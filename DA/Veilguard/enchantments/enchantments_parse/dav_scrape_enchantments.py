#!/usr/bin/env python3
"""dav_scrape_enchantments.py
Scrapes object and ability enchantment tables from the wiki.

Source: Enchantments_(The_Veilguard) page
  Sections 3-6:  Weapon, Helm/armor, Amulet, Ring enchantments → Pool=Rook
  Sections 8-9:  Companion weapon, Companion armor               → Pool=Companions
  Sections 11-14: Universal, Warrior, Rogue, Mage ability enchants

Output: enchantments_raw.json with keys:
  object_enchantments  – list of {enchantment, shop_rank, pool, notes}
  ability_enchantments – list of {ability_name, enchantments, shop_ranks}
                         where enchantments is a list and shop_ranks is a list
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
_DEFAULT_OUT = _SCRIPT_DIR.parent / "enchantments_json" / "enchantments_raw.json"
_SLEEP = 0.3

# (section_index, pool)
_OBJECT_SECTIONS = [
    (3,  "Rook"),        # Weapon enchantments
    (4,  "Rook"),        # Helm/vitaar/armor enchantments
    (5,  "Rook"),        # Amulet enchantments
    (6,  "Rook"),        # Ring enchantments
    (8,  "Companions"),  # Companion weapon enchantments
    (9,  "Companions"),  # Companion armor enchantments
]

_ABILITY_SECTIONS = [
    (11, "Universal"),
    (12, "Warrior"),
    (13, "Rogue"),
    (14, "Mage"),
]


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


def _strip_wiki(text: str) -> str:
    """Remove wiki markup, leaving plain text."""
    text = re.sub(r'\{\{[^}]*\}\}', '', text)
    text = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', text)
    text = re.sub(r"'{2,3}", '', text)
    text = re.sub(r'[\|]+\s*$', '', text)  # strip trailing | (wiki table row delimiters)
    return text.strip()


def parse_object_section(wikitext: str, pool: str) -> list[dict]:
    """Parse one equipment enchantments table."""
    rows = re.findall(
        r'\|-\s*\n\s*\|(\d+)\s*\|\|(.*?)(?:\s*\|\|(.*?))?(?:\n|\Z)',
        wikitext
    )
    enchants = []
    for shop_rank, enchantment, notes in rows:
        e = _strip_wiki(enchantment)
        n = _strip_wiki(notes) if notes.strip() else None
        if not e:
            continue
        enchants.append({
            "enchantment": e,
            "shop_rank":   int(shop_rank),
            "pool":        pool,
            "notes":       n,
        })
    return enchants


def parse_ability_section(wikitext: str, class_name: str) -> list[dict]:
    """
    Parse one ability enchantments table.
    For Universal: simple 2-col table (Shop Rank | Enchantment).
    For class tables: rowspan-based with Ability Name | Shop Rank | Enchantment.
    Returns list of {ability_name, shop_rank, enchantment}.
    """
    entries = []
    if class_name == "Universal":
        rows = re.findall(r'\|-.*?\n\s*\|(\d+)\s*\|\|(.*?)(?:\n|\Z)', wikitext)
        for shop_rank, enchantment in rows:
            e = _strip_wiki(enchantment)
            if not e:
                continue
            entries.append({
                "ability_name": "Universal",
                "shop_rank":    int(shop_rank),
                "enchantment":  e,
            })
    else:
        # Class ability tables use rowspan — parse line by line
        # Pattern: || AbilityName \n |style=...| ShopRank || Enchantment
        lines = wikitext.splitlines()
        current_ability = None
        for line in lines:
            # Ability name lines: || AbilityName (after image cell)
            m_name = re.match(r'\|(?:Rowspan="\d+")?[ \t]*\|(?:Rowspan="\d+")?[ \t]*(.+)', line)
            # Shop rank + enchantment: |style="text-align:center"|5||enchantment text
            m_rank = re.match(r'\|style="text-align:center"\|(\d+)\s*\|\|(.*)', line)
            # Simple rank row: |5||enchantment text
            m_rank2 = re.match(r'\|(\d+)\s*\|\|(.*)', line)

            if m_rank:
                enchantment = _strip_wiki(m_rank.group(2))
                if enchantment and current_ability:
                    entries.append({
                        "ability_name": current_ability,
                        "shop_rank":    int(m_rank.group(1)),
                        "enchantment":  enchantment,
                    })
            elif m_rank2:
                enchantment = _strip_wiki(m_rank2.group(2))
                shop_rank_str = m_rank2.group(1)
                if enchantment and current_ability and shop_rank_str.isdigit():
                    entries.append({
                        "ability_name": current_ability,
                        "shop_rank":    int(shop_rank_str),
                        "enchantment":  enchantment,
                    })
            else:
                # Look for ability name lines:
                #   "|| Name"             (single-row abilities)
                #   "|Rowspan="N"| Name"  (multi-row abilities)
                name_match = re.match(
                    r'\|(?:Rowspan="\d+"[ \t]*)?[ \t]*\|[ \t]*([A-Z][A-Za-z0-9\'\- /]+)\s*$',
                    line, re.IGNORECASE
                )
                if name_match:
                    candidate = name_match.group(1).strip()
                    if not candidate.startswith("File:") and "style" not in candidate.lower():
                        current_ability = candidate
    return entries


def scrape_all() -> dict:
    page = "Enchantments_(The_Veilguard)"
    object_enchants: list[dict] = []
    ability_entries: list[dict] = []

    for section_idx, pool in _OBJECT_SECTIONS:
        print(f"  Fetching object enchantments section {section_idx} (pool={pool})...", flush=True)
        wt = fetch_wikitext(page, section=section_idx)
        object_enchants.extend(parse_object_section(wt, pool))
        time.sleep(_SLEEP)

    for section_idx, class_name in _ABILITY_SECTIONS:
        print(f"  Fetching ability enchantments section {section_idx} ({class_name})...", flush=True)
        wt = fetch_wikitext(page, section=section_idx)
        ability_entries.extend(parse_ability_section(wt, class_name))
        time.sleep(_SLEEP)

    return {
        "object_enchantments": object_enchants,
        "ability_enchantments": ability_entries,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Scrape DAV enchantments from wiki")
    ap.add_argument("output", nargs="?", default=str(_DEFAULT_OUT))
    args = ap.parse_args()

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    print("Fetching enchantment tables...", flush=True)
    data = scrape_all()

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"Scraped {len(data['object_enchantments'])} object enchantments, "
          f"{len(data['ability_enchantments'])} ability enchantment entries → {out}")


if __name__ == "__main__":
    main()
