"""Builds the Crave menu-training site from data/menu.json into dist/.

Run:  python3 -I build.py
"""
import hashlib
import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
DATA = json.loads((ROOT / "data" / "menu.json").read_text(encoding="utf-8"))
CONCEPTS = DATA["concepts"]
# cache-busting version so phones pick up a new stylesheet right after an update
CSS_V = hashlib.md5((ROOT / "assets" / "style.css").read_bytes()).hexdigest()[:8]

BOOK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M2 5c3-1.5 6.5-1.5 10 1 3.5-2.5 7-2.5 10-1v14c-3-1.5-6.5-1.5-10 1-3.5-2.5-7-2.5-10-1z M12 6v14"/></svg>'
TALK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M4 4h16v11H10l-5 4v-4H4z"/></svg>'


def esc(s):
    return html.escape(s, quote=True)


def md(s):
    """Escape text and turn **bold** into <strong>."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(s))


# ---------- flatten the menu ----------

def groups(cat):
    """Yield (subcategory or None, dishes) for a category."""
    if "subcategories" in cat:
        for sub in cat["subcategories"]:
            yield sub, sub.get("dishes", [])
    else:
        yield None, cat.get("dishes", [])


def list_items(node):
    """Items of a list-only page (drinks): flattened across its sections."""
    return [d for sec in node.get("sections", []) for d in sec["dishes"]]


# Every page in reading order: dish pages and list pages (soft drinks, wine, beer…),
# so "next" runs through the whole menu: … desserts → soft drinks → alcohol.
ENTRIES = []
for cat in DATA["categories"]:
    if cat.get("list_only"):
        ENTRIES.append({"kind": "list", "node": cat, "cat": cat, "sub": None,
                        "href": f'cat-{cat["id"]}.html', "name": cat["name"]})
        continue
    ENTRIES.append({"kind": "cat", "node": cat, "cat": cat, "sub": None,
                    "href": f'cat-{cat["id"]}.html', "name": cat["name"]})
    for sub, dishes in groups(cat):
        if sub and sub.get("list_only"):
            ENTRIES.append({"kind": "list", "node": sub, "cat": cat, "sub": sub,
                            "href": f'list-{sub["id"]}.html', "name": sub["name"]})
            continue
        for d in dishes:
            ENTRIES.append({"kind": "dish", "node": d, "cat": cat, "sub": sub,
                            "href": f'dish-{d["id"]}.html', "name": d["name"]})

DISHES = [(e["node"], e["cat"], e["sub"]) for e in ENTRIES if e["kind"] == "dish"]
BY_ID = {d["id"]: (d, c, s) for d, c, s in DISHES}
LIST_ITEMS = {d["id"]: d for e in ENTRIES if e["kind"] == "list" for d in list_items(e["node"])}
LIST_ITEMS_BY_KIND = {"abv": [d for d in LIST_ITEMS.values() if "abv" in d]}


def dish_concepts(d):
    inline = [b["concept"] for b in d.get("training", []) if "concept" in b]
    extra = [c for c in d.get("concepts", []) if c not in inline]
    return inline, extra


CONCEPT_DISHES = {cid: [] for cid in CONCEPTS}
for d, _, _ in DISHES:
    inline, extra = dish_concepts(d)
    for cid in inline + extra:
        CONCEPT_DISHES[cid].append(d)

for cid in CONCEPT_DISHES:
    assert cid in CONCEPTS, cid

# ---------- components ----------

def concept_chip(cid, full=True):
    c = CONCEPTS[cid]
    body = f'<span class="term">{esc(c["term"])}</span>'
    if full:
        body += f'<span class="def">{esc(c["def"])}</span>'
    return (f'<a class="concept" href="glossary.html#{cid}"><span class="ic">{BOOK}</span>'
            f'<span class="txt">{body}</span></a>')


def tell_box(text):
    lines = text.split("\n")
    body = md(lines[0]) if len(lines) == 1 else "<ul>" + "".join(f"<li>{md(l)}</li>" for l in lines) + "</ul>"
    return (f'<div class="tell"><span class="ic">{TALK}</span><span class="txt">'
            f'<span class="lbl">להדגיש ללקוח</span>{body}</span></div>')


def beer_scale():
    beers = sorted(LIST_ITEMS_BY_KIND["abv"], key=lambda b: b["abv"])
    lo, hi = 4, 9.5
    rows = "".join(
        f'<li><span class="bs-name">{esc(b["name"])}</span>'
        f'<span class="bs-bar"><span style="width:{(b["abv"] - lo) / (hi - lo) * 100:.0f}%"></span></span>'
        f'<span class="bs-abv">{b["abv"]:g}%</span></li>' for b in beers)
    return (f'<div class="diagram"><h3>מהקלילה לחזקה</h3><div class="bs-axis"><span>קלילה</span><span>חזקה</span></div>'
            f'<ul class="beer-scale">{rows}</ul></div>')


def beer_guide(items):
    cards = "".join(
        f'<div class="guide-card"><div class="guide-ask">מבקשים בירה {esc(g["ask"])}?</div>'
        f'<div class="guide-picks">{"".join(f"<span>{esc(LIST_ITEMS[pid]['name'])}</span>" for pid in g["picks"])}</div></div>'
        for g in items)
    return f'<div class="diagram"><h3>מה להציע?</h3><div class="guide">{cards}</div></div>'



def blocks(items):
    out = []
    for b in items:
        if "p" in b:
            out.append(f'<p>{md(b["p"])}</p>')
        elif "tell" in b:
            out.append(tell_box(b["tell"]))
        elif "concept" in b:
            out.append(concept_chip(b["concept"]))
        elif "note" in b:
            paras = "".join(f"<p>{md(t)}</p>" for t in b["text"])
            out.append(f'<div class="note"><div class="label">{esc(b["note"])}</div>{paras}</div>')
        elif "beer_scale" in b:
            out.append(beer_scale())
        elif "guide" in b:
            out.append(beer_guide(b["guide"]))
        elif "compare" in b:
            cols = "".join(
                f'<div><h4>{esc(c["title"])}</h4>' + "".join(f"<p>{md(t)}</p>" for t in c["text"]) + "</div>"
                for c in b["compare"])
            out.append(f'<div class="compare">{cols}</div>')
    return "\n".join(out)


def tags(d):
    return "".join(f'<span class="tag{" hot" if "חריף" in t else ""}">{esc(t)}</span>' for t in d.get("tags", []))


def thumb(d, cls="thumb"):
    if d.get("image"):
        return f'<img class="{cls}" src="images/{esc(d["image"])}" alt="{esc(d["name"])}" loading="lazy">'
    return f'<div class="{cls} noimg"><span>{esc(d["name"])}</span></div>'


def dish_card(d):
    return (f'<a class="card" href="dish-{d["id"]}.html">{thumb(d)}'
            f'<div class="card-body"><div class="card-name">{esc(d["name"])}</div>'
            f'<div class="card-en">{esc(d.get("en", ""))}</div></div></a>')


MENU_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h18" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>'


def side_nav(here):
    """Navigation drawer listing every category; the one we're in is open and marked."""
    here = here or {}
    cur = here.get("href")

    def link(href, text, cls=""):
        on = ' aria-current="page"' if href == cur else ""
        return f'<a class="{cls}" href="{href}"{on}>{esc(text)}</a>'

    rows = [f'<li class="sn-top">{link("index.html", "דף הבית")}</li>']
    for cat in DATA["categories"]:
        children = []
        if "subcategories" in cat:
            for sub in cat["subcategories"]:
                href = f'list-{sub["id"]}.html' if sub.get("list_only") else f'cat-{cat["id"]}.html#{sub["id"]}'
                mine = here.get("sub") == sub["id"]
                children.append(f'<li class="{"in" if mine else ""}">{link(href, sub["name"])}</li>')
        else:
            for d in cat.get("dishes", []):
                children.append(f'<li>{link("dish-" + d["id"] + ".html", d["name"])}</li>')
        mine = here.get("cat") == cat["id"]
        head = link(f'cat-{cat["id"]}.html', cat["name"], "sn-cat" + (" in" if mine else ""))
        if children:
            rows.append(f'<li><details{" open" if mine else ""}><summary>{head}<span class="sn-chev" aria-hidden="true"></span></summary>'
                        f'<ul>{"".join(children)}</ul></details></li>')
        else:
            rows.append(f'<li class="sn-flat">{head}</li>')
    rows.append(f'<li class="sn-top sn-sep">{link("glossary.html", "מילון מושגים")}</li>')
    rows.append(f'<li class="sn-top">{link("doneness.html", "מידות עשייה")}</li>')
    rows.append(f'<li class="sn-top">{link("end.html", "סיום")}</li>')
    return (f'<aside class="side" id="side" aria-label="ניווט בתפריט"><div class="side-head">'
            f'<span>התפריט</span><button class="side-close" type="button" aria-label="סגירה">✕</button></div>'
            f'<ul class="sn">{"".join(rows)}</ul></aside><div class="side-dim" hidden></div>')


def page(title, body, active="", here=None):
    nav = [("glossary.html", "מושגים", "glossary"), ("doneness.html", "מידות עשייה", "doneness")]
    links = "".join(f'<a href="{h}"{" class=on" if k == active else ""}>{t}</a>' for h, t, k in nav)
    return f"""<!doctype html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · התלמדות קרייב</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Heebo:wght@300;400;500;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css?v={CSS_V}">
</head>
<body>
<div class="layout">
{side_nav(here)}
<div class="content">
<header class="top"><div class="wrap">
  <button class="menu-btn" type="button" aria-controls="side" aria-expanded="false">{MENU_ICON}<span>תפריט</span></button>
  <a class="logo" href="index.html"><img src="assets/logo.png" alt="CRAVE"></a>
  <nav>{links}</nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="wrap">התלמדות תפריט · קרייב</footer>
</div>
</div>
<script>
(function () {{
  var b = document.body, btn = document.querySelector('.menu-btn'), dim = document.querySelector('.side-dim');
  function set(open) {{ b.classList.toggle('side-open', open); btn.setAttribute('aria-expanded', open); dim.hidden = !open; }}
  btn.addEventListener('click', function () {{ set(!b.classList.contains('side-open')); }});
  dim.addEventListener('click', function () {{ set(false); }});
  document.querySelector('.side-close').addEventListener('click', function () {{ set(false); }});
  document.addEventListener('keydown', function (e) {{ if (e.key === 'Escape') set(false); }});
  var side = document.getElementById('side'), cur = side.querySelector('[aria-current]');
  if (cur) side.scrollTop = cur.offsetTop - side.clientHeight / 2;
}})();
</script>
</body>
</html>
"""


# ---------- pages ----------

def loc_bar(cat, sub, label, pos=""):
    loc = f'<a class="loc-cat" href="cat-{cat["id"]}.html">{esc(cat["name"])}</a>'
    if sub:
        loc += f'<span class="loc-sep">›</span><a class="loc-sub" href="cat-{cat["id"]}.html#{sub["id"]}">{esc(sub["name"])}</a>'
    return (f'<nav class="loc" aria-label="מיקום בתפריט"><div class="loc-top"><span class="loc-label">{label}</span>{pos}</div>'
            f'<div class="loc-path">{loc}</div></nav>')


def starts_category(e):
    return e["kind"] == "cat" or (e["kind"] == "list" and e["sub"] is None)


def pn_nav(i):
    prev_e = ENTRIES[i - 1] if i > 0 else None
    next_e = ENTRIES[i + 1] if i + 1 < len(ENTRIES) else None
    pn = '<nav class="pn">'
    if prev_e:
        pn += (f'<a class="prev" href="{prev_e["href"]}"><span class="arrow" aria-hidden="true">→</span>'
               f'<span><small>הקודם</small>{esc(prev_e["name"])}</span></a>')
    else:
        pn += ('<a class="prev" href="index.html"><span class="arrow" aria-hidden="true">→</span>'
               '<span><small>חזרה</small>לתפריט הראשי</span></a>')
    if next_e:
        if starts_category(next_e):
            cls, label = "next cat-next", "לקטגוריה הבאה"
        elif next_e["kind"] == "dish" and next_e["cat"]["id"] != "bar":
            cls, label = "next", "המנה הבאה"
        else:
            cls, label = "next", "הבא"
        pn += (f'<a class="{cls}" href="{next_e["href"]}"><span><small>{label}</small>{esc(next_e["name"])}</span>'
               f'<span class="arrow" aria-hidden="true">←</span></a>')
    else:
        pn += ('<a class="next cat-next" href="end.html"><span><small>זהו, הגעתם לסוף</small>לעמוד הסיום</span>'
               '<span class="arrow" aria-hidden="true">←</span></a>')
    return pn + "</nav>"


def build_dish(i):
    e = ENTRIES[i]
    d, cat, sub = e["node"], e["cat"], e["sub"]
    siblings = [x for x, c, sb in DISHES if c is cat and sb is sub]
    pos = f'<span class="loc-pos">{siblings.index(d) + 1} מתוך {len(siblings)}</span>'
    parts = [loc_bar(cat, sub, "נמצא בתפריט תחת", pos),
             thumb(d, "hero"),
             f'<h1>{esc(d["name"])}</h1>',
             f'<div class="en">{esc(d.get("en", ""))}</div>']
    if d.get("tags"):
        parts.append(f'<div class="tags">{tags(d)}</div>')

    menu = f'<p>{esc(d["menu"])}</p>' if d.get("menu") else ""
    if d.get("addons"):
        menu += f'<p class="addons"><strong>תוספות בתשלום:</strong> {esc(d["addons"])}</p>'
    if menu:
        parts.append(f'<section class="box"><h2>מהתפריט</h2>{menu}</section>')

    choices = list(d.get("choices", []))
    for holder in (sub, cat):
        if holder:
            choices += holder.get("shared_choices", [])
    doneness = d.get("doneness") or (sub or {}).get("doneness") or cat.get("doneness")
    if choices or doneness:
        lis = "".join(f"<li>{md(c)}</li>" for c in choices)
        if doneness:
            lis += '<li><a href="doneness.html">מידות עשייה: מה כל אחת אומרת ›</a></li>'
        parts.append(f'<section class="box"><h2>בחירות ותוספות</h2><ul class="choices">{lis}</ul></section>')

    inline, extra = dish_concepts(d)
    if d.get("training"):
        parts.append(f'<section class="training"><h2>מה חשוב לדעת</h2>{blocks(d["training"])}</section>')
    if extra:
        title = "מושגים נוספים במנה" if inline else "מושגים במנה"
        parts.append(f'<section class="training"><h2>{title}</h2>{"".join(concept_chip(c) for c in extra)}</section>')

    if d.get("related"):
        links = "".join(dish_card(BY_ID[r][0]) for r in d["related"] if r in BY_ID)
        parts.append(f'<section><h2>קשור</h2><div class="grid small">{links}</div></section>')

    parts.append(pn_nav(i))
    (DIST / e["href"]).write_text(page(d["name"], "\n".join(parts), here={"cat": cat["id"], "sub": (sub or {}).get("id"), "href": e["href"]}), encoding="utf-8")


def build_list(i):
    e = ENTRIES[i]
    node, cat, sub = e["node"], e["cat"], e["sub"]
    parts = []
    if sub:
        parts.append(loc_bar(cat, None, "נמצא בתפריט תחת"))
        t = f'<div class="tagline">{esc(node["tagline"])}</div>' if node.get("tagline") else ""
        parts.append(f'<div class="cat-head"><h1>{esc(node["name"])}</h1>{t}</div>')
    else:
        parts.append(f'<nav class="crumbs"><a href="index.html">תפריט</a> › <span>{esc(cat["name"])}</span></nav>')
        parts.append(cat_header(cat))
    parts.append(blocks(node.get("intro", [])))
    for sec in node["sections"]:
        if sec.get("name"):
            t = f'<div class="tagline">{esc(sec["tagline"])}</div>' if sec.get("tagline") else ""
            parts.append(f'<h2 class="sub">{esc(sec["name"])}</h2>{t}')
        parts.append(blocks(sec.get("intro", [])))
        parts.append(price_list(sec["dishes"]))
    parts.append(blocks(node.get("outro", [])))
    parts.append(pn_nav(i))
    (DIST / e["href"]).write_text(page(e["name"], "\n".join(parts), here={"cat": cat["id"], "sub": (sub or {}).get("id"), "href": e["href"]}), encoding="utf-8")


DONENESS_BANNER = ('<a class="dn-banner" href="doneness.html">'
                   '<span>בואו נדבר על מידות עשייה</span><span class="arrow" aria-hidden="true">←</span></a>')


def price_list(items):
    rows = "".join(
        f'<li>{thumb(d, "li-img") if d.get("image") else ""}<div class="li-body"><div class="li-name">{esc(d["name"])}</div>'
        + (f'<div class="li-sub">{esc(d["sub"])}</div>' if d.get("sub") else "")
        + (f'<div class="li-desc">{esc(d["menu"])}</div>' if d.get("menu") else "")
        + (f'<div class="li-abv">{d["abv"]:g}% אלכוהול</div>' if d.get("abv") else "")
        + (f'<div class="li-abv{" solid" if d["serve"] == "כוס ובקבוק" else ""}">{esc(d["serve"])}</div>' if d.get("serve") else "")
        + (f'<div class="li-note">{md(d["note"])}</div>' if d.get("note") else "")
        + ('<div class="li-gallery">' + "".join(f'<img src="images/{esc(im)}" alt="" loading="lazy">' for im in d["images"]) + "</div>"
           if d.get("images") else "")
        + "</div></li>" for d in items)
    return f'<ul class="plain">{rows}</ul>'


def cat_header(cat):
    num = [c["id"] for c in DATA["categories"]].index(cat["id"]) + 1
    img = f'<img src="images/{esc(cat["image"])}" alt="">' if cat.get("image") else ""
    first = next((d for _, ds in groups(cat) for d in ds if d.get("image")), None)
    if not img and first:
        img = f'<img src="images/{esc(first["image"])}" alt="">'
    t = f'<div class="cc-tag">{esc(cat["tagline"])}</div>' if cat.get("tagline") else ""
    return (f'<header class="cat-cover">{img}<div class="cc-body">'
            f'<div class="cc-num">קטגוריה {num} מתוך {len(DATA["categories"])}</div>'
            f'<h1>{esc(cat["name"])}</h1><div class="cc-en">{esc(cat.get("en", ""))}</div>{t}</div></header>')


def build_category(i):
    cat = ENTRIES[i]["node"]
    parts = [f'<nav class="crumbs"><a href="index.html">תפריט</a> › <span>{esc(cat["name"])}</span></nav>', cat_header(cat)]
    parts.append(blocks(cat.get("intro", [])))
    for sub, dishes in groups(cat):
        if sub:
            t = f'<div class="tagline">{esc(sub["tagline"])}</div>' if sub.get("tagline") else ""
            parts.append(f'<h2 class="sub" id="{sub["id"]}">{esc(sub["name"])}</h2>{t}')
            if sub.get("list_only"):
                parts.append(f'<a class="dn-banner" href="list-{sub["id"]}.html"><span>לעמוד {esc(sub["name"])}</span>'
                             '<span class="arrow" aria-hidden="true">←</span></a>')
                continue
            parts.append(blocks(sub.get("intro", [])))
        parts.append(f'<div class="grid">{"".join(dish_card(d) for d in dishes)}</div>')
        if (sub or {}).get("doneness"):
            parts.append(DONENESS_BANNER)
    if cat.get("doneness"):
        parts.append(DONENESS_BANNER)
    parts.append(blocks(cat.get("outro", [])))
    parts.append(pn_nav(i))
    (DIST / f'cat-{cat["id"]}.html').write_text(page(cat["name"], "\n".join(parts), here={"cat": cat["id"], "href": f'cat-{cat["id"]}.html'}), encoding="utf-8")


def build_index():
    cards = []
    for cat in DATA["categories"]:
        first = {"image": cat["image"]} if cat.get("image") else next((d for _, ds in groups(cat) for d in ds if d.get("image")), None)
        img = (f'<img src="images/{esc(first["image"])}" alt="" loading="lazy">' if first
               else f'<div class="noimg">{esc(cat["name"])}</div>')
        subs = " · ".join(s["name"] for s in cat.get("subcategories", []))
        count = sum(len(ds) for _, ds in groups(cat)) + len(list_items(cat))
        meta = subs or f"{count} פריטים"
        cards.append(f'<a class="cat-card" href="cat-{cat["id"]}.html">{img}<div class="cat-body">'
                     f'<div class="cat-name">{esc(cat["name"])}</div><div class="cat-meta">{esc(meta)}</div></div></a>')

    index = [{"t": d["name"], "e": d.get("en", ""), "m": d.get("menu", ""), "u": f'dish-{d["id"]}.html', "k": c["name"]}
             for d, c, _ in DISHES]
    index += [{"t": c["term"], "e": "", "m": c["def"], "u": f"glossary.html#{cid}", "k": "מושג"} for cid, c in CONCEPTS.items()]

    body = f"""
<section class="hero-home">
  <img class="home-logo" src="assets/logo.png" alt="CRAVE">
  <h1>התלמדות תפריט</h1>
  <p>כל המנות של קרייב: מה יש בהן, מה חשוב לדעת ומה להדגיש ללקוח.</p>
  <input id="q" type="search" placeholder="חיפוש מנה או מושג…" autocomplete="off">
  <ul id="results" class="results"></ul>
</section>
<section class="legend">
  <a class="concept mini" href="glossary.html"><span class="ic">{BOOK}</span><span class="txt"><span class="term">מושג</span></span></a>
  <span>מושג שצריך להכיר ולדעת להסביר</span>
  <div class="tell mini"><span class="ic">{TALK}</span><span class="txt"><span class="lbl">להדגיש ללקוח</span></span></div>
  <span>משהו שחשוב להגיד ללקוח כשהוא מזמין</span>
</section>
<a class="dn-banner" href="{ENTRIES[0]["href"]}"><span>להתחיל ללמוד מההתחלה</span><span class="arrow" aria-hidden="true">←</span></a>
<h2 class="sub">התפריט</h2>
<div class="cats">{"".join(cards)}</div>
<script>
const IDX = {json.dumps(index, ensure_ascii=False)};
const q = document.getElementById('q'), res = document.getElementById('results');
const norm = s => s.toLowerCase().replace(/[׳'"״\\-]/g, '');
q.addEventListener('input', () => {{
  const v = norm(q.value.trim());
  res.innerHTML = '';
  if (!v) return;
  IDX.filter(x => norm(x.t + ' ' + x.e + ' ' + x.m).includes(v)).slice(0, 12).forEach(x => {{
    const li = document.createElement('li');
    const a = document.createElement('a'); a.href = x.u;
    const b = document.createElement('strong'); b.textContent = x.t;
    const s = document.createElement('span'); s.textContent = x.k;
    a.append(b, s); li.append(a); res.append(li);
  }});
  if (!res.children.length) res.innerHTML = '<li class="none">לא נמצא</li>';
}});
</script>"""
    (DIST / "index.html").write_text(page("תפריט", body, "menu", {"href": "index.html"}), encoding="utf-8")


def build_glossary():
    items = sorted(CONCEPTS.items(), key=lambda kv: kv[1]["term"])
    rows = []
    for cid, c in items:
        dishes = " · ".join(f'<a href="dish-{d["id"]}.html">{esc(d["name"])}</a>' for d in CONCEPT_DISHES[cid])
        rows.append(f'<article class="gl" id="{cid}"><div class="concept static"><span class="ic">{BOOK}</span>'
                    f'<span class="txt"><span class="term">{esc(c["term"])}</span><span class="def">{esc(c["def"])}</span></span></div>'
                    f'<div class="gl-dishes">מופיע ב: {dishes or "—"}</div></article>')
    body = f'<div class="cat-head"><h1>מילון מושגים</h1><div class="tagline">כל המושגים שצריך להכיר, ובאילו מנות הם מופיעים.</div></div>{"".join(rows)}'
    (DIST / "glossary.html").write_text(page("מושגים", body, "glossary", {"href": "glossary.html"}), encoding="utf-8")


def build_end():
    n_dishes = sum(1 for e in ENTRIES if e["kind"] == "dish")
    last = ENTRIES[-1]
    body = f"""
<section class="end">
  <img class="home-logo" src="assets/logo.png" alt="CRAVE">
  <div class="end-badge">✓</div>
  <h1>כל הכבוד!</h1>
  <p class="end-lead">עברתם על כל התפריט של קרייב.</p>
  <div class="end-stats">
    <div><strong>{len(DATA["categories"])}</strong><span>קטגוריות</span></div>
    <div><strong>{n_dishes}</strong><span>מנות ומשקאות</span></div>
    <div><strong>{len(CONCEPTS)}</strong><span>מושגים</span></div>
  </div>
  <p>לפני שמתחילים משמרת, כדאי לעבור שוב על:</p>
  <a class="dn-banner" href="glossary.html"><span>מילון המושגים</span><span class="arrow" aria-hidden="true">←</span></a>
  <a class="dn-banner" href="doneness.html"><span>מידות עשייה</span><span class="arrow" aria-hidden="true">←</span></a>
  <nav class="pn">
    <a class="prev" href="{last["href"]}"><span class="arrow" aria-hidden="true">→</span><span><small>הקודם</small>{esc(last["name"])}</span></a>
    <a class="next" href="index.html"><span><small>חזרה</small>לתפריט הראשי</span><span class="arrow" aria-hidden="true">←</span></a>
  </nav>
</section>"""
    (DIST / "end.html").write_text(page("סיום", body, here={"href": "end.html"}), encoding="utf-8")


def build_doneness():
    dn = DATA["doneness"]
    linked = [d for d, c, s in DISHES if d.get("doneness") or (s or {}).get("doneness") or c.get("doneness")]
    seen, uniq = set(), []
    for d in linked:
        if d["id"] not in seen:
            seen.add(d["id"]); uniq.append(d)
    body = (f'<div class="cat-head"><h1>בואו נדבר על מידות עשייה</h1></div>'
            f'<img class="doneness" src="assets/{esc(dn["image"])}" alt="מידות עשייה: רייר, מדיום רייר, מדיום, מדיום וול, וול דאן">'
            f'<p>{md(dn["intro"])}</p>{blocks(dn["blocks"])}'
            f'<h2 class="sub">מנות עם בחירת מידת עשייה</h2><div class="grid small">{"".join(dish_card(d) for d in uniq)}</div>')
    (DIST / "doneness.html").write_text(page("מידות עשייה", body, "doneness", {"href": "doneness.html"}), encoding="utf-8")


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    shutil.copytree(ROOT / "assets", DIST / "assets")
    shutil.copytree(ROOT / "images", DIST / "images")
    (DIST / "data").mkdir()
    shutil.copy(ROOT / "data" / "menu.json", DIST / "data" / "menu.json")
    for d, _, _ in DISHES:
        if d.get("image"):
            assert (ROOT / "images" / d["image"]).exists(), d["image"]
    for i, e in enumerate(ENTRIES):
        {"dish": build_dish, "list": build_list, "cat": build_category}[e["kind"]](i)
    build_index()
    build_glossary()
    build_doneness()
    build_end()
    print(f"built {len(DISHES)} dishes, {len(DATA['categories'])} categories, {len(CONCEPTS)} concepts -> {DIST}")


if __name__ == "__main__":
    main()
