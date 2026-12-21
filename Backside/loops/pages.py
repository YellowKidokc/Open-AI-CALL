"""Local FTP previews. Only write under a new run directory."""
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

from ..production_preview.build import BUILD, HERE, build

MEDIA = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.mp3', '.mp4', '.wav', '.ogg', '.webm'}


def prepare(source, work, media_root=None):
    media_root = media_root or source.parent
    raw = source.read_text(encoding='utf-8-sig')
    if not raw.strip():
        raise ValueError('Empty Markdown')
    changes = []
    for attempt in range(3):
        paper = raw.partition(BUILD)[0]
        missing = []
        if not re.search(r'^# .+', paper, re.M):
            missing.append('title')
        if BUILD not in raw:
            missing.append('production footer')
        if not missing:
            break
        changes.extend(missing)
        if 'title' in missing:
            raw = '# ' + source.stem + '\n\n' + raw
        if 'production footer' in missing:
            raw += '\n\n' + (HERE / 'PRODUCTION.md').read_text(encoding='utf-8-sig')
    if raw.count(BUILD) != 1:
        raise ValueError('Expected a single FTP production footer')
    footer = raw.split(BUILD)[1].partition('~~~ftp-page\n')[2]
    cfg = json.loads(footer.strip().removesuffix('~~~').strip())
    assets = [cfg.get(k) for k in ('audio', 'video')]
    assets.extend(item['src'] for item in cfg.get('pictures', {}).values())
    soup = BeautifulSoup(MarkdownIt().render(paper), 'html.parser')
    for image in soup.find_all('img'):
        if not image.get('alt', '').strip():
            raise ValueError('Add alt text to Markdown images')
        url = urlsplit(image['src'])
        if url.scheme or url.netloc:
            raise ValueError('Use local images for offline verification')
        assets.append(unquote(url.path))
    for rel in filter(None, assets):
        path = Path(rel)
        if path.anchor or '..' in path.parts or path.suffix.lower() not in MEDIA:
            raise ValueError(f'Use relative local media paths: {rel}')
        original = (media_root / path).resolve()
        original.relative_to(media_root.resolve())
        target = work / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)
    staged = work / source.name
    staged.write_text(raw, encoding='utf-8')
    build(staged)
    page = staged.with_suffix('.preview.html')
    checks = staged.with_suffix('.checks.json')
    report = json.loads(checks.read_text(encoding='utf-8'))
    doc = BeautifulSoup(page.read_text(encoding='utf-8'), 'html.parser')
    article = doc.select_one('#pageContent [data-reader-layer="college"]')
    if not report['shell']['ok'] or not article or BUILD in str(article):
        raise ValueError('FTP shell validation failed')
    if any(not img.get('alt', '').strip() for img in article.find_all('img')):
        raise ValueError('Missing alternative text')
    report['added_to_copy'] = changes
    checks.write_text(json.dumps(report, indent=2), encoding='utf-8')
    return page


def measure(browser, page, trusted):
    results = []
    for width in (375, 768, 1366):
        tab = browser.new_page(viewport={'width': width, 'height': 850},
                               java_script_enabled=trusted, service_workers='block')
        try:
            def local(route):
                url = urlsplit(route.request.url)
                asset = (page.parent / unquote(url.path.lstrip('/'))).resolve()
                if (url.netloc == '127.0.0.1' and page.parent in asset.parents
                        and asset.is_file() and (asset == page or asset.suffix.lower() in MEDIA)):
                    return route.fulfill(path=asset)
                route.abort()
            tab.route('**/*', local)
            tab.goto('http://127.0.0.1/' + quote(page.name), timeout=15000)
            scope = '#pageContent' if trusted else 'body'
            target = tab.locator(scope)
            if not target.is_visible():
                raise ValueError('Article hidden')
            result = target.evaluate("""el => ({
              overflow: Math.max(0, document.documentElement.scrollWidth - innerWidth,
                                 el.scrollWidth - el.clientWidth),
              broken: Array.from(el.querySelectorAll('img')).filter(i => !i.naturalWidth).length,
              wide: Array.from(el.querySelectorAll('pre,table,img,video,p,figure')).filter(
                e => e.getBoundingClientRect().right > innerWidth + 1).length
            })""")
            results.append(dict(width=width, **result))
        finally:
            tab.close()
    return results


def style_loop(page, trusted, style, custom=''):
    import tinycss2
    from playwright.sync_api import sync_playwright

    base = page.read_text(encoding='utf-8-sig')
    if not re.search(r'</head>', base, re.I):
        base = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body>' + base + '</body></html>'
    if '</style' in custom.lower():
        raise ValueError('Expected CSS only')
    scope = '#pageContent' if trusted else 'body'
    styles = {'original': '', 'compact': 'line-height:1.45;margin-block:.6em;',
              'reading': 'line-height:1.8;max-inline-size:70ch;margin-inline:auto;'}
    css = custom + '\n'
    if styles[style]:
        css += f'{scope} p {{{styles[style]}}}\n'
    repairs = [
        'S {overflow-wrap:anywhere;min-width:0} S :is(img,video,figure,table,pre){max-width:100%;box-sizing:border-box} S :is(table,pre){display:block;overflow-x:auto}',
        'S, S * {min-width:0!important;max-width:100%!important;box-sizing:border-box!important;overflow-wrap:anywhere!important} S pre {white-space:pre-wrap!important}'
    ]
    history = []
    with sync_playwright() as pw:
        executable = shutil.which('chromium') or shutil.which('google-chrome')
        browser = pw.chromium.launch(executable_path=executable)
        try:
            for i in range(3):
                rules = tinycss2.parse_stylesheet(css, skip_whitespace=True, skip_comments=True)
                for rule in rules:
                    if rule.type == 'error':
                        raise ValueError(rule.message)
                    if rule.type == 'qualified-rule':
                        for decl in tinycss2.parse_blocks_contents(rule.content):
                            if decl.type == 'error':
                                raise ValueError(decl.message)
                markup = re.sub('</head>', lambda m: '<style id="loop-css">' + css +
                                '</style></head>', base, count=1, flags=re.I)
                page.write_text(markup, encoding='utf-8')
                (page.parent / 'changes.css').write_text(css, encoding='utf-8')
                checks = measure(browser, page, trusted)
                history.append(checks)
                (page.parent / 'layout.json').write_text(json.dumps(history, indent=2), encoding='utf-8')
                if any(r['broken'] for r in checks):
                    raise ValueError('Images failed to load. Check local assets.')
                if all(r['overflow'] <= 1 and not r['wide'] for r in checks):
                    return
                if i < len(repairs):
                    css += '\n' + repairs[i].replace('S', scope)
        finally:
            browser.close()
    raise ValueError('Overflow remains after three passes. See layout.json')


def stage_html(source, work):
    """Stage existing HTML and its local images and linked stylesheets."""
    doc = BeautifulSoup(source.read_text(encoding='utf-8-sig'), 'html.parser')
    for tag in doc.select('img[src], link[rel~=stylesheet][href]'):
        attr = 'src' if tag.name == 'img' else 'href'
        url = urlsplit(tag[attr])
        if url.scheme or url.netloc:
            continue
        rel = Path(unquote(url.path))
        if rel.anchor or '..' in rel.parts or rel.suffix.lower() not in MEDIA | {'.css'}:
            raise ValueError(f'Unsupported local reference {rel}')
        path = (source.parent / rel).resolve()
        path.relative_to(source.parent.resolve())
        if tag.name == 'link':
            css = path.read_text(encoding='utf-8-sig')
            if '</style' in css.lower():
                raise ValueError('Invalid linked CSS')
            inline = doc.new_tag('style')
            inline.string = css
            tag.replace_with(inline)
        else:
            (work / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, work / rel)
    page = work / source.name
    page.write_text(str(doc), encoding='utf-8')
    return page
