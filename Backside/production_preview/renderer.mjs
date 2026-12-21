// Local FTP shell renderer adapted from the uploaded production preview.
const LAYER_META = {
  highschool: { label: "High School / Easy Translation", role: "easy_translation",     slot: "article.layer.highschool" },
  college:    { label: "College / Standard Article",     role: "standard_article",     slot: "article.layer.college" },
  phd:        { label: "PhD / Technical Translation",    role: "academic_translation", slot: "article.layer.phd" },
};

const SITE_ORIGIN = "https://faiththruphysics.com";

/* ── helpers ─────────────────────────────────────────────────────────────── */

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"]/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
function safeJson(obj) { return JSON.stringify(obj, null, 2).replace(/</g, "\\u003c"); }
function abs(url) {
  if (!url) return undefined;
  if (/^https?:\/\//i.test(url)) return url;
  return SITE_ORIGIN + (url.startsWith("/") ? url : "/" + url);
}
/* ── SEO block (mirrors the canonical FTP_SEO structure) ─────────────────── */

function seoBlock(p) {
  const seo = p.seo || {};
  const pg = p.page || {};
  const title = seo.title || pg.title || "Untitled";
  const desc = seo.description || pg.subtitle || "";
  const ogDesc = seo.ogDescription || desc;
  const url = seo.canonicalUrl || "";
  const kw = Array.isArray(seo.keywords) ? seo.keywords.join(", ") : (seo.keywords || "");
  const dp = seo.datePublished || pg.date || "";
  const dm = seo.dateModified || dp;
  const schemaType = seo.schemaType || "Article";
  const author = pg.author;
  const crumbs = (p.breadcrumbs || []).map((b, i) => {
    const item = { "@type": "ListItem", position: i + 1, name: b.label };
    const u = abs(b.url);
    if (u) item.item = u;
    return item;
  });
  const articleSchema = {
    "@context": "https://schema.org", "@type": schemaType,
    headline: pg.title || title,
    description: desc,
    author: author ? { "@type": "Person", name: author } : undefined,
    datePublished: dp, dateModified: dm,
    mainEntityOfPage: url,
  };
  const crumbSchema = { "@context": "https://schema.org", "@type": "BreadcrumbList", itemListElement: crumbs };
  return [
    "<title>" + esc(title) + "</title>",
    '<meta name="description" content="' + esc(desc) + '"/>',
    kw ? '<meta name="keywords" content="' + esc(kw) + '"/>' : "",
    url ? '<link rel="canonical" href="' + esc(url) + '"/>' : "",
    '<meta property="og:type" content="article"/>',
    '<meta property="og:title" content="' + esc(title) + '"/>',
    '<meta property="og:description" content="' + esc(ogDesc) + '"/>',
    url ? '<meta property="og:url" content="' + esc(url) + '"/>' : "",
    dp ? '<meta property="article:published_time" content="' + esc(dp) + '"/>' : "",
    dm ? '<meta property="article:modified_time" content="' + esc(dm) + '"/>' : "",
    '<meta name="twitter:card" content="summary"/>',
    '<meta name="twitter:title" content="' + esc(title) + '"/>',
    '<meta name="twitter:description" content="' + esc(ogDesc) + '"/>',
    '<script type="application/ld+json" data-schema="article" data-shell-zone="seo" data-shell-role="article_schema" data-json-source="seo" data-rail-code="16O">\n'
      + safeJson(articleSchema) + "\n</script>",
    '<script type="application/ld+json" data-schema="breadcrumbs" data-shell-zone="seo" data-shell-role="breadcrumb_schema" data-json-source="breadcrumbs" data-rail-code="16O">\n'
      + safeJson(crumbSchema) + "\n</script>",
  ].filter(Boolean).join("\n");
}

/* ── reader layers ───────────────────────────────────────────────────────── */

function layerSection(name, payload, articleHtml, report) {
  const meta = LAYER_META[name];
  const rl = (payload.reader_layers && payload.reader_layers[name]) || {};
  const status = (rl.status || "pending").toLowerCase();
  const label = rl.label || meta.label;
  let html = rl.html || "";
  if (name === "college" && articleHtml) html = articleHtml;
  const hasContent = html && html !== "INLINE_CONTENT_SLOT";
  const ready = status === "ready" && hasContent;
  let body;
  if (ready) {
    body = html;
  } else {
    if (status === "ready" && !hasContent) {
      report.warnings.push("reader_layers." + name + " is marked ready but has no HTML — rendered as pending.");
    }
    body = '<p>This reading layer has not yet been generated for this page. The full payload reserves this slot; when <code>reader_layers.'
      + name + ".html</code> ships, it renders here with no template edits.</p>";
  }
  return '<!-- READER LAYER: ' + label + " — status from reader_layers." + name + " -->\n"
    + '    <section class="ftp-reader-layer" data-reader-layer="' + name + '"\n'
    + '             data-shell-zone="reader_layer" data-shell-role="' + meta.role + '"\n'
    + '             data-json-source="reader_layers.' + name + '" data-output-slot="' + meta.slot + '"\n'
    + '             data-rail-code="9R" data-shell-status="' + (ready ? "ready" : status) + '">\n'
    + '      <div class="ftp-reader-layer-label">' + esc(label) + (ready ? "" : " — Pending") + "</div>\n"
    + body + "\n    </section>";
}

/* ── validation report (the pour receipt) ────────────────────────────────── */

function validate(payload, articleHtml) {
  const report = { ok: true, errors: [], warnings: [], checks: {} };
  const pg = payload.page || {};
  if (!pg.title) report.errors.push("payload.page.title is missing");
  if (!payload.seo || !payload.seo.canonicalUrl) report.warnings.push("seo.canonicalUrl is missing");
  const claims = payload.claims || [];
  const claimIds = new Set(claims.map(c => c.id));
  const html = articleHtml || ((payload.reader_layers || {}).college || {}).html || "";
  const anchored = new Set();
  const re = /data-claim="([^"]+)"/g;
  let m;
  while ((m = re.exec(html))) anchored.add(m[1]);
  const orphanAnchors = [...anchored].filter(id => !claimIds.has(id));
  if (orphanAnchors.length) report.errors.push("anchors with no matching claim: " + orphanAnchors.join(", "));
  const unanchored = claims.filter(c => !anchored.has(c.id)).map(c => c.id);
  report.checks.claims = { total: claims.length, anchored: anchored.size, unanchored };
  const proofRefs = [];
  (payload.proofs || []).forEach(pr => (pr.claimIds || []).forEach(id => proofRefs.push(pr.id + "->" + id)));
  const badProofRefs = proofRefs.filter(s => !claimIds.has(s.split("->")[1]));
  if (badProofRefs.length) report.errors.push("proofs reference unknown claims: " + badProofRefs.join(", "));
  const badMtl = [];
  (payload.mtl || []).forEach(u => (u.claimIds || []).forEach(id => { if (!claimIds.has(id)) badMtl.push(u.id + "->" + id); }));
  if (badMtl.length) report.errors.push("mtl units reference unknown claims: " + badMtl.join(", "));
  report.checks.proofs = (payload.proofs || []).length;
  report.checks.mtl = (payload.mtl || []).length;
  report.checks.terms = (payload.terms || []).length;
  report.ok = report.errors.length === 0;
  return report;
}

/* ── the pour ────────────────────────────────────────────────────────────── */

function renderPage(tpl, payload, articleHtml) {
  const report = validate(payload, articleHtml);
  if (!tpl.includes("%%SHELL_DATA_JSON%%")) report.errors.push("template missing %%SHELL_DATA_JSON%% token");
  for (const t of ["%%FTP_SEO%%", "%%READER_LAYER_HIGHSCHOOL%%", "%%READER_LAYER_COLLEGE%%", "%%READER_LAYER_PHD%%"]) {
    if (!tpl.includes(t)) report.errors.push("template missing " + t + " token");
  }
  if (!report.ok) return { html: null, report };
  let html = tpl
    .replace(/(<!-- FTP_SEO:START[^\n]*-->)[\s\S]*?(<!-- FTP_SEO:END -->)/, (m, start, end) => start + "\n" + seoBlock(payload) + "\n" + end)
    .replace(/(<script id="shell-data"[^>]*?type="application\/json"[^>]*>)[\s\S]*?(<\/script>)/,
             (mm, open, close) => open + "\n" + safeJson(payload) + "\n" + close)
    .replace("%%READER_LAYER_HIGHSCHOOL%%", () => layerSection("highschool", payload, null, report))
    .replace("%%READER_LAYER_COLLEGE%%", () => layerSection("college", payload, articleHtml, report))
    .replace("%%READER_LAYER_PHD%%", () => layerSection("phd", payload, null, report));
  report.bytes = html.length;
  return { html, report };
}

/* Local adapter. Read stdin only, never call the worker router. */
import fs from 'node:fs';
const input = JSON.parse(fs.readFileSync(0,'utf8'));
const output = renderPage(input.template,input.payload,input.articleHtml);
process.stdout.write(JSON.stringify(output));
