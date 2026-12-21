"""DeepSeek front door and manual, offline preview mode."""
import argparse
import json
import os
import re
import tempfile
from pathlib import Path

from Controller.team import context
from Controller.desk import discover_programs
from ..api import HERE, complete, settings
from ..hub import yes, main as batch_hub
from .binary import binary
from .resources import PROJECTS, catalog, launch, location
from .research import METHODS, crossref, research

ROUTES = ('html', 'css', 'publish-preview', 'brief', 'audit', 'binary', 'oai', 'dp', 'deep-research', 'develop-page')
STYLES = ('original', 'reading', 'compact')
SUFFIXES = {'.md', '.markdown', '.html', '.css', '.txt', '.csv', '.json'}
ROUTER = Path(__file__).with_name('director.md').read_text(encoding='utf-8')


def choose(ask, task, files):
    resources = catalog()
    resources.update({key:'Registered local program. Requires one working folder and operator approval.'
                      for key in discover_programs()})
    available = [*ROUTES, *resources]
    if 'mastra' in available:
        if not os.getenv('EXA_API_KEY'):
            resources['mastra'] = 'Unavailable until EXA_API_KEY is set'
            available.remove('mastra')
    if not settings('OR')[0]:
        available.remove('binary')
    decision = ask(ROUTER, {'task': task, 'filenames': [p.name for p in files],
                            'available': available, 'external_inventory': resources})
    if not isinstance(decision, dict) or decision.get('loop') not in available:
        raise ValueError('Unknown route. Choose a loop manually.')
    style = decision.get('style', 'original')
    if style not in STYLES:
        raise ValueError('Unknown style.')
    print('DeepSeek:', str(decision.get('reason', ''))[:300])
    return decision['loop'], style


def collect(locations):
    files = []
    for location in locations:
        path = Path(location.strip('"')).expanduser().resolve(strict=True)
        entries = sorted(path.iterdir()) if path.is_dir() else [path]
        for entry in entries:
            if path.is_dir() and entry.name.endswith(('.preview.html', '.checks.json')):
                continue
            if (entry.is_symlink() or not entry.is_file() or entry.name.startswith('.')
                    or entry.name.lower() == 'config.txt' or entry.suffix.lower() not in SUFFIXES):
                continue
            if entry not in files:
                files.append(entry)
    return files


def render(route, style, files, out):
    from .pages import prepare, style_loop
    pages = [p for p in files if p.suffix.lower() in ('.md', '.markdown', '.html')]
    sheets = [p for p in files if p.suffix.lower() == '.css']
    if not pages:
        raise ValueError('Select a Markdown document or an HTML page for layout testing.')
    if route != 'css' and any(p.suffix.lower() == '.html' for p in pages):
        raise ValueError('Select Markdown alone for rendering or CSS mode for existing HTML.')
    if route == 'html' and sheets:
        raise ValueError('Choose publish-preview to include a CSS file.')
    custom = '\n'.join(p.read_text(encoding='utf-8-sig') for p in sheets)
    failures = []
    for n, src in enumerate(pages, 1):
        work = out / f'{n:02}'
        work.mkdir()
        try:
            trusted = src.suffix.lower() != '.html'
            if trusted:
                page = prepare(src, work)
            else:
                from .pages import stage_html
                page = stage_html(src, work)
            if route != 'html':
                style_loop(page, trusted, style, custom)
            print('Ready:', page)
        except Exception as error:
            failures.append(src.name)
            (work / 'failure.txt').write_text(str(error), encoding='utf-8')
            print('Check', src.name, error)
    if failures:
        raise ValueError(f'{len(failures)} page(s) need review.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--loop', choices=('auto', 'controller', 'snapshot', *ROUTES, *PROJECTS))
    parser.add_argument('--version', choices=('classic', 'forge', 'views'))
    parser.add_argument('--style', choices=STYLES)
    parser.add_argument('--prompt')
    parser.add_argument('--out', type=Path, default=HERE.parent / 'DP' / 'Outbox')
    parser.add_argument('paths', nargs='*')
    args = parser.parse_args()
    print('Auto (DeepSeek) | html | css | publish-preview (both) | brief | audit')
    print('controller | deep-research | develop-page')
    print('binary (OpenRouter) | oai | dp | connected:', ', '.join(catalog()) or 'none')
    route = args.loop or input('Loop [auto] ').strip().lower() or 'auto'
    if route == 'controller':
        from Controller.__main__ import main as controller
        return controller([])
    if route not in ('auto', 'controller', 'snapshot', *ROUTES, *PROJECTS):
        raise ValueError('Unknown loop')
    if route in ('oai', 'dp'):
        return batch_hub(route.upper())
    if route in ('prediction', 'pipeline'):
        return launch(route, '', yes)
    task = args.prompt if args.prompt is not None else input('Prompt (paths can be in double quotes): ')
    locations = args.paths or re.findall(r'"([^"]+)"', task)
    if not args.paths and route not in PROJECTS:
        locations = [s for s in locations if Path(s).expanduser().exists()]
        for path in locations:
            task = task.replace('"' + path + '"', Path(path).name)
        while len(locations) < (1 if route == 'snapshot' else 2):
            value = input('File or folder (Enter to finish): ').strip()
            if not value:
                break
            locations.append(value)
    if len(locations) > 2:
        raise ValueError('Choose at most two locations.')
    files = [] if route == 'snapshot' else collect(locations)
    if route == 'auto' and len(files) > 100:
        raise ValueError('For more than 100 files choose a local loop manually.')
    for path in files:
        print('Selected:', path)
    config = settings('DP')

    def ask(system, data):
        if not config[0]:
            raise ValueError('Set DEEPSEEK_API_KEY or use a manual local loop.')
        title = files[0].stem if len(files)==1 else task
        with context(title=title, name=route + ' / ' + system.splitlines()[0][:60]):
            reply = complete(config, [{'role': 'system', 'content': system},
                                  {'role': 'user', 'content': json.dumps(data, ensure_ascii=False)}])
        return json.loads(reply.strip().removeprefix('```json').removesuffix('```').strip())

    style = args.style or 'original'
    if route == 'auto':
        if not config[0]:
            raise ValueError('Auto needs DEEPSEEK_API_KEY. Manual HTML and CSS work offline.')
        print('Routing prompt:', task)
        if not yes('Send prompt, filenames and tool inventory to DeepSeek for one routing call?'):
            return
        route, preset = choose(ask, task, files)
        style = args.style or preset
    print('Selected loop:', route)
    if route.startswith('program/'):
        from Controller.__main__ import main as controller
        if len(locations) != 1 or not Path(locations[0]).is_dir():
            raise ValueError('Select one working folder for a registered program.')
        return controller(['program','--program',str(discover_programs()[route]),
                           '--source',locations[0],'--prompt='+task])
    if route in ('deep-research', 'develop-page'):
        from Controller.__main__ import main as controller
        mode = 'page' if route == 'develop-page' else 'research'
        if mode == 'page' and len(locations) != 1:
            raise ValueError('Select one Markdown file.')
        options = [mode, '--prompt=' + task, '--style', style]
        options.extend('--source=' + location for location in locations)
        if mode == 'research' and yes('Include Crossref searches?'):
            options.append('--online')
        return controller(options)
    if route in PROJECTS:
        return launch(route, task, yes)
    if route in ('oai', 'dp'):
        return batch_hub(route.upper())
    if route == 'snapshot':
        if len(locations) != 1:
            raise ValueError('Select one folder to snapshot.')
        source = Path(locations[0].strip('"')).expanduser().resolve(strict=True)
        version = args.version or input('Snapshot classic, forge or views [views] ').strip().lower() or 'views'
        if version not in ('classic', 'forge', 'views'):
            raise ValueError('Unknown Snapshot version.')
        if source == args.out.resolve() or source in args.out.resolve().parents:
            raise ValueError('Choose an outbox outside the source folder using --out.')
    elif route in METHODS:
        if not task.strip() or not config[0]:
            raise ValueError('Research requires a question and DEEPSEEK_API_KEY.')
        corpus = {}
        for path in files:
            if path.suffix.lower() in ('.md', '.txt', '.markdown', '.csv', '.json'):
                if path.stat().st_size > 240000:
                    raise ValueError(f'Choose a smaller excerpt of {path.name}')
                corpus[f'{len(corpus)+1}. {path.name}'] = path.read_text(encoding='utf-8-sig')
        if yes('Add scholarly abstracts? Enter a separate public Crossref query'):
            query = input('Public search terms: ').strip()
            if query:
                corpus.update(crossref(query))
        if not corpus:
            raise ValueError('Provide text sources or search for abstracts.')
        print('Research sources:', *corpus, sep='\n')
        if not yes('Send these sources and question to DeepSeek for up to six paid calls?'):
            return
    elif route == 'binary':
        pass
    elif locations and not files:
        raise ValueError('No supported files in selected locations.')
    elif not files:
        if not task.strip() or not config[0]:
            raise ValueError('Supply a local file or a writing prompt with a DeepSeek key.')
        if not yes('Generate a Markdown draft with one additional paid DeepSeek call?'):
            return
        draft = ask('Return JSON with one markdown string field. Write a draft with a # title. '
                    'No assets, production footer or claims of approval.', {'task': task})['markdown']
        if not isinstance(draft, str) or '<!-- FTP PRODUCTION -->' in draft or '![' in draft:
            raise ValueError('Expected a text-only draft.')
    elif route != 'html' and not args.style:
        style = input(f'Style original, reading or compact [{style}] ').strip() or style
        if style not in STYLES:
            raise ValueError('Unknown style')
    args.out.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=route + '-', dir=args.out.resolve()))
    print('Run directory:', out)
    if route == 'snapshot':
        from .resources import snapshot
        snapshot(source, out, version)
    elif route == 'binary':
        binary(task, files, out, yes)
    elif route in METHODS:
        research(route, task, corpus, out, ask)
        print('Ready:', out / 'report.md')
    else:
        if not files:
            source = out / 'Draft.md'
            source.write_text(draft, encoding='utf-8')
            files = [source]
        render(route, style, files, out)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as error:
        print('Stopped:', error)
        raise SystemExit(1)
