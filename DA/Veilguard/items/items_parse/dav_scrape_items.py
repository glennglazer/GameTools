#!/usr/bin/env python3
"""dav_scrape_items.py
Scrapes weapons, armor, and accessories from the Dragon Age: The Veilguard wiki.

Strategy: iterate over item subcategories via MediaWiki API, fetch each individual
item page's wikitext, and parse the ItemInfoBoxVeilguard template.

Output: items_raw.json with keys:
  weapons     – list of raw weapon infobox dicts
  armor       – list of raw armor infobox dicts
  accessories – list of raw accessory infobox dicts
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

_API  = "https://dragonage.fandom.com/api.php"
_UA   = "GameTools-Scraper/1.0 (https://github.com/glennglazer/GameTools)"
_SCRIPT_DIR  = Path(__file__).parent.resolve()
_DEFAULT_OUT = _SCRIPT_DIR.parent / "items_json" / "items_raw.json"
_SLEEP = 0.3

_WEAPON_CATEGORIES = [
    "Category:Dragon Age: The Veilguard axes",
    "Category:Dragon Age: The Veilguard broadswords",
    "Category:Dragon Age: The Veilguard companion weapons",
    "Category:Dragon Age: The Veilguard daggers",
    "Category:Dragon Age: The Veilguard mageknives and spellblades",
    "Category:Dragon Age: The Veilguard scepters",
    "Category:Dragon Age: The Veilguard great axes",
    "Category:Dragon Age: The Veilguard heaters",
    "Category:Dragon Age: The Veilguard longbows",
    "Category:Dragon Age: The Veilguard longswords",
    "Category:Dragon Age: The Veilguard mauls",
    "Category:Dragon Age: The Veilguard orbs",
    "Category:Dragon Age: The Veilguard rapiers",
    "Category:Dragon Age: The Veilguard sabers",
    "Category:Dragon Age: The Veilguard shortbows",
    "Category:Dragon Age: The Veilguard staves",
    "Category:Dragon Age: The Veilguard targes",
]
_UNIQUE_WEAPON_CAT = "Category:Dragon Age: The Veilguard unique weapons"

_ARMOR_CATEGORIES = [
    "Category:Dragon Age: The Veilguard armor",
    "Category:Dragon Age: The Veilguard helms",
    "Category:Dragon Age: The Veilguard companion armor",
]
_UNIQUE_ARMOR_CAT = "Category:Dragon Age: The Veilguard unique armor"

_ACCESSORY_CATEGORIES = [
    "Category:Dragon Age: The Veilguard amulets",
    "Category:Dragon Age: The Veilguard belts",
    "Category:Dragon Age: The Veilguard rings",
    "Category:Dragon Age: The Veilguard trinkets",
    "Category:Dragon Age: The Veilguard keepsakes",
]

_COMPANION_SHORT = {
    "Bellara Lutare":     "Bellara",
    "Lace Harding":       "Lace",
    "Lucanis Dellamorte": "Lucanis",
    "Emmrich Volkarin":   "Emmrich",
    "Neve Gallus":        "Neve",
    "Davrin":             "Davrin",
    "Taash":              "Taash",
}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_category_members(category: str, limit: int = 500) -> list[str]:
    url = (
        f"{_API}?action=query&list=categorymembers"
        f"&cmtitle={urllib.parse.quote(category)}&cmlimit={limit}&cmtype=page&format=json"
    )
    data = fetch_json(url)
    return [m["title"] for m in data["query"]["categorymembers"]]


def fetch_wikitext(page: str) -> str:
    url = (
        f"{_API}?action=parse&page={urllib.parse.quote(page)}"
        "&prop=wikitext&format=json"
    )
    data = fetch_json(url)
    return data["parse"]["wikitext"]["*"]


def _strip_wiki_links(text: str) -> str:
    """Remove wiki link markup, keeping display text."""
    text = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', text)
    text = re.sub(r"'{2,3}", '', text)
    return text.strip()


def _parse_infobox(wikitext: str) -> dict:
    """Extract all fields from ItemInfoBoxVeilguard template."""
    m = re.search(r'\{\{ItemInfoBoxVeilguard(.*?)\}\}', wikitext, re.DOTALL)
    if not m:
        return {}
    body = m.group(1)
    fields = {}
    # Split on | at start of a line or after newline
    # Use regex to find field assignments: |field = value
    for fm in re.finditer(r'\|(\w+)\s*=\s*((?:(?!\|\w+\s*=).)*)', body, re.DOTALL):
        key = fm.group(1).strip()
        val = fm.group(2).strip()
        # Remove trailing pipe
        val = re.sub(r'\s*\|$', '', val)
        # Clean up HTML line breaks → space
        val = val.replace('<br>', '\n').replace('<br />', '\n').replace('<br/>', '\n')
        # Strip wiki links
        val = _strip_wiki_links(val)
        fields[key] = val.strip()
    return fields


def _get_owner(fields: dict) -> str:
    companion_raw = fields.get("companion", "").strip()
    if not companion_raw:
        return "Rook"
    # Strip wiki links
    name = _strip_wiki_links(companion_raw)
    # Map to short name
    return _COMPANION_SHORT.get(name, name.split()[0])


def _parse_stat_field(raw: str) -> dict:
    """
    Parse weapon_damage / weapon_stagger / armor_defense / armor_ability_damage
    into {start, per_rarity, per_level, maximum} or {base} for unique items.
    """
    if not raw:
        return {}
    # Regular item: "Start: N\nPer rarity: +N\nPer level: +N\nMaximum: N"
    start_m    = re.search(r'Start:\s*([\d.]+)', raw)
    rarity_m   = re.search(r'Per rarity:\s*\+?([\d.]+)', raw)
    level_m    = re.search(r'Per level:\s*\+?([\d.]+)', raw)
    max_m      = re.search(r'Maximum:\s*([\d.]+)', raw)
    # Unique item: "179 Physical (base damage)" or "179"
    base_m     = re.search(r'^([\d.]+)\s', raw.strip())

    if start_m:
        return {
            "start":    float(start_m.group(1)),
            "per_rarity": float(rarity_m.group(1)) if rarity_m else None,
            "per_level":  float(level_m.group(1))  if level_m  else None,
            "maximum":    float(max_m.group(1))     if max_m    else None,
        }
    if base_m:
        return {"base": float(base_m.group(1))}
    return {}


def _parse_weapon_page(page: str, wikitext: str, unique_pages: set) -> dict | None:
    fields = _parse_infobox(wikitext)
    if not fields:
        return None

    damage_raw  = fields.get("weapon_damage", "")
    stagger_raw = fields.get("weapon_stagger", "")
    damage  = _parse_stat_field(damage_raw)
    stagger = _parse_stat_field(stagger_raw)

    is_unique = page in unique_pages or bool(damage.get("base"))

    effects = {
        "Effect 1": fields.get("ability1") or None,
        "Effect 2": fields.get("ability2") or None,
        "Effect 3": fields.get("ability3") or None,
        "Effect 4": fields.get("ability4") or None,
    }

    locations_raw = fields.get("locations", "")
    acquisitions = [
        _strip_wiki_links(line.lstrip("*").strip())
        for line in locations_raw.splitlines()
        if line.strip().startswith("*")
    ]

    return {
        "name":           fields.get("name", page),
        "wiki_page":      page,
        "type":           fields.get("type", ""),
        "owner":          _get_owner(fields),
        "unique":         is_unique,
        "base_rarity":    fields.get("base_rarity", "Common") if not is_unique else "Unique",
        "damage_start":   damage.get("start", damage.get("base")),
        "damage_per_rarity": damage.get("per_rarity"),
        "damage_per_level":  damage.get("per_level"),
        "maximum_damage":    damage.get("maximum"),
        "stagger_start":     stagger.get("start", stagger.get("base")),
        "stagger_per_rarity": stagger.get("per_rarity"),
        "stagger_per_level":  stagger.get("per_level"),
        "maximum_stagger":    stagger.get("maximum"),
        "effects":        effects,
        "acquisition":    acquisitions,
    }


def _parse_armor_page(page: str, wikitext: str, unique_pages: set) -> dict | None:
    fields = _parse_infobox(wikitext)
    if not fields:
        return None

    # Armor uses armor_defense and armor_ability_damage fields
    defense_raw     = fields.get("armor_defense", "")
    ab_damage_raw   = fields.get("armor_ability_damage", "")
    defense    = _parse_stat_field(defense_raw)
    ab_damage  = _parse_stat_field(ab_damage_raw)

    is_unique = page in unique_pages
    owner = _get_owner(fields)

    effects = {
        "Effect 1": fields.get("ability1") or None,
        "Effect 2": fields.get("ability2") or None,
        "Effect 3": fields.get("ability3") or None,
        "Effect 4": fields.get("ability4") or None,
    }

    locations_raw = fields.get("locations", "")
    acquisitions = [
        _strip_wiki_links(line.lstrip("*").strip())
        for line in locations_raw.splitlines()
        if line.strip().startswith("*")
    ]

    return {
        "name":               fields.get("name", page),
        "type":               fields.get("type", ""),
        "owner":              owner,
        "unique":             is_unique,
        "base_rarity":        fields.get("base_rarity", "Common") if not is_unique else "Unique",
        "defense_start":      defense.get("start", defense.get("base")) if owner == "Rook" else None,
        "defense_per_rarity": defense.get("per_rarity") if owner == "Rook" else None,
        "defense_per_level":  defense.get("per_level")  if owner == "Rook" else None,
        "maximum_defense":    defense.get("maximum")    if owner == "Rook" else None,
        "ab_damage_start":    ab_damage.get("start", ab_damage.get("base")),
        "ab_damage_per_rarity": ab_damage.get("per_rarity"),
        "ab_damage_per_level":  ab_damage.get("per_level"),
        "maximum_ab_damage":    ab_damage.get("maximum"),
        "effects":    effects,
        "acquisition": acquisitions,
    }


def _parse_accessory_page(page: str, wikitext: str) -> dict | None:
    fields = _parse_infobox(wikitext)
    if not fields:
        return None

    item_type = fields.get("type", "")
    owner = _get_owner(fields)

    # For accessories with companion field, owner is the companion
    # Trinkets and Keepsakes belong to companions
    if item_type.lower() in ("trinket", "keepsake") and owner == "Rook":
        # owner might be encoded differently; treat as companion item
        pass

    # Effects: amulets may have class-specific effects
    # Fields: warrior_effects, rogue_effects, mage_effects, all_effects
    # or ability1-4 for non-class-split items
    warrior_fx = fields.get("warrior_effects") or fields.get("warrior_effect")
    rogue_fx   = fields.get("rogue_effects")   or fields.get("rogue_effect")
    mage_fx    = fields.get("mage_effects")    or fields.get("mage_effect")

    has_class_split = any([warrior_fx, rogue_fx, mage_fx])

    if has_class_split:
        # Build per-class effect JSON
        def _class_effects(raw):
            if not raw:
                return None
            effs = [line.strip() for line in raw.splitlines() if line.strip()]
            d = {f"Effect {i+1}": e for i, e in enumerate(effs[:4])}
            for j in range(len(d) + 1, 5):
                d[f"Effect {j}"] = None
            return d
        all_effects     = None
        warrior_effects = _class_effects(warrior_fx)
        rogue_effects   = _class_effects(rogue_fx)
        mage_effects    = _class_effects(mage_fx)
    else:
        def _std_effects():
            d = {
                "Effect 1": fields.get("ability1") or None,
                "Effect 2": fields.get("ability2") or None,
                "Effect 3": fields.get("ability3") or None,
                "Effect 4": fields.get("ability4") or None,
            }
            return d
        all_effects     = _std_effects()
        warrior_effects = None
        rogue_effects   = None
        mage_effects    = None

    # Maximum healing: belts only
    max_healing = None
    if item_type.lower() == "belt":
        mh_m = re.search(r'(\d+)', fields.get("maximum_healing", ""))
        if mh_m:
            max_healing = int(mh_m.group(1))

    locations_raw = fields.get("locations", "")
    acquisitions = [
        _strip_wiki_links(line.lstrip("*").strip())
        for line in locations_raw.splitlines()
        if line.strip().startswith("*")
    ]

    return {
        "name":            fields.get("name", page),
        "type":            item_type,
        "owner":           owner,
        "base_rarity":     fields.get("base_rarity", "Common"),
        "maximum_healing": max_healing,
        "all_effects":     all_effects,
        "mage_effects":    mage_effects,
        "rogue_effects":   rogue_effects,
        "warrior_effects": warrior_effects,
        "acquisition":     acquisitions,
    }


def scrape_category_pages(categories: list[str]) -> tuple[set[str], list[tuple[str, str]]]:
    """
    Returns (all_pages_set, [(page_title, wikitext), ...])
    """
    seen_pages: set[str] = set()
    results: list[tuple[str, str]] = []

    for cat in categories:
        print(f"  Listing {cat}...", flush=True)
        pages = get_category_members(cat)
        time.sleep(_SLEEP)
        for page in pages:
            if page in seen_pages:
                continue
            seen_pages.add(page)
            print(f"    Fetching {page}...", flush=True)
            try:
                wt = fetch_wikitext(page)
                results.append((page, wt))
                time.sleep(_SLEEP)
            except Exception as e:
                print(f"    WARNING: could not fetch {page}: {e}", file=sys.stderr)

    return seen_pages, results


def scrape_all() -> dict:
    weapons: list[dict] = []
    armor: list[dict] = []
    accessories: list[dict] = []

    # ── Unique weapon pages ────────────────────────────────────────────────────
    print("Listing unique weapon pages...", flush=True)
    unique_weapon_pages = set(get_category_members(_UNIQUE_WEAPON_CAT))
    time.sleep(_SLEEP)

    # ── Weapons ───────────────────────────────────────────────────────────────
    print("\nScraping weapons...", flush=True)
    _, weapon_pages = scrape_category_pages(_WEAPON_CATEGORIES)
    for page, wt in weapon_pages:
        item = _parse_weapon_page(page, wt, unique_weapon_pages)
        if item and item.get("name"):
            weapons.append(item)

    # ── Unique armor pages ─────────────────────────────────────────────────────
    print("\nListing unique armor pages...", flush=True)
    try:
        unique_armor_pages = set(get_category_members(_UNIQUE_ARMOR_CAT))
        time.sleep(_SLEEP)
    except Exception:
        unique_armor_pages = set()

    # ── Armor ─────────────────────────────────────────────────────────────────
    print("\nScraping armor...", flush=True)
    _, armor_pages = scrape_category_pages(_ARMOR_CATEGORIES)
    for page, wt in armor_pages:
        item = _parse_armor_page(page, wt, unique_armor_pages)
        if item and item.get("name"):
            armor.append(item)

    # ── Accessories ────────────────────────────────────────────────────────────
    print("\nScraping accessories...", flush=True)
    _, acc_pages = scrape_category_pages(_ACCESSORY_CATEGORIES)
    for page, wt in acc_pages:
        item = _parse_accessory_page(page, wt)
        if item and item.get("name"):
            accessories.append(item)

    return {
        "weapons":     weapons,
        "armor":       armor,
        "accessories": accessories,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Scrape DAV items (weapons/armor/accessories) from wiki")
    ap.add_argument("output", nargs="?", default=str(_DEFAULT_OUT))
    args = ap.parse_args()

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    print("Scraping DAV items (this may take several minutes)...")
    data = scrape_all()

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"\nDone: {len(data['weapons'])} weapons, "
          f"{len(data['armor'])} armor, "
          f"{len(data['accessories'])} accessories → {out}")


if __name__ == "__main__":
    main()
