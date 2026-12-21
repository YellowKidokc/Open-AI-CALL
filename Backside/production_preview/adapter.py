"""Preview adapter. Read existing design policy and corrections without writing live state."""
from pathlib import Path
import sys, tempfile, shutil, re
from bs4 import BeautifulSoup
V0=Path(__file__).resolve().parents[1]/'engine_v0'
from ..engine_v0.design_engine import Engine
from ..engine_v0 import sentence_layer as sl

def decorate(body):
    engine=Engine(V0/'design_registry.json',V0/'counters.json')
    soup=BeautifulSoup(body,'html.parser')
    for el in soup.find_all(['p','h2','h3','ul','ol','blockquote']):
        if el.find_parent(['details','figure']):continue
        if el.name=='p':
            example=BeautifulSoup(engine.para('text'),'html.parser').p
            el.attrs.update(example.attrs)
        elif el.name in ['h2','h3']:
            header=BeautifulSoup(engine.head('text',int(el.name[1])),'html.parser')
            h=header.find(el.name)
            h.clear()
            for child in list(el.contents):h.append(child.extract())
            el.replace_with(header)
        else:
            if el.name=='blockquote':
                d=engine.pick('blocks',fit='quote')
                el.name='div'
                el['id']=engine.nid('b')
            else:
                d=engine.pick('lists',fit='ordered' if el.name=='ol' else None)
                el['id']=engine.nid('l')
            el['class']=d['class']
            el['data-design']=d['name']
    # v0 matches paragraphs only when id precedes class.
    return re.sub(r'<p class="dropcap" id="(p-\d+)">',r'<p id="\1" class="dropcap">',str(soup))

def finish(page):
    css=(V0/'design-library.css').read_text(encoding='utf8')
    css=css.replace(':root{',':scope{')
    page=page.replace('</head>','<style>@scope (#pageContent) {\n'+css+'\n}</style></head>')
    with tempfile.TemporaryDirectory() as tmp:
        previous=sl.IDS,sl.SPLIT
        try:
            sl.IDS=Path(tmp)/'sentence_ids.json'
            if previous[0].exists():shutil.copyfile(previous[0],sl.IDS)
            sl.SPLIT=re.compile(r'(?:(?<=[.!?…])|(?<=[.!?…]["”’)]))\s+(?=[A-Z"“(<])')
            out=Path(tmp)/'preview.html'
            out.write_text(page,encoding='utf8')
            sl.main(out)
            return out.read_text(encoding='utf8')
        finally:sl.IDS,sl.SPLIT=previous
