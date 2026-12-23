#!/usr/bin/env python3
"""dav_scrape_runes.py
Scrapes the Dragon Age: The Veilguard runes table from the wiki.

The Runes_(The_Veilguard) page uses DPL (Dynamic Page Lists) so the
wikitext only contains the template — the actual data is in the rendered
HTML. This script fetches the rendered HTML via the MediaWiki parse API
and extracts the table rows.

Output: runes_raw.json — list of dicts with keys:
  name, active_ability, passive_ability, location
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

_API = "https://dragonage.fandom.com/api.php"
_UA  = "GameTools-Scraper/1.0 (https://github.com/glennglazer/GameTools)"
_SCRIPT_DIR = Path(__file__).parent.resolve()
_DEFAULT_OUT = _SCRIPT_DIR.parent / "runes_json" / "runes_raw.json"


def _fetch(params: dict) -> str:
    qs = urllib.parse.urlencode(params)
    url = f"{_API}?{qs}"
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


import urllib.parse


def _strip_html(html: str) -> str:
    """Remove all HTML tags and decode simple entities."""
    text = re.sub(r"<[^>]+>", "", html)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", text).strip()


def scrape_runes() -> list[dict]:
    params = {
        "action": "parse",
        "page": "Runes_(The_Veilguard)",
        "prop": "text",
        "format": "json",
    }
    raw = _fetch(params)
    data = json.loads(raw)
    html = data["parse"]["text"]["*"]

    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.DOTALL)

    runes = []
    for row in rows:
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.DOTALL)
        if len(cells) < 4:
            continue
        cols = [_strip_html(c) for c in cells]
        # Skip header rows
        if cols[0].lower() in ("image", "name"):
            continue
        name           = cols[1] if len(cols) > 1 else cols[0]
        active_ability = cols[2] if len(cols) > 2 else ""
        passive_ability= cols[3] if len(cols) > 3 else ""
        location       = cols[4] if len(cols) > 4 else ""
        # If 4 columns (no image column in some rows)
        if len(cols) == 4:
            name            = cols[0]
            active_ability  = cols[1]
            passive_ability = cols[2]
            location        = cols[3]
        runes.append({
            "name":            name,
            "active_ability":  active_ability,
            "passive_ability": passive_ability,
            "location":        location,
        })
    return runes


def main() -> None:
    ap = argparse.ArgumentParser(description="Scrape DAV runes table from wiki")
    ap.add_argument("output", nargs="?", default=str(_DEFAULT_OUT))
    args = ap.parse_args()

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    runes = scrape_runes()
    if not runes:
        print("ERROR: no runes found", file=sys.stderr)
        sys.exit(1)

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(runes, fh, ensure_ascii=False, indent=2)
    print(f"Scraped {len(runes)} runes → {out}")


if __name__ == "__main__":
    main()
