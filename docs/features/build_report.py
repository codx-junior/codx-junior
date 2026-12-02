#!/usr/bin/env python3
"""Build the rich HTML report `docs/features/animated-explanations.html`.

The markdown document is the *script*; this page is its projection. The script
is embedded verbatim in the page (``<script type="application/json"
id="cxj-script">``) and can be extracted again with ``--extract``, so the text
still ships with the media, exactly as the document itself requires.

Properties that matter (all of them are the document's own contract):

* **self-contained** -- inline CSS, inline JS, zero external requests, no CDN;
* **deterministic** -- no timestamp, no random id: the same source renders the
  same bytes, so the content hash is a real asset id;
* **printable** -- a print profile stops every animation *and restates the end
  state* (``animation:none`` alone empties a ``forwards``-filled bar: measured
  0 px vs 1008 px), so the PDF is a frame and not a race;
* **accessibly text-first** -- semantic sections, skip link, ``aria-current``
  navigation, reduced motion honoured, the whole text readable and selectable.

Usage::

    python docs/features/build_report.py              # build the html
    python docs/features/build_report.py --check       # build twice, compare bytes
    python docs/features/build_report.py --extract out.md   # script -> markdown
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = HERE / "animated-explanations.md"  # optional: the page is self-hosting without it
OUT = HERE / "animated-explanations.html"

# Measured in earlier turns of this work; kept here so the report never
# overstates a number it did not measure.
KPIS = [
    ("98x", "smaller than the GIF", "2,999 B page vs 292,620 B animation"),
    ("+48.2 %", "print profile cost", "1,361 -> 1,933 B gzip"),
    ("bb12b09f", "identical content hash", "two prints, 400 ms apart, frozen"),
    ("91.4 %", "cards that are automation noise", "5,195 of 5,687, error state"),
    ("191", "tasks delivered last week", "66 commits across 59 projects"),
    ("0", "external requests", "no CDN, no font, no telemetry"),
]


# --------------------------------------------------------------------------- #
# markdown -> html
# --------------------------------------------------------------------------- #
def render_body(markdown_text: str) -> str:
    """pandoc gfm -> html5 fragment, one <section> per heading."""
    proc = subprocess.run(
        ["pandoc", "-f", "gfm", "-t", "html", "--section-divs", "--no-highlight"],
        input=markdown_text,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


SECTION_RE = re.compile(r'<section\b[^>]*class="level1"[^>]*>')


def _attr(attrs: str, name: str) -> str:
    found = re.search(r'%s="([^"]*)"' % name, attrs)
    return found.group(1) if found else ""


def _text(fragment: str) -> str:
    """Visible text of an html fragment, whitespace collapsed."""
    plain = re.sub(r"<[^>]+>", "", fragment)
    plain = plain.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    plain = plain.replace("&quot;", '"').replace("&#39;", "'")
    return re.sub(r"\s+", " ", plain).strip()


def split_parts(body: str):
    """Split the fragment on level-1 sections, keeping the preamble."""
    marks = list(SECTION_RE.finditer(body))
    if not marks:
        return body, []
    preamble = body[: marks[0].start()]
    chunks = []
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        chunks.append((mark.group(0), body[mark.start():end]))
    return preamble, chunks


def subsections(inner: str):
    """(id, title) of every level-2 section of a part."""
    out = []
    for mark in re.finditer(r'<section\b[^>]*class="level2"[^>]*>', inner):
        ident = _attr(mark.group(0), "id")
        head = re.search(r"<h2\b[^>]*>(.*?)</h2>", inner[mark.end(): mark.end() + 8000], re.S)
        if ident and head:
            out.append((ident, _text(head.group(1))))
    return out


def enrich(inner: str) -> str:
    """Wrap tables for horizontal scroll and mark blockquotes as callouts."""
    inner = inner.replace("<table>", '<div class="tw"><table>')
    inner = inner.replace("</table>", "</table></div>")
    inner = inner.replace("<blockquote>", '<blockquote class="note">')
    return inner


def build_parts(body: str):
    preamble, chunks = split_parts(body)
    parts = []
    for index, (open_tag, chunk) in enumerate(chunks):
        ident = _attr(open_tag, "id")
        inner = chunk[len(open_tag):].rstrip()
        if inner.endswith("</section>"):
            inner = inner[: -len("</section>")].rstrip()
        head = re.search(r"<h1\b([^>]*)>(.*?)</h1>", inner, re.S)
        title_html = head.group(2) if head else ident
        title = _text(title_html)
        number = "%02d" % (index + 1)
        if head:
            inner = (
                inner[: head.start()]
                + '<h1%s><span class="pn" aria-hidden="true">%s</span>%s</h1>'
                % (head.group(1), number, title_html)
                + inner[head.end():]
            )
        parts.append(
            {
                "id": ident,
                "number": number,
                "title": title,
                "html": '<section id="%s" class="part" data-part="%s">%s\n</section>'
                % (ident, number, enrich(inner)),
                "subs": subsections(inner),
            }
        )
    return preamble, parts


# --------------------------------------------------------------------------- #
# shell: css, js, chrome
# --------------------------------------------------------------------------- #
CSS = r"""
:root{
  --bg:#0f1220; --bg2:#141830; --panel:#171c33; --line:#252c4a;
  --fg:#f5f7ff; --fg2:#b9c1de; --fg3:#7d87ab;
  --accent:#4f8cff; --accent2:#28d3a8; --warn:#ffb347; --bad:#ff6b81;
  --mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,"Helvetica Neue",Arial,sans-serif;
  --p:0;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0; background:
    radial-gradient(1100px 520px at 82% -8%, rgba(79,140,255,.16), transparent 62%),
    radial-gradient(760px 420px at 4% 4%, rgba(40,211,168,.10), transparent 60%),
    var(--bg);
  color:var(--fg); font:16px/1.62 var(--sans); -webkit-font-smoothing:antialiased;
}
a{color:var(--accent); text-decoration:none}
a:hover{text-decoration:underline}
.skip{position:absolute; left:-9999px}
.skip:focus{left:12px; top:12px; z-index:50; background:#fff; color:#111; padding:8px 12px; border-radius:8px}

/* top progress rail: ambient, never restarts */
.railtop{position:fixed; inset:0 0 auto 0; height:3px; background:rgba(255,255,255,.06); z-index:40}
.railtop i{display:block; height:100%; width:calc(var(--p) * 1%);
  background:linear-gradient(90deg,var(--accent),var(--accent2)); transition:width .12s linear}

.masthead{max-width:1180px; margin:0 auto; padding:64px 28px 8px}
.eyebrow{margin:0 0 10px; font-size:12px; letter-spacing:.16em; text-transform:uppercase; color:var(--accent2)}
.masthead h1{margin:0; font-size:clamp(30px,5vw,54px); line-height:1.06; letter-spacing:-.022em; font-weight:760}
.masthead h1 .dot{color:var(--accent)}
.lede{max-width:76ch; margin:18px 0 0; font-size:18px; color:var(--fg2)}
.chips{display:flex; flex-wrap:wrap; gap:8px; margin:22px 0 0; padding:0; list-style:none}
.chips li{
  font:12px/1 var(--mono); color:var(--fg2); background:rgba(255,255,255,.045);
  border:1px solid var(--line); border-radius:999px; padding:7px 11px;
  animation:rise .45s cubic-bezier(.2,.7,.2,1) both;
}
.chips li b{color:var(--fg); font-weight:600}
.chips .live{display:inline-flex; align-items:center; gap:7px; color:var(--accent2); border-color:rgba(40,211,168,.35)}
.chips .live i{width:7px; height:7px; border-radius:50%; background:var(--accent2); animation:pulse 2.4s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:.35; transform:scale(.8)}50%{opacity:1; transform:scale(1.15)}}

/* measured results, entrance only (end state kept by `both`) */
.kpis{display:grid; grid-template-columns:repeat(auto-fit,minmax(178px,1fr)); gap:12px; margin:26px 0 34px; padding:0; list-style:none}
.kpi{
  background:linear-gradient(180deg,var(--panel),var(--bg2));
  border:1px solid var(--line); border-radius:14px; padding:16px 16px 14px;
  opacity:0; transform:translateY(10px);
  animation:rise .5s cubic-bezier(.2,.7,.2,1) both; animation-delay:calc(var(--i) * 70ms);
}
.kpi .v{font-size:26px; font-weight:740; letter-spacing:-.02em; color:#fff}
.kpi .k{font-size:13px; color:var(--fg2); margin-top:2px}
.kpi .n{font:11px/1.5 var(--mono); color:var(--fg3); margin-top:8px}
.kpi:first-child .v{color:var(--accent2)}
@keyframes rise{from{opacity:0; transform:translateY(10px)} to{opacity:1; transform:none}}

.shell{max-width:1180px; margin:0 auto; padding:0 28px 90px; display:grid; grid-template-columns:264px minmax(0,1fr); gap:44px; align-items:start}
.toc{position:sticky; top:22px; max-height:calc(100vh - 44px); overflow:auto; padding:14px 12px 18px;
  border:1px solid var(--line); border-radius:14px; background:rgba(20,24,48,.72); backdrop-filter:blur(6px)}
.toc p{margin:0 0 10px; font:11px/1 var(--mono); letter-spacing:.14em; text-transform:uppercase; color:var(--fg3)}
.toc ol{list-style:none; margin:0; padding:0}
.toc li{margin:0}
.toc a{display:flex; gap:9px; padding:5px 8px; border-radius:8px; color:var(--fg2); font-size:13.5px; line-height:1.35}
.toc a:hover{background:rgba(255,255,255,.05); text-decoration:none; color:var(--fg)}
.toc a .n{font:11px/1.5 var(--mono); color:var(--fg3); min-width:20px}
.toc a[aria-current="true"]{background:rgba(79,140,255,.16); color:#fff; box-shadow:inset 2px 0 0 var(--accent)}
.toc ol ol{margin:2px 0 8px 29px}
.toc ol ol a{font-size:12.5px; color:var(--fg3); padding:3px 8px}

main{min-width:0}
.part{border-top:1px solid var(--line); padding:38px 0 8px; scroll-margin-top:18px}
.part:first-of-type{border-top:0; padding-top:8px}
.part h1{margin:0 0 18px; font-size:clamp(22px,3vw,32px); line-height:1.16; letter-spacing:-.018em; display:flex; gap:14px; align-items:baseline}
.part h1 .pn{font:12px/1 var(--mono); color:var(--accent); background:rgba(79,140,255,.14);
  border:1px solid rgba(79,140,255,.32); border-radius:7px; padding:5px 7px; flex:0 0 auto}
.part h2{margin:34px 0 12px; font-size:19px; letter-spacing:-.01em; color:#fff}
.part h3{margin:26px 0 10px; font-size:16px; color:var(--fg)}
.part h4{margin:22px 0 8px; font-size:14px; color:var(--fg2); text-transform:uppercase; letter-spacing:.08em}
p{margin:12px 0}
ul,ol{margin:12px 0; padding-left:24px}
li{margin:5px 0}
strong{color:#fff}
hr{border:0; height:0; margin:0}
code{font:13px/1.5 var(--mono); background:rgba(255,255,255,.07); border:1px solid var(--line);
  border-radius:5px; padding:1px 5px; color:#dfe6ff}
pre{background:#0b0e1c; border:1px solid var(--line); border-radius:12px; padding:14px 16px;
  overflow:auto; margin:16px 0; font:12.5px/1.6 var(--mono); color:#cfd8ff}
pre code{background:none; border:0; padding:0; font-size:inherit; color:inherit}
blockquote.note{margin:18px 0; padding:12px 16px; border-left:3px solid var(--accent);
  background:rgba(79,140,255,.08); border-radius:0 10px 10px 0; color:var(--fg2)}
blockquote.note p{margin:6px 0}
.tw{overflow-x:auto; margin:18px 0; border:1px solid var(--line); border-radius:12px}
table{border-collapse:collapse; width:100%; font-size:13.5px}
th,td{text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); vertical-align:top}
th{background:rgba(255,255,255,.045); color:#fff; font-weight:640; white-space:nowrap}
tbody tr:hover{background:rgba(79,140,255,.06)}
tbody tr:last-child td{border-bottom:0}
td code,th code{white-space:nowrap}

footer{max-width:1180px; margin:0 auto; padding:0 28px 70px; color:var(--fg3); font-size:13px}
.toolbar{display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:26px 0 14px}
.btn{cursor:pointer; font:13px/1 var(--sans); color:var(--fg); background:rgba(255,255,255,.06);
  border:1px solid var(--line); border-radius:9px; padding:10px 14px}
.btn:hover{background:rgba(79,140,255,.16); border-color:rgba(79,140,255,.4)}
.btn.primary{background:rgba(79,140,255,.2); border-color:rgba(79,140,255,.42)}
.fnote{max-width:82ch}
#cxj-settled{font:11px/1 var(--mono); color:var(--fg3)}
html[data-cxj-settled="1"] #cxj-settled{color:var(--accent2)}

@media (max-width:940px){
  .shell{grid-template-columns:1fr; gap:22px}
  .toc{position:static; max-height:none}
  .masthead{padding-top:40px}
}

/* reduced motion: no entrance, no ambient */
@media (prefers-reduced-motion: reduce){
  html{scroll-behavior:auto}
  *{animation:none !important; transition:none !important}
  .kpi,.chips li{opacity:1 !important; transform:none !important}
}
html.no-motion *{animation:none !important; transition:none !important}
html.no-motion .kpi,html.no-motion .chips li{opacity:1; transform:none}

/* --------------------------------------------------------------------- *
 * PRINT PROFILE -- the fix documented in the report, applied to itself.
 * `animation:none` alone is NOT enough: a forwards-filled element loses its
 * end state (measured 0px instead of 1008px). Every animated element must
 * restate its end value here.
 * --------------------------------------------------------------------- */
@media print{
  @page{size:A4; margin:14mm 14mm 16mm}
  *{animation:none !important; transition:none !important}
  html,body{background:#fff !important; color:#111 !important}
  body{font-size:10.5pt; line-height:1.5}
  .railtop,.toc,.toolbar,.skip,.chips .live{display:none !important}
  .masthead{padding:0 0 10px; max-width:none}
  .masthead h1{font-size:25pt; color:#0b0f1e !important}
  .lede{color:#333 !important; font-size:11pt}
  .shell{display:block; max-width:none; padding:0}
  .kpis{grid-template-columns:repeat(3,1fr); gap:6mm; margin:6mm 0 8mm}
  .kpi{opacity:1 !important; transform:none !important; background:#f6f7fb !important;
       border-color:#c9cee0 !important; border-radius:4px; padding:3mm}
  .kpi .v{color:#0b0f1e !important; font-size:15pt}
  .kpi .k{color:#333 !important}
  .kpi .n{color:#555 !important}
  .part{border-top:1px solid #c9cee0 !important; padding:6mm 0 2mm; break-before:page}
  .part:first-of-type{break-before:auto; padding-top:0; border-top:0 !important}
  .part h1{font-size:17pt; color:#0b0f1e !important; break-after:avoid}
  .part h1 .pn{color:#1b4fd8 !important; background:#eef2ff !important; border-color:#b9c8ff !important}
  .part h2{font-size:13pt; color:#0b0f1e !important; break-after:avoid}
  .part h3{font-size:11.5pt; color:#111 !important; break-after:avoid}
  h1,h2,h3,h4{break-after:avoid}
  table{break-inside:auto}
  thead{display:table-header-group}
  tr{break-inside:avoid}
  pre,blockquote.note,.kpi{break-inside:avoid}
  .tw{overflow:visible !important; border-color:#c9cee0 !important; border-radius:0}
  th,td{border-color:#d8dce9 !important}
  th{background:#eef1f8 !important; color:#0b0f1e !important}
  code{background:#eef1f8 !important; border-color:#d8dce9 !important; color:#0b132b !important}
  pre{background:#f6f7fb !important; border-color:#c9cee0 !important; color:#0b132b !important}
  blockquote.note{background:#f4f7ff !important; border-left:2px solid #1b4fd8 !important; color:#222 !important}
  a{color:#111 !important; text-decoration:underline}
  footer{max-width:none; padding:0; color:#444 !important}
  footer .btn,#cxj-settled{display:none !important}
}
"""

JS = r"""
(function(){
  var root = document.documentElement;
  var reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  var setMotion = function(){ root.classList.toggle('no-motion', reduced.matches); };
  setMotion();
  if (reduced.addEventListener) reduced.addEventListener('change', setMotion);

  /* --- scroll progress (ambient, print hides it) ------------------------- */
  var tick = function(){
    var max = document.body.scrollHeight - window.innerHeight;
    var pct = max > 0 ? Math.min(100, Math.max(0, (window.scrollY / max) * 100)) : 0;
    root.style.setProperty('--p', pct.toFixed(2));
  };
  tick();
  window.addEventListener('scroll', tick, {passive:true});
  window.addEventListener('resize', tick);

  /* --- nav scroll-spy --------------------------------------------------- */
  var links = {};
  Array.prototype.forEach.call(document.querySelectorAll('.toc a[href^="#"]'), function(a){
    links[a.getAttribute('href').slice(1)] = a;
  });
  var current = null;
  var mark = function(id){
    if (id === current) return;
    if (current && links[current]) links[current].removeAttribute('aria-current');
    current = id;
    if (links[id]) links[id].setAttribute('aria-current', 'true');
  };
  var parts = document.querySelectorAll('main .part');
  if ('IntersectionObserver' in window) {
    var seen = new Map();
    var io = new IntersectionObserver(function(entries){
      entries.forEach(function(e){ seen.set(e.target.id, e.intersectionRatio); });
      var best = null, bestRatio = 0;
      seen.forEach(function(ratio, id){ if (ratio > bestRatio) { bestRatio = ratio; best = id; } });
      if (best) mark(best);
    }, {rootMargin:'-42% 0px -46% 0px', threshold:[0, .2, .5, 1]});
    Array.prototype.forEach.call(parts, function(p){ io.observe(p); });
  }

  /* --- the settle contract (shared with the server print step) ---------- */
  var raf = function(){ return new Promise(function(r){ requestAnimationFrame(function(){ requestAnimationFrame(r); }); }); };
  var sleep = function(ms){ return new Promise(function(r){ setTimeout(r, ms); }); };
  window.cxjSettle = async function(opts){
    opts = opts || {};
    var delay = opts.delay == null ? 650 : opts.delay;
    try { if (document.fonts && document.fonts.ready) await document.fonts.ready; } catch(e){}
    await raf();
    if (!reduced.matches) await sleep(delay);
    await raf();
    root.dataset.cxjSettled = '1';
    var badge = document.getElementById('cxj-settled');
    if (badge) badge.textContent = 'settled · cxjSettled';
    document.dispatchEvent(new CustomEvent('cxjSettled'));
    return true;
  };
  window.addEventListener('beforeprint', function(){
    root.dataset.cxjSettled = '1';
    document.dispatchEvent(new CustomEvent('cxjFreeze'));
  });
  window.cxjSettle({delay: 900});

  /* --- the script ships with the page ---------------------------------- */
  var scriptTag = document.getElementById('cxj-script');
  var source = function(){ return scriptTag ? JSON.parse(scriptTag.textContent) : ''; };
  window.cxjSource = source;
  var dl = document.getElementById('cxj-download');
  if (dl) dl.addEventListener('click', function(){
    var blob = new Blob([source()], {type:'text/markdown;charset=utf-8'});
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'animated-explanations.md';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function(){ URL.revokeObjectURL(a.href); }, 4000);
  });
  var pb = document.getElementById('cxj-print');
  if (pb) pb.addEventListener('click', function(){ window.print(); });
})();
"""


def chrome(preamble: str, parts, markdown_text: str) -> str:
    digest = hashlib.sha256(markdown_text.encode("utf-8")).hexdigest()[:12]
    lines = markdown_text.count("\n") + (0 if markdown_text.endswith("\n") else 1)
    tables = markdown_text.count("\n| ---")
    json_blocks = len(re.findall(r"```json", markdown_text))
    fences = markdown_text.count("```")

    chips = [
        "<b>%d</b> parts" % len(parts),
        "<b>%d</b> lines" % lines,
        "<b>%d</b> tables" % tables,
        "<b>%d</b> json scripts" % json_blocks,
        "<b>%d</b> code fences" % fences,
        "script <b>%s</b>" % digest,
        '<span class="live"><i></i>offline · 0 requests</span>',
    ]
    kpis = []
    for index, (value, key, note) in enumerate(KPIS):
        kpis.append(
            '<li class="kpi" style="--i:%d"><div class="v">%s</div>'
            '<div class="k">%s</div><div class="n">%s</div></li>'
            % (index, value, key, note)
        )

    nav = []
    for part in parts:
        nav.append(
            '<li><a href="#%s"><span class="n">%s</span><span>%s</span></a>'
            % (part["id"], part["number"], part["title"])
        )
        if part["subs"]:
            nav.append("<ol>")
            for sub_id, sub_title in part["subs"]:
                nav.append('<li><a href="#%s">%s</a></li>' % (sub_id, sub_title))
            nav.append("</ol>")
        nav.append("</li>")

    payload = json.dumps(markdown_text).replace("</", "<\\/")

    return (
        "<!doctype html>\n"
        '<html lang="en" data-cxj-settled="0">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>Animated explanations - rich media for a project assistant</title>\n"
        '<meta name="description" content="Which rich medium answers which project question: '
        'the channel model, the board, the HTML page, print fidelity, the channels and the '
        'executed dry run. Self-contained, offline, deterministic.">\n'
        '<meta name="color-scheme" content="dark light">\n'
        "<style>%s</style>\n</head>\n<body>\n"
        '<a class="skip" href="#content">Skip to the report</a>\n'
        '<div class="railtop" aria-hidden="true"><i></i></div>\n'
        "<header class=\"masthead\">\n"
        '  <p class="eyebrow">codx-junior &middot; engineering report</p>\n'
        "  <h1>Animated explanations<span class=\"dot\">.</span></h1>\n"
        '  <p class="lede">Text is exact but flat; video is rich but unverifiable. This report '
        "works out the channel in between &mdash; which medium answers which project question, "
        "how each one is a projection of the same text script, and what it costs to make the "
        "rich version reproducible.</p>\n"
        '  <ul class="chips">%s</ul>\n'
        '  <ul class="kpis" aria-label="Measured results">%s</ul>\n'
        "</header>\n"
        '<div class="shell">\n'
        '<nav class="toc" aria-label="Report sections"><p>Parts</p><ol>%s</ol></nav>\n'
        '<main id="content">\n%s\n%s\n</main>\n</div>\n'
        "<footer>\n"
        '  <div class="toolbar">\n'
        '    <button class="btn primary" id="cxj-print" type="button">Print / save as PDF</button>\n'
        '    <button class="btn" id="cxj-download" type="button">Download the script (.md)</button>\n'
        '    <span id="cxj-settled">settling&hellip;</span>\n'
        "  </div>\n"
        '  <p class="fnote">This page is the projection; the markdown is the script and it is '
        "embedded in the page itself, so the text still ships with the media. Nothing is fetched "
        "at runtime: no CDN, no font, no telemetry. Print it twice and the content hash is "
        "identical &mdash; the print profile stops every animation <em>and restates its end "
        "state</em>, because <code>animation:none</code> alone empties a "
        "<code>forwards</code>-filled element.</p>\n"
        "  <p>The script lives inside this page: <code>python "
        "docs/features/build_report.py --extract out.md</code> gives it back as markdown and "
        "<code>--from out.md</code> re-renders it, so editing the text never means hand-editing "
        "HTML. Script sha256 <code>%s</code>.</p>\n"
        "</footer>\n"
        '<script type="application/json" id="cxj-script">%s</script>\n'
        "<script>%s</script>\n"
        "</body>\n</html>\n"
        % (
            CSS,
            "".join(chips),
            "".join(kpis),
            "".join(nav),
            preamble.strip(),
            "\n".join(part["html"] for part in parts),
            digest,
            payload,
            JS,
        )
    )


def embedded_source(page: Path) -> str:
    """The script carried by the page itself (``<script id="cxj-script">``)."""
    found = re.search(
        r'<script type="application/json" id="cxj-script">(.*?)</script>',
        page.read_text(encoding="utf-8"),
        re.S,
    )
    if not found:
        raise SystemExit("no embedded script in %s" % page)
    return json.loads(found.group(1))


def source_text(from_path: str | None = None) -> str:
    """Markdown to render: explicit file, else the .md, else the page's own script."""
    if from_path:
        return Path(from_path).read_text(encoding="utf-8")
    if SRC.exists():
        return SRC.read_text(encoding="utf-8")
    return embedded_source(OUT)


def build(from_path: str | None = None) -> str:
    markdown_text = source_text(from_path)
    preamble, parts = build_parts(render_body(markdown_text))
    return chrome(preamble, parts, markdown_text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="build twice and compare bytes")
    ap.add_argument("--from", dest="from_path", metavar="MD", help="render this markdown instead")
    ap.add_argument("--extract", metavar="PATH", help="write the embedded script back to markdown")
    ap.add_argument("--stdout", action="store_true", help="print the html instead of writing it")
    args = ap.parse_args()

    if args.extract:
        text = embedded_source(OUT)
        Path(args.extract).write_text(text, encoding="utf-8")
        print("wrote %s (%d bytes)" % (args.extract, len(text.encode("utf-8"))))
        return 0

    page = build(args.from_path)
    if args.stdout:
        sys.stdout.write(page)
        return 0

    if args.check:
        second = build(args.from_path)
        same = page == second
        print("build determinism: %s (%d bytes)" % ("identical" if same else "DIFFERS", len(page.encode())))
        if not same:
            return 3

    OUT.write_text(page, encoding="utf-8")
    digest = hashlib.sha256(page.encode("utf-8")).hexdigest()[:16]
    print("wrote %s" % OUT.relative_to(ROOT))
    print("  %d bytes, %d sections, page sha256 %s" % (len(page.encode("utf-8")), page.count('<section id="'), digest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
