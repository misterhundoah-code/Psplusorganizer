"""PlayStation Store prices from the PlatPrices API v2 (https://platprices.com/api/v2/docs).

The key comes from the PLATPRICES_KEY environment variable (a GitHub secret) and is sent in the X-API-Key
header. It is never written to any file.

PlatPrices' condition: wherever their data appears on the site, show a visible "Price via PlatPrices" link to
platprices.com next to each game.

The free plan allows 1,000 requests a month (250 a day, 30 a minute), lists of 25 rows per request, 500 rows deep
into any one list, and 2 store regions. /account, /account/usage, /account/regions and /status are free.

Modes:
  --probe   Free account check, sets the regions to US and CA, then spends about 4 requests trying out the
            lookups we'd rely on. Writes data/platprices/probe.json so the results can be read without the key.
"""
import argparse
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()
    if a.probe:
        probe()
    else:
        sys.exit("Only --probe so far.")
