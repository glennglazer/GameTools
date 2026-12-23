#!/usr/bin/env python3
"""dav_parse_enchantments.py
Parse raw enchantments JSON into 2 target JSON files:
  veilguard_object_enchantments.json
  veilguard_ability_enchantments.json

Object enchantment schema:
  enchantment  TEXT
  shop_rank    INTEGER
  pool         TEXT  (Rook | Companions)
  notes        TEXT nullable

Ability enchantment schema:
  ability_name   TEXT  (Universal for universal enchantments)
  enchantment_1  TEXT
  enchantment_2  TEXT nullable
  shop_rank      INTEGER  (shop rank for enchantment_1)
"""
import argparse
import json
import sys
from pathlib import Path

_SCRIPT_DIR  = Path(__file__).parent.resolve()
_DEFAULT_IN  = _SCRIPT_DIR / "enchantments_raw.json"
_DEFAULT_DIR = _SCRIPT_DIR


def parse_object_enchantments(raw: list[dict]) -> list[dict]:
    # Dedup by (enchantment, pool) — same enchantment may appear in multiple sections;
    # keep the first occurrence (lowest shop_rank after pre-sorting).
    pre_sorted = sorted(raw, key=lambda x: (x["pool"], x["shop_rank"], x["enchantment"]))
    seen: set[tuple] = set()
    result = []
    for item in pre_sorted:
        key = (item["enchantment"].strip(), item["pool"])
        if key in seen:
            continue
        seen.add(key)
        result.append({
            "enchantment": item["enchantment"].strip(),
            "shop_rank":   item["shop_rank"],
            "pool":        item["pool"],
            "notes":       item.get("notes"),
        })
    return result


def parse_ability_enchantments(raw: list[dict]) -> list[dict]:
    """
    Group by (ability_name) — per ability keep at most 2 enchantments,
    ordered by shop_rank ascending.
    Each output row: ability_name, enchantment_1, enchantment_2 (nullable), shop_rank.
    shop_rank = the rank for enchantment_1.
    """
    # Group entries by ability_name, preserving insertion order
    from collections import defaultdict
    groups: dict[str, list] = defaultdict(list)
    for entry in raw:
        groups[entry["ability_name"]].append(entry)

    result = []
    for ability_name, entries in groups.items():
        # Sort by shop_rank
        entries_sorted = sorted(entries, key=lambda e: e["shop_rank"])
        enc1 = entries_sorted[0]["enchantment"]
        enc2 = entries_sorted[1]["enchantment"] if len(entries_sorted) > 1 else None
        shop_rank = entries_sorted[0]["shop_rank"]
        result.append({
            "ability_name":   ability_name,
            "enchantment_1":  enc1,
            "enchantment_2":  enc2,
            "shop_rank":      shop_rank,
        })

    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Parse DAV enchantments raw JSON")
    ap.add_argument("input",   nargs="?", default=str(_DEFAULT_IN))
    ap.add_argument("out_dir", nargs="?", default=str(_DEFAULT_DIR))
    args = ap.parse_args()

    in_path = Path(args.input)
    out_dir = Path(args.out_dir)

    if not in_path.exists():
        print(f"ERROR: input not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    with open(in_path, encoding="utf-8") as fh:
        raw = json.load(fh)

    out_dir.mkdir(parents=True, exist_ok=True)

    obj_enc   = parse_object_enchantments(raw["object_enchantments"])
    ability_enc = parse_ability_enchantments(raw["ability_enchantments"])

    def _save(name: str, data: list) -> None:
        p = out_dir / name
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        print(f"  {len(data):4d} records → {p}")

    print("Parsing enchantments:")
    _save("veilguard_object_enchantments.json",  obj_enc)
    _save("veilguard_ability_enchantments.json", ability_enc)


if __name__ == "__main__":
    main()
