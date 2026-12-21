"""Build ordered batches without accessing either API."""
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from call_openai import IMAGE_EXTENSIONS, TEXT_EXTENSIONS
from .props import Prop


@dataclass
class Job:
    path: Path
    prop: Prop = None
    number: int = 0
    extra: list = field(default_factory=list)
    enabled: bool = True


@dataclass
class Batch:
    label: str
    jobs: list
    serial: bool = False


def natural(path):
    return [int(p) if p.isdigit() else p for p in re.split(r'(\d+)', path.name.casefold())]


def children(folder):
    return sorted((p for p in folder.iterdir()
                   if not p.name.startswith('.') and not p.is_symlink()
                   and not getattr(p, 'is_junction', lambda: False)()), key=natural)


def files(folder):
    entries = children(folder)
    for path in entries:
        if path.is_dir():
            yield from files(path)
    yield from (p for p in entries if p.is_file())


def plan(root, provider):
    batches, skipped = [], []
    allowed = TEXT_EXTENSIONS | (IMAGE_EXTENSIONS if provider == 'OAI' else set())

    def add(label, paths, serial=False):
        jobs = []
        for path in paths:
            if path.suffix.lower() in allowed and path.name.lower() != 'config.txt':
                jobs.append(Job(path))
            else:
                skipped.append(path)
        if jobs:
            batches.append(Batch(label, jobs, serial))

    def groups(folder):
        entries = children(folder)
        for child in entries:
            if child.is_dir():
                add(f'Group / {child.name}', files(child))
        add('Grouping', (p for p in entries if p.is_file()))

    special = ('priority', 'series', 'grouping')
    if root.name.casefold() == 'series':
        add('Series', files(root), True)
    elif root.name.casefold() == 'grouping':
        groups(root)
    else:
        entries = children(root)
        folders = [p for p in entries if p.is_dir()]
        for kind in special:
            for folder in folders:
                if folder.name.casefold() == kind:
                    if kind == 'grouping':
                        groups(folder)
                    else:
                        add(folder.name, files(folder), kind == 'series')
        for folder in folders:
            if folder.name.casefold() not in special:
                add(folder.name, files(folder))
        add('Loose files', (p for p in entries if p.is_file()))
    return batches, skipped


def execute(batches, workers, run, report):
    if not 1 <= workers <= 30:
        raise ValueError('Choose between 1 and 30 workers.')
    failed = 0
    for batch in batches:
        with ThreadPoolExecutor(max_workers=1 if batch.serial else workers) as pool:
            pending = {pool.submit(run, job): job for job in batch.jobs if job.enabled}
            for future in as_completed(pending):
                error = future.exception()
                if error:
                    failed += 1
                report(pending[future], error)
    return failed
