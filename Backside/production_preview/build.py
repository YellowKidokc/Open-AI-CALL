from pathlib import Path
from markdown_it import MarkdownIt
import sys,json,re,subprocess,html,urllib.parse
HERE=Path(__file__).resolve().parent
START='<!-- ==================== AI REVIEW LOG ==================== -->'
END='<!-- ++++++++++++++++++++ END AI REVIEW LOG ++++++++++++++++++++ -->'
BUILD='<!-- FTP PRODUCTION -->'
def build(src):
    source=Path(src).resolve()
    raw=source.read_text(encoding='utf-8-sig')
    if raw.count(BUILD)!=1: raise ValueError('Expected one FTP PRODUCTION footer')
    paper,production=raw.split(BUILD)
    cfg=json.loads(production.split('~~~ftp-page\n',1)[1].strip().removesuffix('~~~').strip())
    if cfg.get('shell')!='ftp-v3': raise ValueError('Unknown shell')
    checks=re.findall(r'^- \[([ xX])\] (.+)$',production,re.M)
    if not checks:raise ValueError('Checklist missing')
    title=re.search('^# (.+)$',paper,re.M)
    if not title:raise ValueError('Missing title')
    name=title[1].strip()
    paper=paper[:title.start()]+paper[title.end():]
    log=''
    if START in paper or END in paper:
        if paper.count(START)!=1 or paper.count(END)!=1:raise ValueError('Check review markers')
        paper,tail=paper.split(START)
        log,extra=tail.split(END)
        if extra.strip():raise ValueError('Unexpected content after review')
    md=MarkdownIt('commonmark',{'html':False}).enable('table')
    p={k:[] for k in 'domains verification terms claims proofs mtl glyphs audio video breadcrumbs'.split()}
    p.update({k:{} for k in 'audit stats navigation mindmap formalPaper settings paperGrade'.split()})
    p.update(page=dict(title=name,id=source.stem,byline=cfg.get('byline',''),subtitle=cfg.get('subtitle',''),status='draft'),
             shell_contract={'version':'ftp-shell-v3.0.0'},seo={'title':name},
             reader_layers={level:{'status':'ready' if level=='college' else 'pending','html':''} for level in ['college','highschool','phd']})
    assets=[]
    def asset(path):
        f=(source.parent/path).resolve()
        rel=f.relative_to(source.parent).as_posix()
        if not f.is_file() or not f.stat().st_size:raise ValueError('Missing or empty asset '+path)
        assets.append(rel)
        return urllib.parse.quote(rel)
    for key in ['audio','video']:
        if cfg.get(key):
            p[key].append(dict(id=key,label=cfg.get(key+'Label',key.title()),status='ready',url=asset(cfg[key]),type='file'))
    for key,img in cfg.get('pictures',{}).items():
        token='[[picture:'+key+']]'
        if paper.count(token)!=1 or not img['alt'].strip():raise ValueError('Check picture marker/alt '+key)
        asset(img['src'])
    def render(text):
        out=md.render(text)
        for key,img in cfg.get('pictures',{}).items():
            token='<p>[[picture:'+key+']]</p>'
            if token not in out:continue
            url=urllib.parse.quote(Path(img['src']).as_posix())
            out=out.replace(token,'<figure><img style="max-width:100%;height:auto" src="'+url+'" alt="'+html.escape(img['alt'])+'"><figcaption>'+html.escape(img.get('caption',''))+'</figcaption></figure>')
        if '[[picture:' in out:raise ValueError('Unresolved picture marker')
        return out
    from .adapter import decorate,finish
    body=decorate(render(paper))
    if log.strip():body+=START+'<details><summary>AI Review Log</summary>'+render(log)+'</details>'+END
    data=dict(template=(HERE/'ftp-shell-template.html').read_text(encoding='utf-8-sig'),payload=p,articleHtml=body)
    result=json.loads(subprocess.run(['node',str(HERE/'renderer.mjs')],input=json.dumps(data).encode(),timeout=40,stdout=subprocess.PIPE,check=True).stdout)
    if not result['html'] or re.search(r'%%[A-Z_]+%%',result['html']):raise ValueError(result['report'])
    page=result['html'].replace('</head>','<meta name="robots" content="noindex"><style>.ftp-article table{display:block;overflow:auto} .ftp-article td,.ftp-article th{padding:.4rem;text-align:left} .ftp-article summary{cursor:pointer}</style></head>')
    report=dict(mode='Local preview only. No publication approval inferred.',assets=assets,unchecked=[s for x,s in checks if x==' '],reviewLog=bool(log.strip()),shell=result['report'])
    source.with_suffix('.preview.html').write_text(finish(page),encoding='utf8')
    source.with_suffix('.checks.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(source.name,len(report['unchecked']),'unchecked')
if __name__=='__main__':
    for filename in sys.argv[1:]:build(filename)
