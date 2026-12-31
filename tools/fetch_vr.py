#!/usr/bin/env python3
"""Which games on the wall support PlayStation VR or PlayStation VR2.

Runs in GitHub Actions (see .github/workflows/vr.yml). Reads Wikipedia's "List of PlayStation VR games" and
"List of PlayStation VR2 games" (CC BY-SA 4.0), matches the titles to data/games.json, and writes data/vr.json:

  {"asOf": "2026-12-04", "sources": [...], "games": {"resident-evil-village": {"v": ["PSVR2"], "both": true}, ...},
   "unmatched": {"PSVR": 480, "PSVR2": 400}}

"v" lists the headsets a game supports. "both" is set when the PS VR2 list marks the game (with a double dagger)
as having VR and non-VR modes, so it's also playable on a TV; the PS VR list doesn't mark that, so for PS VR
games it's unknown. Games the lists don't mention are left out, which means "not listed", not "no VR".
"""
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

import mwparserfromhell as mw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_art import S, load_games, norm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PAGES = {"PSVR": "List_of_PlayStation_VR_games", "PSVR2": "List_of_PlayStation_VR2_games"}
# Wikimedia asks automated clients to identify themselves (https://meta.wikimedia.org/wiki/User-Agent_policy).
WIKI_UA = "WallOfPSPlus/1.0 (https://wallofpsplus.com/about; weekly VR list update) python-requests"
# Wikipedia's title -> the wall's title, where they differ by more than punctuation
ALIASES = {
    "Tetris Effect": "Tetris Effect: Connected",
}
# Edition words are stripped so "X: Deluxe Edition" finds "X". VR is deliberately NOT stripped: a Wikipedia row like
# "Among Us VR" or "DOOM 3: VR Edition" is a separate VR release, not VR support in the flat game on the wall.
EDITION = re.compile(r"(crossgen|digitaldeluxe|deluxe|standard|complete|definitive|ultimate|gold|goty|gameoftheyear|ps4andps5)?edition$")
# Rows that match a wall title but aren't VR support in that game (The Last Guardian only had a VR demo).
NOT_VR = {"thelastguardian"}
# Rows to print in the log when they don't match, so a wrong drop is easy to spot.
WATCH = ("wipeout", "werewolves", "stardrone", "doom")


def wikitext(page):
    for attempt in range(3):
        r = S.get("https://en.wikipedia.org/w/api.php", params={
            "action": "parse", "page": page, "prop": "wikitext", "format": "json", "formatversion": "2", "maxlag": "5"},
            headers={"User-Agent": WIKI_UA, "Api-User-Agent": WIKI_UA}, timeout=60)
        if r.status_code in (429, 503) and attempt < 2:
            wait = int(r.headers.get("Retry-After") or 30 * (attempt + 1))
            print(f"Wikipedia said {r.status_code}; waiting {wait}s")
            time.sleep(min(wait, 120))
            continue
        r.raise_for_status()
        return r.json()["parse"]["wikitext"]


def visible(raw):
    """The cell as a reader sees it: link labels kept, refs and icon templates dropped, sort templates unwrapped."""
    raw = re.sub(r"<ref.*?(</ref>|/>)", "", raw, flags=re.S)
    code = mw.parse(raw)
    for tpl in code.filter_templates(recursive=False):
        name = str(tpl.name).strip().lower()
        keep = ""
        if name in ("sort", "sortname", "nowrap", "nobold", "small", "lang", "vgrelease", "abbr") and tpl.params:
            pos = [p for p in tpl.params if not p.showkey]
            keep = str(pos[-1].value) if pos and name not in ("sortname",) else " ".join(str(p.value) for p in pos[:2])
        try:
            code.replace(tpl, keep)
        except ValueError:
            pass
    t = code.strip_code()
    return re.sub(r"\s+", " ", re.sub(r"[‡†*§]", "", t)).strip()


def titles(text):
    """(visible title, link label, has a double dagger, raw cell) for the first cell of every data row."""
    out = []
    for table in (t for t in mw.parse(text).filter_tags() if t.tag == "table"):
        for tr in table.contents.filter_tags(recursive=False):
            if tr.tag != "tr":
                continue
            cells = [c for c in tr.contents.filter_tags(recursive=False) if c.tag in ("td", "th")]
            if not cells or all(c.tag == "th" for c in cells) and len(cells) > 2:
                continue
            raw = str(cells[0].contents)
            both = "‡" in raw or "{{double dagger" in raw.lower() or "&Dagger;" in raw
            m = re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", re.sub(r"<ref.*?(</ref>|/>)", "", raw, flags=re.S))
            link = re.sub(r"''+", "", (m.group(2) or m.group(1))).strip() if m else ""
            t = visible(raw)
            if t and len(t) < 120:
                out.append((t, link, both, raw.strip()))
    return out


def main():
    games = load_games()
    by_title = {}
    for g in games:
        # PS1 to PS3 versions can't run in a headset, whatever a newer game of the same name does: the wall's
        # Resident Evil 4 is the PS3 one, and the PS VR2 mode belongs to the 2023 remake.
        if re.match(r"PS([123P]\b|one|P)", str(g.get("sys") or "")) or g.get("s3"):
            continue
        by_title.setdefault(norm(g["t"]), []).append(g["id"])
        bare = EDITION.sub("", norm(g["t"]))
        if bare and bare != norm(g["t"]):
            by_title.setdefault(bare, []).append(g["id"])

    out, unmatched, sources = {}, {}, []
    for vr, page in PAGES.items():
        rows = titles(wikitext(page))
        if len(rows) < 100:
            sys.exit(f"Only {len(rows)} rows read from {page}; the layout may have changed. Leaving data/vr.json alone.")
        sources.append("https://en.wikipedia.org/wiki/" + page)
        missed = 0
        for t, link, both, raw in rows:
            ids = None
            for cand in dict.fromkeys([t, link]):
                if not cand:
                    continue
                k = norm(ALIASES.get(cand, cand))
                ids = by_title.get(k) or by_title.get(EDITION.sub("", k))
                if ids:
                    break
            k = norm(ALIASES.get(t, t))
            # A visible title ending in VR is a separate VR release unless the wall has that exact title.
            if ids and ((re.search(r"vr(edition)?$|vrdemo$|vrexperience$", k) and k not in by_title) or k in NOT_VR):
                print(f"  skipped {vr} row {t!r} (separate VR release or demo); raw: {raw[:160]!r}")
                ids = None
            if not ids:
                missed += 1
                if any(w in k for w in WATCH):
                    print(f"  unmatched {vr} row {t!r}; link {link!r}; raw: {raw[:160]!r}")
                continue
            for gid in ids:
                e = out.setdefault(gid, {"v": []})
                if vr not in e["v"]:
                    e["v"].append(vr)
                if both and vr == "PSVR2":
                    e["both"] = True
        unmatched[vr] = missed
        print(f"{vr}: {len(rows)} rows, {len(rows) - missed} matched to the wall")
    for e in out.values():
        e["v"].sort()
    if len(out) < 10:
        sys.exit(f"Only {len(out)} matches; something is wrong. Leaving data/vr.json alone.")
    (ROOT / "data/vr.json").write_text(json.dumps(
        {"asOf": date.today().isoformat(), "sources": sources, "games": dict(sorted(out.items())), "unmatched": unmatched},
        ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    names = {g["id"]: g["t"] for g in games}
    print(f"{len(out)} wall games with VR support:")
    for gid, e in sorted(out.items()):
        print(f"  {names.get(gid, gid)}: {', '.join(e['v'])}{' (also without VR)' if e.get('both') else ''}")


if __name__ == "__main__":
    main()
