#!/usr/bin/env python3
"""Design Engine v0 — words in (.md), pretty page out (.html).
Reads design_registry.json (the curated list), rotates only 'approved' designs,
tracks rotation in counters.json, links design-library.css. Every part gets an id.
Successor to ../counter_engine.py (original left untouched).
Usage: python design_engine.py page.md -o out/page.html
"""
import argparse, html, json, re, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLOCK_RE = re.compile(r"<!--\s*BLOCK:(\w+)(?:\s+label=\"(.*?)\")?\s*-->", re.I)
END_RE = re.compile(r"<!--\s*ENDBLOCK\s*-->", re.I)

class Engine:
    def __init__(self, registry, counters):
        self.reg = json.loads(Path(registry).read_text(encoding="utf-8"))
        self.cpath = Path(counters)
        self.c = json.loads(self.cpath.read_text(encoding="utf-8")) if self.cpath.exists() else {}
        for k in ("lists", "blocks", "headers", "pages"): self.c.setdefault(k, 0)
        self.ids = {"h": 0, "p": 0, "b": 0, "l": 0}
        self.paras_since_h2 = None

    # ── picking ─────────────────────────────────────
    def pick(self, kind, fit=None, forced=None):
        pool = [d for d in self.reg[kind] if d.get("status") == "approved"]
        self.c[kind] += 1                                  # override still counts (spec §6)
        if forced:
            for d in self.reg[kind]:
                if d["name"] == forced: return d
            return {"name": forced, "class": "box box-" + forced}
        if fit:
            fitting = [d for d in pool if fit in d.get("fits", ["any"])]
            pool = fitting or [d for d in pool if "any" in d.get("fits", ["any"])] or pool
        else:
            pool = [d for d in pool if "any" in d.get("fits", ["any"])] or pool
        return pool[(self.c[kind] - 1) % len(pool)]

    def nid(self, k):
        self.ids[k] += 1
        return f"{k}-{self.ids[k]:03d}"

    # ── inline ──────────────────────────────────────
    def inline(self, t):
        t = html.escape(t, quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<!\*)\*(?!\s)(.+?)\*", r"<em>\1</em>", t)
        t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
        return t

    def para(self, text):
        rule = self.reg.get("dropcap", {}).get("rule", "off")
        n = self.ids["p"] + 1
        cap = (rule == "every_other_paragraph" and n % 2 == 1) or \
              (rule == "after_h2" and self.paras_since_h2 == 0)
        if self.paras_since_h2 is not None: self.paras_since_h2 += 1
        cls = ' class="dropcap"' if cap else ""
        return f'<p id="{self.nid("p")}"{cls}>{self.inline(text)}</p>\n'

    # ── blocks ──────────────────────────────────────
    def block(self, body_lines, kind=None, label="", fit=None):
        d = self.pick("blocks", fit=fit, forced=kind)
        bid = self.nid("b")
        lab = f'<div class="box-label">{html.escape(label)}</div>' if label else ""
        paras = [p.strip() for p in "\n".join(body_lines).split("\n\n") if p.strip()]
        inner = "".join(self.para(p) for p in paras)
        return f'\n<div id="{bid}" class="{d["class"]}" data-design="{d["name"]}">{lab}{inner}</div>\n'

    def lst(self, items, ordered):
        d = self.pick("lists", fit="ordered" if ordered else None)
        lid, tag = self.nid("l"), "ol" if ordered else "ul"
        lis = []
        for i, it in enumerate(items, 1):
            body = self.inline(it)
            if d["name"] == "icon": body = f'<i class="fas fa-circle"></i> <div>{body}</div>'
            lis.append(f'<li id="{lid}-{i:02d}">{body}</li>')
        return f'\n<{tag} id="{lid}" class="{d["class"]}" data-design="{d["name"]}">\n' + "\n".join(lis) + f"\n</{tag}>\n"

    def head(self, text, level):
        d = self.pick("headers")
        hid = self.nid("h")
        if level == 2: self.paras_since_h2 = 0
        h = f"<h{level}>{self.inline(text)}</h{level}>"
        if d["name"] == "kicker":
            return f'\n<div id="{hid}" class="{d["class"]}" data-design="kicker"><div class="tag">Section</div>{h}</div>\n'
        return f'\n<h{level} id="{hid}" class="{d["class"]}" data-design="{d["name"]}">{self.inline(text)}</h{level}>\n'

    # ── compile ─────────────────────────────────────
    def compile(self, md):
        out, lines, i, title = [], md.splitlines(), 0, "Untitled"
        para_buf = []
        def flush():
            if para_buf: out.append(self.para(" ".join(para_buf))); para_buf.clear()
        while i < len(lines):
            s = lines[i].strip()
            m = BLOCK_RE.match(s)
            if m:
                flush(); body = []; i += 1
                while i < len(lines) and not END_RE.match(lines[i].strip()):
                    body.append(lines[i]); i += 1
                out.append(self.block(body, kind=m.group(1).lower(), label=m.group(2) or "")); i += 1; continue
            if re.match(r"^([-*+]|\d+[.)])\s", s):
                flush(); ordered = bool(re.match(r"^\d", s)); items = []
                while i < len(lines) and re.match(r"^\s*([-*+]|\d+[.)])\s", lines[i]):
                    items.append(re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", lines[i])); i += 1
                out.append(self.lst(items, ordered)); continue
            if s.startswith(">"):
                flush(); q = []
                while i < len(lines) and lines[i].strip().startswith(">"):
                    q.append(lines[i].strip().lstrip(">").strip()); i += 1
                out.append(self.block(q, fit="quote")); continue
            if s.startswith("# "): flush(); title = s[2:]; out.append(f'<h1 id="title">{self.inline(title)}</h1>\n')
            elif s.startswith("## "): flush(); out.append(self.head(s[3:], 2))
            elif s.startswith("### "): flush(); out.append(self.head(s[4:], 3))
            elif s in ("---", "***", "___"): flush(); out.append("<hr/>\n")
            elif not s: flush()
            else: para_buf.append(s)
            i += 1
        flush()
        return title, "".join(out)

    def run(self, md_path, out_path):
        self.c["pages"] += 1
        title, body = self.compile(Path(md_path).read_text(encoding="utf-8"))
        out = Path(out_path); out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(HERE / "design-library.css", out.parent / "design-library.css")
        page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html.escape(title)}</title>
<link href="https://fonts.googleapis.com/css2?family=Crimson+Text:ital,wght@0,400;0,600;1,400&family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet"/>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css"/>
<link rel="stylesheet" href="design-library.css"/>
</head><body>
<article id="article" data-source="{html.escape(Path(md_path).name)}">
{body}
</article>
</body></html>"""
        out.write_text(page, encoding="utf-8")
        self.cpath.write_text(json.dumps(self.c, indent=2), encoding="utf-8")
        print(f"Built {out}  | rotation: lists={self.c['lists']} blocks={self.c['blocks']} headers={self.c['headers']}")

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("input"); a.add_argument("-o", "--output", required=True)
    a.add_argument("--registry", default=str(HERE / "design_registry.json"))
    a.add_argument("--counters", default=str(HERE / "counters.json"))
    x = a.parse_args()
    Engine(x.registry, x.counters).run(x.input, x.output)
