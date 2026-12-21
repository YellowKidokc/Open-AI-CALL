import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from . import evidence
from .__main__ import main
from .actions import bindings, developer, offline
from .core import Controller, read, write


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.sources = self.base / 'sources'
        self.sources.mkdir()
        self.run = self.base / 'run'
        self.quotes = ['The observations support the original claim.',
                       'The second experiment failed to reproduce it.']
        for n, text in enumerate(self.quotes):
            (self.sources / f'{n}.txt').write_text(text, encoding='utf-8')

    def engine(self, ask):
        steps, choices = bindings(read(self.run / 'state.json'))
        return Controller(self.run, ask, steps, choices, developer)

    def test_repeat_switch_stop(self):
        Controller.create(self.run, 'goal', 'one', mode='program')
        steps = {'one': Mock(return_value='ok'), 'two': Mock(return_value='done')}
        ask = Mock(side_effect=[dict(action='repeat', instruction='review'),
                                dict(action='switch', step='two'), dict(action='stop')])
        engine = Controller(self.run, ask, steps, lambda *_: list(steps))
        engine.run()
        self.assertEqual(engine.state['status'], 'review')
        self.assertEqual(steps['one'].call_count, 2)
        self.assertEqual(steps['two'].call_count, 1)

    def test_bad_switch_pauses_and_resume_does_not_reexecute(self):
        Controller.create(self.run, 'test', 'one', mode='program')
        step = Mock(return_value='success')
        ask = Mock(side_effect=[dict(action='switch', step='unknown'), dict(action='stop')])
        for expected in ['paused', 'review']:
            engine = Controller(self.run, ask, {'one': step}, lambda *_: ['one'])
            engine.run()
            self.assertEqual(engine.state['status'], expected)
        self.assertEqual(step.call_count, 1)

    def test_budget(self):
        Controller.create(self.run, 'test', 'one', mode='program')
        ask = Mock(return_value=dict(action='repeat', instruction='try again'))
        engine = Controller(self.run, ask, {'one': lambda *_: 'ok'}, lambda *_: ['one'])
        engine.run(calls=2)
        self.assertEqual(ask.call_count, 2)
        self.assertEqual(engine.state['status'], 'paused')
        self.assertIn('budget', engine.state['reason'])

    def test_external_command_rollback(self):
        config = read(Path(__file__).parent / 'Programs/example.json')
        source = Path(__file__).parent / 'Example'
        Controller.create(self.run, 'demo', 'convert', source, mode='program', program=config, local=True)
        engine = self.engine(offline)
        engine.run()
        self.assertTrue((self.run / 'pass-001/failure.json').exists())
        self.assertIn(',}', (self.run / 'start/input.json').read_text())
        self.assertEqual((self.run / 'pass-003/work/count.txt').read_text(), '4')
        self.assertEqual(engine.state['calls'], 0)
        self.assertEqual(engine.state['status'], 'review')

    def test_failed_check_never_advances(self):
        config = {'start': 'a', 'steps': {
            'a': {'run': ['{python}', '-c', 'print("runs")'],
                  'check': ['{python}', '-c', 'raise SystemExit(5)'],
                  'next': ['b']}, 'b': {'run': ['never'], 'next': []}}}
        Controller.create(self.run, 'test', 'a', mode='program', program=config)
        ask = Mock()
        engine = self.engine(ask)
        engine.run()
        self.assertEqual(engine.state['status'], 'paused')
        self.assertEqual(engine.state['checkpoint'], 'start')
        self.assertIn('check exit 5', engine.state['reason'])
        ask.assert_not_called()

    def test_patch_requires_approval_and_recheck(self):
        config = {'steps': {'verify': {'run': ['{python}', '-c',
                   "from pathlib import Path; assert Path('0.txt').read_text() == 'fixed'"],
                    'editable': ['0.txt'], 'next': []}}}
        Controller.create(self.run, 'test', 'verify', self.sources, mode='program', program=config)
        ask = Mock(return_value={'file': '0.txt', 'old': self.quotes[0], 'new': 'fixed'})
        with patch('builtins.input', return_value='n'):
            denied = self.engine(ask)
            denied.run()
        self.assertEqual(denied.state['status'], 'paused')
        with patch('builtins.input', return_value='yes'):
            accepted = self.engine(ask)
            accepted.run()
        self.assertEqual(accepted.state['status'], 'review')
        self.assertEqual((self.sources / '0.txt').read_text(), self.quotes[0])

    def paper(self, n):
        return dict(title=f'Point {n}', argument=f'Evidence [S{n}]', counterargument='Obstacle',
                    reply='Reply', limits='Limits', evidence=[dict(id=f'S{n}', quote=self.quotes[n-1],
                                                                  reason='Evidence')])

    def research_model(self, instruction, data):
        if 'allowed' in data:
            step = data['result']['step']
            if step == 'challenge':
                return dict(action='stop', reason='Read the drafts')
            return dict(action='switch', step={'intake':'screen','screen':'papers','papers':'challenge'}[step])
        if 'previews' in data:
            return dict(shortlist=[dict(id='S1', why='support'), dict(id='S2', why='opposes')])
        if 'papers' in data:
            return dict(verdict='review', critique='Check contrary evidence', next='Replicate')
        return dict(papers=[self.paper(1), self.paper(2)])

    def test_twelve_prompt_queue_review_and_more(self):
        queue = self.base / 'prompts'
        queue.mkdir()
        for i in range(1, 13):
            (queue / f'{i}.md').write_text(f'Question {i}?')
        args = ['research','--queue',str(queue),'--source',str(self.sources),'--out',str(self.run)]
        with patch('Controller.__main__.contact', return_value=self.research_model), redirect_stdout(io.StringIO()):
            self.assertEqual(main(args), 0)
            reports = list(self.run.glob('*/pass-004/work/READ-ME.md'))
            self.assertEqual(len(reports), 12)
            job = reports[0].parents[2]
            more = ['--resume', str(job), '--action', 'more','--prompt', 'Find stronger counterevidence']
            self.assertEqual(main(more), 0)
            self.assertTrue((job / 'pass-008/work/paper-2.md').exists())
            self.assertEqual(read(job/'state.json')['reader'], 'Find stronger counterevidence')
            self.assertEqual(main(['--resume',str(job),'--action','approve']), 0)
            self.assertEqual(read(job/'state.json')['status'], 'approved')

    def test_unsupported_quotes_do_not_reach_challenge(self):
        Controller.create(self.run, 'question', 'intake', mode='research', roots=[str(self.sources)], online=False)
        def bad(system, data):
            result = self.research_model(system, data)
            if 'papers' in result:
                result['papers'][0]['evidence'][0]['quote'] = 'This invented quotation must fail.'
            return result
        engine = self.engine(bad)
        engine.run()
        self.assertEqual(engine.state['status'], 'paused')
        self.assertEqual(engine.state['step'], 'papers')
        self.assertFalse(list(self.run.rglob('paper-*.md')))
        self.assertEqual(len(list(self.run.rglob('failure.json'))), 3)

    def test_intake_dedup_and_abstract_limits(self):
        (self.sources / 'duplicate.txt').write_text(self.quotes[0])
        (self.sources / 'links.txt').write_text('https://example.org/a\n' * 100)
        with patch('Controller.evidence.search', return_value=[
                (f'https://doi.org/10.0000/{i}', 'Title', f'Example abstract long enough to test {i}')
                for i in range(100)]):
            data = evidence.retrieve([self.sources], 'observations', True)
        self.assertEqual(data['total'], 102)
        self.assertEqual(len(data['links']), 101)
        self.assertEqual(len(data['sources']), 100)
        self.assertEqual(data['sources']['S1']['label'], '1/0.txt')
