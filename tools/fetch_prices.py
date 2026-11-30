"""PlayStation Store prices from the PlatPrices API v2 (https://platprices.com/api/v2/docs).

NOT RUN ANY MORE. On 30 Nov 2026 PlatPrices' automated review warned that the weekly bulk refresh below read too
many products: the free plan is for live lookups inside the site, not copying the catalogue. Prices are now looked
up one game at a time by the API Worker (worker/src/index.js, /api/price) when someone opens a game, using
data/price-ids.json (wall id to PlatPrices id), which came from this script's one run. Kept for reference and for
matching a new game by hand now and then; never put the bulk refresh back on a schedule.

The key comes from the PLATPRICES_KEY environment variable (a GitHub secret) and is sent in the X-API-Key
header. It is never written to any file.

PlatPrices' condition: wherever their data appears on the site, show a visible "Price via PlatPrices" link to
platprices.com next to each game.

The free plan allows 1,000 requests a month (250 a day, 30 a minute), lists of 25 rows per request, 500 rows deep
into any one list, and 2 store regions. /account, /account/usage, /account/regions and /status are free.

Modes:
  (default) Weekly refresh. Pages through the Extra, Premium and Essential lists (about 31 requests for the
            whole catalogue), matches them to the wall, then looks up wall games outside the catalogue 25 at a
            time by their store product ID, and finds product IDs for a few more of them by name each run.
            Writes data/prices.json for the site and appends any new sale to data/platprices/discounts.json.
            Stops early if the month's remaining quota falls under RESERVE.
  --probe   Free account check, sets the regions to US and CA, then spends about 4 requests trying out the
            lookups we'd rely on. Writes data/platprices/probe.json so the results can be read without the key.
"""
import argparse
import re
import unicodedata
from datetime import date
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://platprices.com/api/v2"
OUT = ROOT / "data/platprices"
REGIONS = ["US", "CA"]
REGION = "US"            # the region the site shows, in US$
RESERVE = 150            # never spend the month's last 150 requests
SEARCHES = int(os.environ.get("SEARCHES") or 120)   # name lookups per run for wall games outside the catalogue
DAILY = 240              # the free plan allows 250 requests a day
USED = {"n": 0}


def call(path, params=None, method="GET", body=None):
    key = os.environ.get("PLATPRICES_KEY", "").strip()
    if not key:
        sys.exit("PLATPRICES_KEY isn't set.")
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "X-API-Key": key, "Accept": "application/json", "User-Agent": "wallofpsplus.com price fetcher",
        **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            status, text = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode("utf-8", "replace")
    try:
        out = json.loads(text)
    except ValueError:
        out = {"raw": text[:2000]}
    time.sleep(2.5)   # well inside 30 a minute
    if path not in ("/account", "/account/usage", "/account/regions", "/status"):
        USED["n"] += 1
    return status, out


PRIVATE = ("key", "email", "mail", "owner", "contact", "user", "token", "secret", "ip")


def redact(obj):
    """Account replies can carry details about the key holder; nothing like that goes into the public repo."""
    if isinstance(obj, dict):
        return {k: ("[hidden]" if any(w in k.lower() for w in PRIVATE) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


def trim(obj, rows=3):
    """Keep a probe readable: only the first few rows of any list."""
    if isinstance(obj, list):
        return [trim(x, rows) for x in obj[:rows]] + ([f"... {len(obj) - rows} more"] if len(obj) > rows else [])
    if isinstance(obj, dict):
        return {k: trim(v, rows) for k, v in obj.items()}
    return obj


def probe():
    res = {}
    res["account"] = call("/account")
    st, acct = res["account"]
    regions = (acct.get("data") or acct).get("allowed_regions") if isinstance(acct, dict) else None
    if regions is not None and sorted(regions) != sorted(REGIONS):
        res["set_regions"] = call("/account/regions", method="PUT", body={"regions": REGIONS})
    res["status_before"] = call("/status")

    ids = json.loads((ROOT / "data/psn-ids.json").read_text(encoding="utf-8"))
    titles = list(ids.get("t", {}).items())
    ps5 = [t for t, _ in titles if t.startswith("PPSA")][:13]
    ps4 = [t for t, _ in titles if t.startswith("CUSA")][:12]
    sample = ps5 + ps4
    res["batch_sample_ids"] = {t: ids["t"][t] for t in sample}
    res["batch_by_title_ids"] = trim(call("/games/batch", {"psnids": ",".join(sample), "region": "us"}), 25)
    res["by_psnid_title"] = trim(call(f"/games/by-psnid/{ps5[0]}", {"region": "us"}))
    res["extra_list"] = trim(call("/games", {"psplus": "extra", "region": "us", "limit": 25, "page": 1,
                                             "group_mode": 1, "sort": "name", "order": "asc"}), 25)
    res["premium_list"] = trim(call("/games", {"psplus": "premium", "region": "us", "limit": 25, "page": 1,
                                               "group_mode": 1, "sort": "name", "order": "asc"}), 5)
    res["status_after"] = call("/status")
    OUT.mkdir(parents=True, exist_ok=True)
    for k in ("account", "set_regions", "status_before", "status_after"):
        if k in res:
            res[k] = redact(res[k])
    (OUT / "probe.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res["status_after"], indent=1))
    print("Batch:", res["batch_by_title_ids"][0], "by-psnid:", res["by_psnid_title"][0],
          "extra:", res["extra_list"][0], "premium:", res["premium_list"][0])


EDITION = re.compile(r"\b(ps4|ps5|ps4 and ps5|ps4 & ps5|standard|digital|deluxe|complete|definitive|ultimate|gold|"
                     r"game of the year|goty|edition|remastered|director s cut|cross gen|bundle)\b")


def norm(t, loose=False):
    t = re.sub("[\u2122\u00ae\u00a9]", "", t or "")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    if loose:
        t = EDITION.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def title_id(psnid):
    m = re.search(r"(CUSA|PPSA)\d{5}", psnid or "")
    return m.group(0) if m else None


def slim(g):
    """What the site needs from one PlatPrices game object, in cents."""
    url = g.get("PlatPricesURL") or ""
    m = re.search(r"/game/([^/?#]+)", url)
    until = (g.get("DiscountedUntil") or "")[:10] if (g.get("DiscPerc") or 0) > 0 else None
    out = {"b": g.get("BasePrice"), "s": g.get("SalePrice"), "p": g.get("PlusPrice"), "d": g.get("DiscPerc") or 0,
           "lo": g.get("LowestEverPrice"), "lp": g.get("LowestEverPlusPrice"), "u": until,
           "pp": m.group(1) if m else str(g.get("PPID")), "n": g.get("ProductName") or g.get("GameName")}
    return {k: v for k, v in out.items() if v not in (None, "")}


JUNK = re.compile(r"\b(upgrade|pack|content|showcase|scenarios?|soundtrack|season pass|gift|currency|coins|points|"
                  r"pre-?order|bonus|add-?on|expansion|trial|demo|vc|virtual currency)\b", re.I)
SANE = range(0, 1_000_000)   # PlatPrices uses -1 and 8388607 for prices it doesn't have


def pick(g, title):
    """A grouped card's representative product isn't always the game itself (it can be an upgrade, a gift pack or a
    bundle), so choose the edition that best fits the wall's title: same name first, then the base edition, then
    the cheapest full game. Returns a game object, or None when nothing sensible has a price."""
    rep_ok = lambda e: not e.get("IsDLC") and e.get("BasePrice") in SANE and not JUNK.search(e.get("ProductName") or "")
    eds = [e for e in (g.get("editions") or []) if rep_ok(e)]
    if not g.get("editions") and rep_ok(g):
        eds = [g]
    if not eds:
        return None
    want = norm(title, True)
    best = next((e for e in eds if norm(e.get("ProductName"), True) == want), None) \
        or next((e for e in eds if e.get("edition_role") == "base" and e.get("BasePrice")), None) \
        or min((e for e in eds if e.get("BasePrice")), key=lambda e: e["BasePrice"], default=None) or eds[0]
    if best.get("PSNID") == g.get("PSNID"):
        return g
    out = {k: v for k, v in g.items() if not k.startswith("LowestEver") and k not in ("DiscountedUntil", "LastDiscounted")}
    out.update({k: best.get(k) for k in ("PSNID", "PPID", "ProductName", "BasePrice", "SalePrice", "PlusPrice", "DiscPerc")})
    if best.get("DiscPerc") == g.get("DiscPerc"):
        out["DiscountedUntil"], out["LastDiscounted"] = g.get("DiscountedUntil"), g.get("LastDiscounted")
    return out


def status_left():
    st, s = call("/status")
    d = s.get("data") or {}
    return d.get("remaining_this_month"), d.get("allowed_regions") or []


def ensure_regions():
    left, regions = status_left()
    if sorted(regions) != sorted(REGIONS):
        st, out = call("/account/regions", method="PUT", body={"regions": REGIONS})
        print("Regions:", st, (out.get("data") or out.get("error")))
    return left


def page_list(tier, budget):
    """Every row of one PS Plus tier list, 25 a page. Free plans stop 500 rows deep, so anything past that is
    read from the other end."""
    rows, base = [], {"psplus": tier, "region": REGION.lower(), "limit": 25, "group_mode": 1, "sort": "name"}
    st, first = call("/games", {**base, "order": "asc", "page": 1})
    if st != 200:
        print(f"{tier}: {st} {first.get('error')}")
        return rows
    rows += first.get("data") or []
    pg = (first.get("meta") or {}).get("pagination") or {}
    total, pages = pg.get("total") or 0, pg.get("total_pages") or 1
    for page in range(2, min(pages, 20) + 1):
        if USED["n"] >= budget:
            return rows
        st, out = call("/games", {**base, "order": "asc", "page": page})
        rows += (out.get("data") or []) if st == 200 else []
    for page in range(1, -(-max(0, total - 500) // 25) + 1):
        if USED["n"] >= budget:
            return rows
        st, out = call("/games", {**base, "order": "desc", "page": page})
        rows += (out.get("data") or []) if st == 200 else []
    print(f"{tier}: {total} listed, {len(rows)} read")
    return rows


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def refresh():
    games = json.loads((ROOT / "data/games.json").read_text(encoding="utf-8"))
    wall = {g["id"]: g for g in games if not g.get("s3")}   # PS3 streaming games have no store price
    ids = load(ROOT / "data/psn-ids.json", {})
    by_concept, by_title = dict(ids.get("c", {})), dict(ids.get("t", {}))
    for g in wall.values():
        m = re.search(r"/concept/(\d+)", g.get("u") or "")
        if m:
            by_concept[m.group(1)] = g["id"]
    by_name = {}
    for g in wall.values():
        by_name.setdefault(norm(g["t"]), g["id"])
        by_name.setdefault(norm(g["t"], True), g["id"])

    mp = load(OUT / "map.json", {"psnid": {}, "miss": {}})
    prices = load(ROOT / "data/prices.json", {})
    pg = prices.get("g", {})
    log = load(OUT / "discounts.json", {})
    today = date.today().isoformat()

    left = ensure_regions()
    if left is None or left < RESERVE + 40:
        sys.exit(f"Only {left} requests left this month, so skipping this run.")
    budget = min(left - RESERVE, DAILY)

    def take(wid, g, how):
        if wid not in wall:
            return
        g = pick(g, wall[wid]["t"])
        if not g:
            mp["miss"][wid] = today
            return False
        mp["psnid"][wid] = {"id": g.get("PSNID"), "how": how}
        mp["miss"].pop(wid, None)
        pg[wid] = {**slim(g), "t": today}
        if (g.get("DiscPerc") or 0) > 0 and g.get("LastDiscounted"):
            seen = (g["LastDiscounted"] or "")[:10]
            hist = log.setdefault(wid, [])
            if not hist or hist[-1][0] != seen:
                hist.append([seen, g.get("DiscPerc"), g.get("SalePrice"), g.get("PlusPrice"), pg[wid].get("u")])
        return True

    def match(g):
        c = str(g.get("ConceptID") or "")
        if c and c in by_concept:
            return by_concept[c], "concept"
        for ed in [g] + (g.get("editions") or []):
            t = title_id(ed.get("PSNID")) or title_id(g.get("NpTitleId"))
            if t and t in by_title:
                return by_title[t], "title"
        for nm in (g.get("GameName"), g.get("ProductName")):
            for loose in (False, True):
                k = norm(nm, loose)
                if k in by_name:
                    return by_name[k], "name"
        return None, None

    # 1. the catalogue lists
    hit = set()
    for tier in ("extra", "premium", "essential"):
        for g in page_list(tier, budget):
            wid, how = match(g)
            if wid and take(wid, g, how):
                hit.add(wid)
    print(f"Catalogue lists matched {len(hit)} wall games ({USED['n']} requests so far)")

    # 2. wall games outside those lists whose product ID we already know, 25 to a request
    known = [w for w in wall if w not in hit and (mp["psnid"].get(w) or {}).get("id")]
    for i in range(0, len(known), 25):
        if USED["n"] >= budget:
            break
        chunk = known[i:i + 25]
        st, out = call("/games/batch", {"psnids": ",".join(mp["psnid"][w]["id"] for w in chunk), "region": REGION.lower()})
        if st != 200:
            print("batch:", st, out.get("error"))
            continue
        back = {g.get("PSNID"): g for g in out.get("data") or []}
        for w in chunk:
            g = back.get(mp["psnid"][w]["id"])
            if g and take(w, g, mp["psnid"][w]["how"]):
                hit.add(w)

    # 3. a few more by name each run, newest monthly games first
    todo = [g for g in wall.values() if g["id"] not in hit and g["id"] not in mp["psnid"]
            and mp["miss"].get(g["id"], "") < date.fromordinal(date.today().toordinal() - 90).isoformat()]
    todo.sort(key=lambda g: g.get("e") or "", reverse=True)
    found = 0
    for g in todo[:SEARCHES]:
        if USED["n"] >= budget:
            break
        st, out = call("/games/search", {"q": g["t"], "region": REGION.lower()})
        cands = [c for c in (out.get("data") or []) if not c.get("IsDLC") and not c.get("IsDemoOrSoundtrack")
                 and c.get("BasePrice") in SANE and not JUNK.search(c.get("ProductName") or "")]
        want, loose = norm(g["t"]), norm(g["t"], True)
        best = next((c for c in cands if norm(c.get("ProductName")) == want or norm(c.get("GameName")) == want), None) \
            or next((c for c in cands if norm(c.get("GameName"), True) == loose or norm(c.get("ProductName"), True) == loose), None)
        if best and take(g["id"], best, "search"):
            hit.add(g["id"])
            found += 1
        else:
            mp["miss"][g["id"]] = today
    print(f"Name lookups: {found} of {min(len(todo), SEARCHES)} found; {len(todo) - min(len(todo), SEARCHES)} still to try")

    # games no longer on the wall drop out of the price file; the map and the sale log keep them for the predictor
    pg = {k: v for k, v in pg.items() if k in wall and v.get("b") in SANE and not JUNK.search(v.get("n") or "")}
    OUT.mkdir(parents=True, exist_ok=True)
    (ROOT / "data/prices.json").write_text(json.dumps({"asOf": today, "region": REGION, "currency": "USD",
        "source": "PlatPrices", "g": dict(sorted(pg.items()))}, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    (OUT / "map.json").write_text(json.dumps(mp, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    (OUT / "discounts.json").write_text(json.dumps(log, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    fresh = sum(1 for v in pg.values() if v.get("t") == today)
    print(f"Prices for {len(pg)} of {len(wall)} wall games ({fresh} refreshed today), {USED['n']} requests used this run")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()
    probe() if a.probe else refresh()
