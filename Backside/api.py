"""Provider settings and a single Chat Completions request."""
import json
import os
from pathlib import Path
from urllib import request

from call_openai import IMAGE_EXTENSIONS, build_messages, parse_config

HERE = Path(__file__).resolve().parent
PROVIDERS = {
    'OR': ('OPENROUTER_API_KEY', 'https://openrouter.ai/api/v1', 'openai/gpt-4.1-nano'),
    'OAI': ('OPENAI_API_KEY', 'https://api.openai.com/v1', 'gpt-4o'),
    'DP': ('DEEPSEEK_API_KEY', 'https://api.deepseek.com', 'deepseek-v4-flash'),
}


def settings(provider):
    variable, url, default = PROVIDERS[provider]
    cfg = parse_config(HERE.parent / 'config.txt') if provider == 'OAI' else {}
    cfg.update(parse_config(HERE / f'{provider}.local'))
    key = os.getenv(variable) or cfg.get(variable, '')
    if key.startswith('sk-PASTE'):
        key = ''
    return key, url, cfg.get('MODEL') or default


def messages(job, prompt, shared):
    instructions = '\n\n'.join([prompt, *shared, *job.extra])
    path = job.path
    if path.suffix.lower() in IMAGE_EXTENSIONS:
        return build_messages(instructions, [(path.name, path, 'image')])
    text = path.read_text(encoding='utf-8-sig')
    if not text.strip() or '\x00' in text:
        raise ValueError('Empty or binary input')
    content = f'{instructions}\n\n--- FILE: {path.name} ---\n{text}'
    return [{'role': 'user', 'content': content}]


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def complete(settings_tuple, payload):
    key, url, model = settings_tuple
    body = json.dumps({'model': model, 'messages': payload}).encode()
    req = request.Request(url + '/chat/completions', data=body, headers={
        'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    with request.build_opener(NoRedirect).open(req, timeout=180) as response:
        choice = json.load(response)['choices'][0]
    answer = choice['message']['content']
    if not isinstance(answer, str) or not answer.strip() or choice.get('finish_reason') == 'length':
        raise ValueError('Empty or truncated response')
    return answer
