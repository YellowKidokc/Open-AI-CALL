import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from . import observer, report
from .actions import bindings, developer
from .core import Controller, read


class RepairMemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.source = self.parent / 'source'
        self.source.mkdir()
        (self.source / 'value.txt').write_text('broken')
        (self.source / 'expected.txt').write_text('fixed')
        self.spec = {'start': 'verify', 'steps': {'verify': {
            'run': ['{python}', '-c', 'print("built")'],
            'check': ['{python}', '-c', "from pathlib import Path; assert Path('value.txt').read_text() == Path('expected.txt').read_text()"],
            'editable': ['value.txt'], 'next': []}}}

    def execute(self, name, replacement='fixed', old='broken'):
        folder = self.parent / name
        Controller.create(folder, 'test', 'verify', self.source, mode='program', program=self.spec)
        steps, choices = bindings(read(folder / 'state.json'))
        ask = Mock(return_value=dict(file='value.txt', old=old, new=replacement, reason='Restore required value'))
        engine = Controller(folder, ask, steps, choices, developer)
        with patch('builtins.input', return_value='yes'):
            engine.run()
        events = [json.loads(line) for line in (folder / 'events.jsonl').read_text().splitlines()]
        return engine, ask, events

    def test_verified_patch_reused_without_model_or_prompt(self):
        _, first, _ = self.execute('original')
        first.assert_called_once()
        engine, ask, events = self.execute('next')
        ask.assert_not_called()
        self.assertEqual(engine.state['calls'], 0)
        repair, = [e for e in events if e['event'] == 'repair']
        self.assertEqual(repair['reused']['run'], 'original')
        self.assertEqual([e['outcome'] for e in events if e['event'] == 'recheck'], ['pass'])
        self.assertEqual((self.source / 'value.txt').read_text(), 'broken')
        report.render(engine.root)
        self.assertIn('Previously verified in original', (engine.root / 'Review.html').read_text(encoding='utf-8'))

    def test_rejected_fix_is_skipped(self):
        old, _, _ = self.execute('rejected')
        observer.human(old.root, old.state, 'reject')
        _, ask, _ = self.execute('next')
        ask.assert_called_once()

    def test_tampered_copy_is_skipped(self):
        old, _, _ = self.execute('tampered')
        (old.root / 'pass-001/repair/value.txt').write_text('changed')
        _, ask, _ = self.execute('next')
        ask.assert_called_once()

    def test_different_input_and_different_program_are_skipped(self):
        self.execute('original')
        (self.source / 'value.txt').write_text('other')
        _, ask, _ = self.execute('changed', old='other')
        ask.assert_called_once()
        self.spec['steps']['verify']['run'][-1] = 'print("new build")'
        _, ask, _ = self.execute('different', old='other')
        ask.assert_called_once()

    def test_failed_replay_restores_original_before_normal_repair(self):
        self.execute('old')
        (self.source / 'expected.txt').write_text('different')
        engine, ask, events = self.execute('new', 'different')
        ask.assert_called_once()
        self.assertEqual(ask.call_args.args[1]['files']['value.txt'], 'broken')
        self.assertEqual([e['outcome'] for e in events if e['event']=='recheck'], ['fail','pass'])
        self.assertEqual(engine.state['status'], 'review')

    def test_rejecting_replay_retires_original(self):
        self.execute('original')
        reused, ask, _ = self.execute('reuse')
        ask.assert_not_called()
        observer.human(reused.root, reused.state, 'reject')
        _, fallback, _ = self.execute('after-rejection')
        fallback.assert_called_once()

    def test_missing_history_or_failed_check_cannot_supply_patch(self):
        old, _, _ = self.execute('old')
        log = old.root / 'events.jsonl'
        events = [json.loads(line) for line in log.read_text().splitlines()]
        for event in events:
            if event['event'] == 'recheck':
                event['outcome'] = 'fail'
        log.write_text(''.join(json.dumps(e) + '\n' for e in events))
        _, ask, _ = self.execute('next')
        ask.assert_called_once()
