"""Desktop registry, history and worker. Importing this module does not start Tk."""
import builtins
from collections import defaultdict
from contextlib import closing
import json
import os
import sys

from . import observer, team
from .core import read, programs

HERE = team.HERE
RUNS = HERE / 'Runs'
PROGRAMS = HERE / 'Programs'
ROOT = HERE.parent


def registry():
    from Backside.loops.__main__ import ROUTES
    from Backside.loops.resources import catalog
    result = {'Repair demo': ('demo', None), 'Markdown → HTML + CSS': ('page', None),
              'Research or prompt queue': ('research', None), 'DeepSeek auto': ('auto', None)}
    for name in dict.fromkeys([*ROUTES, *catalog()]):
        if name not in ('develop-page', 'deep-research'):
            result[name.upper() if name in ('oai', 'dp') else name] = (name, None)
    for path in discover_programs().values():
        result['Program / '+path.stem] = ('program', str(path))
    return result


def discover_programs():
    result = {}
    for path in sorted(PROGRAMS.glob('*.json')):
        if path.is_symlink():
            continue
        try:
            cfg = read(path)
            steps, _ = programs(cfg)
            if cfg['start'] in steps:
                result['program/'+path.stem] = path
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            continue
    return result


def history():
    for file in sorted(RUNS.glob('*/state.json'), key=lambda p: -p.stat().st_mtime):
        if file.parent.is_symlink():
            continue
        try:
            state = read(file)
            yield file.parent, state
        except (OSError, ValueError):
            continue


def score():
    rows = defaultdict(lambda: dict(passes=0, checks=0, predictions=0, correct=0, reused=0,
                                    calls=0, cost=0, unknown=0))
    modes = {}
    for folder, state in history():
        label = state['mode']
        if label == 'program':
            label += ' / '+state.get('program', {}).get('start', 'unknown')
        modes[folder.name] = label
        row = rows[label]
        try:
            events = (folder/'events.jsonl').read_text(encoding='utf-8').splitlines()
        except OSError:
            continue
        for line in events:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e['event'] == 'assessment':
                o = e['opinion']
                if o['outcome'] in ('pass','fail'):
                    row['checks'] += 1
                    row['passes'] += o['outcome']=='pass'
                    guess = o['forecast']['guess']
                    if guess in ('yes','no'):
                        row['predictions'] += 1
                        row['correct'] += (guess=='yes') == (o['outcome']=='pass')
            if e['event']=='repair' and e.get('reused'):
                row['reused'] += 1
    with closing(team.database()) as db:
        for run,name,cost in db.execute('SELECT run,name,cost FROM calls'):
            row = rows[modes.get(run, name.split(' / ')[0])]
            row['calls'] += 1
            row['cost'] += cost or 0
            row['unknown'] += cost is None
    return rows


def engine_score():
    """Per-engine hits on loop checks and reader decisions. Kept apart from Prediction_GUI's own history."""
    if not (RUNS / '.opinions.sqlite3').is_file():
        return []
    with closing(observer.database(RUNS / 'any')) as db:
        return db.execute('''SELECT engine, sum(guess=outcome), count(*) FROM engine_votes
                             GROUP BY engine ORDER BY 1.0*sum(guess=outcome)/count(*) DESC, engine''').fetchall()


def dispatch(job):
    from .__main__ import main
    from Backside.loops import __main__ as loops
    mode, program = job['loop']
    paths = job['sources']
    task = job['task']
    local = job['local']
    action = job.get('action')
    if action:
        args = ['--resume', job['folder'], '--action', action]
        if action == 'more' and not task:
            raise ValueError('Add a request for evidence in the feedback box.')
    elif mode in ('demo','program','page','research'):
        args = [mode]
        if mode=='page':
            args.extend(['--style',job['style']])
        if mode in ('program','page') and len(paths)!=1:
            raise ValueError('Select one Markdown file for publishing or one folder for a program.')
        if program:
            args += ['--program', program]
        if mode=='research' and not task:
            args += ['--queue', str(HERE/'Prompts')]
    else:
        if local and mode not in ('html','css','publish-preview','snapshot','forecast'):
            raise ValueError('Switch off Local only to enable this provider or external tool.')
        if local and not paths and mode != 'forecast':
            raise ValueError('Select local source files first.')
        if mode in ('oai','dp') and (task or paths):
            raise ValueError('For DP/OAI clear the sources and task. Choose inbox and instructions in the guided prompts.')
        style = [] if mode == 'auto' else ['--style',job['style']]
        sys.argv = ['loops','--loop',mode,'--prompt='+task,*style,*paths]
        return loops.main()
    if local:
        args += ['--local']
    if job['online'] and not local:
        args += ['--online']
    if task:
        args += ['--prompt='+task]
    for path in paths:
        args += ['--source='+path]
    return main(args)


def worker():
    job = json.loads(sys.stdin.readline())
    def prompt(message=''):
        print('\n'+job['marker']+json.dumps(message), flush=True)
        answer = sys.stdin.readline()
        if not answer:
            raise EOFError('Window closed')
        return json.loads(answer)
    builtins.input = prompt
    if job['local']:
        os.environ['LOOP_OFFLINE'] = '1'
        for key in ('OPENAI_API_KEY','DEEPSEEK_API_KEY','OPENROUTER_API_KEY','EXA_API_KEY'):
            os.environ.pop(key, None)
    try:
        return dispatch(job)
    except Exception as exc:
        print('Stopped:', exc)
        return 1


if __name__ == '__main__':
    sys.exit(worker())
