"""Self-contained local review pages. User and model text is never HTML."""
import json
from html import escape
from urllib.parse import quote

from .core import read


def page(title, content):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>{escape(title)}</title>
<style>
body{{background:#f6f5ef;color:#152d35;font:17px/1.55 system-ui;margin:0}}
main{{max-width:55rem;margin:auto;padding:clamp(1rem,4vw,4rem);overflow-wrap:anywhere}}
h1,h2{{font-family:Georgia,serif;line-height:1.12}}h1{{font-size:clamp(2rem,5vw,3.5rem)}}
h2{{margin-top:1.8em}} small{{color:#51696b;letter-spacing:.08em}}
article,details{{padding:1.15rem;background:white;border:1px solid #d6dfdc;margin:.65em 0}}
summary{{cursor:pointer;font-weight:600}}pre{{font:inherit;white-space:pre-wrap}}
a{{color:#05665d;text-underline-offset:4px}} nav{{display:flex;gap:1rem;flex-wrap:wrap}}
strong{{color:#884721}}blockquote{{border-left:3px solid #c27b41;padding-left:1em;margin-left:0}}
.panel{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(14rem,100%),1fr));gap:.6rem}}
.panel article{{margin:0;border-top:4px solid #376976;font-size:.93rem}}
.panel b{{display:block;font:600 1.25rem Georgia,serif;margin:.4rem 0}}
.flag{{background:#ffedcf;padding:.8rem;border-left:4px solid #ac5326}}
</style></head><body><main><small>LOOP CONTROLLER / LOCAL REVIEW</small>
<h1>{escape(title)}</h1>{content}</main></body></html>"""


def panel(opinion):
    result = opinion['resolution']
    nlp = opinion['nlp']
    forecast = opinion['forecast']
    guess = 'Likely solved' if result['guess'] == 'yes' else 'Likely unresolved'
    expected = 'pass' if forecast['guess'] == 'yes' else 'fail'
    prediction = (f"{result['correct']} of {result['samples']} earlier reader decisions predicted correctly"
                  if result['samples'] else 'No reader decisions yet')
    signals = ', '.join(nlp['signals']) or 'No clear wording either way'
    votes = ', '.join(f'{name} {vote}' for name, vote in result['votes'].items())
    flags = ''.join('<p class="flag">' + escape(text) + '</p>' for text in opinion['flags'])
    return f"""
    <section class="panel">
    <article><small>RESOLUTION GUESS</small><b>{guess}</b>{escape(result['basis'].capitalize())}
    <br>{prediction}</article>
    <article><small>LOCAL NLP</small><b>{escape(nlp['opinion'].capitalize())}</b>{escape(signals)}</article>
    <article><small>OBSERVED STEP</small><b>{escape(opinion['outcome'].capitalize())}</b>
    {escape(result['reason'])}</article></section>{flags}
    <details><summary>Prediction details · pass {opinion['attempt']}</summary>
    <p>Before execution the forecast was {expected}. Prior step predictions matched
    {forecast['correct']} of {forecast['samples']} recorded outcomes.</p>
    <p>Reader approval votes — {escape(votes)}. A history-based prediction requires three
    prior decisions and agreement. The prediction cannot approve a run.</p>
    <p>{escape(nlp['backend'])}. Keywords — {escape(', '.join(nlp.get('keywords', [])) or 'none')}.</p></details>"""


def audit(root):
    log = root / 'events.jsonl'
    if not log.exists():
        return ''
    entries = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
    checks = {item['repair_pass']: item for item in entries if item['event'] == 'recheck'}
    sections = []
    for row in entries:
        if row['event'] == 'repair':
            check = checks.get(row['attempt'])
            status = (f"Recheck on pass {check['attempt']} — {check['outcome']}" if check
                      else row['outcome'])
            patches = ''.join('<pre>' + escape(c['diff']) +
                              ('\n… diff truncated' if c['truncated'] else '') + '</pre>'
                              for c in row['changes'] if 'diff' in c)
            files = ''.join('<li>' + escape(f"{c['operation']} · {c['file']}") + '</li>'
                            for c in row['changes'])
            source = row.get('reused')
            provenance = (f"<p>Previously verified in {escape(source['run'])}, pass {source['attempt']} "
                          f"on {escape(source['verified'])}.</p>" if source else '')
            sections.append(f"<article><small>PASS {row['attempt']} / {escape(row['step'])}</small>"
                            f"<h3>{escape(row['method'])}</h3>{provenance}<strong>{escape(status)}</strong>"
                            f"<pre>{escape(row['reason'])}</pre><ul>{files or '<li>No file changes</li>'}</ul>"
                            f"{patches}<details><summary>Trigger and recorded changes</summary><pre>{escape(row['trigger'])}"
                            f"\n{escape(json.dumps(row['changes'], indent=2))}</pre></details></article>")
        elif row['event'] == 'page_adjustment':
            sections.append('<article>Automatic page adjustment — ' + escape(row['reason']) +
                            '. Added ' + escape(', '.join(row['added'])) + '.</article>')
        elif row['event'] == 'layout_checks' and len(row['measurements']) > 1:
            sections.append('<details><summary>Layout repairs and measurements</summary><pre>' +
                            escape(json.dumps(row, indent=2)) + '</pre></details>')
    return ('<h2>Repair record</h2>' + ''.join(sections) if sections else '') + (
        '<p><a href="events.jsonl">Full event log</a> · UTC timestamps</p>')


def render(root):
    state = read(root / 'state.json')
    work = root / state['checkpoint']
    def link(filename, label):
        path = work / filename
        if not path.is_file() or root not in path.resolve().parents:
            return ''
        return f'<a href="{quote(path.relative_to(root).as_posix())}">{escape(label)}</a>'

    items = [f'<strong>{escape(state["status"].upper())}</strong> · {state["attempts"]} passes · '
             f'{state["calls"]} AI requests', '<p>' + escape(state['reason']) + '</p>',
             '<p>' + escape(state['task']) + '</p>']
    if state.get('opinion') and state['opinion']['attempt'] == state['attempts']:
        items.append(panel(state['opinion']))
    if state['status'] == 'review':
        items.append('<p>You can approve or reject this result from CONTROLLER.bat → review.</p>')
    items.append(audit(root))
    if state['mode'] == 'research':
        items.append('<nav>' + ''.join(link(name, label) for name, label in [
            ('links.txt', 'Collected links'), ('index.json', 'Source index'),
            ('screen.json', 'Shortlist'), ('paper-1.md', 'Draft 1'), ('paper-2.md', 'Draft 2')]) + '</nav>')
        if (work / 'challenge.json').exists():
            review = read(work / 'challenge.json')
            items.append('<h2>Skeptical review pass</h2><article><strong>' +
                         escape(review['verdict']) + '</strong><pre>' +
                         escape(str(review['critique'])) + '</pre>' + escape(str(review['next'])) + '</article>')
        if (work / 'papers.json').exists():
            sources = read(work / 'index.json')['sources']
            for paper in read(work / 'papers.json')['papers']:
                items.append('<h2>' + escape(paper['title']) + '</h2>')
                for name in ('argument', 'counterargument', 'reply', 'limits'):
                    items.append('<h3>' + name.capitalize() + '</h3><pre>' + escape(paper[name]) + '</pre>')
                for row in paper['evidence']:
                    src = sources[row['id']]
                    items.append('<article>' + escape(f"{row['id']} · {src['kind']} · {src['label']}") +
                                 '<blockquote>' + escape(row['quote']) + '</blockquote>' +
                                 escape(str(row['reason'])) + '</article>')
    if state['mode'] == 'page' and (work / 'current.json').exists():
        items.append(link(read(work / 'current.json')['page'], 'Open the HTML preview'))
    items.append('<h2>Pass history</h2>')
    for row in state['history']:
        label = f"{row['attempt']:02} · {row['step']} → " + row.get('next', 'check failed' if 'error' in row else 'pending')
        saved = root / f"pass-{row['attempt']:03}" / 'opinion.json'
        notes = panel(read(saved)) if saved.exists() else ''
        items.append('<details><summary>' + escape(label) + '</summary><pre>' +
                     escape(row.get('error', row.get('result', ''))) + '</pre>' +
                     escape(row.get('instruction', '')) + notes + '</details>')
    items.append('<p>Use CONTROLLER.bat → review with run name <b>' + escape(root.name) + '</b>.</p>')
    (root / 'Review.html').write_text(page(root.name, ''.join(items)), encoding='utf-8')


def batch(folder, jobs):
    cards = []
    for root in jobs:
        state = read(root / 'state.json')
        verdict = state.get('opinion', {}).get('resolution', {}).get('guess')
        badge = {'yes': 'Likely solved', 'no': 'Likely unresolved'}.get(verdict, 'Not assessed')
        cards.append(f'<article>{badge} · <strong>{escape(state["status"])}</strong> · '
                     f'<a href="{quote(root.name)}/Review.html">{escape(root.name)}</a>'
                     f'<p>{escape(state["task"][:300])}</p></article>')
    folder.write_text(page('Research queue', ''.join(cards)), encoding='utf-8')
