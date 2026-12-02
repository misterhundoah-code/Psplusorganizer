#!/usr/bin/env python3
"""PS Plus Premium game trials, from Sony's own game lists on playstation.com.

The game finder on playstation.com/ps-plus/games fills its sections from the same public lists that
fetch_regions.py reads for the Game Catalogue and Classics (/bin/imagic/gameslist?categoryList=...). The trials
section's list name isn't documented, so this first finds it: it reads the PS Plus games page for list names, then
tries the likely ones, and keeps whichever returns games.

  --probe   Writes data/trials-probe.json: which list names returned games, and the fields of a sample entry.
  (default) Reads the trials list (plus-trials-list, US store) and writes data/trials.json for the site and shop:
            {"asOf": "2026-12-02", "feed": "plus-trials-list", "games": [
               {"t": title, "id": wall id or null, "c": concept id, "p": ["PS5"], "g": ["ACTION"], "y": 2024,
                "u": store page, "img": "trials/<concept>.webp"}]}
            and saves each trial's cover (Sony's square key art, 256 px) to trials/<concept>.webp, once.

Runs in GitHub Actions (.github/workflows/trials.yml), which can reach playstation.com.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_art import S, load_games, norm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LOC = "en-us"
GUESSES = ["plus-game-trials-list", "plus-trials-list", "plus-gametrials-list", "game-trials-list", "plus-games-trials-list",
           "plus-time-limited-trials-list", "plus-game-trial-list", "plus-trial-list", "plus-premium-trials-list"]


def gameslist(feed):
    url = f"https://www.playstation.com/bin/imagic/gameslist?locale={LOC}&categoryList={feed}"
    try:
        r = S.get(url, timeout=40)
        if r.status_code != 200:
            return None, r.status_code
        data = r.json()
        games = [g for grp in (data if isinstance(data, list) else []) for g in grp.get("games", []) or []]
        return games, 200
    except Exception as e:
        return None, str(e)[:120]


def names_on_page():
    """List names mentioned anywhere on the PS Plus games page (they sit in data attributes and scripts)."""
    try:
        html = S.get(f"https://www.playstation.com/{LOC}/ps-plus/games/", timeout=40).text
    except Exception as e:
        print("Couldn't read the games page:", e)
        return [], ""
    found = set(re.findall(r"plus-[a-z0-9-]+-list", html)) | set(re.findall(r"categoryList[\"'=:\s]+([a-z0-9-]+)", html))
    near = ""
    m = re.search(r"(?is)trials.{0,1500}", html)
    if m:
        near = re.sub(r"\s+", " ", m.group(0))[:1500]
    return sorted(found), near


def find_feed():
    page, near = names_on_page()
    tried = {}
    for feed in [f for f in page if "trial" in f] + GUESSES + [f for f in page if "trial" not in f]:
        if feed in tried:
            continue
        games, st = gameslist(feed)
        tried[feed] = {"status": st, "games": len(games) if games is not None else None}
        print(f"{feed}: {tried[feed]}")
    return page, near, tried


FEED = "plus-trials-list"


def cover(concept, url):
    """Save Sony's square key art for a trial at 256 px, unless it's already there. Returns the site path or None."""
    from io import BytesIO
    from PIL import Image
    out = ROOT / "trials" / f"{concept}.webp"
    if out.exists():
        return f"trials/{concept}.webp"
    if not url:
        return None
    try:
        r = S.get(url, params={"w": 256}, timeout=40)
        r.raise_for_status()
        im = Image.open(BytesIO(r.content)).convert("RGB")
        w, h = im.size
        side = min(w, h)
        im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)).resize((256, 256), Image.LANCZOS)
        out.parent.mkdir(exist_ok=True)
        im.save(out, "WEBP", quality=78, method=6)
        return f"trials/{concept}.webp"
    except Exception as e:
        print(f"  cover for {concept}: {e}")
        return None


def main(probe):
    if probe:
        page, near, tried = find_feed()
        hits = {f: v for f, v in tried.items() if v["games"]}
        sample = {}
        for f in list(hits)[:3]:
            games, _ = gameslist(f)
            sample[f] = games[:2]
        out = {"asOf": date.today().isoformat(), "namesOnPage": page, "tried": tried, "sample": sample, "pageNearTrials": near}
        (ROOT / "data/trials-probe.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return
    games, st = gameslist(FEED)
    if not games:
        sys.exit(f"The trials list didn't load ({st}); leaving data/trials.json as it is.")
    wall_games = load_games()
    ids = json.loads((ROOT / "data/psn-ids.json").read_text(encoding="utf-8"))
    by_concept = dict(ids.get("c", {}))
    for g in wall_games:
        m = re.search(r"/concept/(\d+)", g.get("u") or "")
        if m:
            by_concept[m.group(1)] = g["id"]
    by_name = {norm(g["t"]): g["id"] for g in wall_games}
    rows, seen = [], set()
    for g in games:
        title = (g.get("name") or "").strip()
        c = str(g.get("conceptId") or "")
        if not title or not c or c in seen:
            continue
        seen.add(c)
        wid = by_concept.get(c) or by_name.get(norm(title))
        y = (g.get("releaseDate") or "")[:4]
        rows.append({"t": title, "id": wid, "c": c, "p": [d for d in ("PS4", "PS5") if d in (g.get("device") or [])],
                     "g": [x.replace("_", " ").title() for x in (g.get("genre") or [])][:3], "y": int(y) if y.isdigit() else None,
                     "u": g.get("conceptUrl") or f"https://store.playstation.com/en-us/concept/{c}",
                     "img": cover(c, g.get("imageUrl"))})
    rows.sort(key=lambda r: norm(r["t"]))
    (ROOT / "data/trials.json").write_text(json.dumps({"asOf": date.today().isoformat(), "feed": FEED, "region": LOC, "games": rows},
                                                       indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(rows)} trials, {sum(1 for r in rows if r['id'])} also on the wall, {sum(1 for r in rows if r['img'])} with covers")


if __name__ == "__main__":
    main("--probe" in sys.argv)
