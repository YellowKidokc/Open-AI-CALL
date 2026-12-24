"""Local advisory signals and an append-only event log outside working copies."""
import difflib
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

GUI = Path(__file__).resolve().parents[2] / 'Prediction_GUI'
if GUI.is_dir():
    sys.path.insert(0, str(GUI))
try:
    if not GUI.is_dir():
        raise ImportError
    from engines.frequency_baseline.engine import FrequencyBaseline
    from engines.recency_baseline.engine import RecencyBaseline
    from nlp import steps as language
    BASELINES = (FrequencyBaseline, RecencyBaseline)
except ImportError:
    BASELINES = ()
    language = None
finally:
    if GUI.is_dir():
        sys.path.remove(str(GUI))


def bridge(mode, timeout=60, **data):
    """Ask Prediction_GUI's engines through its own environment, without provider keys."""
    if not (GUI / 'harness/registry.py').is_file():
        raise FileNotFoundError('Connect Prediction_GUI beside this hub with CONNECT_TOOLS.bat first.')
    python = GUI / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    env = {k: v for k, v in os.environ.items()
           if not re.search('TOKEN|API_KEY|PASSWORD|SECRET', k, re.I)}
    process = subprocess.run([str(python) if python.exists() else sys.executable,
                              str(Path(__file__).with_name('engines_bridge.py')), str(GUI)],
                             input=json.dumps(dict(data, mode=mode)).encode(), capture_output=True,
                             env=env, cwd=GUI, timeout=timeout)
    if process.returncode:
        raise ValueError('Prediction engines failed: ' + process.stderr.decode('utf-8', 'replace')[-600:])
    return json.loads(process.stdout)


def now():
    return datetime.now(timezone.utc).isoformat()


def event(root, state, kind, **data):
    row = dict(time=now(), attempt=state['attempts'], step=state['step'], event=kind, **data)
    with (root / 'events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    return row


def scope(state):
    spec = json.dumps(state.get('program', {}), sort_keys=True)
    return '/'.join((state['mode'], state['step'], hashlib.sha256(spec.encode()).hexdigest()))


def database(root):
    db = sqlite3.connect(root.parent / '.opinions.sqlite3')
    db.execute("""CREATE TABLE IF NOT EXISTS observations (
        run TEXT, attempt INTEGER, scope TEXT, target TEXT, time TEXT, guess TEXT,
        outcome TEXT, PRIMARY KEY(run, attempt, target))""")
    db.execute("""CREATE TABLE IF NOT EXISTS engine_votes (
        run TEXT, attempt INTEGER, scope TEXT, target TEXT, engine TEXT, guess TEXT,
        outcome TEXT, PRIMARY KEY(run, attempt, target, engine))""")
    return db


def forecast(root, state, target, default):
    with closing(database(root)) as db:
        rows = db.execute('''SELECT time, outcome, guess FROM observations
                             WHERE scope=? AND target=? ORDER BY time''',
                          (scope(state), target)).fetchall()
        rates = {name: hits / total for name, hits, total in db.execute(
            '''SELECT engine, sum(guess=outcome), count(*) FROM engine_votes
               WHERE scope=? AND target=? GROUP BY engine''', (scope(state), target))}
    samples = [SimpleNamespace(timestamp=t, subject=value) for t, value, _ in rows]
    votes = {}
    for cls in BASELINES:
        engine = cls()
        engine.fit(samples)
        prediction = engine.predict({})
        votes[engine.name] = prediction.top.value if prediction.top else 'abstain'
    if BASELINES and len(rows) >= 3:
        try:
            votes = bridge('vote', samples=[(t, value) for t, value, _ in rows], rates=rates)['votes']
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print('Using the two built-in baselines:', str(error)[-200:], flush=True)
    if not BASELINES:
        votes['local_frequency'] = max(('no', 'yes'), key=lambda v:
            sum(outcome == v for _, outcome, _ in rows)) if rows else 'abstain'
    # The ensemble already repeats its peers' votes, so it is shown but not counted again.
    ballots = [v for name, v in votes.items() if v in ('yes', 'no') and name != 'ensemble_weighted']
    leader = max(('no', 'yes'), key=ballots.count)
    agreed = ballots.count(leader) * 2 > len(ballots)
    guess = leader if agreed and len(samples) >= 3 else default
    return dict(guess=guess, votes=votes, samples=len(samples),
                correct=sum(v == g for _, v, g in rows), basis='history' if agreed and len(rows) >= 3 else 'rule')


def score(root, state, target, guess, actual, votes):
    with closing(database(root)) as db, db:
        db.execute('INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?,?,?)',
                   (root.name, state['attempts'], scope(state), target, now(), guess, actual))
        db.executemany('INSERT OR IGNORE INTO engine_votes VALUES(?,?,?,?,?,?,?)',
                       [(root.name, state['attempts'], scope(state), target, name, vote, actual)
                        for name, vote in votes.items() if vote in ('yes', 'no')])


def human(root, state, action, reason=''):
    opinion = state.get('opinion', {})
    verdict = {'approve': 'yes', 'reject': 'no'}.get(action)
    event(root, state, 'operator', action=action, reason=reason, outcome=verdict)
    if verdict and opinion.get('attempt') == state['attempts']:
        score(root, state, 'approval', opinion['resolution']['guess'], verdict,
              opinion['resolution']['votes'])


def predict(root, state):
    # A cautious initial prediction has no measured accuracy until an outcome arrives.
    result = forecast(root, state, 'pass', 'no' if state.get('failures') else 'yes')
    event(root, state, 'forecast', checkpoint=state['checkpoint'], forecast=result)
    print('Forecast before execution:', 'pass' if result['guess'] == 'yes' else 'fail',
          f"({result['samples']} prior outcomes)", flush=True)
    return result


def second_opinion(text):
    clean = re.sub(r'\b(?:no|zero|0)\s+(?:errors?|failures?|issues?|warnings?)\b', '', text, flags=re.I)
    blockers = re.findall(r'\b(?:not (?:fixed|solved|ready|resolved|passed)|unresolved|'
                          r'failed|failures?|blocked|incomplete|missing|broken|traceback|'
                          r'needs? (?:work|revision)|more evidence|revise|regression)\b', clean, re.I)
    positives = re.findall(r'\b(?:passed|verified|resolved|fixed|solved|successful|completed)\b', clean, re.I)
    signals = list(dict.fromkeys(blockers or positives))[:6]
    result = dict(opinion='concern' if blockers else 'positive' if positives else 'unclear',
                  signals=signals, backend='local phrase rules')
    if language:
        doc = SimpleNamespace(path='result', text=text)
        out = {'result': {}, '_corpus': {}}
        language.stats([doc], {}, out)
        language.keywords([doc], {'top': 6}, out)
        result.update(out['result'], backend='Prediction_GUI NLP + local phrase rules')
    return result


def assess(root, state, forecast_data, result, outcome):
    step = state['step']
    spec = state.get('program', {}).get('steps', {}).get(step, {})
    if outcome in ('pass', 'fail'):
        score(root, state, 'pass', forecast_data['guess'], 'yes' if outcome == 'pass' else 'no',
              forecast_data['votes'])
    text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
    if state['mode'] == 'page' and outcome == 'pass':
        text = json.dumps(result) if step == 'html' else (
            'Layout checks passed' if result and all(
                not r['broken'] and not r['wide'] and r['overflow'] <= 1 for r in result)
            else 'Layout checks incomplete')
    nlp = second_opinion(text)
    if outcome != 'pass':
        reason = 'Execution failed' if outcome == 'fail' else 'Execution paused before verification'
        likely = False
    elif state['mode'] == 'research':
        likely = step == 'challenge' and result.get('verdict') == 'review'
        reason = 'Drafts reached reader review' if likely else 'Evidence review is unfinished'
    elif state['mode'] == 'page':
        likely = step == 'css' and text == 'Layout checks passed'
        reason = 'Layout checks passed' if likely else 'Layout check still needed'
    else:
        likely = bool(spec.get('check'))
        reason = ('Configured check passed' if spec.get('check') else
                  'No separate acceptance check')
    resolution = forecast(root, state, 'approval', 'yes' if likely else 'no')
    if outcome != 'pass' or (state['mode'] in ('research', 'page') and not likely):
        resolution.update(guess='no', basis='required check')
    resolution['reason'] = reason
    flags = []
    if resolution['guess'] == 'yes' and nlp['opinion'] == 'concern':
        flags.append('NLP found unresolved language despite a positive prediction')
    if resolution['guess'] == 'no' and nlp['opinion'] == 'positive':
        flags.append('Positive wording conflicts with the prediction')
    if resolution['basis'] == 'history' and (resolution['guess'] == 'yes') != likely:
        flags.append('Past reader decisions point away from the current check-based estimate')
    if len(set(resolution['votes'].values()) & {'yes', 'no'}) > 1:
        flags.append('Prediction engines disagree')
    opinion = dict(attempt=state['attempts'], forecast=forecast_data, outcome=outcome,
                   resolution=resolution, nlp=nlp, flags=flags)
    state['opinion'] = opinion
    event(root, state, 'assessment', opinion=opinion)
    print('Likely solved:' if resolution['guess'] == 'yes' else 'Likely unresolved:',
          reason, '| NLP:', nlp['opinion'], *flags, flush=True)
    return opinion


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(131072), b''):
            digest.update(block)
    return digest.hexdigest()


def changes(before, after):
    def files(root):
        return {p.relative_to(root).as_posix(): p for p in root.rglob('*')
                if not p.is_symlink() and p.is_file() and root.resolve() in p.resolve().parents}
    left, right = files(before), files(after)
    result = []
    for name in sorted(left.keys() | right.keys()):
        a, b = left.get(name), right.get(name)
        old, new = fingerprint(a) if a else None, fingerprint(b) if b else None
        if old == new:
            continue
        change = dict(file=name, before=old, after=new,
                      operation='added' if not a else 'removed' if not b else 'modified')
        if a and b and max(a.stat().st_size, b.stat().st_size) <= 64000:
            try:
                lines = list(difflib.unified_diff(a.read_text(encoding='utf-8').splitlines(),
                                                  b.read_text(encoding='utf-8').splitlines(),
                                                  fromfile=name, tofile=name, n=0, lineterm=''))
                change['hunks'] = [line for line in lines if line.startswith('@@ ')]
                if lines and not name.lower().endswith(('.pem', '.key', 'config.txt', '.ini')):
                    patch = '\n'.join(lines)
                    change['diff'] = patch[:4000]
                    change['truncated'] = len(patch) > 4000
            except UnicodeDecodeError:
                pass
        result.append(change)
    return result
