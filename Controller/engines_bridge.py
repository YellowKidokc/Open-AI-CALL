"""Runs inside Prediction_GUI's own Python so its engine libraries are available.

Usage: python engines_bridge.py PREDICTION_GUI_FOLDER   (JSON on stdin, JSON on stdout)
vote      fits every engine on the supplied outcomes only. Nothing is stored.
forecast  asks every engine about the real event history and logs open predictions.
"""
import contextlib
import datetime
import json
import sys


def vote(data):
    from harness.contract import Event
    from harness.registry import discover, load
    events = [Event(subject=value, action='outcome', source='ai-loop', timestamp=stamp)
              for stamp, value in data['samples']]
    engines = []
    votes = {}
    for meta in discover():
        try:
            engines.append(load(meta))
        except Exception:
            votes[meta['name']] = 'unavailable'
    peers = []
    for engine in sorted(engines, key=lambda e: bool(getattr(e, 'wants_peers', False))):
        try:
            engine.fit(events)
            answer = engine.predict({'_peer_predictions': list(peers), '_peer_hit_rates': data['rates']}
                                    if getattr(engine, 'wants_peers', False) else {})
            peers.append(answer)
            votes[engine.name] = answer.top.value if answer.top else 'abstain'
        except Exception:
            votes[engine.name] = 'unavailable'
    return {'votes': votes}


def forecast(data):
    from harness.runner import Runner
    # Same situation key as the Prediction_GUI window, so an outcome entered there scores these.
    runner = Runner(context_keys=('subject',))
    count = runner.ledger.event_count()
    if not count:
        return {'events': 0, 'predictions': []}
    now = datetime.datetime.now(datetime.timezone.utc)
    answers = runner.shadow({'subject': '', 'words': data['request'], 'timestamp': now.isoformat(),
                             'hour': now.hour, 'dow': now.weekday()})
    rates = {row['engine']: row for row in runner.scoreboard()}
    return {'events': count, 'errors': runner.errors, 'predictions': [dict(
        engine=p.engine, target=p.target, guess=p.top.value if p.top else None,
        confidence=p.top.confidence if p.top else None, why=p.guidance,
        hits=rates.get(p.engine, {}).get('hits', 0), scored=rates.get(p.engine, {}).get('scored', 0))
        for p in answers]}


if __name__ == '__main__':
    sys.path.insert(0, sys.argv[1])
    request = json.loads(sys.stdin.buffer.read().decode('utf-8'))
    with contextlib.redirect_stdout(sys.stderr):
        result = {'vote': vote, 'forecast': forecast}[request['mode']](request)
    print(json.dumps(result))
