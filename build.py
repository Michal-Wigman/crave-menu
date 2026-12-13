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
            yield sub, sub["dishes"]
    else:
        yield None, cat["dishes"]


DISHES = []  # ordered list of (dish, cat, sub)
for cat in DATA["categories"]:
    if cat.get("list_only"):
        continue
    for sub, dishes in groups(cat):
        for d in dishes:
            DISHES.append((d, cat, sub))
BY_ID = {d["id"]: (d, c, s) for d, c, s in DISHES}

LIST_ITEMS = {}  # items on list-only pages (drinks, bar), by id
for cat in DATA["categories"]:
    if cat.get("list_only"):
        for sub, dishes in groups(cat):
            for d in dishes:
                LIST_ITEMS[d["id"]] = d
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


def page(title, body, active=""):
    nav = [("index.html", "תפריט", "menu"), ("glossary.html", "מושגים", "glossary"), ("doneness.html", "מידות עשייה", "doneness")]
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
<header class="top"><div class="wrap">
  <a class="logo" href="index.html"><img src="assets/logo.png" alt="CRAVE"></a>
  <nav>{links}</nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="wrap">התלמדות תפריט · קרייב</footer>
</body>
</html>
"""


# ---------- pages ----------

def build_dish(i):
    d, cat, sub = DISHES[i]
    siblings = [x for x, c, sb in DISHES if c is cat and sb is sub]
    pos = f'<span class="loc-pos">מנה {siblings.index(d) + 1} מתוך {len(siblings)}</span>'
    loc = f'<a class="loc-cat" href="cat-{cat["id"]}.html">{esc(cat["name"])}</a>'
    if sub:
        loc += f'<span class="loc-sep">›</span><a class="loc-sub" href="cat-{cat["id"]}.html#{sub["id"]}">{esc(sub["name"])}</a>'

    parts = [f'<nav class="loc" aria-label="מיקום בתפריט"><div class="loc-top"><span class="loc-label">המנה נמצאת בתפריט תחת</span>{pos}</div><div class="loc-path">{loc}</div></nav>',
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
    elif d.get("pending"):
        parts.append('<section class="training"><h2>מה חשוב לדעת</h2><p class="soon">הדרכה תתווסף בהמשך.</p></section>')
    if extra:
        title = "מושגים נוספים במנה" if inline else "מושגים במנה"
        parts.append(f'<section class="training"><h2>{title}</h2>{"".join(concept_chip(c) for c in extra)}</section>')

    if d.get("related"):
        links = "".join(dish_card(BY_ID[r][0]) for r in d["related"] if r in BY_ID)
        parts.append(f'<section><h2>קשור</h2><div class="grid small">{links}</div></section>')

    prev_d = DISHES[i - 1][0] if i > 0 else None
    next_d = DISHES[i + 1][0] if i + 1 < len(DISHES) else None
    pn = '<nav class="pn">'
    if prev_d:
        pn += (f'<a class="prev" href="dish-{prev_d["id"]}.html"><span class="arrow" aria-hidden="true">→</span>'
               f'<span><small>הקודמת</small>{esc(prev_d["name"])}</span></a>')
    if next_d:
        pn += (f'<a class="next" href="dish-{next_d["id"]}.html"><span><small>המנה הבאה</small>{esc(next_d["name"])}</span>'
               f'<span class="arrow" aria-hidden="true">←</span></a>')
    pn += "</nav>"
    parts.append(pn)

    (DIST / f'dish-{d["id"]}.html').write_text(page(d["name"], "\n".join(parts)), encoding="utf-8")


DONENESS_BANNER = ('<a class="dn-banner" href="doneness.html">'
                   '<span>בואו נדבר על מידות עשייה</span><span class="arrow" aria-hidden="true">←</span></a>')


def price_list(items):
    rows = "".join(
        f'<li>{thumb(d, "li-img") if d.get("image") else ""}<div class="li-body"><div class="li-name">{esc(d["name"])}</div>'
        + (f'<div class="li-sub">{esc(d["sub"])}</div>' if d.get("sub") else "")
        + (f'<div class="li-desc">{esc(d["menu"])}</div>' if d.get("menu") else "")
        + (f'<div class="li-abv">{d["abv"]:g}% אלכוהול</div>' if d.get("abv") else "")
        + (f'<div class="li-note">{md(d["note"])}</div>' if d.get("note") else "")
        + "</div></li>" for d in items)
    return f'<ul class="plain">{rows}</ul>'


def cat_header(cat):
    t = f'<div class="tagline">{esc(cat["tagline"])}</div>' if cat.get("tagline") else ""
    return f'<div class="cat-head"><div class="en">{esc(cat.get("en", ""))}</div><h1>{esc(cat["name"])}</h1>{t}</div>'


def build_category(cat):
    parts = [f'<nav class="crumbs"><a href="index.html">תפריט</a> › <span>{esc(cat["name"])}</span></nav>', cat_header(cat)]
    parts.append(blocks(cat.get("intro", [])))
    for sub, dishes in groups(cat):
        if sub:
            t = f'<div class="tagline">{esc(sub["tagline"])}</div>' if sub.get("tagline") else ""
            parts.append(f'<h2 class="sub" id="{sub["id"]}">{esc(sub["name"])}</h2>{t}')
            parts.append(blocks(sub.get("intro", [])))
        if cat.get("list_only"):
            parts.append(price_list(dishes))
        else:
            parts.append(f'<div class="grid">{"".join(dish_card(d) for d in dishes)}</div>')
        if (sub or {}).get("doneness"):
            parts.append(DONENESS_BANNER)
    if cat.get("doneness"):
        parts.append(DONENESS_BANNER)
    parts.append(blocks(cat.get("outro", [])))
    (DIST / f'cat-{cat["id"]}.html').write_text(page(cat["name"], "\n".join(parts)), encoding="utf-8")


def build_index():
    cards = []
    for cat in DATA["categories"]:
        first = next((d for _, ds in groups(cat) for d in ds if d.get("image")), None)
        img = (f'<img src="images/{esc(first["image"])}" alt="" loading="lazy">' if first and not cat.get("list_only")
               else f'<div class="noimg">{esc(cat["name"])}</div>')
        subs = " · ".join(s["name"] for s in cat.get("subcategories", []))
        count = sum(len(ds) for _, ds in groups(cat))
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
    (DIST / "index.html").write_text(page("תפריט", body, "menu"), encoding="utf-8")


def build_glossary():
    items = sorted(CONCEPTS.items(), key=lambda kv: kv[1]["term"])
    rows = []
    for cid, c in items:
        dishes = " · ".join(f'<a href="dish-{d["id"]}.html">{esc(d["name"])}</a>' for d in CONCEPT_DISHES[cid])
        rows.append(f'<article class="gl" id="{cid}"><div class="concept static"><span class="ic">{BOOK}</span>'
                    f'<span class="txt"><span class="term">{esc(c["term"])}</span><span class="def">{esc(c["def"])}</span></span></div>'
                    f'<div class="gl-dishes">מופיע ב: {dishes or "—"}</div></article>')
    body = f'<div class="cat-head"><h1>מילון מושגים</h1><div class="tagline">כל המושגים שצריך להכיר, ובאילו מנות הם מופיעים.</div></div>{"".join(rows)}'
    (DIST / "glossary.html").write_text(page("מושגים", body, "glossary"), encoding="utf-8")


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
    (DIST / "doneness.html").write_text(page("מידות עשייה", body, "doneness"), encoding="utf-8")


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
    for i in range(len(DISHES)):
        build_dish(i)
    for cat in DATA["categories"]:
        build_category(cat)
    build_index()
    build_glossary()
    build_doneness()
    print(f"built {len(DISHES)} dishes, {len(DATA['categories'])} categories, {len(CONCEPTS)} concepts -> {DIST}")


if __name__ == "__main__":
    main()
