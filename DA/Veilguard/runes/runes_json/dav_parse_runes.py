#!/usr/bin/env python3
"""dav_parse_runes.py
Parse raw runes JSON into the target schema for veilguard_runes.

Input:  runes_raw.json  (from dav_scrape_runes.py)
Output: veilguard_runes.json

Schema:
  name            TEXT NOT NULL
  active_ability  TEXT NOT NULL
  passive_ability TEXT NOT NULL
  location        TEXT NOT NULL
"""
import argparse
import json
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).parent.resolve()
_DEFAULT_IN  = _SCRIPT_DIR / "runes_raw.json"
_DEFAULT_OUT = _SCRIPT_DIR / "veilguard_runes.json"


def parse_runes(raw: list[dict]) -> list[dict]:
    seen: set[str] = set()
    runes = []
    for item in raw:
        name = item.get("name", "").strip()
        if not name:
            continue
        name_lower = name.lower()
        if name_lower in seen:
            continue
        seen.add(name_lower)
        active   = item.get("active_ability", "").strip()
        passive  = item.get("passive_ability", "").strip()
        location = item.get("location", "").strip()
        runes.append({
            "name":            name,
            "active_ability":  active,
            "passive_ability": passive,
            "location":        location,
        })
    return sorted(runes, key=lambda r: r["name"])


def main() -> None:
    ap = argparse.ArgumentParser(description="Parse DAV runes raw JSON")
    ap.add_argument("input",  nargs="?", default=str(_DEFAULT_IN))
    ap.add_argument("output", nargs="?", default=str(_DEFAULT_OUT))
    args = ap.parse_args()

    in_path  = Path(args.input)
    out_path = Path(args.output)

    if not in_path.exists():
        print(f"ERROR: input not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    with open(in_path, encoding="utf-8") as fh:
        raw = json.load(fh)

    runes = parse_runes(raw)
    if not runes:
        print("ERROR: no runes parsed", file=sys.stderr)
        sys.exit(1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(runes, fh, ensure_ascii=False, indent=2)

    print(f"Parsed {len(runes)} runes → {out_path}")


if __name__ == "__main__":
    main()
