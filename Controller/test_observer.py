import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from . import observer, report
from .__main__ import main
from .actions import bindings, developer, offline
from .core import Controller, read


class ObserverTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / 'trial'
        self.source = Path(__file__).parent / 'Example'
        self.config = read(self.source.parent / 'Programs/example.json')

    def events(self):
        return [json.loads(line) for line in (self.root / 'events.jsonl').read_text().splitlines()]

    def demo(self):
        Controller.create(self.root, 'demo', 'convert', self.source, local=True,
                          mode='program', program=self.config)
        steps, choices = bindings(read(self.root / 'state.json'))
        with redirect_stdout(io.StringIO()):
            Controller(self.root, offline, steps, choices, developer).run()
        report.render(self.root)
        return read(self.root / 'state.json')

    def test_order_and_repair_provenance(self):
        state = self.demo()
        events = self.events()
        first = [e['event'] for e in events if e['attempt'] == 1]
        self.assertLess(first.index('forecast'), first.index('command_start'))
        self.assertLess(first.index('failure'), first.index('repair'))
        repair, = [e for e in events if e['event'] == 'repair']
        self.assertIn('JSONDecodeError', repair['trigger'])
        self.assertEqual(repair['outcome'], 'awaiting recheck')
        change, = repair['changes']
        self.assertEqual(change['file'], 'input.json')
        self.assertNotEqual(change['before'], change['after'])
        self.assertIn(',}', change['diff'])
        recheck, = [e for e in events if e['event'] == 'recheck']
        self.assertEqual((recheck['repair_pass'], recheck['attempt'], recheck['outcome']), (1, 2, 'pass'))
        work = self.root / state['checkpoint']
        self.assertEqual({p.name for p in work.iterdir()}, {'input.json','output.txt','count.txt'})
        self.assertIn('Recheck on pass 2', (self.root / 'Review.html').read_text(encoding='utf-8'))
        self.assertEqual(state['opinion']['resolution']['samples'], 0)
        self.assertEqual(state['calls'], 0)

    def test_failed_repairs_are_not_confirmed(self):
        self.config['steps']['convert']['repair'] = ['{python}', '-c', 'print("no change")']
        state = self.demo()
        self.assertEqual(state['status'], 'paused')
        self.assertEqual(state['opinion']['resolution']['guess'], 'no')
        self.assertEqual([e['outcome'] for e in self.events() if e['event']=='recheck'], ['fail','fail'])
        self.assertFalse(any(e.get('changes') for e in self.events()))

    def test_nlp_conflict_in_director_and_report(self):
        Controller.create(self.root, 'goal', 'test', mode='program',
                          program={'steps': {'test': {'check': ['check']}}})
        ask = Mock(return_value={'action':'stop','reason':'Let the reader decide.'})
        steps = {'test': lambda *_: 'Tests passed. Main issue still not solved. <script>alert()</script>'}
        engine = Controller(self.root, ask, steps, lambda *_: ['test'])
        engine.run()
        opinion = ask.call_args.args[1]['advisory']
        self.assertEqual(opinion['resolution']['guess'], 'yes')
        self.assertEqual(opinion['nlp']['opinion'], 'concern')
        self.assertTrue(opinion['flags'])
        if observer.GUI.exists():
            self.assertIn('frequency_baseline', opinion['forecast']['votes'])
            self.assertIn('keywords', opinion['nlp'])
        report.render(self.root)
        page = (self.root / 'Review.html').read_text(encoding='utf-8')
        self.assertIn('NLP found unresolved', page)
        self.assertNotIn('<script>', page)
        self.assertEqual(engine.state['status'], 'review')

    def test_feedback_changes_next_prediction_without_scoring_guesses(self):
        for index in range(3):
            self.root = self.base / str(index)
            state = self.demo()
            self.assertEqual(state['opinion']['resolution']['samples'], index)
            self.assertEqual(main(['--resume',str(self.root),'--action','reject','--prompt','Still broken']), 0)
            self.assertEqual(read(self.root / 'state.json')['status'], 'needs_work')
        self.root = self.base / 'next'
        state = self.demo()
        guess = state['opinion']['resolution']
        self.assertEqual((guess['samples'], guess['guess'], guess['basis']), (3, 'no', 'history'))
        self.assertEqual(state['opinion']['outcome'], 'pass')
        self.assertEqual(state['status'], 'review')

    def vote(self, votes, rows=3):
        state = dict(mode='program', step='test', attempts=1, program={})
        for n in range(rows):
            observer.score(self.base / f'old{n}', state, 'pass', 'yes', 'yes', {'good': 'yes', 'bad': 'no', 'quiet': 'abstain'})
        with patch.object(observer, 'BASELINES', (Mock(return_value=Mock(**{'predict.return_value.top.value': 'yes'})),)), \
                patch.object(observer, 'bridge', **votes) as bridge:
            return observer.forecast(self.root, state, 'pass', 'default'), bridge

    def test_all_engines_vote_by_majority(self):
        result, bridge = self.vote(dict(return_value={'votes': {
            'a': 'no', 'b': 'no', 'c': 'yes', 'd': 'abstain', 'ensemble_weighted': 'yes'}}))
        self.assertEqual((result['guess'], result['basis']), ('no', 'history'))
        self.assertEqual(bridge.call_args.kwargs['rates'], {'good': 1, 'bad': 0})

    def test_ties_and_broken_engines_fall_back(self):
        tied, _ = self.vote(dict(return_value={'votes': {'a': 'no', 'b': 'yes'}}))
        self.assertEqual((tied['guess'], tied['basis']), ('default', 'rule'))
        broken, _ = self.vote(dict(side_effect=ValueError('engine crashed')))
        self.assertEqual(broken['guess'], 'yes')

    @unittest.skipUnless((observer.GUI / 'harness/registry.py').is_file(), 'Connect Prediction_GUI')
    def test_real_engines(self):
        samples = [(f'2026-01-0{n}T00:00:00+00:00', 'yes') for n in range(1, 7)]
        votes = observer.bridge('vote', samples=samples, rates={})['votes']
        self.assertEqual(votes['frequency_baseline'], 'yes')
        self.assertEqual(votes['ensemble_weighted'], 'yes')

    def test_unknown_and_negated_signals(self):
        self.assertEqual(observer.second_opinion('No errors. Verified.')['opinion'], 'positive')
        self.assertEqual(observer.second_opinion('Not resolved.')['opinion'], 'concern')
        self.assertEqual(observer.second_opinion('')['opinion'], 'unclear')
