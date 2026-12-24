"""Universal loop controller. Run with python -m Controller."""
import argparse
import json
import os
import re
import shutil
from pathlib import Path
from .team import complete, context

from . import report, observer
from .actions import bindings, developer, offline
from .core import Controller, Review, read, write

HERE = Path(__file__).resolve().parent
RUNS = HERE / 'Runs'
PROMPTS = HERE / 'Prompts'
SOURCES = HERE / 'Sources'


def yes(message):
    return input(message + ' [y/N] ').strip().lower() in ('yes', 'y')


def path(value):
    return Path(value.strip().strip('"')).expanduser().resolve(strict=True)


def provider():
    try:
        from Backside.api import settings
    except ModuleNotFoundError:
        config = os.getenv('DEEPSEEK_API_KEY'), 'https://api.deepseek.com', os.getenv('DEEPSEEK_MODEL', 'deepseek-v4-flash')
    else:
        config = settings('DP')
    if not config[0]:
        raise Review('Set DEEPSEEK_API_KEY or choose local mode.')

    def ask(instruction, data):
        reply = complete(config, [{'role': 'system', 'content': instruction},
                                  {'role': 'user', 'content': json.dumps(data, ensure_ascii=False)}])
        return json.loads(reply.strip().removeprefix('```json').removesuffix('```').strip())
    return ask


def contact(local, online, count, calls):
    if online and not yes('Allow Crossref searches using the prompt and follow-up terms?'):
        raise Review('Search declined. Rerun with online search off.')
    if local:
        return offline
    ask = provider()
    if not yes(f'{count} job(s), at most {calls * count} DeepSeek calls. Send prompts, excerpts, '
               'results, errors and any registered editable text? Charges may apply.'):
        raise Review('Cancelled before calling DeepSeek.')
    return ask


def run_job(root, ask, args):
    state = read(root / 'state.json')
    steps, choices = bindings(state)
    engine = Controller(root, ask, steps, choices, developer)
    title = state.get('paper_title') or (Path(state['document']).stem if state.get('document') else state['task'])
    with context(run=root.name, title=title, paper=state.get('paper_id')):
        engine.run(limit=args.steps, calls=args.calls)
    s = engine.state
    report.render(root)
    print('Open:', root / 'Review.html')
    print(s['status'], s['reason'], '\nRun:', root, '\nCurrent copy:', root / s['checkpoint'])
    if s['status'] == 'review' and s['mode'] == 'research':
        print('Read:', root / s['checkpoint'] / 'READ-ME.md')
    return s['status']


def new_run(parent, label):
    parent.mkdir(parents=True, exist_ok=True)
    from uuid import uuid4
    return parent / (re.sub('[^a-zA-Z0-9_-]', '_', label)[:40] + '-' + uuid4().hex[:10])


def prompts(folder):
    def natural(p):
        return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', p.name.lower())]
    return sorted([p for p in folder.iterdir() if p.suffix.lower() in ('.md', '.txt')
                   and not p.is_symlink() and p.is_file() and not p.name.startswith('.')
                   and p.name.lower() != 'config.txt'], key=natural)


def review(args):
    root = path(args.resume)
    state = read(root / 'state.json')
    print(state['task'], state['status'], state['reason'], sep='\n')
    print('Current copy:', root / state['checkpoint'])
    if state['status'] == 'approved':
        return 0
    action = args.action or input('resume / more / approve / reject / quit [quit] ').lower().strip()
    if action in ('approve', 'reject'):
        if state['status'] != 'review' or (state['mode'] == 'research' and
                                           state['step'] != 'challenge'):
            raise Review('Approval requires completed checks and, for research, a challenged pair.')
        reason = args.prompt or ('Approved by operator' if action == 'approve' else 'Marked unresolved by operator')
        observer.human(root, state, action, reason)
        state.update(status='approved' if action == 'approve' else 'needs_work', reason=reason)
        if action == 'reject':
            state['reader'] = reason
            state['feedback'] = reason
        write(root / 'state.json', state)
        report.render(root)
        print(state['status'], 'Recorded locally.')
        return 0
    if action not in ('resume', 'more'):
        return 0
    if action == 'resume' and args.prompt:
        state['reader'] = args.prompt
        state['feedback'] = args.prompt
    if action == 'more':
        if state['mode'] != 'research':
            raise Review('More evidence is for research jobs. Use resume for another program pass.')
        feedback = args.prompt or input('What evidence or argument should change? ')
        for source in args.source:
            if str(path(source)) not in state['roots']:
                state['roots'].append(str(path(source)))
        state['reader'] = feedback
        if any(root == Path(r) or Path(r) in root.parents for r in state['roots']):
            raise Review('Keep the run separate from source folders.')
        prior = root / state['checkpoint'] / 'challenge.json'
        if prior.is_file():
            feedback += '\nPrior critique: ' + str(read(prior))[:1200]
        state.update(step='intake', feedback=feedback, failures=0, online=args.online)
        state.pop('pending', None)
    if state['mode'] == 'program':
        print(json.dumps(state['program'], indent=2))
        if not yes('Run these trusted commands from the saved checkpoint?'):
            return 0
    if state['status'] in ('repair', 'running'):
        if not yes('An interrupted command may have external effects. Retry from its saved input?'):
            return 0
    if state['mode'] == 'research' and not state['roots']:
        raise Review('Supply a source folder.')
    state['local'] = args.local
    if os.getenv('LOOP_OFFLINE') == '1':
        state['online'] = False
    if args.local and state['mode'] == 'research' and (state['step'] != 'intake' or state.get('pending')):
        raise Review('Local research mode only indexes sources. Use more to reindex.')
    ask = contact(args.local, state.get('online', False), 1, args.calls)
    observer.human(root, state, action, state.get('reader', ''))
    state.update(status='ready', failures=0)
    write(root / 'state.json', state)
    return int(run_job(root, ask, args) in ('paused', 'incomplete'))


def main(argv=None, results=None):
    """Run a job. Pass a list as results to receive the finished run folders."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['research', 'page', 'program', 'demo', 'review'], nargs='?')
    parser.add_argument('--source', action='append', default=[])
    parser.add_argument('--prompt')
    parser.add_argument('--queue', type=Path)
    parser.add_argument('--program', type=Path)
    parser.add_argument('--out', type=Path, default=RUNS)
    parser.add_argument('--steps', type=int, default=int(os.getenv('LOOP_STEPS', '10')))
    parser.add_argument('--calls', type=int, default=int(os.getenv('LOOP_CALLS', '24')))
    parser.add_argument('--style', choices=['original','compact','reading'], default='original')
    parser.add_argument('--online', action='store_true')
    parser.add_argument('--local', action='store_true')
    parser.add_argument('--resume')
    parser.add_argument('--action', choices=['resume', 'more', 'approve', 'reject'])
    args = parser.parse_args(argv)
    if not 1 <= args.steps <= 50 or not 1 <= args.calls <= 100:
        raise Review('Set steps from 1 to 50 and calls from 1 to 100.')
    interactive = not args.mode and not args.resume
    if interactive:
        menu = 'research / program / demo / review'
        if (HERE.parent / 'Backside/loops/pages.py').is_file():
            menu += ' / page'
        args.mode = input(menu + ' [research] ').strip().lower() or 'research'
    if args.mode == 'review' or args.resume:
        if interactive:
            for folder in sorted(args.out.glob('*/state.json'), key=lambda f: -f.stat().st_mtime)[:12]:
                print(folder.parent.name, read(folder)['status'])
            name = input('Run name or folder: ').strip().strip('"')
            args.resume = str(args.out / name)
            args.action = input('resume / more / approve / reject / quit [quit] ').strip() or 'quit'
            if args.action == 'reject':
                args.prompt = input('What is still unresolved? ')
            if args.action == 'more':
                extra = input('Extra source folder (Enter to reuse existing sources): ').strip()
                if extra:
                    args.source.append(extra)
                args.online = yes('Include Crossref?')
            if args.action in ('resume', 'more'):
                args.local = yes('Local only, without AI?')
        if not args.resume:
            raise Review('Provide --resume RUN_FOLDER')
        return review(args)
    is_demo = args.mode == 'demo'
    if is_demo:
        args.mode, args.local = 'program', True
        args.source, args.program = [str(HERE / 'Example')], HERE / 'Programs/example.json'
        args.prompt = 'Repair JSON, verify the conversion and count words.'
    elif interactive:
        args.local = yes('Local only, without AI?')
    parent = args.out.resolve()
    jobs = []
    if args.mode == 'research':
        if interactive:
            args.prompt = input('Research question (Enter for all files in Controller/Prompts): ').strip()
            for n in range(2):
                value = input('Source file or folder (Enter to finish, default Controller/Sources): ').strip()
                if not value:
                    break
                args.source.append(value)
            args.online = yes('Include online Crossref searches?')
        roots = [str(path(x)) for x in args.source] or [str(SOURCES)]
        if any(parent == Path(r) or Path(r) in parent.parents for r in roots):
            raise Review('Keep run folders outside your source tree.')
        print('Sources:', *roots)
        tasks = [('research', args.prompt)] if args.prompt else [
            (p.stem, p.read_text(encoding='utf-8-sig').strip()) for p in prompts(args.queue or PROMPTS)]
        if not tasks or any(not text.strip() for _, text in tasks):
            raise Review('Use one question per nonempty .txt or .md file in Controller/Prompts.')
        for label, task in tasks:
            print(label, task[:100])
            jobs.append((label, dict(task=task, start='intake', roots=roots, online=args.online)))
    elif args.mode == 'program':
        if not args.program:
            choices = sorted((HERE / 'Programs').glob('*.json'))
            for n, file in enumerate(choices, 1):
                print(n, file.name)
            value = input('Program number or JSON file: ').strip()
            args.program = choices[int(value)-1] if value.isdecimal() and 1 <= int(value) <= len(choices) else path(value)
        config = read(args.program)
        steps, _ = bindings(dict(mode='program', program=config))
        if config['start'] not in steps:
            raise Review('The program needs a registered start step.')
        source = path(args.source[0] if args.source else input('Working folder to copy: '))
        if source == parent or source in parent.parents or not source.is_dir():
            raise Review('Choose a working directory outside the run tree.')
        print(json.dumps(config, indent=2))
        if not is_demo and not yes(
                'Trust these commands and allow reruns? They have normal system access.'):
            return 0
        jobs.append(('program', dict(task=args.prompt or input('Goal: '), start=config['start'],
                                     source=source, program=config)))
    elif args.mode == 'page':
        if not (HERE.parent / 'Backside/loops/pages.py').is_file():
            raise Review('The FTP page adapter needs the full hub package.')
        md = path(args.source[0] if args.source else input('Markdown file: '))
        if md.suffix.lower() not in ('.md', '.markdown'):
            raise Review('Choose a Markdown file')
        jobs.append(('page', dict(task=args.prompt or 'Build HTML, then verify CSS and layout.',
                                  start='html', style=args.style, document=md.name, original=str(md))))
    else:
        raise Review('Unknown mode')
    ask = contact(args.local, args.online, len(jobs), args.calls)
    failed = 0
    index, reports = [], []
    for label, options in jobs:
        root = new_run(parent, label)
        try:
            Controller.create(root, mode=args.mode, local=args.local,
                              paper_id=os.getenv('PAPER_ID'), paper_title=os.getenv('PAPER_TITLE'), **options)
            if args.mode == 'page':
                shutil.copyfile(md, root / 'start' / md.name)
            status = run_job(root, ask, args)
            failed += status in ('paused', 'incomplete')
            checkpoint = read(root / 'state.json')['checkpoint']
            reports.append(root)
            if results is not None:
                results.append(root)
            index.append(f'{root.name}  {status}  {checkpoint}')
        except Exception as exc:
            print(label, 'paused:', exc)
            index.append(f'{root.name}  failed')
            failed += 1
    if len(jobs) > 1:
        manifest = new_run(parent, 'queue').with_suffix('.txt')
        manifest.write_text('\n'.join(index), encoding='utf-8')
        report.batch(manifest.with_suffix('.html'), reports)
        print('Queue results:', manifest.with_suffix('.html'))
    print(len(jobs), 'jobs,', failed, 'paused')
    return int(bool(failed))


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print('Stopped:', exc)
        raise SystemExit(1)
