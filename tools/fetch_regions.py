#!/usr/bin/env python3
"""Work out which Game Catalogue and Classics games each country gets.

Runs in GitHub Actions (see .github/workflows/regions.yml), which can reach Sony's
servers. For every store region the site offers, it downloads Sony's own PS Plus
lists (the ones behind the game finder on playstation.com), matches each entry to
a game in data/games.json, and writes data/regions.json:

  {
    "asOf": "2026-11-20",
    "regions": {
      "pt-br": {"cat": [ids in the Game Catalogue], "cl": [ids in the Classics],
                "stream": false,      # top tier is Deluxe: no cloud streaming, so no PS3 games
                "from": "es-ar",      # Sony has no list for Brazil; this region's list stands in
                "extra": [entries for games the site doesn't list yet]},
      ...
    }
  }

It also writes each region's official age ratings, taken from the same lists, to
data/ratings/<region>.json (see rating_entry for the format).

A region whose lists can't be downloaded is left out, and the site then shows
the full list for it. Sony doesn't publish its PS3 streaming list, so the only
thing recorded about PS3 streaming is whether the region has it at all: regions
whose top tier is Deluxe rather than Premium have no cloud streaming.
"""
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_art import S, concept_of, load_games, norm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FEEDS = {"cat": "plus-games-list", "cl": "plus-classics-list"}
# Regions Sony publishes no list for, and the region whose list is used instead.
STAND_IN = {"pt-br": "es-ar"}


def site_regions():
    """The region codes offered in the site's region menu, so the two never drift apart."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    line = re.search(r"const REGIONS=\[(.*?)\];", html).group(1)
    return re.findall(r'\["([a-z]{2}-[a-z]{2})"', line)


def fetch(loc, feed):
    url = f"https://www.playstation.com/bin/imagic/gameslist?locale={loc}&categoryList={feed}"
    for attempt in range(3):
        try:
            r = S.get(url, timeout=40)
            r.raise_for_status()
            data = r.json()
            return [g for grp in (data if isinstance(data, list) else []) for g in grp.get("games", []) or []]
        except Exception as e:
            print(f"  {loc}/{feed}: attempt {attempt + 1} failed: {e}")
            time.sleep(3)
    return None


def top_tier(loc):
    """'deluxe' or 'premium', read from the region's PS Plus page. Returns None if unsure."""
    try:
        r = S.get(f"https://www.playstation.com/{loc}/ps-plus/", timeout=40)
        r.raise_for_status()
        html = r.text
    except Exception as e:
        print(f"  {loc}: couldn't read the PS Plus page: {e}")
        return None
    # Japanese and Korean pages write the tier names in their own scripts.
    deluxe = len(re.findall(r"(?:PlayStation|PS)\s*Plus\s+(?:Deluxe|デラックス|디럭스)", html))
    premium = len(re.findall(r"(?:PlayStation|PS)\s*Plus\s+(?:Premium|プレミアム|프리미엄)", html))
    print(f"  {loc}: page mentions Deluxe {deluxe}x, Premium {premium}x")
    if deluxe > premium:
        return "deluxe"
    if premium > deluxe:
        return "premium"
    return None


# Minimum age for ratings whose name carries no number.
NAMED_AGES = {
    "ESRB_EARLY_CHILDHOOD": 3, "ESRB_EVERYONE": 6, "ESRB_EVERYONE_10": 10, "ESRB_E_10_T": 13,
    "ESRB_TEEN": 13, "ESRB_MATURE": 17, "ESRB_MATURE_17": 17, "ESRB_ADULTS_ONLY": 18,
    "CERO_A": 0, "CERO_B": 12, "CERO_C": 15, "CERO_D": 17, "CERO_Z": 18,
    "ACB_G": 0, "ACB_PG": 8, "ACB_M": 15, "ACB_MA15": 15, "ACB_MA_15": 15, "ACB_R18": 18, "ACB_R_18": 18,
    "CLASSIND_L": 0, "GRAC_ALL": 0, "OFLC_G": 0, "OFLC_PG": 8, "OFLC_M": 16,
    "OFLCAU_PG": 8, "OFLCAU_M": 15, "OFLCNZ_PG": 8, "OFLCNZ_M": 16,
    "SKOREA_M": 19,          # Sony shows it as "GRAC 19+"
    "USK_RESTRICTED": 18,    # "keine Jugendfreigabe"
}
# Badge text where Sony's own wording is long or unclear.
LABELS = {"USK_RESTRICTED": "USK 18", "USK_EVERYONE": "USK 0", "SKOREA_M": "GRAC 19+",
          "SKOREA_ALL": "GRAC All", "SKOREA_12": "GRAC 12+", "SKOREA_15": "GRAC 15+"}
ESRB_SHORT = {6: "E", 10: "E10+", 13: "T", 17: "M", 18: "AO", 3: "EC"}
UNKNOWN_RATINGS = set()


def rating_age(name):
    """Minimum age for a Sony rating name such as ESRB_TEEN, PEGI_16 or CLASSIND_14. None if unclear."""
    n = (name or "").upper()
    if not n or "PENDING" in n or n.endswith("_RP") or "NOT_RATED" in n:
        return None
    if n in NAMED_AGES:
        return NAMED_AGES[n]
    m = re.search(r"(\d{1,2})(?!.*\d)", n)
    if m and 0 <= int(m.group(1)) <= 21:
        return int(m.group(1))
    if re.search(r"_(ALL|L|G|E|EVERYONE)$", n):
        return 0
    UNKNOWN_RATINGS.add(n)
    return None


def rating_entry(e):
    """[label, minimum age or null, full name, [content descriptors]] from a feed entry, or None.
    The label is short enough for a badge (E10+, PEGI 16, CERO C); the full name and the descriptors
    are Sony's own wording in the region's language."""
    a = e.get("ageRating") or {}
    name = (a.get("name") or "").upper()
    if not name:
        return None
    if re.search(r"PENDING|REVIEW|NOT_RATED|_RP$", name):
        return None                      # not rated yet: show nothing rather than "pending"
    age = rating_age(name)
    auth = (a.get("authority") or name.split("_")[0]).upper()
    full = (a.get("description") or "").strip()
    if auth == "ESRB" and age in ESRB_SHORT:
        label = ESRB_SHORT[age]
    elif name in LABELS:
        label = LABELS[name]
    elif full and len(full) <= 12:
        label = full                     # "PEGI 16", "IARC 12+", "GRAC 15+", "ACB MA 15+"
    else:
        tail = name[len(auth) + 1:] if name.startswith(auth + "_") else name
        label = f"{auth} {tail.replace('_', ' ')}".strip()
        if len(label) > 14:
            label = full[:14] or label[:14]
    descs = [d.get("description") for d in (a.get("descriptors") or []) + (a.get("interactiveElements") or [])
             if isinstance(d, dict) and d.get("description")]
    return [label, age, full or label, descs[:12]]


def platforms(g):
    dev = g.get("device") or []
    if isinstance(dev, str):
        dev = [dev]
    out = []
    for d in dev:
        d = str(d).upper().replace(" ", "")
        for p in ("PS5", "PS4", "PS3", "PS2", "PS1", "PSP", "PSVR2", "PSVR"):
            if p in d and p not in out:
                out.append(p)
    return out


def main():
    games = load_games()
    links = json.loads((ROOT / "data/links.json").read_text(encoding="utf-8")) if (ROOT / "data/links.json").exists() else {}
    by_cid, by_title = {}, {}
    for g in games:
        for cid in (concept_of(g), links.get(g["id"])):
            if cid and re.fullmatch(r"\d+", str(cid)):
                by_cid.setdefault(str(cid), []).append(g)
        by_title.setdefault(norm(g["t"]), []).append(g)

    def match(entry, kind):
        """Find the site's game for a feed entry, preferring one already flagged for this list."""
        # 1. Exact title. Editions of one game often share a store id (Death Stranding and its
        #    Director's Cut, Uncharted 4 and The Lost Legacy), so the title comes first.
        names = [n for n in (entry.get("nameEn"), entry.get("name")) if n]
        cands = next((by_title[norm(n)] for n in names if norm(n) in by_title), [])
        flag = (lambda x: x.get("cat")) if kind == "cat" else (lambda x: x.get("cl") and x.get("sys") != "PS3")
        # A Classic can share its title with a newer game (Ratchet & Clank, the PS2 original, and the 2016
        # remake). If no game with that title is in this list but the store id points to one that is, use it.
        if cands and not any(flag(c) for c in cands):
            by_id = [c for c in by_cid.get(str(entry.get("conceptId") or ""), []) if flag(c)]
            if by_id:
                cands = by_id
        # 2. Store id.
        if not cands:
            cands = by_cid.get(str(entry.get("conceptId") or ""), [])
        # 3. Sony's name starts with the site's title ("Cricket 26 - The Official Game of the Ashes").
        if not cands:
            for n in map(norm, names):
                hits = [t for t in by_title if len(t) >= 8 and n.startswith(t)]
                if hits:
                    cands = by_title[max(hits, key=len)]
                    break
        if not cands:
            return None
        best = [c for c in cands if flag(c)] or cands
        return best[0]["id"]

    out = {"asOf": date.today().isoformat(), "regions": {}}
    psn_ids = {}
    (ROOT / "data/ratings").mkdir(exist_ok=True)
    for loc in site_regions():
        reg, ok = {"cat": [], "cl": [], "extra": []}, True
        ratings, auths = {}, {}
        src = STAND_IN.get(loc, loc)
        if src != loc:
            reg["from"] = src
        tier = top_tier(loc)
        if tier:
            reg["stream"] = tier == "premium"
        for kind, feed in FEEDS.items():
            entries = fetch(src, feed)
            if entries is None:
                ok = False
                break
            seen = set()
            for e in entries:
                gid = match(e, kind)
                if gid:
                    # Sony's ids for the game, so a PlayStation library import can match by id, not just by name.
                    if e.get("conceptId"):
                        psn_ids.setdefault("c", {})[str(e["conceptId"])] = gid
                    tid = re.search(r"-((?:CUSA|PPSA|NPUA|NPUB|NPEA|NPEB|BCUS|BLUS|BCES|BLES|PCSA|PCSE)\d{5})_", e.get("productId") or "")
                    if tid:
                        psn_ids.setdefault("t", {})[tid.group(1)] = gid
                if gid and gid not in ratings:
                    r = rating_entry(e)
                    if r:
                        ratings[gid] = r
                        a = ((e.get("ageRating") or {}).get("authority") or "").upper()
                        auths[a] = auths.get(a, 0) + 1
                if gid:
                    if gid not in seen:
                        seen.add(gid)
                        reg[kind].append(gid)
                else:
                    reg["extra"].append({
                        "t": e.get("nameEn") or e.get("name") or "",
                        "name": e.get("name") or "",
                        "cid": str(e.get("conceptId") or ""),
                        "p": platforms(e),
                        "list": kind,
                    })
            time.sleep(0.4)
        if not ok or not (reg["cat"] or reg["cl"]):
            print(f"{loc}: skipped (lists unavailable)")
            continue
        reg["cat"].sort()
        reg["cl"].sort()
        out["regions"][loc] = reg
        auth = max(auths, key=auths.get) if auths else ""
        (ROOT / f"data/ratings/{loc}.json").write_text(json.dumps(
            {"asOf": out["asOf"], "auth": auth, "games": dict(sorted(ratings.items()))},
            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{loc}: {len(reg['cat'])} catalogue, {len(reg['cl'])} classics matched; {len(reg['extra'])} not on the site; "
              f"{len(ratings)} rated ({auths})")

    if not out["regions"]:
        sys.exit("No region lists could be downloaded; leaving data/regions.json alone.")
    (ROOT / "data/regions.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if psn_ids:
        (ROOT / "data/psn-ids.json").write_text(json.dumps({k: dict(sorted(v.items())) for k, v in psn_ids.items()},
                                                           separators=(",", ":")), encoding="utf-8")
        print(f"Sony ids: {len(psn_ids.get('c', {}))} concepts, {len(psn_ids.get('t', {}))} title ids")
    if UNKNOWN_RATINGS:
        print("Ratings with no known minimum age (add them to NAMED_AGES):", sorted(UNKNOWN_RATINGS))


if __name__ == "__main__":
    main()
