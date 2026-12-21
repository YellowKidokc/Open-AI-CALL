"""Interactive front door for the OAI and DP launchers."""
import argparse
import tempfile
from pathlib import Path
from urllib.error import HTTPError

from Controller.team import context
from .api import HERE, PROVIDERS, complete, messages, settings
from .props import expand, load_props, select
from .queueing import execute, plan


def yes(question):
    return input(question + ' [y/N] ').strip().lower() in ('y', 'yes')


def pick(title, default):
    value = input(f'{title} [Enter for {default}, ? to browse, or paste path] ').strip()
    if value == '?':
        try:
            import tkinter as tk
            from tkinter.filedialog import askdirectory
            window = tk.Tk()
            window.withdraw()
            try:
                value = askdirectory(title=title, initialdir=default)
            finally:
                window.destroy()
        except (ImportError, RuntimeError, OSError):
            value = input('Paste folder path: ')
        except tk.TclError:
            value = input('Paste folder path: ')
        if not value:
            raise ValueError('Folder selection cancelled.')
    return Path(value.strip('"') or default).expanduser().resolve()


def additions():
    lines = []
    for n in range(1, 6):
        line = input(f'Anything else to add? {n}/5 (Enter or no to finish) ').strip()
        if line.lower() in ('', 'no', 'n'):
            break
        lines.append(line)
    return lines


def edit(jobs, shared, props):
    while True:
        value = input('Call number to review, edit or skip (Enter to continue) ').strip()
        if not value:
            return
        if not value.isdecimal() or not 1 <= int(value) <= len(jobs):
            print('Choose a listed call number.')
            continue
        job = jobs[int(value) - 1]
        print(job.path, job.prop.instructions(), *shared, *job.extra, sep='\n')
        if yes('Skip this call?'):
            job.enabled = False
        else:
            job.enabled = True
            number = input("Switch format for this call? Enter a number or leave blank: ").strip()
            if number.isdecimal() and int(number) in props:
                job.prop = props[int(number)]
            elif number:
                print("Unknown number. Keeping current format.")
            if yes('Set or replace extra instructions for this call?'):
                job.extra = additions()


def diagnose(provider, key, inbox, outbox):
    print('Key:', 'present (untested)' if key else 'missing ' + PROVIDERS[provider][0])
    print('Props:', sorted(load_props(HERE / 'Props')))
    batches, skipped = plan(inbox, provider)
    print('Eligible files:', sum(len(b.jobs) for b in batches))
    for path in skipped:
        print('Skipped', path)
    with tempfile.TemporaryFile(dir=outbox):
        print('Outbox writable. No API request made.')
    for batch in batches:
        for job in batch.jobs:
            try:
                messages(job, 'Check', [])
            except (ValueError, OSError) as exc:
                print('Check', job.path, exc)


def main(provider):
    base = HERE.parent / provider
    inbox, outbox = base / 'Inbox', base / 'Outbox'
    for name in ('Priority', 'Series', 'Grouping'):
        (inbox / name).mkdir(parents=True, exist_ok=True)
    outbox.mkdir(parents=True, exist_ok=True)
    config = settings(provider)
    key, url, model = config
    print(f'\n{provider}   {model}   {url}')
    action = input('1 Default inbox   2 Choose folders   3 Troubleshoot   Q Quit [1] ').strip().lower()
    if action == '3':
        diagnose(provider, key, inbox, outbox)
        return 0
    if action == '2':
        inbox = pick('Inbox', inbox)
        outbox = pick('Outbox', outbox)
    elif action not in ('', '1'):
        return 0
    if not inbox.is_dir():
        raise ValueError(f'Inbox not found: {inbox}')
    if inbox == outbox or inbox in outbox.parents or outbox in inbox.parents:
        raise ValueError('Choose separate inbox and outbox folders without nesting.')
    batches, skipped = plan(inbox, provider)
    for path in skipped:
        print('Skipping unsupported or reserved file:', path.relative_to(inbox))
    if not batches:
        print(f'No eligible files. Add UTF-8 text files to {inbox}')
        return 0
    props = load_props(HERE / 'Props')
    for n, prop in sorted(props.items()):
        print(f'{n:02}  {prop.prompt[:90]}')
    while True:
        try:
            selected = select(props, input('Numbers, e.g. 1,3 or all [first] ').strip() or str(min(props)))
            break
        except ValueError:
            print('Choose one or more listed numbers.')
    queue = list(expand(batches, selected))
    jobs = []
    for batch in queue:
        print(batch.label, '(serial)' if batch.serial else '(parallel)')
        for job in batch.jobs:
            jobs.append(job)
            job.number = len(jobs)
            print(f'  {len(jobs)}. {job.path.relative_to(inbox)}')
    print('Shared instructions for every call')
    shared = additions()
    edit(jobs, shared, props)
    for n, job in enumerate(jobs, 1):
        status = f"format {job.prop.number:02}" if job.enabled else "skipped"
        print(f"{n}. {job.path.relative_to(inbox)} ({status})")
    count = sum(job.enabled for job in jobs)
    if not count:
        print('All calls skipped.')
        return 0
    while True:
        value = input('Parallel calls 1-30 [1] ').strip() or '1'
        if value.isdecimal() and 1 <= int(value) <= 30:
            break
    print(f'{count} calls to {provider} ({model}) with up to {value} in parallel.')
    print(f'From {inbox} to {outbox}')
    if not key:
        print(f'Preview only. Set {PROVIDERS[provider][0]} for live calls.')
        return 0
    if not yes('Send these files now? API charges may apply.'):
        print('Cancelled. No calls sent.')
        return 0

    outbox.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix=f'{provider}-', dir=outbox))
    print('Saving in', run_dir)

    def run(job):
        target = run_dir / f'{job.prop.number:02}' / job.path.relative_to(inbox)
        target = target.with_name(f'{job.number:04}-{target.name}.reply.txt')
        target.parent.mkdir(parents=True, exist_ok=True)
        with context(title=job.path.stem, name=f'{provider} format {job.prop.number:02}', run=run_dir.name):
            reply = complete(config, messages(job, job.prop.instructions(), shared))
        target.write_text(reply, encoding='utf-8')

    def report(job, error):
        status = 'OK'
        if error:
            status = f'HTTP {error.code}' if isinstance(error, HTTPError) else type(error).__name__
            if isinstance(error, HTTPError):
                status += {401: ' Check API key', 403: ' Check access', 404: ' Check model',
                           429: ' Check quota or lower parallelism'}.get(error.code, '')
            elif isinstance(error, UnicodeDecodeError):
                status = 'Use UTF-8 text'
            elif isinstance(error, ValueError):
                status = str(error)
        print(f'{job.number}. {status}  {job.prop.number:02}  {job.path.relative_to(inbox)}', flush=True)

    failed = execute(queue, int(value), run, report)
    print(f'{count - failed} saved, {failed} failed.')
    return int(bool(failed))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('provider', choices=('OAI', 'DP'))
    try:
        raise SystemExit(main(parser.parse_args().provider))
    except (OSError, ValueError, EOFError, KeyboardInterrupt) as error:
        print('Stopped.', error)
        raise SystemExit(1)
