#!/usr/bin/env python3
"""Builds the plain-HTML pages that search engines read.

Runs in GitHub Actions after the game data changes (see .github/workflows/pages.yml) and can be run
locally with `python3 tools/build_pages.py`. It needs nothing but the data files. It writes:

  lists/<slug>.html   one page per list in LISTS: the games as a real HTML table, sorted, with a
                      button that opens the same filters on the interactive wall (/?players=c&...)
  lists/index.html    all the lists
  index.html          the block between <!-- guides:start --> and <!-- guides:end --> (leaving soon,
                      the lists, and the FAQ) and the structured data between <!-- ld:start --> and
                      <!-- ld:end --> in <head>
  sitemap.xml         the home page, the lists, the shop and the legal pages

Every number on these pages is computed from the data each run, so nothing goes stale. Availability is
for Canada and the US (the site's base data); each page says so and the wall shows other countries.
"""
import html
import json
import re
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://wallofpsplus.com"


def load(name, default=None):
    try:
        return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


RAW = load("games.json")
GAMES = RAW if isinstance(RAW, list) else RAW["games"]
CAT = load("catalogue.json", {})
FACTS = load("facts.json", {})
FACTS = FACTS.get("games", FACTS) if isinstance(FACTS, dict) else {}
XPLAY = (load("crossplay.json", {}) or {}).get("games", {})
PREDICT = load("predict-page.json")
WRITEUPS = load("writeups.json", {}) or {}      # id -> a few sentences, written by hand, reused on every list
COPY = load("list-copy.json", {}) or {}
COOP = load("coop.json", {}) or {}               # id -> {"couch": players on one console, "online": players online}, checked by hand         # slug -> title, intro, how many to feature, FAQ
WIDE = {p.stem for p in (ROOT / "art" / "wide").glob("*.webp")} if (ROOT / "art" / "wide").exists() else set()     # from tools/predict/model.py; the page is skipped until it exists
RATINGS = (load("ratings/en-ca.json", {}) or {}).get("games", {})
ART = set(load("art.json", []) or [])
ABOUT = load("about.json", {}) or {}            # id -> {"x": Wikipedia's description, "w": article title}
LEAVING = CAT.get("leaving", {}) or {}
COMING = load("coming.json", {}) or {}
VRD = load("vr.json")                          # from tools/fetch_vr.py: PS VR and PS VR2 support, from Wikipedia
TRIALS = load("trials.json")                    # from tools/fetch_trials.py (weekly): PS Plus Premium game trials
REGION_NOTES = {k: v for k, v in (load("region-notes.json", {}) or {}).items() if not k.startswith("_")}
TODAY = date.today()

esc = html.escape


def modes(g):
    return (FACTS.get(g["id"]) or {}).get("modes", "")


_PS4_KEYS = None
def ps5_only(g):
    """In the Extra catalogue with no PS4 version there: not on PS5 with a PS4 edition, and not a game whose
    other edition in the catalogue (Persona 5 Royal, The Last of Us Part II) is on PS4."""
    global _PS4_KEYS
    if _PS4_KEYS is None:
        _PS4_KEYS = {edition_key(x["t"]) for x in GAMES if x.get("cat") and "PS4" in (x.get("p") or [])}
    return bool(g.get("cat")) and (g.get("p") or []) == ["PS5"] and edition_key(g["t"]) not in _PS4_KEYS


def available(g):
    """In the Game Catalogue (Extra) or the Classics (Premium) for Canada and the US."""
    return bool(g.get("cat") or g.get("cl"))


def tier(g):
    return "Extra" if g.get("cat") else "Premium"


WD_ESRB = {"Everyone": 6, "Kids to Adults": 6, "Everyone 10+": 10, "Teen": 13, "Mature 17+": 17, "Adults Only 18+": 18}


def age(g):
    """Minimum age, the same way the wall works it out: Sony's rating for Canada, else Wikidata's ESRB."""
    r = RATINGS.get(g["id"])
    if isinstance(r, list) and len(r) > 1:
        return r[1]
    return WD_ESRB.get((FACTS.get(g["id"]) or {}).get("esrb"))


def by_score(gs):
    return sorted(gs, key=lambda g: (-(g.get("m") or 0), g["t"].lower()))


def nice_date(d):
    d = date.fromisoformat(d)
    return f"{d.day} {d.strftime('%B %Y')}"


def short_date(d):
    d = date.fromisoformat(d)
    return f"{d.day} {d.strftime('%b')}"


def hours(v):
    if v is None:
        return ""
    return f"{v:.0f} h" if v >= 10 else f"{v:.1f} h".replace(".0 h", " h")


# slug, title (also the <h1>), description, intro, filter function, wall link query, row limit
LISTS = [
    ("best-ps-plus-extra-games", "The best PS Plus Extra games, by Metascore",
     "Every game in the PS Plus Extra Game Catalogue ranked by Metascore, with completion times from HowLongToBeat.",
     "The highest-rated games in the PS Plus Game Catalogue right now, ranked by Metascore.",
     lambda g: g.get("cat"), "src=c&sort=m", 60),
    ("best-ps-plus-premium-classics", "The best PS Plus Premium Classics",
     "The highest-rated PS1, PS2 and PSP Classics and PS4 remasters in PS Plus Premium, ranked by Metascore.",
     "The top-rated PS1, PS2 and PSP Classics and PS4 remasters that come with PS Plus Premium.",
     lambda g: g.get("cl") and not g.get("s3"), "src=cl&sort=m", 60),
    ("best-ps3-games-ps-plus-premium", "The best PS3 games to stream on PS Plus Premium",
     "The best PS3 games you can stream with PS Plus Premium, ranked by Metascore, checked on a PS5.",
     "The top-rated PS3 games you can stream with PS Plus Premium.",
     lambda g: g.get("s3") and available(g), "src=s3&sort=m", 0),
    ("ps-plus-co-op-games", "PS Plus co-op games",
     "PS Plus Extra and Premium games you can play co-op, ranked by Metascore, with completion times.",
     "Games in PS Plus Extra and Premium that support co-op play, from Wikidata's game modes, ranked by Metascore.",
     lambda g: available(g) and g["id"] in COOP, "src=plus&players=c&sort=m", 80),
    ("ps-plus-couch-co-op-games", "The best couch co-op games on PS Plus",
     "PS Plus games you can play together on one console, with how many players each takes.",
     "PS Plus games with couch co-op, ranked by Metascore.",
     lambda g: available(g) and (COOP.get(g["id"]) or {}).get("couch"), "src=plus&players=c&sort=m", 80),
    ("ps-plus-online-co-op-games", "The best online co-op games on PS Plus",
     "PS Plus games you can play with friends online, with how many players each takes.",
     "PS Plus games with online co-op, ranked by Metascore.",
     lambda g: available(g) and (COOP.get(g["id"]) or {}).get("online"), "src=plus&players=c&sort=m", 80),
    ("ps-plus-crossplay-games", "PS Plus games with Xbox and PC crossplay",
     "PS Plus games you can play with friends on Xbox or PC, from Wikipedia's crossplay list.",
     "PS Plus games that let you play with friends on Xbox or PC, according to Wikipedia's list of games with "
     "cross-platform play. The list is incomplete, so a game that isn't here may still have crossplay.",
     lambda g: g["id"] in XPLAY and available(g), "src=plus&players=xp&sort=m", None),
    ("short-ps-plus-games", "Short PS Plus games you can finish in under 10 hours",
     "The best PS Plus Extra and Premium games with a main story under 10 hours, from HowLongToBeat.",
     "Games in PS Plus Extra and Premium whose main story takes under 10 hours on HowLongToBeat, best-rated first.",
     lambda g: available(g) and g.get("h") is not None and g["h"] < 10, "src=plus&tlen=0-10&sort=m", 80),
    ("long-ps-plus-games", "Long PS Plus games: 40 hours and up",
     "The best big PS Plus games with a main story of 40 hours or more, from HowLongToBeat.",
     "PS Plus Extra and Premium games whose main story alone takes 40 hours or more, best-rated first.",
     lambda g: available(g) and (g.get("h") or 0) >= 40, "src=plus&tlen=40-9999&sort=m", 60),
    ("ps-plus-ps5-games", "The best PS5 games on PS Plus",
     "The highest-rated PS5 games in the PS Plus Extra Game Catalogue, ranked by Metascore.",
     "The best-rated PS5 games in the PS Plus Game Catalogue.",
     ps5_only, "src=c&plat=only5&sort=m", 60),
    ("ps-plus-rpgs", "The best RPGs on PS Plus", "The best role-playing games in PS Plus Extra and Premium, ranked by Metascore.",
     "Role-playing games in PS Plus Extra and Premium, best-rated first.",
     lambda g: available(g) and "RPG" in (g.get("g") or []), "src=plus&styles=RPG&sort=m", 60),
    ("ps-plus-jrpgs", "The best JRPGs on PS Plus",
     "The best Japanese RPGs on PS Plus Extra and Premium, ranked by Metascore, with how long each takes.",
     "JRPGs on PS Plus, ranked by Metascore.",
     lambda g: available(g) and "JRPG" in (g.get("g") or []), "src=plus&styles=JRPG&sort=m", 60),
    ("ps-plus-horror-games", "The best horror games on PS Plus", "The best horror games in PS Plus Extra and Premium, ranked by Metascore.",
     "Horror games in PS Plus Extra and Premium, best-rated first.",
     lambda g: available(g) and "Horror" in (g.get("g") or []), "src=plus&styles=Horror&sort=m", 60),
    ("ps-plus-shooters", "The best shooters on PS Plus", "The best shooters in PS Plus Extra and Premium, ranked by Metascore.",
     "Shooters in PS Plus Extra and Premium, best-rated first.",
     lambda g: available(g) and "Shooter" in (g.get("g") or []), "src=plus&styles=Shooter&sort=m", 60),
    ("ps-plus-open-world-games", "The best open-world games on PS Plus",
     "The best open-world games in PS Plus Extra and Premium, ranked by Metascore.",
     "Open-world games in PS Plus Extra and Premium, best-rated first.",
     lambda g: available(g) and "Open World" in (g.get("g") or []), "src=plus&styles=Open%20World&sort=m", 60),
    ("ps-plus-games-for-kids", "PS Plus games for kids and families",
     "PS Plus Extra and Premium games rated E or E10+ by the ESRB, ranked by Metascore.",
     "PS Plus Extra and Premium games rated E (Everyone) or E10+ by the ESRB, best-rated first. Ratings are "
     "from the PlayStation Store for Canada and the US.",
     lambda g: available(g) and age(g) is not None and age(g) <= 10, "src=plus&age=12&sort=m", 80),
]


CSS_LINK = '<link rel="stylesheet" href="/fonts/fonts.css"><link rel="stylesheet" href="/lists/lists.css">'
ICONS = '<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png">'
ANALYTICS = ""
try:  # reuse the site's own analytics snippet, so list pages are counted the same way
    m = re.search(r"<script[^>]+cloudflareinsights\.com/beacon\.min\.js[^>]*></script>", (ROOT / "index.html").read_text())
    ANALYTICS = m.group(0) if m else ""
except FileNotFoundError:
    pass


# The bar across the top of every page, the wall included (update_index writes it into index.html).
NAV = [("", "/", "The wall"), ("store", "/store/", "Walk the shop"), ("coming-to-ps-plus", "/lists/coming-to-ps-plus", "Predictions"),
       ("leaving-ps-plus", "/lists/leaving-ps-plus", "Leaving soon"), ("new-on-ps-plus", "/lists/new-on-ps-plus", "New this month"),
       ("best-ps-plus-extra-games", "/lists/best-ps-plus-extra-games", "Best of Extra"),
       ("ps-plus-co-op-games", "/lists/ps-plus-co-op-games", "Co-op"),
       ("ps-plus-premium-game-trials", "/lists/ps-plus-premium-game-trials", "Game trials"),
       ("ps-plus-vr-games", "/lists/ps-plus-vr-games", "VR games"),
       ("lists", "/lists/", "All lists"), ("about", "/about", "About"), ("faq", "/faq", "FAQ")]
COOP_SLUGS = {"ps-plus-co-op-games", "ps-plus-couch-co-op-games", "ps-plus-online-co-op-games"}


def site_nav(current):
    cur = "ps-plus-co-op-games" if current in COOP_SLUGS else current
    if cur == "index" or cur in {k for k, *_ in LISTS} - {k for k, *_ in NAV} or cur == "ps-plus-monthly-games-history":
        cur = "lists"   # lists without a tab of their own light up All lists
    links = "".join(f'<a href="{u}"{" aria-current=page" if k == cur else ""}>{esc(t)}</a>' for k, u, t in NAV
                    if (k != "coming-to-ps-plus" or PREDICT) and (k != "ps-plus-premium-game-trials" or (TRIALS and TRIALS.get("games")))
                    and (k != "ps-plus-vr-games" or (VRD and VRD.get("games"))))
    # On a phone the bar scrolls sideways; bring the current page's link into view.
    js = ("<script>(function(){var n=document.currentScript.previousElementSibling.firstElementChild,"
          "a=n.querySelector('[aria-current]');if(a&&a.offsetLeft+a.offsetWidth>n.clientWidth)"
          "n.scrollLeft=a.offsetLeft-(n.clientWidth-a.offsetWidth)/2;})();</script>")
    return f'<nav class="sitenav" aria-label="Site"><div class="sitenav-in">{links}</div></nav>{js}'


def page(slug, title, desc, body, canonical):
    return f"""<!DOCTYPE html>
<!-- Generated by tools/build_pages.py from the data files. Don't edit by hand: changes are overwritten. -->
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | Wall of PS Plus</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Wall of PS Plus">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{canonical}"><meta property="og:image" content="{SITE}/og.png">
<meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#FFC925">
{ICONS}{CSS_LINK}
</head><body>
{site_nav(slug)}
<header class="sign"><a class="home" href="/"><img src="/logo.svg" alt="Wall of PS Plus" width="724" height="340"></a></header>
<main>
{body}
</main>
<footer>
<p>Wall of PS Plus is a free, independent fan-made tool for sorting the PS Plus catalogue. It isn't affiliated with Sony;
PlayStation and PS Plus are trademarks of Sony Interactive Entertainment. Metascores are from Metacritic, completion times from
HowLongToBeat, age ratings and availability from the PlayStation Store, and game modes and crossplay from Wikidata and Wikipedia, and box art, trailers, themes, makers and similar games from IGDB.
Cover art belongs to Sony and the games' publishers. The short synopses were drafted with Claude and haven't all been checked by hand.</p>
<p><a href="/">Open the wall</a> · <a href="/lists/">All lists</a> · <a href="/about">About</a> · <a href="/faq">FAQ</a> · <a href="/privacy">Privacy</a> ·
<a href="https://github.com/misterhundoah-code/Psplusorganizer/issues/new/choose" rel="noopener">Report a problem</a></p>
</footer>
{REGION_JS if 'class="plinks"' in body else ""}{ANALYTICS}
</body></html>
"""


def table(gs, numbered=True, show_leave=True):
    rows = []
    for i, g in enumerate(gs, 1):
        cover = (f'<img src="/art/{g["id"]}.webp" alt="" width="60" height="75" loading="lazy" decoding="async">'
                 if g["id"] in ART else '<span class="nocover" aria-hidden="true"></span>')
        plat = " / ".join(g.get("p") or []) or ("Classic" if g.get("cl") else "")
        tags = ", ".join((g.get("g") or [])[:3])
        bits = [b for b in (plat, tier(g), str(g.get("y") or ""), tags) if b]
        lv = LEAVING.get(g["id"])
        leave = f'<span class="leave">Leaving {esc(short_date(lv))}</span>' if lv and show_leave else ""
        synopsis = f'<span class="d">{esc(g["d"])}</span>' if g.get("d") else ""
        rows.append(
            f'<tr data-tier="{"x" if g.get("cat") else "p"}"><td class="n">{i if numbered else ""}</td><td class="cv">{cover}</td>'
            f'<td class="t"><b>{esc(g["t"])}</b>{leave}<span class="meta">{esc(" · ".join(bits))}</span>{synopsis}'
            f'{plinks(g["t"], {}, g.get("u"), reviews=False)}</td>'
            f'<td class="m">{g.get("m") or "–"}</td><td class="h">{hours(g.get("h")) or "–"}</td></tr>')
    return ('<table><thead><tr><th class="n"><span class="vh">Rank</span></th><th class="cv"><span class="vh">Cover</span></th>'
            '<th>Game</th><th class="m">Metascore</th><th class="h">Main story</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table>")


EDITION = re.compile(r"\b(ultimate|deluxe|digital deluxe|complete|definitive|gold|game of the year|goty|standard|remastered|"
                     r"director'?s cut|ps4 (and|&) ps5|edition)\b")
def edition_key(t):
    """One key per game across its editions: Persona 5 Royal and its Ultimate Edition, The Last of Us Part II and its remaster."""
    t = re.sub(r"[’'™®©]", "", t.lower())
    t = re.sub(r"\(.*?\)", " ", t)
    t = EDITION.sub(" ", re.split(r"\s[–—-]\s", t)[0])
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def one_per_game(gs):
    """Keeps the best entry for each game: the one with a write-up, else the newest."""
    best = {}
    for g in gs:
        k = edition_key(g["t"])
        cur = best.get(k)
        if cur is None or ((g["id"] in WRITEUPS) > (cur["id"] in WRITEUPS)) or (
                (g["id"] in WRITEUPS) == (cur["id"] in WRITEUPS) and (g.get("y") or 0) > (cur.get("y") or 0)):
            best[k] = g
    keep = {id(g) for g in best.values()}
    return [g for g in gs if id(g) in keep]


def mc_url(g):
    t = re.sub(r"\s*\((?:PS\d|PSP|Classic|\d{4})\)\s*$", "", re.sub(r"[®™]", "", g["t"]))
    return "https://www.metacritic.com/search/" + urllib.parse.quote(t) + "/?category=13"


def yt_url(g):
    plat = "PS5" if "PS5" in (g.get("p") or []) else ((g.get("p") or ["PlayStation"])[0])
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(f"{g['t']} {plat} trailer")


def coop_line(g, kind):
    n = (COOP.get(g["id"]) or {}).get(kind)
    if not n: return ""
    if kind == "couch": return f"{'Up to ' if n > 2 else ''}{n} players on one console"
    return f"Online, {'up to ' if n > 2 else ''}{n} players"


OC = json.loads((ROOT / "data" / "opencritic.json").read_text(encoding="utf-8")) if (ROOT / "data" / "opencritic.json").exists() else {}


def oc_bit(g):
    """'99% recommend it on OpenCritic', linked to the game's OpenCritic page as their terms ask."""
    o = OC.get(g["id"]) or {}
    if not o.get("u"):
        return ""
    a = f'<a href="{esc(o["u"])}" rel="noopener">OpenCritic</a>'
    return f'{o["r"]}% recommend it on {a}' if o.get("r") is not None else (f'{o["s"]} on {a}' if o.get("s") is not None else "")


def meta_html(bits, g):
    """The card's meta line, with the OpenCritic figure right after the Metascore."""
    out = [esc(b) for b in bits]
    o, oc = OC.get(g["id"]) or {}, oc_bit(g)
    if oc and o.get("r") is not None:
        oc = f'{o["r"]}% recommend on <a href="{esc(o["u"])}" rel="noopener">OpenCritic</a>'
    if oc:
        at = next((i + 1 for i, b in enumerate(bits) if b.startswith("Metascore")), len(out))
        out.insert(at, oc)
    return " · ".join(out)


def picks(chosen, cp):
    """The featured cards at the top of a list: art, write-up and links for each chosen game."""
    out = []
    for i, g in enumerate(chosen, 1):
        if g["id"] in WIDE:
            art = f'<img src="/art/wide/{g["id"]}.webp" alt="" width="960" height="540" loading="{"eager" if i < 3 else "lazy"}" decoding="async">'
            cls = "art wide"
        elif g["id"] in ART:
            art = f'<img src="/art/{g["id"]}.webp" alt="" width="256" height="256" loading="lazy" decoding="async"><img class="bg" src="/art/{g["id"]}.webp" alt="" aria-hidden="true">'
            cls = "art cover"
        else:
            art, cls = "", "art none"
        plat = " / ".join(g.get("p") or [])
        bits = [b for b in ((cp.get("notes") or {}).get(g["id"], ""), coop_line(g, cp["coop"]) if cp.get("coop") else "", plat, "Needs Premium" if not g.get("cat") and not cp.get("all_premium") else "", f"Metascore {g['m']}" if g.get("m") else "", f"about {hours(g.get('h'))} main story" if g.get("h") else "") if b]
        lv = LEAVING.get(g["id"])
        leave = f'<span class="leave">Leaving {esc(short_date(lv))}</span>' if lv else ""
        text = (cp.get("writeups") or {}).get(g["id"]) or WRITEUPS.get(g["id"]) or g.get("d") or ""
        links = [f'<a class="ps" href="{esc(g["u"])}" rel="noopener">PlayStation Store</a>' if g.get("u") else "",
                 f'<a href="{esc(mc_url(g))}" rel="noopener">Metacritic</a>',
                 f'<a href="{esc(yt_url(g))}" rel="noopener">Trailers on YouTube</a>',
                 f'<a href="/?q={urllib.parse.quote(g["t"])}">Open on the wall</a>']
        out.append(f'<article class="pick"><div class="{cls}">{art}<span class="rank">{i}</span></div><div class="pbody">'
                   f'<h2>{esc(g["t"])}</h2>{leave}<p class="meta">{meta_html(bits, g)}</p><p>{esc(text)}</p>'
                   f'<p class="plinks">{"".join(l for l in links if l)}</p></div></article>')
    return '<div class="picks">' + "".join(out) + "</div>"


TIER_JS = """<script>(function(){var me=document.currentScript,tb=me.previousElementSibling,box=tb.previousElementSibling;if(!box||!box.classList.contains("tiert"))return;
function set(t){box.querySelectorAll("button").forEach(function(b){b.setAttribute("aria-pressed",b.dataset.t===t)});
var n=0;tb.querySelectorAll("tbody tr").forEach(function(r){var on=t==="all"||r.dataset.tier==="x";r.hidden=!on;if(on){var c=r.querySelector("td.n");if(c)c.textContent=++n;}});}
box.addEventListener("click",function(e){var b=e.target.closest("button");if(b)set(b.dataset.t)});
try{var s=JSON.parse(localStorage.getItem("psplus-sorter")||"null");if(s&&(s.tier==="extra"||s.tier==="essential"))set("x");}catch(e){}})();</script>"""


def tier_toggle(gs):
    """Extra members can hide the Premium-only games from the full list. Starts on Extra only when the
    visitor told the wall they have Essential or Extra; the page itself (and what Google sees) lists everything."""
    x = sum(1 for g in gs if g.get("cat"))
    if x in (0, len(gs)):
        return ""
    return (f'<div class="tiert" role="group" aria-label="Which games to show">'
            f'<button type="button" class="btn" data-t="all" aria-pressed="true">Extra and Premium ({len(gs)})</button>'
            f'<button type="button" class="btn" data-t="x" aria-pressed="false">Extra only ({x})</button></div>')


def fill(text, vals):
    return re.sub(r"\{(\w+)\}", lambda m: str(vals.get(m.group(1), m.group(0))), text)


def faq_html(faq, vals):
    qa = [(fill(q, vals), fill(a, vals)) for q, a in faq]
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", "", a)}} for q, a in qa]}
    return ('<h2>Questions</h2><div class="faq">' + "".join(f"<h3>{esc(q)}</h3><p>{a}</p>" for q, a in qa) + "</div>"
            + f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>')


def list_hub():
    """The lists page: every list as a card with three covers, grouped by what you'd come looking for."""
    keep = {s: k for s, _, _, _, k, *_ in LISTS}
    names = {s: t for s, t, *_ in LISTS}
    byid = {g["id"]: g for g in GAMES}
    # The month you can claim now, which isn't always the newest one on the wall (next month's are added early).
    months = sorted({g["e"] for g in GAMES if g.get("e")})
    current = ((load("coming.json", {}) or {}).get("monthly") or {}).get("month")
    latest = current if current in months else (months[-1] if months else "")
    news = [g for g in GAMES if g.get("new") and g.get("cat")]
    special = {
        "ps-plus-monthly-games": ("This month's monthly games", [g for g in GAMES if g.get("e") == latest]),
        "new-on-ps-plus": ("New and coming soon", news),
        "leaving-ps-plus": ("Leaving soon", [byid[i] for i in LEAVING if i in byid]),
        "ps-plus-monthly-games-history": ("Every monthly game since 2013", [g for g in GAMES if g.get("e")]),
    }
    if PREDICT:
        special["coming-to-ps-plus"] = ("Predictions: likely to join next", [])
    if TRIALS and TRIALS.get("games"):
        special["ps-plus-premium-game-trials"] = ("Premium game trials", [])
    if VRD and VRD.get("games"):
        special["ps-plus-vr-games"] = ("Games you can play in VR", [byid[i] for i in VRD["games"] if i in byid])
    groups = [
        ("What's changing", ["ps-plus-monthly-games", "new-on-ps-plus", "leaving-ps-plus", "coming-to-ps-plus"]),
        ("Best of the catalogue", ["best-ps-plus-extra-games", "best-ps-plus-premium-classics", "best-ps3-games-ps-plus-premium",
                                   "ps-plus-ps5-games"]),
        ("Play together", ["ps-plus-co-op-games", "ps-plus-couch-co-op-games", "ps-plus-online-co-op-games",
                           "ps-plus-crossplay-games"]),
        ("By style and length", ["ps-plus-rpgs", "ps-plus-jrpgs", "ps-plus-horror-games", "ps-plus-shooters",
                                 "ps-plus-open-world-games", "ps-plus-games-for-kids", "short-ps-plus-games", "long-ps-plus-games"]),
        ("Also worth a look", ["ps-plus-vr-games", "ps-plus-premium-game-trials", "ps-plus-monthly-games-history"]),
    ]
    placed = {s for _, ss in groups for s in ss}
    rest = [s for s in names if s not in placed]
    if rest:
        groups.append(("More", rest))   # a list added later still shows up
    used, out = set(), []
    for head, slugs in groups:
        cards = []
        for s in slugs:
            if s in special:
                name, gs = special[s]
            elif s in names:
                name, gs = names[s], [g for g in GAMES if keep[s](g)]
            else:
                continue
            if s in COPY:
                gs = one_per_game(by_score(gs))   # the count the list's own page gives
            ranked = [g for g in one_per_game(by_score(gs)) if g["id"] in ART]
            # Prefer covers no other card has used, so the page isn't the same three games over and over.
            pick = ([g for g in ranked if g["id"] not in used] + [g for g in ranked if g["id"] in used])[:3]
            used.update(g["id"] for g in pick)
            art = "".join(f'<img src="/{"box" if (ROOT / "box" / (g["id"] + ".webp")).exists() else "art"}/{esc(g["id"])}.webp" alt="" loading="lazy" decoding="async">' for g in pick)
            n = f'<span>{len(gs)} games</span>' if gs else '<span>None confirmed yet</span>' if s == "leaving-ps-plus" else ""
            cards.append(f'<li><a href="/lists/{s}"><span class="fan" aria-hidden="true">{art}</span><b>{esc(name)}</b>{n}</a></li>')
        if cards:
            out.append(f'<h2>{esc(head)}</h2><ul class="lhub">{"".join(cards)}</ul>')
    return "".join(out)


def list_nav(current=None):
    items = "".join(f'<li><a href="/lists/{s}"{" aria-current=page" if s == current else ""}>{esc(t)}</a></li>'
                    for s, t, *_ in LISTS)
    lv = f'<li><a href="/lists/leaving-ps-plus"{" aria-current=page" if current == "leaving-ps-plus" else ""}>Games leaving PS Plus soon</a></li>'
    pr = (f'<li><a href="/lists/coming-to-ps-plus"{" aria-current=page" if current == "coming-to-ps-plus" else ""}>Likely to join PS Plus next: predictions</a></li>'
          if PREDICT else "")
    nw = f'<li><a href="/lists/new-on-ps-plus"{" aria-current=page" if current == "new-on-ps-plus" else ""}>New on PS Plus: coming soon</a></li>'
    mo = f'<li><a href="/lists/ps-plus-monthly-games"{" aria-current=page" if current == "ps-plus-monthly-games" else ""}>This month\'s PS Plus monthly games</a></li>'
    hi = f'<li><a href="/lists/ps-plus-monthly-games-history"{" aria-current=page" if current == "ps-plus-monthly-games-history" else ""}>Every PS Plus monthly game since 2013</a></li>'
    vr = (f'<li><a href="/lists/ps-plus-vr-games"{" aria-current=page" if current == "ps-plus-vr-games" else ""}>PS Plus games you can play in VR</a></li>'
          if VRD and VRD.get("games") else "")
    tr = (f'<li><a href="/lists/ps-plus-premium-game-trials"{" aria-current=page" if current == "ps-plus-premium-game-trials" else ""}>PS Plus Premium game trials</a></li>'
          if TRIALS and TRIALS.get("games") else "")
    return f'<ul class="lists">{mo}{nw}{lv}{pr}{hi}{tr}{vr}{items}</ul>'


def plinks(t, x, store=None, reviews=True):
    """Store, trailer and review links for a game (lists/predict.js builds the same ones on the predictions page). The
    store link is the game's own store page when we have it, else a search, in Canada's store; REGION_JS switches it to
    the visitor's own region."""
    q = urllib.parse.quote(re.sub(r"[™®]", "", t))
    store = store if store and str(store).startswith("https://store.playstation.com/") else f"https://store.playstation.com/en-ca/search/{q}"
    rev = f"https://www.metacritic.com/game/{urllib.parse.quote(x['mc'])}/" if x.get("mc") else f"https://www.metacritic.com/search/{q}/"
    return (f'<p class="plinks"><a class="ps" href="{esc(store)}" target="_blank" rel="noopener">PlayStation Store</a>'
            f'<a href="https://www.youtube.com/results?search_query={urllib.parse.quote(t + " trailer")}" target="_blank" rel="noopener">Trailers</a>'
            + (f'<a href="{rev}" target="_blank" rel="noopener">Reviews</a>' if reviews else "") + '</p>')


# Switches store links to the visitor's own region: the one they picked on the wall, else a guess from the browser.
REGION_JS = """<script>(()=>{let r="";try{r=(JSON.parse(localStorage.getItem("psplus-sorter")||"{}")||{}).region||"";}catch(e){}
if(!/^[a-z]{2}-[a-z]{2}$/.test(r)){const l=(navigator.language||"").toLowerCase();r=["en-us","en-ca","fr-ca","en-gb","en-au"].includes(l)?l:"en-us";}
document.querySelectorAll(".plinks a.ps").forEach(a=>{a.href=a.href.replace(/store\\.playstation\\.com\\/[a-z]{2}-[a-z]{2}\\//,"store.playstation.com/"+r+"/");});})();</script>"""


def announced(x, byid):
    """The game behind an announced title: the wall's entry if it's there yet, else the hand-made share-card entry in
    data/cards.json (Metascore, length, a sentence), matched by title, until it arrives in data/games.json."""
    g = byid.get(x.get("id") or "")
    if g:
        return g
    return CARDS.get(card_key(x.get("t")))


def card_key(t):
    t = re.sub(r"\s*[-–:]\s*(cross-gen|deluxe|standard|digital deluxe) edition\s*$", "", t or "", flags=re.I)
    return re.sub(r"[^a-z0-9]", "", t.lower().replace("’", "'"))


CARDS = {card_key(c.get("t")): dict(c, card=1) for c in (load("cards.json", {}) or {}).get("games", [])}


def predict_page():
    """Which games are likely to join PS Plus next (data/predict-page.json, from tools/predict/model.py). The top 25
    Game Catalog picks are in the HTML; lists/predict.js loads the rest, the tabs, search and the month-by-month charts."""
    d = PREDICT["extra"]
    start = date.fromisoformat(d["start"] + "-01")
    mon = start.strftime("%B %Y")
    pct = lambda p: f"{round(p * 100)}%" if p >= 0.1 else (f"{p * 100:.1f}%" if p >= 0.001 else "<0.1%")
    items = []
    for n, r in enumerate(d["rows"][:25], 1):
        t, p, y, pub, why = r[:5]
        x = r[6] if len(r) > 6 else {}
        chips = "".join(f'<li class="{"up" if sg > 0 else "down"}">{esc(w)}</li>' for sg, w in why)
        ms = (f' <span class="msw"><span class="msc {"hi" if x["m"] >= 75 else "mid" if x["m"] >= 50 else "lo"}">{x["m"]}</span> Metascore</span>'
              if x.get("m") else "")
        items.append(f'<li class="g" data-n="{n}"><span class="n">{n}</span><div class="t"><b>{esc(t)}</b><span class="meta">{esc(" · ".join(b for b in (y, pub) if b))}{ms}</span></div>'
                     f'<div class="pc"><b>{pct(p)}</b><span>1 in {round(1 / p) if p else "–"}</span></div><ul class="why">{chips}</ul>{plinks(t, x)}</li>')
    top3 = ", ".join(r[0] for r in d["rows"][:3])
    bt = d["backtest"]; tot = sum(r["added"] for r in bt); hit = sum(r["top50"] for r in bt)
    rows = "".join(f'<tr><td>{date.fromisoformat(r["month"] + "-01").strftime("%B %Y")}</td><td class="num">{r["added"]}</td>'
                   f'<td class="num">{r["top50"]}</td><td>{esc(", ".join(r["found"])) or "None"}</td></tr>' for r in reversed(bt))
    title = f"Which games are coming to PS Plus? Predictions from {mon}"
    desc = (f"Every PS4 and PS5 game ranked by its chance of joining the PS Plus Game Catalog or the monthly games in the next three months. "
            f"Top picks right now: {top3}.")
    body = f"""<h1>Which games are coming to PS Plus next?</h1>
<p class="note"><b>A note on accuracy:</b> these are educated guesses, not inside information. The model catches a fair share of each
month's additions but misses plenty, and the game details it learns from, like publishers and release dates, come from Wikipedia and
Wikidata and are sometimes wrong. We're always refining it and checking the data, so if you spot something off,
<a href="https://github.com/misterhundoah-code/Psplusorganizer/issues/new/choose" rel="noopener">let us know</a>.</p>
<p class="intro">Every PS4 and PS5 game that isn't on PS Plus yet, ranked by how likely it is to join in the next three months. The odds come from a
model trained on every lineup Sony has announced since PS Plus Extra launched in 2022, so treat this as a watchlist rather than a promise.
Open any game to see how its chances change month by month.</p>
<p class="small">Updated {esc(date.fromisoformat(PREDICT["asof"]).strftime("%-d %B %Y"))}. <span id="pwhen">Chances are for the three months from {esc(mon)}.</span></p>
<div class="ptabs" id="ptabs" role="tablist" hidden><button type="button" role="tab" data-k="extra" aria-selected="true">Game Catalog (Extra)</button><button type="button" role="tab" data-k="essential" aria-selected="false">Monthly games (Essential)</button></div>
<form class="pfind" id="pfind" hidden><label for="pq" class="vh">Look up a game</label><input id="pq" type="search" placeholder="Look up a game, like Elden Ring or Ghost of Yōtei" autocomplete="off"></form>
<ol class="plist" id="plist">{"".join(items)}</ol>
<button type="button" class="pmore" id="pmore" hidden>Show the next 50</button>
<h2>How it works</h2>
<p class="small">For every month since PS Plus Extra launched (and since 2019 for the monthly games), each PS4 and PS5 game that could have been
added is one example, and the games Sony actually added are the hits. The model learns how much each signal mattered. The bars show how
strongly each one pushes a game up or down.</p>
<div class="psig" id="psig"></div>
<details class="small"><summary>Rules and limits</summary><ul>
<li>The year's biggest launches are held back: nothing anywhere near as big as GTA VI has ever joined in its first year, so those wait until the year is up.</li>
<li>Free-to-play games are left out, since they don't need PS Plus.</li>
<li>Popularity is how often the game's Wikipedia article was read in the last 60 days: a good guide to interest today, but not to how big a game was at launch.</li>
<li>Deals between Sony and publishers are invisible to the model, so surprise launch-day indies will always catch it out.</li>
<li>Games without a Wikipedia or Wikidata entry are missing, or the model knows less about them.</li></ul>
<p>Sources: Wikidata and Wikipedia (CC BY-SA) for games, publishers, release dates and page views; the PlayStation Blog for past lineups.</p></details>
<section id="plive" hidden><h2>Our record so far</h2><p class="small">Each month we save our top 50 before Sony announces the lineup, then count how many we had.</p>
<table><thead><tr><th>Month</th><th class="num">Added</th><th class="num">In our top 50</th><th>Ones we had</th></tr></thead><tbody id="plivebody"></tbody></table></section>
<h2>How it did on months it hadn't seen</h2>
<p class="small" id="pbtnote">We trained the model without the last 12 months, then had it rank each of them. Of the {tot} games Sony added
that we could match, {hit} ({round(hit / max(tot, 1) * 100)}%) were in that month's top 50. Picking 50 at random would catch less than 1%.</p>
<table><thead><tr><th>Month</th><th class="num">Added</th><th class="num">In our top 50</th><th>Ones we had in the top 50</th></tr></thead><tbody id="pbt">{rows}</tbody></table>
<h2>More PS Plus lists</h2>{list_nav("coming-to-ps-plus")}
<script src="/lists/predict.js" defer></script>"""
    return page("coming-to-ps-plus", title, desc, body, f"{SITE}/lists/coming-to-ps-plus")


def first_tuesday(y, m):
    d = date(y, m, 1)
    return d + timedelta(days=(1 - d.weekday()) % 7)


def blurb(g):
    """One or two sentences about a game: our own write-up if there is one, else the start of Wikipedia's description."""
    if g and WRITEUPS.get(g["id"]):
        t = WRITEUPS[g["id"]]
    else:
        t = ((ABOUT.get(g["id"]) or {}).get("x") or "").split("\n")[0] if g else ""
        t = " ".join(re.split(r"(?<=[.!?])\s+", t)[:2])
    return t


def monthly_card(x, g, when):
    """A monthly game: cover, name, platforms, scores, length, a sentence or two, and a link to it on the wall."""
    gid = (g or {}).get("id")
    if gid and gid in ART:
        cover = f'<img src="/art/{gid}.webp" alt="" width="120" height="150" loading="lazy" decoding="async">'
    elif x.get("img"):
        cover = f'<img class="wide" src="{esc(x["img"])}" alt="" width="240" height="135" loading="lazy" decoding="async">'
    else:
        cover = '<span class="nocover" aria-hidden="true"></span>'
    bits = [esc(" and ".join(x.get("p") or (g or {}).get("p") or []))]
    if g and g.get("card") and g.get("g"):
        bits.insert(0, esc(g["g"]))
    if g and g.get("m"):
        bits.append(f'Metascore {g["m"]}')
    oc = oc_bit(g) if g else ""
    if oc and (OC.get(gid) or {}).get("r") is not None:
        oc = f'{OC[gid]["r"]}% recommend on <a href="{esc(OC[gid]["u"])}" rel="noopener">OpenCritic</a>'
    if oc:
        bits.append(oc)
    if g and g.get("h") is not None:
        bits.append(f"about {esc(hours(g['h']))} main story")
    text = g.get("d") if g and g.get("card") else blurb(g)
    wall = f'<a href="/?q={urllib.parse.quote(x["t"])}">Find it on the wall</a>' if g and not g.get("card") else ""
    links = plinks(x["t"], {}, None if (g or {}).get("card") else (g or {}).get("u"))
    return (f'<li class="mcard">{cover}<div><h3>{esc(x["t"])}</h3><p class="meta">{" · ".join(b for b in bits if b)}</p>'
            f'{f"<p>{esc(text)}</p>" if text else ""}{links}{f"<p class=small>{wall}</p>" if wall else ""}</div></li>')


def region_note(month):
    """Small print under a month's lineup when it differs by country (data/region-notes.json)."""
    return f'<p class="regnote">{esc(REGION_NOTES[month])}</p>' if REGION_NOTES.get(month) else ""


def monthly_page():
    """This month's monthly games (Essential): the ones to claim now, and next month's once Sony announces them.
    Built from data/coming.json (Sony's PlayStation Blog posts), so it updates itself each month."""
    slug = "ps-plus-monthly-games"
    byid = {g["id"]: g for g in GAMES}
    # Games announced but not on the wall yet: their share-card entry stands in (see announced()).
    for x in COMING.get("games", []) + (COMING.get("monthly") or {}).get("games", []):
        c = announced(x, byid)
        if c and c.get("card"):
            x["id"] = x.get("id") or c.get("id")
            byid.setdefault(x["id"], c)
    today = TODAY.isoformat()
    cur = COMING.get("monthly") or {}
    nxt = [x for x in COMING.get("games", []) if x.get("tier") == "Essential" and (x.get("date") or "") > today]
    nxt_post = next((p for p in COMING.get("posts", []) if p.get("kind") == "monthly" and nxt and p.get("month") == nxt[0]["date"][:7]), None)
    if cur.get("games"):
        cy, cm = map(int, cur["month"].split("-"))
        swap = date.fromisoformat(nxt[0]["date"]) if nxt else first_tuesday(cy + cm // 12, cm % 12 + 1)
        last_day = cur.get("until") or (swap - timedelta(days=1)).isoformat()
        cur_name = date(cy, cm, 1).strftime("%B %Y")
    else:
        cur_name, last_day, swap = "", None, None
    nxt_name = date.fromisoformat(nxt[0]["date"]).strftime("%B %Y") if nxt else ""
    head = nxt_name or cur_name or TODAY.strftime("%B %Y")
    names = [x["t"] for x in (nxt or cur.get("games") or [])]
    title = f"PS Plus monthly games for {head}" + (f": {', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else (f": {names[0]}" if names else ""))
    desc = (f"The PS Plus monthly games for {head}, free to claim with every tier, including Essential: "
            + (", ".join(names) if names else "the lineup") + ", with Metascores, completion times and claim dates.")
    o = [f'<h1>PS Plus monthly games for {esc(head)}</h1>']
    if nxt:
        arrive = date.fromisoformat(nxt[0]["date"])
        o.append(f'<p class="intro">Sony has announced the monthly games for {esc(nxt_name)}. They\'re free to claim with any PS Plus tier, '
                 f'including Essential, from {esc(arrive.strftime("%A"))} {esc(nice_date(nxt[0]["date"]))}'
                 + (f'. Until then you can still claim {esc(cur_name.split()[0])}\'s games, below' if cur.get("games") else "")
                 + '.</p>')
        o.append(f'<h2>Coming {esc(arrive.strftime("%A"))} {esc(nice_date(nxt[0]["date"]))}</h2><ul class="mlist">'
                 + "".join(monthly_card(x, byid.get(x.get("id") or ""), "next") for x in nxt) + "</ul>"
                 + region_note(nxt[0]["date"][:7]))
    if cur.get("games"):
        ld = date.fromisoformat(last_day)
        left = (ld - TODAY).days
        o.append(f'<h2>{"Claim now" if nxt else "Free to claim now"}: {esc(cur_name.split()[0])}\'s games</h2>'
                 f'<p class="intro">Claim these by {esc(ld.strftime("%A"))} {esc(nice_date(last_day))}'
                 + (f" ({left} day{'s' if left != 1 else ''} left)" if 0 <= left <= 31 else "")
                 + '. Once claimed, they\'re yours to play for as long as you\'re a PS Plus member, on any tier. '
                 'Adding them to your library is enough; you don\'t need to download them.</p>'
                 + '<ul class="mlist">' + "".join(monthly_card(x, byid.get(x.get("id") or ""), "now") for x in cur["games"]) + "</ul>"
                 + region_note(cur.get("month", "")))
    if not nxt:
        if swap:
            ann = swap - timedelta(days=(swap.weekday() - 2) % 7 or 7)
            o.append(f'<p class="note">Sony usually announces the next month\'s games on the last Wednesday before they arrive, so expect '
                     f'{esc(date(swap.year, swap.month, 1).strftime("%B"))}\'s lineup on Wednesday {esc(nice_date(ann.isoformat()))}, '
                     f'free to claim from Tuesday {esc(nice_date(swap.isoformat()))}. This page updates the same day.</p>')
    srcs = [p for p in ([nxt_post] if nxt_post else []) if p] 
    links = "".join(f'<li><a href="{esc(p["url"])}" rel="noopener">{esc(p["title"])}</a></li>' for p in srcs)
    if cur.get("url"):
        links += f'<li><a href="{esc(cur["url"])}" rel="noopener">Sony\'s announcement of {esc(cur_name.split()[0])}\'s games</a></li>'
    if links:
        o.append(f"<h2>Sony's announcements</h2><ul>{links}</ul>")
    o.append('<p>Missed a month? See <a href="/lists/ps-plus-monthly-games-history">every PS Plus monthly game since 2013</a>. '
             'For how claiming works, see the <a href="/faq">PS Plus FAQ</a>.</p>')
    o.append(f"<h2>More PS Plus lists</h2>{list_nav(slug)}")
    return slug, page(slug, title, desc, "".join(o), f"{SITE}/lists/{slug}")


# Claim tags on the monthly games history page. They live in the same browser storage as the wall's
# ("psplus-lib": game id -> 1 claimed, -1 didn't claim), so the wall sees them, and an account syncs them
# the next time the wall opens (its three-way merge keeps changes made here).
CLAIM_JS = """<script>
(()=>{const K="psplus-lib";let L={},O={};
try{L=JSON.parse(localStorage.getItem(K)||"{}")||{};O=JSON.parse(localStorage.getItem("psplus-owned")||"{}")||{};}catch(e){return;}
const bought=new Set(Object.values(O).filter(o=>o&&o.id&&!o.plus).map(o=>o.id));
const items=[...document.querySelectorAll(".mgrid li[data-id]")],hide=document.getElementById("claimhide");
const sum=()=>{const n=items.filter(li=>L[li.dataset.id]||bought.has(li.dataset.id)).length;
  document.getElementById("claimsum").innerHTML="<b>Did you claim these?</b> Tap Claimed or Didn't claim on each game, so the wall knows which past monthly games you can still play. You've tagged <b>"+n+"</b> of "+items.length+".";};
const paint=li=>{const id=li.dataset.id,v=L[id];li.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(+b.dataset.v===v)));
  li.classList.toggle("tagged",!!v||bought.has(id));li.hidden=hide.checked&&(!!v||bought.has(id));};
items.forEach(li=>{const id=li.dataset.id,box=document.createElement("span");box.className="libset";
  if(bought.has(id)){box.innerHTML='<span class="bought">Bought</span>';}
  else{box.setAttribute("role","group");box.setAttribute("aria-label","Did you claim "+li.querySelector("b").textContent+"?");
    box.innerHTML='<button type="button" class="yes" data-v="1">\u2713 Claimed</button><button type="button" class="no" data-v="-1">\\u2715 Didn\\u2019t claim</button>';}
  li.querySelector("div").appendChild(box);paint(li);});
document.querySelector(".mgrid")&&document.addEventListener("click",e=>{const b=e.target.closest(".mgrid button[data-v]");if(!b)return;
  const li=b.closest("li"),id=li.dataset.id,v=+b.dataset.v;
  try{L=JSON.parse(localStorage.getItem(K)||"{}")||{};}catch(x){}
  if(L[id]===v)delete L[id];else L[id]=v;try{localStorage.setItem(K,JSON.stringify(L));}catch(x){}
  const keep=hide.checked;hide.checked=false;paint(li);hide.checked=keep;sum();});
hide.addEventListener("change",()=>{items.forEach(paint);document.querySelectorAll(".mon").forEach(m=>{m.hidden=![...m.querySelectorAll("li")].some(li=>!li.hidden);});});
document.getElementById("claimbar").hidden=false;sum();})();
</script>"""


def monthly_history_page():
    """Every PS4 and PS5 monthly game since November 2013, newest month first, from games.json's `e` field."""
    slug = "ps-plus-monthly-games-history"
    gs = [g for g in GAMES if g.get("e")]
    by_month = {}
    for g in gs:
        by_month.setdefault(g["e"], []).append(g)
    months = sorted(by_month, reverse=True)
    years = sorted({m[:4] for m in months}, reverse=True)
    first = date.fromisoformat(months[-1] + "-01").strftime("%B %Y")
    secs = []
    for y in years:
        ms = [m for m in months if m.startswith(y)]
        blocks = []
        for m in ms:
            cards = []
            for g in sorted(by_month[m], key=lambda g: (-(g.get("m") or 0), g["t"].lower())):
                cover = (f'<img src="/art/{g["id"]}.webp" alt="" width="48" height="60" loading="lazy" decoding="async">'
                         if g["id"] in ART else '<span class="nocover" aria-hidden="true"></span>')
                plat = " / ".join(g.get("p") or [])
                now = '<span class="now">In Extra now</span>' if g.get("cat") else ""
                score = f'<span class="ms" title="Metascore" aria-label="Metascore {g.get("m")}">{g["m"]}</span>' if g.get("m") else ""
                cards.append(f'<li data-id="{esc(g["id"])}">{cover}<div><b>{esc(g["t"])}</b><span class="meta">{esc(plat)}</span>{now}</div>{score}</li>')
            label = date.fromisoformat(m + "-01").strftime("%B")
            blocks.append(f'<div class="mon" id="m{m}"><h3>{label} {y}</h3><ul class="mgrid">{"".join(cards)}</ul></div>')
        n = sum(len(by_month[m]) for m in ms)
        secs.append(f'<section id="y{y}"><h2>{y} <span class="cnt">{n} game{"s" if n != 1 else ""}</span></h2>{"".join(blocks)}</section>')
    jump = "".join(f'<a href="#y{y}">{y}</a>' for y in years)
    title = "Every PS Plus monthly game ever, month by month"
    desc = (f"All {len(gs)} PS4 and PS5 games given away with PS Plus since {first}, newest first, with Metascores and "
            "which ones you can still play in the Game Catalog.")
    body = f"""<h1>Every PS Plus monthly game</h1>
<p class="intro">All {len(gs)} PS4 and PS5 monthly games Sony has given PS Plus members since the PS4 launched in {first}, newest first.
These are the North American lineups. Each month's games could only be claimed during that month, so if you were a member then and
claimed them, they're still in your library to play while you subscribe. Games marked In Extra now are back in the Game Catalog, so
Extra and Premium members can play them even if they missed the month.</p>
<p class="small">The PS3 and PS Vita games Sony also gave away until 2019 aren't listed. A game offered twice appears under its most recent month.
Spot a gap? <a href="https://github.com/misterhundoah-code/Psplusorganizer/issues/new/choose" rel="noopener">Let us know</a>.</p>
<div class="claimbar" id="claimbar" hidden><p id="claimsum"></p>
<label class="check"><input type="checkbox" id="claimhide"> Hide games I've already tagged</label>
<p class="small">Tags are saved in this browser and shared with the wall. If you have an account, they sync the next time you open the wall.</p></div>
<nav class="yjump" aria-label="Jump to a year">{jump}</nav>
{"".join(secs)}
<h2>More PS Plus lists</h2>{list_nav(slug)}{CLAIM_JS}"""
    return slug, page(slug, title, desc, body, f"{SITE}/lists/{slug}")


def vr_page():
    """Wall games with PS VR or PS VR2 support (data/vr.json, from Wikipedia's lists), PS VR2 first."""
    slug = "ps-plus-vr-games"
    byid = {g["id"]: g for g in GAMES}
    vr = {k: v for k, v in VRD["games"].items() if k in byid}

    def card(g, e):
        cover = (f'<img src="/art/{esc(g["id"])}.webp" alt="" width="48" height="48" loading="lazy" decoding="async">'
                 if g["id"] in ART else '<span class="nocover" aria-hidden="true"></span>')
        tier = "Extra" if g.get("cat") else "Premium" if g.get("cl") else f"Monthly game, {g.get('el', '')}".strip(", ")
        mode = " · also without VR" if e.get("both") else ""
        meta = " · ".join(x for x in [" / ".join(g.get("p") or []), tier, ", ".join((g.get("g") or [])[:2])] if x) + mode
        score = f'<span class="ms" title="Metascore" aria-label="Metascore {g.get("m")}">{g["m"]}</span>' if g.get("m") else ""
        return (f'<li>{cover}<div><b><a href="/?q={esc(urllib.parse.quote(g["t"]))}">{esc(g["t"])}</a></b>'
                f'<span class="meta">{esc(meta)}</span></div>{score}</li>')

    def grid(key):
        rows = sorted((byid[k] for k, e in vr.items() if key in e["v"]), key=lambda g: (-(g.get("m") or 0), g["t"].lower()))
        return len(rows), "".join(card(g, vr[g["id"]]) for g in rows)

    n2, g2 = grid("PSVR2")
    n1, g1 = grid("PSVR")
    total = len(vr)
    title = "PS Plus games you can play in VR (PS VR and PS VR2)"
    desc = (f"{total} PS Plus games with PS VR or PS VR2 support, from the Game Catalog, Classics and monthly games, "
            "with Metascores and which ones you can also play without a headset.")
    body = f"""<h1>PS Plus games you can play in VR</h1>
<p class="intro">These are the games on the wall that support a PlayStation VR headset: {n2} with PS VR2 and {n1} with the original
PS VR. Some are made for VR, and others are regular games with a VR mode, like a set of missions or the whole campaign in a headset.
On the wall, the PS VR and PS VR2 buttons under Platform filter to the same games.</p>
<p class="small">From Wikipedia's lists of <a href="https://en.wikipedia.org/wiki/List_of_PlayStation_VR2_games">PS VR2</a> and
<a href="https://en.wikipedia.org/wiki/List_of_PlayStation_VR_games">PS VR</a> games, checked weekly. "Also without VR" is from the
PS VR2 list, which marks games that have both modes; the PS VR list doesn't say. The original PS VR works on PS5 with PS4 games,
using the PlayStation Camera adaptor. Sorted by Metascore.</p>
<h2>PS VR2</h2><ul class="mgrid">{g2 or "<li>None on the wall yet.</li>"}</ul>
<h2>PS VR</h2><ul class="mgrid">{g1 or "<li>None on the wall yet.</li>"}</ul>
<h2>More PS Plus lists</h2>{list_nav(slug)}"""
    return slug, page(slug, title, desc, body, f"{SITE}/lists/{slug}")


def trials_page():
    """PS Plus Premium game trials, A to Z, from data/trials.json (Sony's US list)."""
    slug = "ps-plus-premium-game-trials"
    ts = TRIALS["games"]
    byid = {g["id"]: g for g in GAMES}
    cards = []
    for t in ts:
        g = byid.get(t.get("id")) if t.get("id") else None
        if g and g["id"] in ART:
            cover = f'<img src="/art/{esc(g["id"])}.webp" alt="" width="48" height="48" loading="lazy" decoding="async">'
        elif t.get("img"):
            cover = f'<img src="/{esc(t["img"])}" alt="" width="48" height="48" loading="lazy" decoding="async">'
        else:
            cover = '<span class="nocover" aria-hidden="true"></span>'
        meta = " · ".join(x for x in [" / ".join(t.get("p") or []), ", ".join(t.get("g") or []), str(t.get("y") or "")] if x)
        also = '<span class="now">In Extra now</span>' if g and g.get("cat") else ""
        score = f'<span class="ms" title="Metascore" aria-label="Metascore {g.get("m")}">{g["m"]}</span>' if g and g.get("m") else ""
        link = f'<a href="{esc(t["u"])}" target="_blank" rel="noopener">{esc(t["t"])}</a>' if t.get("u") else esc(t["t"])
        cards.append(f'<li>{cover}<div><b>{link}</b><span class="meta">{esc(meta)}</span>{also}</div>{score}</li>')
    n, asof = len(ts), nice_date(TRIALS.get("asOf") or TODAY.isoformat())
    title = "PS Plus Premium game trials: every game you can try"
    desc = (f"All {n} PS Plus Premium game trials, A to Z: full games you can play for a limited time before deciding "
            "whether to buy, with platforms, genres and links to the PlayStation Store.")
    body = f"""<h1>PS Plus Premium game trials</h1>
<p class="intro">Game trials are one of the extras in PS Plus Premium. Each one lets you play a full game for a limited time,
so you can see whether it's worth buying before you spend anything. There are {n} of them on the US PlayStation Store right now,
listed A to Z below, and each title links to its store page, where you start the trial.</p>
<p class="small">From Sony's own game trials list, checked weekly; last updated {esc(asof)}. Trials vary a little by country, and the
time limit is set game by game. Games marked In Extra now are also in the Game Catalog, so Extra and Premium members can play
the whole thing instead.</p>
<ul class="mgrid">{"".join(cards)}</ul>
<h2>More PS Plus lists</h2>{list_nav(slug)}{REGION_JS.replace(".plinks a.ps", ".mgrid a")}"""
    return slug, page(slug, title, desc, body, f"{SITE}/lists/{slug}")


def inline_md(t):
    t = esc(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    def link(m):
        u = m.group(2)
        ext = u.startswith("http")
        rel = ' rel="noopener"' if ext else ""
        return f'<a href="{u}"{rel}>{m.group(1)}</a>'
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, t)


def md_html(text):
    """Just enough Markdown for content/*.md: #, ##, ### headings, paragraphs, **bold**, [links](url) and pipe tables."""
    out, faq, q = [], [], None
    for block in text.strip().split("\n\n"):
        b = block.strip()
        if b.startswith("### "):
            q = b[4:].strip(); out.append(f"<h3>{inline_md(q)}</h3>")
        elif b.startswith("## "):
            out.append(f"<h2>{inline_md(b[3:].strip())}</h2>")
        elif b.startswith("# "):
            out.append(f"<h1>{inline_md(b[2:].strip())}</h1>")
        elif b.startswith("|"):
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in b.splitlines() if not re.match(r"^\|[\s|:-]+\|$", r.strip())]
            head = "".join(f"<th>{inline_md(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{inline_md(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
            out.append(f'<div class="tw"><table class="prose"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
        else:
            out.append(f"<p>{inline_md(b)}</p>")
            if q:
                faq.append((q, re.sub(r"\s*\(\[.*\)\)$", "", b)))
                q = None
    return "\n".join(out), faq


def content_page(slug, title, desc):
    html, faq = md_html((ROOT / "content" / f"{slug}.md").read_text(encoding="utf-8"))
    ld = ""
    if faq:
        plain = lambda t: re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t).replace("**", "")
        ld = ('<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in faq]}, ensure_ascii=False) + "</script>")
    return page(slug, title, desc, f'<div class="prosepage">{html}</div>{ld}', f"{SITE}/{slug}")


def leaving_games():
    out = [g for g in GAMES if g["id"] in LEAVING]
    return sorted(out, key=lambda g: (LEAVING[g["id"]], g["t"].lower()))


def build():
    (ROOT / "lists").mkdir(exist_ok=True)
    asof = CAT.get("asOf") or TODAY.isoformat()
    written = {}
    for slug, title, desc, intro, keep, query, limit in LISTS:
        gs = by_score([g for g in GAMES if keep(g)])
        cp = COPY.get(slug)
        if cp:
            gs = one_per_game(gs)
            total = len(gs)
            vals = {"month": TODAY.strftime("%B %Y"), "count": total, "count_floor": total // 50 * 50,
                    "top": gs[0]["t"] if gs else "", "top_score": gs[0].get("m") if gs else ""}
            n = cp.get("featured", 10)
            byid = {g["id"]: g for g in gs}
            chosen = [byid[i] for i in cp["picks"] if i in byid][:n] if cp.get("picks") else gs[:n]
            shown = gs[:limit] if limit else gs
            hub = "".join(f'<a class="btn" href="{esc(u)}">{esc(t)}</a> ' for u, t in cp.get("links", []))
            q = esc(query)
            # "about": what the genre or kind of game is, and what we counted; then the picks; then every
            # game on the list, folded away, so the page leads with the picks but still has the whole set.
            about = "".join(f"<p>{esc(fill(t, vals))}</p>" for t in cp.get("about", []))
            nouns = cp.get("nouns", "game")
            body = (f'<h1>{esc(fill(cp.get("h1", title), vals))}</h1><p class="intro">{esc(fill(cp["intro"], vals))}</p>'
                    + (f'<section class="about"><h2>{esc(fill(cp.get("about_h", "What counts"), vals))}</h2>{about}</section>' if about else "")
                    + (f'<p class="hub">{hub}</p>' if hub else "")
                    + (picks(chosen, cp) if chosen else "")
                    + f'<details class="fulllist"{"" if chosen else " open"}><summary>Every {esc(nouns)} on PS Plus ({total})</summary>'
                    f'<p class="intro">All {total}, best-rated first, as of {esc(asof)}. Availability is for Canada and the US;'
                    f' <a href="/?{q}">open the wall</a> to pick your own country and hide what you\'ve played.</p>'
                    f'<p><a class="btn" href="/?{q}">Open these on the wall</a></p>'
                    + tier_toggle(gs) + table(gs) + TIER_JS + "</details>"
                    + (faq_html(cp["faq"], vals) if cp.get("faq") else "") + f'<h2>More PS Plus lists</h2>{list_nav(slug)}')
            written[slug] = page(slug, fill(cp.get("title", title), vals), fill(cp.get("desc", desc), vals), body, f"{SITE}/lists/{slug}")
            continue
        total = len(gs)
        shown = gs[:limit] if limit else gs
        more = (f"Showing the top {len(shown)} of {total}. The wall has all {total}, and lets you hide what you've played."
                if limit and total > limit else f"All {total} games, as of {esc(asof)}.")
        q = esc(query)
        body = (f'<h1>{esc(title)}</h1><p class="intro">{esc(intro)} {more} Availability is for Canada and the US;'
                f' <a href="/?{q}">open the wall</a> to pick your own country.</p>'
                f'<p><a class="btn" href="/?{q}">Open these on the wall</a></p>'
                + table(shown) + f'<h2>More PS Plus lists</h2>{list_nav(slug)}')
        written[slug] = page(slug, title, desc, body, f"{SITE}/lists/{slug}")

    lv = leaving_games()
    when = sorted(set(LEAVING.values()))
    when_txt = " and ".join(nice_date(d) for d in when) if when else ""
    title = f"Games leaving PS Plus{(' on ' + when_txt) if when_txt else ''}"
    desc = (f"The {len(lv)} games Sony has confirmed are leaving the PS Plus Game Catalogue{(' on ' + when_txt) if when_txt else ''}, "
            "with Metascores and completion times.") if lv else "Games confirmed to be leaving the PS Plus Game Catalogue."
    body = (f"<h1>{esc(title)}</h1>"
            + (f'<p class="intro">{esc(CAT.get("leaveNote") or "")} Main story times are from HowLongToBeat, so you can see what you '
               f'still have time to finish.</p><p><a class="btn" href="/?onlyleave=1&amp;sort=time&amp;desc=0">Open these on the wall</a></p>'
               + table(lv, numbered=False, show_leave=False) if lv else '<p class="intro">Sony hasn\'t announced the next games to leave yet. '
               'This page updates when it does.</p>')
            + f"<h2>More PS Plus lists</h2>{list_nav('leaving-ps-plus')}")
    written["leaving-ps-plus"] = page("leaving-ps-plus", title, desc, body, f"{SITE}/lists/leaving-ps-plus")

    cg = [x for x in COMING.get("games", []) if (x.get("date") or "") >= TODAY.isoformat()]
    byid = {g["id"]: g for g in GAMES}
    months = sorted({x["date"][:7] for x in cg})
    mname = " and ".join(date.fromisoformat(m + "-01").strftime("%B") for m in months)
    title = f"New on PS Plus{(' in ' + mname) if mname else ''}: games coming soon"
    desc = (f"The {len(cg)} games Sony has announced for PS Plus Essential, Extra and Premium that haven't arrived yet, with "
            "arrival dates.") if cg else "Games Sony has announced for PS Plus that haven't arrived yet."
    rows = []
    for x in cg:
        g = announced(x, byid)
        cover = (f'<img src="/art/{g["id"]}.webp" alt="" width="60" height="75" loading="lazy">' if g and g.get("id") in ART
                 else f'<img class="wide" src="{esc(x["img"])}" alt="" width="60" height="75" loading="lazy">' if x.get("img")
                 else '<span class="nocover" aria-hidden="true"></span>')
        plats = ", ".join(x.get("p") or [])
        score = (g or {}).get("m")
        rows.append(f'<tr><td class="n"></td><td class="cv">{cover}</td><td class="t"><b>{esc(x["t"])}</b>'
                    f'<span class="leave" style="background:var(--blue)">Arrives {esc(short_date(x["date"]))}</span>'
                    f'<span class="meta">{esc(" · ".join(b for b in (x.get("tier"), (g or {}).get("g") if (g or {}).get("card") else "", plats) if b))}</span>'
                    f'{plinks(x["t"], {}, None if (g or {}).get("card") else (g or {}).get("u"), reviews=False)}</td>'
                    f'<td class="m">{score or "–"}</td><td class="h">{hours((g or {}).get("h")) or "–"}</td></tr>')
    srcs = "".join(f'<li><a href="{esc(p["url"])}" rel="noopener">{esc(p["title"])}</a></li>' for p in COMING.get("posts", [])
                   if str(p.get("url", "")).startswith("https://blog.playstation.com/"))
    body = (f"<h1>{esc(title)}</h1>"
            + (f'<p class="intro">Games Sony has announced for PS Plus that arrive soon, in order of arrival. '
               f'Dates are from Sony\'s announcements on the PlayStation Blog; a few vary by country.</p>'
               '<table><thead><tr><th class="n"><span class="vh">#</span></th><th class="cv"><span class="vh">Cover</span></th>'
               '<th>Game</th><th class="m">Metascore</th><th class="h">Main story</th></tr></thead><tbody>' + "".join(rows)
               + "</tbody></table>" + "".join(region_note(m) for m in sorted({(x.get("date") or "")[:7] for x in cg if x.get("tier") == "Essential"}))
               + f"<h2>Sony's announcements</h2><ul>{srcs}</ul>" if cg else
               '<p class="intro">Nothing announced right now. Sony announces the monthly games near the end of each month and '
               'the Extra and Premium additions about a week before they arrive; this page updates the same day.</p>')
            + f"<h2>More PS Plus lists</h2>{list_nav('new-on-ps-plus')}")
    written["new-on-ps-plus"] = page("new-on-ps-plus", title, desc, body, f"{SITE}/lists/new-on-ps-plus")

    if PREDICT:
        written["coming-to-ps-plus"] = predict_page()
    ms, mtext = monthly_page()
    written[ms] = mtext
    hs, htext = monthly_history_page()
    written[hs] = htext
    if TRIALS and TRIALS.get("games"):
        ts, ttext = trials_page()
        written[ts] = ttext
    if VRD and VRD.get("games"):
        vs, vtext = vr_page()
        written[vs] = vtext

    body = ('<h1>PS Plus lists</h1><p class="intro">Ready-made lists from Wall of PS Plus, updated whenever the catalogue '
            'changes. Each one opens on the interactive wall, where you can filter further and keep track of what you\'ve played.</p>'
            + list_hub())
    written["index"] = page("index", "PS Plus lists", "Ready-made lists of PS Plus Extra and Premium games: best-rated, co-op, crossplay, short, for kids, leaving soon and more.",
                            body, f"{SITE}/lists/")

    for slug, title, desc in (("about", "About PS Plus and Wall of PS Plus",
                               "What PS Plus is, how PS Now became part of it, what each tier includes, when games are announced and arrive, and how to use the Wall of PS Plus."),
                              ("faq", "PS Plus FAQ", "Answers to common PlayStation Plus questions: tiers and prices, monthly games, the Game Catalog, streaming, sharing and billing.")):
        text = content_page(slug, title, desc)
        p = ROOT / f"{slug}.html"
        if not p.exists() or p.read_text(encoding="utf-8") != text:
            p.write_text(text, encoding="utf-8")
    for slug, text in written.items():
        p = ROOT / "lists" / f"{slug}.html"
        if not p.exists() or p.read_text(encoding="utf-8") != text:
            p.write_text(text, encoding="utf-8")
    for old in (ROOT / "lists").glob("*.html"):   # a list removed from LISTS shouldn't linger
        if old.stem not in written:
            old.unlink()

    update_index(lv, when_txt)
    urls = [f"{SITE}/", f"{SITE}/lists/", f"{SITE}/lists/new-on-ps-plus", f"{SITE}/lists/leaving-ps-plus"] + ([f"{SITE}/lists/coming-to-ps-plus"] if PREDICT else []) + [f"{SITE}/lists/ps-plus-monthly-games", f"{SITE}/lists/ps-plus-monthly-games-history"] + ([f"{SITE}/lists/ps-plus-premium-game-trials"] if TRIALS and TRIALS.get("games") else []) + ([f"{SITE}/lists/ps-plus-vr-games"] if VRD and VRD.get("games") else []) + [f"{SITE}/about", f"{SITE}/faq", f"{SITE}/store/"] + [f"{SITE}/lists/{s}" for s, *_ in LISTS]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"  <url><loc>{u}</loc><changefreq>weekly</changefreq></url>" for u in urls]
    sm += [f"  <url><loc>{SITE}/{p}</loc><changefreq>yearly</changefreq></url>" for p in ("privacy", "terms")]
    (ROOT / "sitemap.xml").write_text("\n".join(sm + ["</urlset>", ""]), encoding="utf-8")
    print(f"Wrote {len(written)} list pages; {len(lv)} games leaving.")


FAQ = [
    ("How do I sort PS Plus Extra games by Metacritic score or length?",
     "Choose Metacritic score or Completion time under Sort, and narrow it down with the Length, Platform, Players and style "
     "filters. Your choices are remembered next time."),
    ("Which games are leaving PS Plus this month?", None),   # filled in from the data
    ("Do I need to sign in with my PSN account?",
     "No. The site never asks for your PlayStation account. Your marks and ratings are saved in your browser. A free, optional "
     "account (a made-up username and a password, no email) syncs them between devices, encrypted so only your password unlocks them."),
    ("Does it show the catalogue for my country?",
     "Yes. Pick your country at the top of the filters and the wall shows that country's Game Catalogue, Classics and age ratings, "
     "from Sony's own lists."),
    ("Is this site made by Sony or does it use AI?",
     "It's an independent fan-made tool, not affiliated with Sony. It was built with the help of Claude, Anthropic's AI model; "
     "no AI runs while you use it, and your data is never sent to an AI service. The AI disclosure link at the top has the details."),
]


def update_index(lv, when_txt):
    p = ROOT / "index.html"
    s = p.read_text(encoding="utf-8")
    leave_answer = ((f"Sony has confirmed {len(lv)} games leaving the Game Catalogue on {when_txt}: "
                     + ", ".join(g["t"] for g in lv) + ".") if lv else
                    "Sony hasn't announced the next games to leave yet.")
    faq = [(q, a or leave_answer) for q, a in FAQ]
    leave_html = ("".join(f'<li><a href="/lists/leaving-ps-plus">{esc(g["t"])}</a> <span>{esc(nice_date(LEAVING[g["id"]]))}'
                          f'{(" · " + hours(g.get("h"))) if g.get("h") else ""}</span></li>' for g in lv)
                  or "<li>Nothing confirmed yet.</li>")
    block = f"""<!-- guides:start (generated by tools/build_pages.py; edit the script, not this block) -->
    <section class="guides" aria-labelledby="guidesttl">
      <h2 id="guidesttl">Sort and filter the whole PS Plus catalogue</h2>
      <p>Wall of PS Plus puts every game in PS Plus Extra and Premium on one wall: the Game Catalogue, the Classics, PS3 streaming and every monthly game since 2013. Sort by Metascore or completion time, filter by length, genre, co-op, crossplay and age rating, and mark what you've played so the wall learns what to put out front. Free, no PSN login, nothing to install.</p>
      <div class="gcols">
        <div><h3>Leaving PS Plus soon</h3><ul class="gleave">{leave_html}</ul></div>
        <div><h3>Ready-made lists</h3>{list_nav()}</div>
      </div>
      <h3>Questions</h3>
      {"".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in faq)}
    </section>
    <!-- guides:end -->"""
    s = re.sub(r"<!-- guides:start.*?<!-- guides:end -->", lambda m: block, s, count=1, flags=re.S)
    nav = f"<!-- nav:start (generated by tools/build_pages.py) -->{site_nav('')}<!-- nav:end -->"
    if "<!-- nav:start" in s: s = re.sub(r"<!-- nav:start.*?<!-- nav:end -->", lambda m: nav, s, count=1, flags=re.S)
    else: s = s.replace("<body>\n", "<body>\n" + nav + "\n", 1)
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": "Wall of PS Plus", "alternateName": ["wallofpsplus.com"], "url": SITE + "/"},
          {"@context": "https://schema.org", "@type": "WebApplication", "name": "Wall of PS Plus", "url": SITE + "/",
           "applicationCategory": "GameApplication", "operatingSystem": "Any (web browser)",
           "offers": {"@type": "Offer", "price": "0", "priceCurrency": "CAD"},
           "description": "Sort and filter every PS Plus Extra and Premium game by Metascore, completion time, genre, co-op, "
                          "crossplay and age rating, and track what you've played."},
          {"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}]
    ld_html = ("<!-- ld:start (generated by tools/build_pages.py) -->\n<script type=\"application/ld+json\">"
               + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>\n<!-- ld:end -->")
    s = re.sub(r"<!-- ld:start.*?<!-- ld:end -->", lambda m: ld_html, s, count=1, flags=re.S)
    p.write_text(s, encoding="utf-8")


if __name__ == "__main__":
    build()
