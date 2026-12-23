#!/usr/bin/env python3
"""dav_scrape_merchants.py
Scrapes merchant data from the Dragon Age: The Veilguard wiki.

Sources:
  - Merchants_(The_Veilguard): faction + general merchant directory
  - Individual faction merchant pages (Amylia, Fletcher, Lorelei, Vorgoth, Mateo, Holden)
    for shop rank upgrade costs and inventory
  - General merchant sections from Merchants_(The_Veilguard) for general inventory

Output: merchants_raw.json with keys:
  merchants      – list of {name, region, location, prerequisite}
  shop_ranks     – list of {merchant_name, faction, shop_rank, allied_strength,
                             gold_cost, primary_material, secondary_material, rare_material}
  inventory      – list of {merchant_name, name, category, type,
                             amount_1, currency_type_1, amount_2, currency_type_2}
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
_DEFAULT_OUT = _SCRIPT_DIR.parent / "merchants_json" / "merchants_raw.json"
_SLEEP = 0.3

_FACTION_MERCHANTS = [
    ("Amylia",               "Veil Jumpers"),
    ("Fletcher_(The_Veilguard)", "Antivan Crows"),
    ("Lorelei",              "Shadow Dragons"),
    ("Vorgoth",              "Mourn Watch"),
    ("Mateo",                "Lords of Fortune"),
    ("Holden",               "Grey Wardens"),
]

_MERCHANTS_PAGE = "Merchants_(The_Veilguard)"


def fetch_wikitext(page: str, section: int | None = None) -> str:
    params: dict = {
        "action": "parse",
        "page": page,
        "prop": "wikitext",
        "format": "json",
    }
    if section is not None:
        params["section"] = section
    qs = urllib.parse.urlencode(params)
    url = f"{_API}?{qs}"
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["parse"]["wikitext"]["*"]


def fetch_sections(page: str) -> list[dict]:
    params = {
        "action": "parse",
        "page": page,
        "prop": "sections",
        "format": "json",
    }
    qs = urllib.parse.urlencode(params)
    url = f"{_API}?{qs}"
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["parse"]["sections"]


def _strip_wiki(text: str) -> str:
    text = re.sub(r'\{\{[^}]*\}\}', '', text)
    text = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', text)
    text = re.sub(r"'{2,3}", '', text)
    return re.sub(r'\s+', ' ', text).strip()


def _parse_currency_cell(cell: str) -> tuple[int | None, str | None, int | None, str | None]:
    """Parse a cost cell that may contain 1 or 2 DATVCurrency templates."""
    pat = re.compile(r'\{\{DATVCurrency\|type=([^|]+)\|(\d+)\}\}', re.IGNORECASE)
    matches = pat.findall(cell)
    if not matches:
        return None, None, None, None
    amount_1 = int(matches[0][1])
    currency_1 = matches[0][0].strip()
    amount_2 = int(matches[1][1]) if len(matches) > 1 else None
    currency_2 = matches[1][0].strip() if len(matches) > 1 else None
    return amount_1, currency_1, amount_2, currency_2


def parse_faction_directory(wikitext: str) -> list[dict]:
    """Parse the faction shops directory table from section 1."""
    rows = re.findall(
        r'\|\-\s*\n\s*\|\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)',
        wikitext,
        re.DOTALL
    )
    merchants = []
    for name, region, location, faction, prereq in rows:
        merchants.append({
            "name":         _strip_wiki(name),
            "region":       _strip_wiki(region),
            "location":     _strip_wiki(location),
            "prerequisite": _strip_wiki(prereq),
        })
    return merchants


def parse_general_merchant_sections(full_wikitext: str) -> list[dict]:
    """Parse general merchant entries: (name, region from section header, location, prerequisite)."""
    merchants = []
    # General shops are in sections 2+ (Treviso, Dock Town, etc.)
    # Look for bullet lines like: * [[Name]] - Location - prerequisite
    # or: * [[Name]] in Location (prerequisite)
    # Merchant page format: | Name | Location | Prerequisite
    rows = re.findall(
        r'\|\-\s*\n\s*\|\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)',
        full_wikitext,
        re.DOTALL
    )
    for name, location, prereq in rows:
        merchants.append({
            "name":         _strip_wiki(name),
            "region":       "",   # will be filled from section context
            "location":     _strip_wiki(location),
            "prerequisite": _strip_wiki(prereq),
        })
    return merchants


def parse_shop_ranks(wikitext: str, merchant_name: str, faction: str) -> list[dict]:
    """Parse the Shop Ranks table from a faction merchant page."""
    # Pattern: | Rank N | Allied Strength | Gold Cost | Primary | Secondary | Rare
    rows = re.findall(
        r'\|\-\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)',
        wikitext
    )
    result = []
    for rank, allied, gold_cost_cell, primary, secondary, rare in rows:
        rank_str = _strip_wiki(rank)
        if not re.match(r'Rank\s*\d', rank_str, re.IGNORECASE):
            continue
        allied_str = re.sub(r'[,\s]', '', _strip_wiki(allied))
        gold_match = re.search(r'\d+', gold_cost_cell)
        gold = int(gold_match.group()) if gold_match else 0
        primary_str   = _strip_wiki(primary)
        secondary_str = _strip_wiki(secondary) or None
        rare_str      = _strip_wiki(rare) or None
        if secondary_str in ("None", "none", ""):
            secondary_str = None
        if rare_str in ("None", "none", ""):
            rare_str = None
        result.append({
            "merchant_name":     merchant_name,
            "faction":           faction,
            "shop_rank":         int(re.search(r'\d+', rank_str).group()),
            "allied_strength":   int(allied_str) if allied_str.isdigit() else 0,
            "gold_cost":         gold,
            "primary_material":  primary_str,
            "secondary_material": secondary_str,
            "rare_material":     rare_str,
        })
    return result


def parse_inventory(wikitext: str, merchant_name: str) -> list[dict]:
    """Parse the Inventory table from a merchant page."""
    rows = re.findall(
        r'\|\-\s*\n'
        r'\s*\|\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|([^\n]+)\s*\n'
        r'\s*\|(\d+)\s*\n'
        r'\s*\|([^\n]+)',
        wikitext
    )
    items = []
    for name, category, item_type, shop_rank_cell, cost_cell in rows:
        a1, c1, a2, c2 = _parse_currency_cell(cost_cell)
        if a1 is None:
            continue
        items.append({
            "merchant_name":   merchant_name,
            "name":            _strip_wiki(name),
            "category":        _strip_wiki(category),
            "type":            _strip_wiki(item_type),
            "amount_1":        a1,
            "currency_type_1": c1,
            "amount_2":        a2,
            "currency_type_2": c2,
        })
    return items


def scrape_all() -> dict:
    all_merchants: list[dict] = []
    all_shop_ranks: list[dict] = []
    all_inventory: list[dict] = []

    # ── Faction merchant directory (section 1) ────────────────────────────────
    print("Fetching faction shops directory...", flush=True)
    faction_wt = fetch_wikitext(_MERCHANTS_PAGE, section=1)
    all_merchants.extend(parse_faction_directory(faction_wt))
    time.sleep(_SLEEP)

    # ── General merchants directory (whole page for general sections) ─────────
    print("Fetching general merchants directory...", flush=True)
    full_wt = fetch_wikitext(_MERCHANTS_PAGE)
    # Parse general merchant tables from sections 2-7
    gen_merchants = parse_general_merchant_sections(full_wt)
    # Annotate region from section context
    sections = fetch_sections(_MERCHANTS_PAGE)
    section_titles = {s["index"]: s["line"] for s in sections}
    # For general merchants, use the section heading as the region
    # We'll re-parse section by section to get proper region
    for section in sections:
        if section["level"] == "2" and section["index"] not in ("1",):
            sec_wt = fetch_wikitext(_MERCHANTS_PAGE, section=int(section["index"]))
            region = section["line"]
            sec_merchants = parse_general_merchant_sections(sec_wt)
            for m in sec_merchants:
                m["region"] = region
                all_merchants.append(m)
            time.sleep(_SLEEP)

    # ── Faction merchant pages (shop ranks + inventory) ────────────────────────
    for page_name, faction in _FACTION_MERCHANTS:
        display_name = page_name.replace("_", " ").replace("(The Veilguard)", "").strip()
        # Use actual display name from directory if available
        for m in all_merchants:
            if faction in m.get("prerequisite", "") or faction.lower() in m.get("name", "").lower():
                display_name = m["name"]
                break
        print(f"Fetching {page_name} (faction={faction})...", flush=True)
        wt = fetch_wikitext(page_name)
        # Find actual display name from wikitext
        name_match = re.search(r"\|name\s*=\s*\[\[([^\]|]+)", wt)
        if name_match:
            display_name = name_match.group(1).strip()
        else:
            # Try CharacterTransformer name field
            nm = re.search(r"\|name\s*=\s*([^\n|]+)", wt)
            if nm:
                display_name = _strip_wiki(nm.group(1))

        all_shop_ranks.extend(parse_shop_ranks(wt, display_name, faction))
        all_inventory.extend(parse_inventory(wt, display_name))
        time.sleep(_SLEEP)

    # Deduplicate merchants by name
    seen = set()
    unique_merchants = []
    for m in all_merchants:
        key = m["name"]
        if key and key not in seen:
            seen.add(key)
            unique_merchants.append(m)

    return {
        "merchants":   unique_merchants,
        "shop_ranks":  all_shop_ranks,
        "inventory":   all_inventory,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Scrape DAV merchants from wiki")
    ap.add_argument("output", nargs="?", default=str(_DEFAULT_OUT))
    args = ap.parse_args()

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    data = scrape_all()

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"Scraped: {len(data['merchants'])} merchants, "
          f"{len(data['shop_ranks'])} shop rank rows, "
          f"{len(data['inventory'])} inventory items → {out}")


if __name__ == "__main__":
    main()
