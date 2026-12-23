#!/usr/bin/env python3
"""dav_scrape_caretaker.py
Scrapes Caretaker power ranks, mementos, and materials from the wiki.

Sources:
  - Caretaker page section 4 (Shop rank table: rank → power needed)
  - Mementos page (name, location, power)
  - Materials_(The_Veilguard) page (material list + merchant exchange data)
  - Regrets_of_the_Dread_Wolf, The_Heart_of_Corruption, Sea_of_Blood
    quest pages (quest reward power amounts)

Output: caretaker_raw.json with keys:
  caretaker_ranks   – list of {rank, caretaker_power_needed}
  mementos          – list of {name, location, power}
  materials         – list of {material, rarity, merchants_text}  (raw)
"""
import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

_API  = "https://dragonage.fandom.com/api.php"
_UA   = "GameTools-Scraper/1.0 (https://github.com/glennglazer/GameTools)"
_SCRIPT_DIR = Path(__file__).parent.resolve()
_DEFAULT_OUT = _SCRIPT_DIR.parent / "caretaker_json" / "caretaker_raw.json"
_SLEEP = 0.3

_CARETAKER_SECTION = 4   # "Shop rank" section index
_QUEST_PAGES = ["Regrets_of_the_Dread_Wolf", "The_Heart_of_Corruption", "Sea_of_Blood"]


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


def parse_caretaker_ranks(wikitext: str) -> list[dict]:
    """Parse the Caretaker shop rank wikitable."""
    import re
    rows = re.findall(r'\|-\s*\n\s*\|(.*?)\s*\n\s*\|(.*)', wikitext)
    ranks = []
    for level_cell, power_cell in rows:
        level = level_cell.strip()
        power = re.sub(r'[,\s]', '', power_cell.strip())
        if not power.isdigit():
            continue
        ranks.append({"rank": level, "caretaker_power_needed": int(power)})
    return ranks


def parse_mementos(wikitext: str) -> list[dict]:
    """Parse the Mementos wikitable rows."""
    import re
    # wikitable rows: | [[...]] \n | location \n | power
    rows = re.findall(
        r'\|\-\s*\n\s*\|\[\[(?:Codex entry: )?([^\]|]+)(?:\|[^\]]*)?\]\]\s*\n\s*\|(.*?)\s*\n\s*\|(\d+)',
        wikitext,
        re.DOTALL
    )
    mementos = []
    for name, location, power in rows:
        name = re.sub(r'\s+', ' ', name.strip())
        location = re.sub(r'\{\{[^}]+\}\}', '', location)
        location = re.sub(r'\[\[([^\]|]+)(?:\|[^\]]*)?\]\]', r'\1', location)
        location = re.sub(r'\s+', ' ', location).strip()
        mementos.append({"name": name, "location": location, "power": int(power)})
    return mementos


def parse_materials_list(wikitext: str) -> list[dict]:
    """Parse the materials list table (Material + Rarity columns)."""
    import re
    rows = re.findall(
        r'\|\-\s*\n\s*\|.*?\n\s*\|\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*\n\s*\|(.*?)\s*\n',
        wikitext,
        re.DOTALL
    )
    materials = []
    seen = set()
    for name, rarity in rows:
        name = name.strip()
        rarity = rarity.strip()
        if name in seen:
            continue
        seen.add(name)
        materials.append({"material": name, "rarity": rarity, "merchants_text": ""})
    return materials


def parse_material_merchant_text(wikitext: str) -> dict[str, str]:
    """Extract the raw merchant text for each material from the Merchants section."""
    import re
    # Split on material subsections (==== Material ====)
    sections = re.split(r'====\s*(.*?)\s*====', wikitext)
    merchant_map: dict[str, str] = {}
    for i in range(1, len(sections), 2):
        mat_name = sections[i].strip()
        content  = sections[i + 1] if i + 1 < len(sections) else ""
        merchant_map[mat_name] = content.strip()
    return merchant_map


def scrape_all() -> dict:
    print("Fetching Caretaker shop rank table...", flush=True)
    caretaker_wt = fetch_wikitext("Caretaker", section=_CARETAKER_SECTION)
    caretaker_ranks = parse_caretaker_ranks(caretaker_wt)
    time.sleep(_SLEEP)

    print("Fetching Mementos...", flush=True)
    mementos_wt = fetch_wikitext("Mementos")
    mementos = parse_mementos(mementos_wt)
    time.sleep(_SLEEP)

    print("Fetching Materials...", flush=True)
    materials_wt = fetch_wikitext("Materials_(The_Veilguard)")
    materials = parse_materials_list(materials_wt)
    merchant_texts = parse_material_merchant_text(materials_wt)
    # Attach raw merchant text to each material
    for m in materials:
        m["merchants_text"] = merchant_texts.get(m["material"], "")
    time.sleep(_SLEEP)

    return {
        "caretaker_ranks": caretaker_ranks,
        "mementos": mementos,
        "materials": materials,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Scrape DAV caretaker data from wiki")
    ap.add_argument("output", nargs="?", default=str(_DEFAULT_OUT))
    args = ap.parse_args()

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    data = scrape_all()

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"Scraped: {len(data['caretaker_ranks'])} ranks, "
          f"{len(data['mementos'])} mementos, "
          f"{len(data['materials'])} materials → {out}")


if __name__ == "__main__":
    main()
