#!/usr/bin/env python3
"""dav_parse_items.py
Parse raw items JSON (weapons, armor, accessories) into 3 target JSON files:
  veilguard_weapons.json
  veilguard_armor.json
  veilguard_accessories.json
"""
import argparse
import json
import sys
from pathlib import Path

_SCRIPT_DIR  = Path(__file__).parent.resolve()
_DEFAULT_IN  = _SCRIPT_DIR / "items_raw.json"
_DEFAULT_DIR = _SCRIPT_DIR

_VALID_OWNERS   = {"Rook", "Davrin", "Taash", "Lace", "Lucanis", "Bellara", "Emmrich", "Neve"}
_VALID_RARITIES = {"Common", "Uncommon", "Rare", "Epic", "Legendary", "Unique"}
_VALID_ACC_TYPES = {"Amulet", "Belt", "Ring", "Keepsake", "Trinket"}
_VALID_ARMOR_TYPES = {"Light", "Medium", "Heavy"}


def _validate_owner(owner: str, name: str) -> str:
    if owner not in _VALID_OWNERS:
        print(f"WARNING: unexpected owner '{owner}' for '{name}', defaulting to Rook", file=sys.stderr)
        return "Rook"
    return owner


def _validate_rarity(rarity: str, name: str) -> str:
    if rarity not in _VALID_RARITIES:
        print(f"WARNING: unexpected rarity '{rarity}' for '{name}', defaulting to Common", file=sys.stderr)
        return "Common"
    return rarity


def _disambiguate_name(name: str, wiki_page: str) -> str:
    """Use wiki page title when it has a disambiguation suffix the item name lacks."""
    if wiki_page and wiki_page.lower().startswith(name.lower()) and len(wiki_page) > len(name):
        return wiki_page
    return name


def parse_weapons(raw: list[dict]) -> list[dict]:
    from collections import Counter
    # Disambiguate items whose base name appears multiple times in the raw data.
    # Wiki uses "(broadsword)", "(rogue)" etc. for genuinely different items;
    # "(The Veilguard)" and "(weapon)" are namespace suffixes, not game-relevant.
    name_counts: Counter = Counter(r.get("name", "").strip() for r in raw if r.get("name", "").strip())

    seen: set[str] = set()
    result = []
    for r in raw:
        name = r.get("name", "").strip()
        if not name:
            continue
        wiki_page = r.get("wiki_page", "").strip()
        owner = _validate_owner(r.get("owner", "Rook"), name)
        item_type = r.get("type", "")
        stored_name = _disambiguate_name(name, wiki_page) if name_counts[name] > 1 else name
        if stored_name in seen:
            continue
        seen.add(stored_name)
        result.append({
            "name":              stored_name,
            "type":              item_type,
            "owner":             owner,
            "unique":            bool(r.get("unique", False)),
            "base_rarity":       _validate_rarity(r.get("base_rarity", "Common"), name),
            "damage_start":      r.get("damage_start"),
            "damage_per_rarity": r.get("damage_per_rarity"),
            "damage_per_level":  r.get("damage_per_level"),
            "maximum_damage":    r.get("maximum_damage"),
            "stagger_start":     r.get("stagger_start"),
            "stagger_per_rarity": r.get("stagger_per_rarity"),
            "stagger_per_level": r.get("stagger_per_level"),
            "maximum_stagger":   r.get("maximum_stagger"),
            "effects":           r.get("effects"),
            "acquisition":       r.get("acquisition", []),
        })
    return sorted(result, key=lambda x: (x["owner"], x["name"]))


def parse_armor(raw: list[dict]) -> list[dict]:
    result = []
    for r in raw:
        name = r.get("name", "").strip()
        if not name:
            continue
        armor_type = r.get("type", "")
        # Normalize type for Rook armor
        if armor_type.lower() == "vitaar":
            armor_type = "Light"  # vitaar occupies the helm slot, treated as light
        elif armor_type.lower() not in ("light", "medium", "heavy"):
            armor_type = ""  # leave empty; companion pieces may not specify

        result.append({
            "name":                 name,
            "type":                 armor_type,
            "owner":                _validate_owner(r.get("owner", "Rook"), name),
            "unique":               bool(r.get("unique", False)),
            "base_rarity":          _validate_rarity(r.get("base_rarity", "Common"), name),
            "defense_start":        r.get("defense_start"),
            "defense_per_rarity":   r.get("defense_per_rarity"),
            "defense_per_level":    r.get("defense_per_level"),
            "maximum_defense":      r.get("maximum_defense"),
            "ab_damage_start":      r.get("ab_damage_start"),
            "ab_damage_per_rarity": r.get("ab_damage_per_rarity"),
            "ab_damage_per_level":  r.get("ab_damage_per_level"),
            "maximum_ab_damage":    r.get("maximum_ab_damage"),
            "effects":              r.get("effects"),
            "acquisition":          r.get("acquisition", []),
        })
    return sorted(result, key=lambda x: (x["owner"], x["name"]))


def parse_accessories(raw: list[dict]) -> list[dict]:
    result = []
    for r in raw:
        name = r.get("name", "").strip()
        if not name:
            continue
        acc_type = r.get("type", "").strip()
        # Normalize belt subtypes (Grenade Belt, Healing Belt, Utility Belt → Belt)
        if acc_type.endswith("Belt"):
            acc_type = "Belt"
        if acc_type and acc_type not in _VALID_ACC_TYPES:
            print(f"WARNING: unexpected accessory type '{acc_type}' for '{name}'", file=sys.stderr)

        result.append({
            "name":            name,
            "type":            acc_type,
            "owner":           _validate_owner(r.get("owner", "Rook"), name),
            "base_rarity":     _validate_rarity(r.get("base_rarity", "Common"), name),
            "maximum_healing": r.get("maximum_healing"),
            "all_effects":     r.get("all_effects"),
            "mage_effects":    r.get("mage_effects"),
            "rogue_effects":   r.get("rogue_effects"),
            "warrior_effects": r.get("warrior_effects"),
            "acquisition":     r.get("acquisition", []),
        })
    return sorted(result, key=lambda x: (x["owner"], x["name"]))


def main() -> None:
    ap = argparse.ArgumentParser(description="Parse DAV items raw JSON")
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

    weapons     = parse_weapons(raw.get("weapons", []))
    armor       = parse_armor(raw.get("armor", []))
    accessories = parse_accessories(raw.get("accessories", []))

    def _save(fname: str, data: list) -> None:
        p = out_dir / fname
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        print(f"  {len(data):4d} records → {p}")

    print("Parsing items:")
    _save("veilguard_weapons.json",     weapons)
    _save("veilguard_armor.json",       armor)
    _save("veilguard_accessories.json", accessories)


if __name__ == "__main__":
    main()
