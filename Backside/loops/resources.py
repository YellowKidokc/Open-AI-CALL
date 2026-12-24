"""Only local, known entry points can launch. Model output never becomes a command."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..api import HERE

ROOT = HERE.parent.parent
PROJECTS = {
    'prediction': ('YellowKidokc/Prediction_GUI', 'fb76a8ca891908e28abb9570851021745ee6abb0', 'gui/app.py'),
    'pipeline': ('YellowKidokc/pipeline-workflows', '02c7d3733ae97b8aaa8255ecdf9e578811c909c3',
                 'BACKSIDE/tools/action_center/action_center.py'),
    'basis': ('anvix9/basis_research_agents', '38c0e414be347dd6695997bb427e3880874984d4', 'main.py'),
    'mastra': ('mastra-ai/template-deep-research', '8a33c09983f55d1fc75152b64e4ff486ad50fc86',
               'src/mastra/index.ts'),
}


def location(name):
    return ROOT / PROJECTS[name][0].split('/')[1]


def interpreter(root):
    return root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def catalog():
    result = {}
    for name, (_, _, entry) in PROJECTS.items():
        folder = location(name)
        if not (folder / entry).is_file():
            continue
        if name == 'pipeline':
            result[name] = sorted(p.parent.name for p in (folder / 'workflows').glob('*/RUN_PIPELINE.bat'))
            if (folder / 'FOLDER_SNAPSHOT/BACKSIDE/run_views.py').is_file():
                result['snapshot'] = ['classic', 'forge', 'views (Snapshot, Keywords, Graphic, Obsidian, Matrix, Academia)']
        elif name == 'prediction':
            result[name] = sorted(p.parent.name for p in (folder / 'engines').glob('*/engine.json')
                                  if not p.parent.name.startswith('_'))
        elif name == 'basis' and interpreter(folder).is_file():
            result[name] = 'Interactive SEEKER CLI. Requires its own model setup.'
        elif name == 'mastra' and (folder / 'node_modules/.bin/mastra').exists():
            result[name] = 'Mastra Studio. Requires Exa and model access.'
    return result


def launch(name, task, confirm):
    available = catalog()
    if name not in available:
        raise ValueError(f'Set up {name} with CONNECT_TOOLS.bat first.')
    root = location(name)
    program = PROJECTS[name][2]
    if name == 'mastra':
        if not os.getenv('EXA_API_KEY'):
            raise ValueError('Set EXA_API_KEY for Mastra Studio and OPENAI_API_KEY for its default agents.')
        print('Open researchWorkflow in Studio, start it and enter your question:', task)
        command = [shutil.which('npm') or 'npm', 'run', 'dev']
    elif name == 'basis':
        if not task.strip():
            raise ValueError('Enter a research question.')
        command = [str(interpreter(root)), program, 'run', '--problem', task]
    else:
        print('Discovered:', ', '.join(available[name]))
        python = interpreter(root)
        command = [str(python) if python.exists() else sys.executable, program]
    print('External project:', root, command)
    if confirm('Launch this tool? It uses its own settings and may incur provider charges.'):
        env = os.environ.copy()
        if name == 'mastra':
            env['MASTRA_TELEMETRY_DISABLED'] = '1'
            if os.name == 'posix' and not os.access(Path.home(), os.W_OK):
                home = HERE / '.studio-home'
                (home / '.config').mkdir(parents=True, exist_ok=True)
                env['HOME'] = str(home)
        if name == 'prediction':
            return window(command, root, env)
        subprocess.run(command, cwd=root, env=env, check=True)


def window(command, root, env):
    """Leave a desktop window open without holding up the next job."""
    log = Path(tempfile.gettempdir()) / 'ai-loop-window.log'
    with log.open('wb') as stream:
        process = subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                   stdout=stream, stderr=stream, start_new_session=os.name != 'nt')
    try:
        code = process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        print('Window open. You can start another job.')
        return
    if code:
        raise ValueError('The window did not open: ' + log.read_text(encoding='utf-8', errors='replace')[-600:])


def snapshot(source, out, version):
    root = location('pipeline') / 'FOLDER_SNAPSHOT'
    entry = {'classic': 'versions/classic/folder_snapshot.py',
             'forge': 'folder_snapshot.py', 'views': 'BACKSIDE/run_views.py'}[version]
    if not (root / entry).is_file():
        raise ValueError('Connect pipeline-workflows with Folder Snapshot installed.')
    if not source.is_dir() or source == out or source in out.parents:
        raise ValueError('Select a source folder separate from the output directory.')
    args = (['--views', 'all', '--no-open', '--output', str(out)] if version == 'views'
            else ['-o', str(out / (version + '.html'))])
    subprocess.run([sys.executable, entry, str(source), *args], cwd=root, check=True)


def setup(name):
    repo, revision, entry = PROJECTS[name]
    folder = location(name)
    if not folder.exists():
        subprocess.run(['git', 'init', str(folder)], check=True)
        subprocess.run(['git', 'remote', 'add', 'origin', f'https://github.com/{repo}.git'],
                       cwd=folder, check=True)
    if not (folder / entry).is_file():
        if any(p.name != '.git' for p in folder.iterdir()):
            raise ValueError(f'Existing checkout incomplete. Check {folder}')
        subprocess.run(['git', 'fetch', '--depth=1', f'https://github.com/{repo}.git', revision],
                       cwd=folder, check=True)
        subprocess.run(['git', '-c', 'core.longpaths=true', 'checkout', '--detach', revision], cwd=folder, check=True)
    print('Using', folder)
    if name == 'basis':
        subprocess.run([sys.executable, '-m', 'venv', '.venv'], cwd=folder, check=True)
        subprocess.run([str(interpreter(folder)), '-m', 'pip', 'install', '-r', 'requirements.txt'],
                       cwd=folder, check=True)
    if name == 'mastra':
        subprocess.run([shutil.which('npm') or 'npm', 'install', '--no-package-lock'],
                       cwd=folder, check=True)


if __name__ == '__main__':
    from ..hub import yes
    for name, (repo, revision, _) in PROJECTS.items():
        if yes(f'Connect {repo} beside this hub? Install its dependencies if needed.'):
            setup(name)
    print(json.dumps(catalog(), indent=2))
