"""Find verified fixes in trusted sibling run logs without executing archived commands."""
import hashlib
import json
import re
from pathlib import Path

from . import observer


def signature(error):
    # Only ignore the generated prefix of a pass path. Keep line numbers and values.
    return re.sub(r'[^\s"\']*?[/\\\\]pass-\d+[/\\\\]work[/\\\\]', '<work>/', error.strip())


def compatible(previous, current, step):
    if previous == current:
        return True
    # Operators must explicitly share a repair family and the exact step contract.
    if not isinstance(previous, dict) or not isinstance(current, dict):
        return False
    family = current.get('repair_family')
    return (isinstance(family, str) and bool(family.strip()) and previous.get('repair_family') == family
            and previous['steps'].get(step) == current['steps'][step])


def candidates(engine, issue):
    state = engine.state
    matches = []
    retired = set()
    for folder in engine.root.parent.iterdir():
        log = folder / 'events.jsonl'
        if folder.is_symlink() or not log.is_file() or log.is_symlink():
            continue
        try:
            prior = json.loads((folder / 'state.json').read_text(encoding='utf-8'))
            if (prior['mode'] != state['mode'] or not compatible(
                        prior.get('program'), state.get('program'), issue['step'])
                    or prior.get('document') != state.get('document')):
                continue
            rows = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
            rejected = any(row.get('action') == 'reject' for row in rows)
            checks = {r['repair_pass']: r for r in rows if r['event'] == 'recheck'}
            errors = {r['attempt']: r for r in rows if r['event'] == 'failure'}
            for row in rows:
                if row['event'] != 'repair' or row['step'] != issue['step']:
                    continue
                n = row['attempt']
                check = checks.get(n)
                source = row.get('reused')
                if source and (rejected or (check and check['outcome'] == 'fail')):
                    retired.add((source['run'], source['attempt']))
                if rejected or source:
                    continue
                if (row['outcome'] != 'awaiting recheck' or not check or check['outcome'] != 'pass'
                        or check['step'] != row['step'] or check['attempt'] <= n
                        or errors[n]['code'] != issue['code']
                        or signature(row['trigger']) != signature(issue['error'])):
                    continue
                if len(row['changes']) == 1:
                    matches.append((str(check['time']), folder, row))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    for verified, folder, row in matches:
        if (folder.name, row['attempt']) not in retired:
            yield verified, folder, row


def replay(engine, work, issue):
    state = engine.state
    if state['mode'] not in ('page', 'program') or state['failures'] != 1:
        return False
    spec = state.get('program', {}).get('steps', {}).get(issue['step'], {})
    allowed = spec.get('editable', []) if state['mode'] == 'program' else [state['document']]
    matches = sorted(candidates(engine, issue), key=lambda x: x[0], reverse=True)
    for time, folder, row in matches:
        try:
            change = row['changes'][0]
            name = change['file']
            path = Path(name)
            if (change['operation'] != 'modified' or path.anchor or '..' in path.parts
                    or path.name.lower() == 'config.txt' or path.name.startswith('.')
                    or path.suffix.lower() in ('.key', '.pem', '.local', '.ini')):
                continue
            # A registered automatic fixer can also repair existing data files.
            if name not in allowed and not (spec.get('repair') and path.suffix.lower() in
                                            ('.txt', '.json', '.md', '.csv', '.css', '.html')):
                continue
            target = work / path
            saved = folder / f"pass-{row['attempt']:03}" / 'repair' / path
            if (not target.is_file() or not saved.is_file() or target.is_symlink() or saved.is_symlink()
                    or work.resolve() not in target.resolve().parents
                    or folder.resolve() not in saved.resolve().parents
                    or saved.stat().st_size > 1_000_000
                    or observer.fingerprint(target) != change['before']):
                continue
            contents = saved.read_bytes()
            contents.decode('utf-8')
            if hashlib.sha256(contents).hexdigest() != change['after']:
                continue
            reason = str(row['reason'])
            method = str(row['method'])
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            continue
        engine.reused = dict(run=folder.name, attempt=row['attempt'], verified=time, file=name)
        engine.fix_method = 'Reused verified fix — ' + method
        engine.fix_reason = reason
        print(f"Seen before in {folder.name}, pass {row['attempt']}. Trying {method} on {name}.")
        print('Previous reason', ascii(reason[:300]))
        target.write_bytes(contents)
        return True
    observer.event(engine.root, state, 'memory_miss', matching_records=len(matches))
    return False
