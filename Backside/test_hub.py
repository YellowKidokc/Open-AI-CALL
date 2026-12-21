import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from . import api, hub
from .props import expand, load_props, select
from .queueing import execute, plan


class HubTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.inbox = self.base / 'Inbox'
        self.outbox = self.base / 'Outbox'
        self.props = load_props(api.HERE / 'Props')

    def add(self, name):
        path = self.inbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('sample material', encoding='utf-8')
        return path

    def test_order(self):
        for name in ['a.txt', 'Other/a.md', 'Series/10.txt', 'Series/2.txt',
                     'Grouping/B/b.txt', 'Grouping/A/a.md', 'Priority/p.txt',
                     'doc.pdf', 'config.txt', '.env', 'a.jpg']:
            self.add(name)
        batches, skipped = plan(self.inbox, 'DP')
        self.assertEqual([b.label for b in batches],
                         ['Priority', 'Series', 'Group / A', 'Group / B', 'Other', 'Loose files'])
        self.assertEqual({p.name for p in skipped}, {'config.txt', 'doc.pdf', 'a.jpg'})
        self.assertTrue(batches[1].serial)
        self.assertEqual([j.path.name for j in batches[1].jobs], ['2.txt', '10.txt'])
        self.assertEqual(len(plan(self.inbox, 'OAI')[1]), 2)

    def test_batch_barriers_and_failure(self):
        self.add('Priority/a.txt')
        self.add('Series/1.txt')
        self.add('Series/2.txt')
        for i in range(30):
            self.add(f'Grouping/Test/{i}.txt')
        barrier = threading.Barrier(30, timeout=10)
        seen = []

        def run(job):
            if job.path.parent.name == 'Test':
                barrier.wait()
            seen.append(job.path.name)
            if job.path.name == 'a.txt':
                raise RuntimeError()

        batches, _ = plan(self.inbox, 'DP')
        self.assertEqual(execute(batches, 30, run, lambda *args: None), 1)
        self.assertEqual(seen[:3], ['a.txt', '1.txt', '2.txt'])
        self.assertEqual(len(seen), 33)
        for invalid in (0, 31):
            with self.assertRaises(ValueError):
                execute(batches, invalid, run, print)

    def test_formats(self):
        for n in range(1, 21):
            path = self.base / f'{n:02}'
            path.mkdir()
            (path / 'prompt.txt').write_text('Same prompt')
            (path / 'template.txt').write_text('Old layout')
        (self.base / '20/template.txt').write_text('Changed layout')
        props = load_props(self.base)
        self.assertEqual(len(select(props, 'all')), 20)
        selected = select(props, '20,2,2')
        self.assertEqual([p.number for p in selected], [2, 20])
        self.assertEqual(selected[0].prompt, selected[1].prompt)
        self.assertIn('Changed layout', selected[1].instructions())
        self.add('a.md')
        first, second = expand(plan(self.inbox, 'DP')[0], selected)
        first.jobs[0].extra.append('First only')
        self.assertFalse(second.jobs[0].extra)

    def test_providers(self):
        for provider, (name, url, model) in api.PROVIDERS.items():
            with patch.dict('os.environ', {name: 'offline'}), patch.object(api, 'parse_config', return_value={}):
                config = api.settings(provider)
            with patch('Controller.team.request.build_opener') as opener, \
                    patch('Controller.team.PRIVATE', self.outbox):
                response = opener.return_value.open.return_value
                response.__enter__.return_value = io.BytesIO(b'{"choices":[{"message":{"content":"reply"}}]}')
                self.assertEqual(api.complete(config, []), 'reply')
                req = opener.return_value.open.call_args.args[0]
                self.assertEqual(req.full_url, url + '/chat/completions')
                self.assertEqual(json.loads(req.data)['model'], model)
                self.assertEqual(req.get_header('Authorization'), 'Bearer offline')

    def launch(self, answers, complete):
        entries = ['2', str(self.inbox), str(self.outbox), *answers]
        with patch('builtins.input', side_effect=entries), patch.object(hub, 'complete', complete), \
                patch.object(hub, 'settings', return_value=('offline', 'test', 'test')), \
                redirect_stdout(io.StringIO()):
            return hub.main('DP')

    def test_confirmation(self):
        self.add('a.txt')
        self.launch(['1', 'no', '', '1', ''], self.fail)
        self.assertFalse(self.outbox.exists())

    def test_edits_skip_and_save(self):
        self.add('a.txt')
        self.add('b.txt')
        requests = []

        def reply(config, messages):
            requests.append(messages[0]['content'])
            return 'response'

        answers = ['1,2', 'shared', '', '1', 'n', '2', 'yes',
                   'extra1', 'extra2', 'extra3', 'extra4', 'extra5',
                   '2', 'yes', '', '31', '1', 'yes']
        self.assertEqual(self.launch(answers, reply), 0)
        self.assertEqual(len(requests), 3)
        self.assertIn('extra5', requests[0])
        self.assertNotIn('extra1', requests[1])
        self.assertTrue(all('shared' in item and 'sample material' in item for item in requests))
        self.assertEqual([p.read_text() for p in self.outbox.rglob('*.txt')], ['response'] * 3)


if __name__ == '__main__':
    unittest.main()
