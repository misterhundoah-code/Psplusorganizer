#!/usr/bin/env python3
"""PS Plus Premium game trials, from Sony's own game lists on playstation.com.

The game finder on playstation.com/ps-plus/games fills its sections from the same public lists that
fetch_regions.py reads for the Game Catalogue and Classics (/bin/imagic/gameslist?categoryList=...). The trials
section's list name isn't documented, so this first finds it: it reads the PS Plus games page for list names, then
tries the likely ones, and keeps whichever returns games.

  --probe   Writes data/trials-probe.json: which list names returned games, and the fields of a sample entry.
  (default) Writes data/trials.json for the site and the shop:
            {"asOf": "2026-12-01", "feed": "<list name>", "games": [
               {"t": title, "id": wall id or null, "c": concept id, "p": ["PS5"], "img": cover url, "h": trial hours or null}]}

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


def entry(g, wall):
    title = (g.get("name") or g.get("title") or "").strip()
    concept = str(g.get("conceptId") or g.get("id") or "")
    img = ""
    for k in ("imageUrl", "image", "boxArt", "coverImage"):
        v = g.get(k)
        if isinstance(v, str) and v.startswith("http"):
            img = v
            break
    plats = sorted({p for p in re.findall(r"PS[45]", json.dumps(g.get("device") or g.get("platforms") or ""))})
    hours = None
    m = re.search(r"(\d+)\s*(?:hours?|hrs?)", json.dumps(g), re.I)
    if m:
        hours = int(m.group(1))
    wid = wall.get(norm(title))
    return {"t": title, "id": wid, "c": concept or None, "p": plats, "img": img or None, "h": hours}


def main(probe):
    page, near, tried = find_feed()
    hits = {f: v for f, v in tried.items() if v["games"]}
    if probe:
        sample = {}
        for f in list(hits)[:3]:
            games, _ = gameslist(f)
            sample[f] = games[:2]
        out = {"asOf": date.today().isoformat(), "namesOnPage": page, "tried": tried, "sample": sample, "pageNearTrials": near}
        (ROOT / "data/trials-probe.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return
    feed = next((f for f in hits if "trial" in f), None)
    if not feed:
        sys.exit("No trials list found; leaving data/trials.json as it is.")
    games, _ = gameslist(feed)
    wall = {norm(g["t"]): g["id"] for g in load_games()}
    rows = [entry(g, wall) for g in games]
    rows = [r for r in rows if r["t"]]
    (ROOT / "data/trials.json").write_text(json.dumps({"asOf": date.today().isoformat(), "feed": feed, "games": rows},
                                                       indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(rows)} trials from {feed}")


if __name__ == "__main__":
    main("--probe" in sys.argv)
