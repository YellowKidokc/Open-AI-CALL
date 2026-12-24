import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from .loops import __main__ as front
from .loops.__main__ import choose, collect
from .loops.binary import compare
from .loops.research import research, check
from .loops.resources import launch


class Loops(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_paths_and_router(self):
        src = self.root / 'doc.md'
        src.write_text('private text')
        for name in ('doc.preview.html', '.env', 'config.txt', 'doc.checks.json'):
            (self.root / name).touch()
        files = collect([str(self.root), str(src)])
        self.assertEqual(files, [src])
        ask = Mock(return_value={'loop': 'publish-preview', 'style': 'reading'})
        self.assertEqual(choose(ask, 'layout', files), [('publish-preview', 'reading', 'layout')])
        self.assertNotIn('private text', str(ask.call_args))
        ask.return_value = {'loop': 'some command'}
        with self.assertRaises(ValueError):
            choose(ask, 'anything', files)

    @patch.object(front, 'catalog', return_value={'prediction': ['frequency_baseline'], 'pipeline': []})
    def test_plan_rules(self, _):
        def plan(*loops):
            steps = [dict(loop=k, task='part ' + k) for k in loops]
            return choose(Mock(return_value={'steps': steps, 'reason': 'why'}), 'all of it', [])
        self.assertEqual(plan('deep-research', 'develop-page', 'forecast'), [
            (k, 'original', 'part ' + k) for k in ('deep-research', 'develop-page', 'forecast')])
        self.assertEqual(plan('pipeline')[0][0], 'pipeline')
        for bad in ([], ['html'] * 4, ['html', 'pipeline'], ['html', 'rm -rf']):
            with self.assertRaises(ValueError):
                plan(*bad)
        with patch.object(front, 'catalog', return_value={}), self.assertRaises(ValueError):
            plan('forecast')

    def run_plan(self, results):
        source = self.root / 'source.md'
        source.write_text('evidence')
        plan = [(k, 'original', k) for k in ('deep-research', 'develop-page', 'audit')]
        with patch.object(front, 'choose', return_value=plan), patch.object(front, 'yes', return_value=True), \
                patch.object(front, 'settings', return_value=('key', 'url', 'model')), \
                patch.object(front, 'execute', side_effect=results) as execute, \
                patch('sys.argv', ['loops', '--loop', 'auto', '--prompt=do it', str(source)]):
            return front.main(), execute.call_args_list, source

    def test_drafts_reach_pages_but_never_evidence(self):
        paper = self.root / 'paper-1.md'
        code, calls, source = self.run_plan([(0, [paper]), (0, [paper]), (0, [])])
        self.assertFalse(code)
        self.assertEqual([c.args[3] for c in calls], [[source], [paper], [source]])
        self.assertEqual(calls[1].args[4], [str(paper)])

    def test_failed_step_stops_the_plan(self):
        code, calls, _ = self.run_plan([(1, [])])
        self.assertEqual((code, len(calls)), (1, 1))

    def test_binary(self):
        candidates = ['rain', 'sun']
        result = compare('Weather?', candidates,
                         lambda q, options: next(o['label'] for o in options if o['text'] == 'sun'))
        self.assertEqual(result['winner'], 1)
        self.assertIsNone(compare('Weather?', candidates, lambda q, options: options[0]['label'])['winner'])
        self.assertIsNone(compare('Weather?', candidates, lambda *_: 'guess')['winner'])

    def test_audit_revision(self):
        quote = 'The intervention had no measurable effect.'
        draft = dict(answer='No effect detected [S1].', gaps='Limited sample.',
                     rows=[dict(claim='The effect was detected', source='S1',
                                quote=quote, reason='Null result', verdict='contradicted')])
        ask = Mock(side_effect=[{}, draft, {'pass': False, 'feedback': 'Check context'},
                                draft, {'pass': True}])
        research('audit', 'Effect?', {'paper.md': quote}, self.root, ask)
        self.assertIn(quote, (self.root / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(ask.call_count, 5)
        self.assertTrue(check(draft, {'S1': 'unrelated text'}, 'audit'))

    def test_brief_requires_second_source_and_stops(self):
        quote = 'Records were incomplete.'
        draft = dict(answer='Missing [S1]', gaps='unknown',
                     rows=[dict(claim='Missing', source='S1', quote=quote,
                                reason='No data', verdict='limitation')])
        ask = Mock(return_value=draft)
        with self.assertRaises(ValueError):
            research('brief', 'Missing?', {'A': quote, 'B': 'other'}, self.root, ask)
        self.assertEqual(ask.call_count, 3)
        self.assertFalse((self.root / 'report.md').exists())

    @patch('Backside.loops.resources.window')
    @patch('Backside.loops.resources.catalog', return_value={'prediction': ['frequency']})
    def test_launch_gate(self, catalog, run):
        launch('prediction', 'arbitrary input', lambda _: False)
        run.assert_not_called()
        launch('prediction', 'arbitrary input', lambda _: True)
        self.assertNotIn('arbitrary input', str(run.call_args))
        self.assertEqual(run.call_args.args[0][-1], 'gui/app.py')

    @unittest.skipUnless(shutil.which('node') and importlib.util.find_spec('markdown_it'),
                         'Install loop requirements and Node')
    def test_template(self):
        from .loops.pages import prepare
        work = self.root / 'out'
        work.mkdir()
        src = self.root / 'Title.md'
        text = 'Some content with **weight** and $&.\n\n## Section\n\nMore words.'
        src.write_text(text)
        page = prepare(src, work).read_text(encoding='utf-8')
        self.assertEqual(src.read_text(), text)
        self.assertIn('<strong>weight</strong>', page)
        self.assertNotIn('%%READER_LAYER', page)
        report = json.loads((work / 'Title.checks.json').read_text())
        self.assertTrue(report['shell']['ok'])
        self.assertEqual(len(report['unchecked']), 7)
        self.assertEqual(report['added_to_copy'], ['title', 'production footer'])
