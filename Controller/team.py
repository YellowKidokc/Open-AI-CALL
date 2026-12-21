"""Shared provider boundary. Only standard-library dependencies for standalone use."""
import contextlib
import contextvars
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import uuid
from urllib import request

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / 'Private'
METHODS = ('Inversion', 'First principles', 'Steelman the opposition',
           'Trace the chain to its weakest link', 'Explain it to a skeptic', 'What is missing?')
SLOTS = threading.BoundedSemaphore(30)
SESSION = uuid.uuid4().hex
_context = contextvars.ContextVar('paper', default={})


@contextlib.contextmanager
def context(**fields):
    token = _context.set({**_context.get(), **fields})
    try:
        yield
    finally:
        _context.reset(token)


def identity():
    meta = _context.get()
    title = os.getenv('PAPER_TITLE') or meta.get('title') or 'General task'
    title = ' '.join(title.split())[:160] or 'General task'
    paper = os.getenv('PAPER_ID') or meta.get('paper') or hashlib.sha256(title.encode()).hexdigest()[:12]
    return paper, title, meta.get('name', 'Paper review')


def preamble(call, method):
    paper, title, name = identity()
    source = PRIVATE / 'team.md'
    if os.getenv('TEAM_PREAMBLE'):
        source = Path(os.environ['TEAM_PREAMBLE'])
    elif not source.exists():
        source = HERE / 'team.md'
    template = source.read_text(encoding='utf-8-sig')
    block = re.search(r'(?ms)^You are part of the team\..*?(?=^\x60\x60\x60|\Z)', template)
    values = dict(PAPER_ID=paper, PAPER_TITLE=title, CALL_ID=call, CALL_NAME=name, METHOD=method)
    if not block or any('{{'+key+'}}' not in block[0] for key in values):
        raise ValueError('Team preamble must contain the five runner fields.')
    return re.sub(r'{{(\w+)}}', lambda m: values[m[1]], block[0].strip())


def database():
    PRIVATE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(PRIVATE / 'ledger.sqlite3', timeout=30)
    db.execute("""CREATE TABLE IF NOT EXISTS calls (
        id TEXT PRIMARY KEY, session TEXT, run TEXT, paper TEXT, name TEXT, model TEXT,
        method TEXT, status TEXT, cost REAL, tokens INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP)""")
    return db


def number(key):
    value = float(os.getenv(key) or 0)
    if value < 0 or not math.isfinite(value):
        raise ValueError('Invalid '+key)
    return value


def reserve(model, payload, output_limit):
    paper, title, name = identity()
    run = _context.get().get('run', SESSION)
    limit = number('LOOP_BUDGET_USD')
    rate = number('LOOP_USD_PER_MILLION')
    if output_limit < 0 or (limit and (not rate or not output_limit)):
        raise ValueError('Set a positive token price and output token limit for budgeted calls.')
    call = uuid.uuid4().hex
    with contextlib.closing(database()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        prior = db.execute('SELECT method FROM calls WHERE paper=? ORDER BY rowid DESC LIMIT 1',
                           (paper,)).fetchone()
        method = METHODS[(METHODS.index(prior[0])+1) % len(METHODS)] if prior else METHODS[0]
        prefix = preamble(call, method)
        messages = [dict(m) for m in payload]
        structured = bool(messages and messages[0]['role'] == 'system')
        if structured:
            instruction = messages[0]['content']
            messages[0]['content'] = prefix + '\n\n' + instruction + (
                '\nTransport rule overrides output formatting only. Return one JSON object with '
                'keys "WHAT CHANGES THE PAPER" (string), "result" (the exact requested JSON object '
                'or four-digit label as a string), "Open floor" (string). Put review notes and '
                'confidence outside result. Never add prose outside the JSON.')
        else:
            messages.insert(0, dict(role='system', content=prefix))
        serialized = json.dumps(messages, ensure_ascii=False)
        if re.search(r'(?i)(?:\bsk-[a-zA-Z0-9_-]{20,}|\bgh[pousr]_[a-zA-Z0-9]{24,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',serialized):
            raise ValueError('Possible credential in prompt. Remove it before sending.')
        if any(os.getenv(k) and os.environ[k] in serialized for k in
               ('DEEPSEEK_API_KEY', 'OPENAI_API_KEY', 'OPENROUTER_API_KEY')):
            raise ValueError('Credential in prompt. Remove it before sending.')
        # Reserve conservatively, including a framing allowance. Unknown charges stay reserved.
        estimate = (len(serialized.encode()) + 512 + output_limit)*rate/1e6 if rate else None
        count, spent = db.execute('SELECT count(*), coalesce(sum(cost),0) FROM calls WHERE session=?',
                                  (SESSION,)).fetchone()
        if count >= int(os.getenv('LOOP_CALL_CAP', '1000000')):
            raise ValueError('Session call limit reached')
        if limit and spent + estimate > limit:
            raise ValueError('Estimated spending limit reached before sending.')
        db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)',
                   (call, SESSION, run, paper, name, model, method, 'reserved', estimate, None))
    return call, messages, structured, rate, method


def unpack(answer, structured):
    if structured:
        try:
            data = json.loads(answer.strip().removeprefix('```json').removesuffix('```').strip())
        except ValueError:
            data = None
        if isinstance(data, dict) and 'result' in data and 'WHAT CHANGES THE PAPER' in data:
            result = data['result']
            return (result if isinstance(result, str) else json.dumps(result, ensure_ascii=False),
                    str(data['WHAT CHANGES THE PAPER']), str(data.get('Open floor', '')))
    match = re.search(r'(?im)^[ \t#*_-]*WHAT CHANGES THE PAPER[ \t:*#_-]*$', answer)
    changes = ''
    if match:
        changes = re.split(r'(?im)^(?:#{1,6}\s+|[ *#_-]*open floor\b|---\s*$)',
                           answer[match.end():].strip(), maxsplit=1)[0].strip()
    floor = re.split(r'(?im)^[ #*_]*open floor\b[^\n]*\n', answer, maxsplit=1)
    return answer, changes, floor[1].strip() if len(floor)>1 else ''


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def complete(config, payload, *, max_tokens=8192, temperature=None, usage_out=None):
    key, url, model = config
    if os.getenv('LOOP_OFFLINE') == '1':
        raise ValueError('Local-only mode blocks paid requests.')
    if not key:
        raise ValueError('Set the provider API key in the environment.')
    if len(key)>8 and key in json.dumps(payload, ensure_ascii=False):
        raise ValueError('Credential in prompt. Remove it before sending.')
    with SLOTS:
        call, messages, structured, rate, method = reserve(model, payload, max_tokens)
        status, tokens, cost = 'failed', None, None
        try:
            body = dict(model=model, messages=messages)
            if max_tokens:
                body['max_tokens'] = max_tokens
            if temperature is not None:
                body['temperature'] = temperature
            req = request.Request(url+'/chat/completions', json.dumps(body).encode(),
                                  {'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
            with request.build_opener(NoRedirect).open(req, timeout=180) as response:
                data = json.load(response)
            usage = data.get('usage') or {}
            if usage_out is not None:
                usage_out.update(usage)
            tokens = usage.get('total_tokens')
            cost = usage.get('cost')
            if cost is None and tokens and rate:
                cost = tokens*rate/1e6
            choice = data['choices'][0]
            answer = choice['message']['content']
            if not isinstance(answer, str) or not answer.strip() or choice.get('finish_reason') == 'length':
                raise ValueError('Empty or truncated response')
            if len(key)>8 and key in answer:
                raise ValueError('Provider returned a credential. Reply discarded.')
            result, changes, floor = unpack(answer, structured)
            folder = PRIVATE / 'Reviews' / call
            folder.mkdir(parents=True)
            for filename, content in [('reply',answer),('WHAT CHANGES THE PAPER',changes),('Open floor',floor)]:
                (folder / (filename+'.md')).write_text(content, encoding='utf-8')
            paper, title, name = identity()
            (folder / 'metadata.json').write_text(json.dumps(dict(paper=paper, title=title, name=name,
                call=call, model=model, method=method, run=_context.get().get('run', SESSION),
                tokens=tokens, cost=cost, missing_changes=not changes,
                missing_floor=not floor), ensure_ascii=False, indent=2), encoding='utf-8')
            status = 'received'
            return result
        finally:
            with contextlib.closing(database()) as db, db:
                db.execute('UPDATE calls SET status=?, tokens=?, cost=coalesce(?,cost) WHERE id=?',
                           (status, tokens, cost, call))
