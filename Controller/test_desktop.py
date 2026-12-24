import io
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch, Mock

from . import team, desk, memory
from .actions import css_page, html_page
from .core import Controller, read, write


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for context in (patch.object(team,'PRIVATE',self.base/'private'),
                        patch.dict(os.environ,dict(PAPER_ID='P1',PAPER_TITLE='Test one',
                            LOOP_CALL_CAP='40',LOOP_BUDGET_USD='0',LOOP_USD_PER_MILLION='1',
                            TEAM_PREAMBLE='',LOOP_OFFLINE='0'))):
            context.start()
            self.addCleanup(context.stop)
        self.config = ('testing-credential', 'https://example.org', 'model')

    def test_parallel_rotation_and_cap(self):
        def reserve(_):
            return team.reserve('model',[],512)[0]
        with patch.dict(os.environ,{'LOOP_CALL_CAP':'30'}), ThreadPoolExecutor(30) as pool:
            self.assertEqual(len(set(pool.map(reserve,range(30)))),30)
            with self.assertRaisesRegex(ValueError,'call limit'):
                reserve(31)
        with closing(team.database()) as db:
            methods = [r[0] for r in db.execute('SELECT method FROM calls ORDER BY rowid')]
        self.assertEqual(methods,list(team.METHODS)*5)
        with patch.dict(os.environ,{'PAPER_ID':'other'}):
            self.assertEqual(team.reserve('model',[],512)[-1],team.METHODS[0])

    def test_envelope(self):
        reply = {'WHAT CHANGES THE PAPER':'Check claim one.', 'result':{'loop':'html'}, 'Open floor':'Missing source.'}
        response = dict(choices=[dict(message=dict(content=json.dumps(reply)))],usage=dict(total_tokens=200))
        with patch.object(team.request,'build_opener') as opener:
            handle = opener.return_value.open
            handle.return_value.__enter__.return_value = io.BytesIO(json.dumps(response).encode())
            answer = team.complete(self.config,[dict(role='system',content='Route this job')])
        self.assertEqual(json.loads(answer),reply['result'])
        message = json.loads(handle.call_args.args[0].data)['messages'][0]['content']
        self.assertTrue(message.startswith('You are part of the team.'))
        self.assertIn('Paper: P1 — Test one',message)
        self.assertNotIn('{{',message)
        self.assertLess(message.index('Open floor'),message.index('Route this job'))
        folder, = (team.PRIVATE/'Reviews').iterdir()
        self.assertEqual((folder/'WHAT CHANGES THE PAPER.md').read_text(),'Check claim one.')
        self.assertEqual((folder/'Open floor.md').read_text(),'Missing source.')
        self.assertAlmostEqual(read(folder/'metadata.json')['cost'],0.0002)
        reply['result']='1234'
        self.assertEqual(team.unpack(json.dumps(reply),True)[0],'1234')

    @unittest.skipUnless(os.name == 'nt' or os.getenv('DISPLAY'), 'Needs a display')
    def test_window_starts_ready_to_type(self):
        import tkinter
        from . import gui
        window = tkinter.Tk()
        self.addCleanup(window.destroy)
        app = gui.App(window)
        self.assertEqual((app.title.get(), app.answer.get(), app.paper.get()), ('', '', ''))
        self.assertEqual((app.loop.get(), app.local.get()), ('DeepSeek auto', False))

    def test_plain_sections(self):
        text = '## WHAT CHANGES THE PAPER\n\nQuote.\n## Notes\nOther\n## Open floor\nQuestion'
        self.assertEqual(team.unpack(text,False),(text,'Quote.','Question'))

    def test_spending_and_secret_block_before_http(self):
        with patch.object(team.request,'build_opener') as opener:
            with patch.dict(os.environ,{'LOOP_BUDGET_USD':'0.00001'}):
                with self.assertRaisesRegex(ValueError,'spending'):
                    team.complete(self.config,[])
            with self.assertRaisesRegex(ValueError,'Credential'):
                team.complete(self.config,[dict(role='user',content=self.config[0])])
            opener.assert_not_called()

    def test_environment_only(self):
        from Backside import api
        with patch.dict(os.environ,{'OPENAI_API_KEY':''}), patch.object(
                api,'parse_config',return_value={'OPENAI_API_KEY':'file-value'}):
            self.assertFalse(api.settings('OAI')[0])

    def test_program_discovery_and_repair_family(self):
        cfg = read(desk.PROGRAMS/'example.json')
        write(self.base/'new.json',cfg)
        write(self.base/'bad.json',{})
        with patch.object(desk,'PROGRAMS',self.base):
            self.assertEqual(list(desk.discover_programs()),['program/new'])
        left = dict(cfg,repair_family='example')
        right = dict(left,start='count')
        self.assertTrue(memory.compatible(left,right,'count'))
        self.assertFalse(memory.compatible(cfg,right,'count'))
        self.assertFalse(memory.compatible(left,dict(right,steps={'count':{}}),'count'))

    def test_stall_and_redirect(self):
        root = self.base/'job'
        Controller.create(root,'test','build')
        ask = Mock(return_value={'action':'repeat','instruction':'retry'})
        engine = Controller(root,ask,{'build':lambda *_:'same'},lambda *_:['build'])
        engine.run()
        self.assertEqual(ask.call_count,2)
        self.assertEqual(engine.state['status'],'paused')
        self.assertIn('three times',engine.state['reason'])
        ask.return_value = {'action':'stop'}
        engine.run()
        self.assertEqual(engine.state['attempts'],3)
        self.assertEqual(engine.state['status'],'review')

    def test_failed_css_rebuilds_from_repaired_markdown(self):
        root = self.base/'page'
        Controller.create(root,'check','html',mode='page',document='demo.md',original=str(self.base/'demo.md'))
        (root/'start/demo.md').write_text('bad')
        seen = []
        def build(source,out,media):
            page = out/'page.html'
            page.write_text(source.read_text())
            write(out/'page.checks.json',{'shell':{'ok':True},'unchecked':[]})
            return page
        def layout(page,*_):
            seen.append(page.read_text())
            if seen[-1]=='bad':
                raise ValueError('layout error')
            write(page.parent/'layout.json',[[dict(overflow=0,broken=[],wide=[])]])
        def repair(engine,step,copy,issue):
            (copy/'demo.md').write_text('fixed')
            return True
        engine = Controller(root,Mock(return_value={'action':'switch','step':'css'}),
            {'html':html_page,'css':css_page},lambda step,_:['css'] if step=='html' else [],repair)
        with patch('Backside.loops.pages.prepare',build),patch('Backside.loops.pages.style_loop',layout):
            engine.run()
        self.assertEqual(seen,['bad','fixed'])
        self.assertEqual(engine.state['status'],'review')
        self.assertEqual((root/'start/demo.md').read_text(),'bad')
