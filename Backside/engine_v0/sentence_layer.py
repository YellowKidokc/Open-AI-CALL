#!/usr/bin/env python3
"""Sentence Layer v0 — runs AFTER design_engine.py.
1. Splits every <p> into <span class="s"> sentences, each with a permanent id.
2. Ids live in sentence_ids.json (text-hash -> id) so they never renumber when
   paragraphs move. Same sentence anywhere = same id.
3. Applies tags from sentence_tags.json (id -> {status, entity, node, note}).
   Tags become data-* attributes; the CSS draws the glyph from data-status.
4. Writes a <script type="application/json" id="page-db"> with every sentence record.
Usage: python sentence_layer.py out/page.html
"""
import hashlib, html, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
IDS, TAGS = HERE / "sentence_ids.json", HERE / "sentence_tags.json"
SPLIT = re.compile(r'(?<=[.!?…])\s+(?=[A-Z"“(<])')
P_RE = re.compile(r'<p id="(p-\d+)"([^>]*)>(.*?)</p>', re.S)

def norm(t): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(t))).strip().lower()

def main(page):
    ids = json.loads(IDS.read_text(encoding="utf-8")) if IDS.exists() else {}
    tags = json.loads(TAGS.read_text(encoding="utf-8")) if TAGS.exists() else {}
    path = Path(page); doc = path.read_text(encoding="utf-8")
    doc = re.sub(r'\n?<script type="application/json" id="page-db">.*?</script>', "", doc, flags=re.S)
    records = []
    occurrences = {}

    def wrap(m):
        pid, attrs, inner = m.groups()
        if 'class="s"' in inner: inner = re.sub(r'<span class="s"[^>]*>(.*?)</span>', r"\1", inner, flags=re.S)
        parts = [x for x in SPLIT.split(inner) if x.strip()]
        spans = []
        for n, sent in enumerate(parts, 1):
            key = hashlib.sha1(norm(sent).encode()).hexdigest()
            sid = ids.setdefault(key, "s-" + key[:8])
            t = tags.get(sid, {})
            occurrences[sid] = occurrences.get(sid, 0) + 1
            if occurrences[sid] > 1:
                sid = f"{sid}-{occurrences[sid]}"
            data = "".join(f' data-{k}="{html.escape(str(v))}"' for k, v in t.items())
            spans.append(f'<span class="s" id="{sid}" data-para="{pid}" data-n="{n}"{data}>{sent}</span>')
            records.append({"id": sid, "para": pid, "n": n, "text": norm(sent) if False else re.sub(r"<[^>]+>", "", html.unescape(sent)).strip(), **t})
        return f'<p id="{pid}"{attrs}>' + " ".join(spans) + "</p>"

    doc = P_RE.sub(wrap, doc)
    db = {"page": path.name, "sentences": records}
    blob = json.dumps(db, ensure_ascii=False, indent=1).replace("</", "<\\/")
    doc = doc.replace("</body>", f'<script type="application/json" id="page-db">\n{blob}\n</script>\n</body>')
    path.write_text(doc, encoding="utf-8")
    IDS.write_text(json.dumps(ids, indent=1), encoding="utf-8")
    print(f"Sentence layer: {len(records)} sentences, {sum(1 for r in records if len(r) > 4)} tagged -> {path}")

if __name__ == "__main__":
    for p in sys.argv[1:]: main(p)
