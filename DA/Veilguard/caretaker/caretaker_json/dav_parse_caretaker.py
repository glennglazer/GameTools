#!/usr/bin/env python3
"""dav_parse_caretaker.py
Parse raw caretaker JSON into 3 target JSON files:
  veilguard_caretaker_ranks.json
  veilguard_mementos.json
  veilguard_materials.json

The Materials table Merchants JSON is built from the raw merchant text
embedded in each material entry:

  Merchants: {MerchantName: [[exchange_material, exchange_amount, received_amount], ...]}
"""
import argparse
import json
import re
import sys
from pathlib import Path

_SCRIPT_DIR  = Path(__file__).parent.resolve()
_DEFAULT_IN  = _SCRIPT_DIR / "caretaker_raw.json"
_DEFAULT_DIR = _SCRIPT_DIR


# ── Caretaker ranks ───────────────────────────────────────────────────────────

def parse_caretaker_ranks(raw: list[dict]) -> list[dict]:
    return [{"rank": r["rank"], "caretaker_power_needed": r["caretaker_power_needed"]}
            for r in raw]


# ── Mementos ─────────────────────────────────────────────────────────────────

def parse_mementos(raw: list[dict]) -> list[dict]:
    return [{"name": m["name"], "location": m["location"], "power": m["power"]}
            for m in raw]


# ── Materials / merchant exchanges ───────────────────────────────────────────

_CURRENCY_RE = re.compile(
    r'\{\{DATVCurrency\|type=([^|]+)\|(\d+)\}\}', re.IGNORECASE
)
_MERCHANT_LINE_RE = re.compile(
    r'\*\s*\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*[-–]\s*(.*)'
)


def _parse_exchanges(line_rest: str) -> list[list]:
    """
    Parse merchant exchange expressions like:
      "70 for {{DATVCurrency|type=heartwood|10}}"
      "3 for {{DATVCurrency|type=Fade-Touched Ore|5}}, 3 for ..."
    Returns list of [exchange_material, exchange_amount, received_amount]
    """
    exchanges = []
    # Split on comma-separated exchange offers
    parts = re.split(r',\s*', line_rest)
    for part in parts:
        m = re.match(r'(\d+)\s+for\s+' + _CURRENCY_RE.pattern, part.strip(), re.IGNORECASE)
        if m:
            received_amount  = int(m.group(1))
            exchange_material = m.group(2).strip()
            exchange_amount  = int(m.group(3))
            exchanges.append([exchange_material, exchange_amount, received_amount])
    return exchanges


def _parse_merchants_json(merchants_text: str) -> dict:
    """Convert raw merchants text to Merchants JSON for one material."""
    result: dict[str, list] = {}
    for line in merchants_text.splitlines():
        m = _MERCHANT_LINE_RE.match(line.strip())
        if not m:
            continue
        merchant_name = m.group(1).strip()
        rest = m.group(2).strip()
        exchanges = _parse_exchanges(rest)
        if exchanges:
            if merchant_name in result:
                result[merchant_name].extend(exchanges)
            else:
                result[merchant_name] = exchanges
    return result


def parse_materials(raw: list[dict]) -> list[dict]:
    materials = []
    for item in raw:
        merchants_json = _parse_merchants_json(item.get("merchants_text", ""))
        materials.append({
            "material":  item["material"],
            "rarity":    item["rarity"],
            "merchants": merchants_json,
        })
    return materials


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(description="Parse DAV caretaker raw JSON")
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

    ranks = parse_caretaker_ranks(raw["caretaker_ranks"])
    mementos = parse_mementos(raw["mementos"])
    materials = parse_materials(raw["materials"])

    def _save(name: str, data: list) -> None:
        p = out_dir / name
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        print(f"  {len(data):4d} records → {p}")

    print("Parsing caretaker data:")
    _save("veilguard_caretaker_ranks.json", ranks)
    _save("veilguard_mementos.json", mementos)
    _save("veilguard_materials.json", materials)


if __name__ == "__main__":
    main()
