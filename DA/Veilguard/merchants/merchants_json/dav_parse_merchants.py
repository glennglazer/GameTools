#!/usr/bin/env python3
"""dav_parse_merchants.py
Parse raw merchants JSON into 3 target JSON files:
  veilguard_merchants.json
  veilguard_merchant_shop_ranks.json
  veilguard_merchant_inventory.json
"""
import argparse
import json
import sys
from pathlib import Path

_SCRIPT_DIR  = Path(__file__).parent.resolve()
_DEFAULT_IN  = _SCRIPT_DIR / "merchants_raw.json"
_DEFAULT_DIR = _SCRIPT_DIR


def parse_merchants(raw: list[dict]) -> list[dict]:
    return [
        {
            "name":         r["name"],
            "region":       r.get("region", ""),
            "location":     r.get("location", ""),
            "prerequisite": r.get("prerequisite", ""),
        }
        for r in raw
        if r.get("name")
    ]


def parse_shop_ranks(raw: list[dict]) -> list[dict]:
    return [
        {
            "merchant_name":     r["merchant_name"],
            "faction":           r["faction"],
            "shop_rank":         r["shop_rank"],
            "allied_strength":   r["allied_strength"],
            "gold_cost":         r["gold_cost"],
            "primary_material":  r["primary_material"],
            "secondary_material": r.get("secondary_material"),
            "rare_material":     r.get("rare_material"),
        }
        for r in raw
    ]


def parse_inventory(raw: list[dict]) -> list[dict]:
    return [
        {
            "merchant_name":   r["merchant_name"],
            "name":            r["name"],
            "category":        r.get("category", ""),
            "type":            r.get("type", ""),
            "amount_1":        r.get("amount_1"),
            "currency_type_1": r.get("currency_type_1"),
            "amount_2":        r.get("amount_2"),
            "currency_type_2": r.get("currency_type_2"),
        }
        for r in raw
        if r.get("name") and r.get("amount_1") is not None
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description="Parse DAV merchants raw JSON")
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

    merchants  = parse_merchants(raw["merchants"])
    shop_ranks = parse_shop_ranks(raw["shop_ranks"])
    inventory  = parse_inventory(raw["inventory"])

    def _save(name: str, data: list) -> None:
        p = out_dir / name
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        print(f"  {len(data):4d} records → {p}")

    print("Parsing merchants:")
    _save("veilguard_merchants.json",              merchants)
    _save("veilguard_merchant_shop_ranks.json",    shop_ranks)
    _save("veilguard_merchant_inventory.json",     inventory)


if __name__ == "__main__":
    main()
