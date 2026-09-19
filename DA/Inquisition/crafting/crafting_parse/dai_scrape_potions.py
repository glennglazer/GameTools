"""Scrape DAI potion/tonic/grenade recipe and upgrade data from the Fandom wiki.

Fetches:
  - Recipe table sections from Recipes_(Inquisition) (potions/tonics/grenades)
  - Individual item pages for each recipe (for base effects and upgrade info)
  - Upgrade cost sections from Herbs_(Inquisition) for each item

Produces dai_potions_raw.json with:
  recipes_sections: list of {type, wikitext} for each recipe section
  item_pages:       list of {name, type, item_page, wikitext} per recipe item
  herbs_sections:   list of {name, wikitext} per herb upgrade section

Usage:
    python3 dai_scrape_potions.py <output_json>
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

WIKI_API = "https://dragonage.fandom.com/api.php"
UA = "GameTools-Scraper/1.0 (https://github.com/glennglazer/GameTools)"
SLEEP = 0.3

RECIPES_PAGE = "Recipes_(Inquisition)"
HERBS_PAGE = "Herbs_(Inquisition)"

# Sections on Recipes_(Inquisition): 1=Potions, 2=Tonics, 3=Grenades
RECIPE_SECTIONS = [
    (1, "Potion"),
    (2, "Tonic"),
    (3, "Grenade"),
]

# Sections on Herbs_(Inquisition) that have upgrade cost tables.
# 8=Potion upgrades header, 12=Grenade upgrades header, 18=Tonic upgrades header (skipped)
# 26=Grand Totals (skipped)
HERBS_UPGRADE_SECTIONS = [
    (9,  "Healing Potion"),
    (10, "Lyrium Potion"),
    (11, "Regeneration Potion"),
    (13, "Antivan Fire"),
    (14, "Confusion Grenade"),
    (15, "Healing Mist"),
    (16, "Jar of Bees"),
    (17, "Pitch Grenade"),
    (19, "Cold Resistance Tonic"),
    (20, "Electrical Resistance Tonic"),
    (21, "Fire Resistance Tonic"),
    (22, "Mighty Offense Tonic"),
    (23, "Rock Armor Tonic"),
    (24, "Spirit Resistance Tonic"),
    (25, "Tears of the Dead"),
]


# ─── Wiki API helpers ─────────────────────────────────────────────────────────

def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_wikitext(page: str) -> str:
    url = (
        f"{WIKI_API}?action=parse&page={urllib.parse.quote(page)}"
        f"&prop=wikitext&format=json"
    )
    data = fetch_json(url)
    if "error" in data:
        return ""
    return data["parse"]["wikitext"]["*"]


def get_section_wikitext(page: str, section: int) -> str:
    url = (
        f"{WIKI_API}?action=parse&page={urllib.parse.quote(page)}"
        f"&prop=wikitext&section={section}&format=json"
    )
    data = fetch_json(url)
    if "error" in data:
        return ""
    return data["parse"]["wikitext"]["*"]


# ─── Fetchers ─────────────────────────────────────────────────────────────────

def fetch_recipe_sections() -> list[dict]:
    """Fetch each recipe type section from the Recipes page."""
    results: list[dict] = []
    for section_idx, recipe_type in RECIPE_SECTIONS:
        print(f"  Fetching {recipe_type} recipes (section {section_idx})...")
        wt = get_section_wikitext(RECIPES_PAGE, section_idx)
        time.sleep(SLEEP)
        results.append({"type": recipe_type, "wikitext": wt})
    return results


def extract_item_pages_from_recipe_table(wikitext: str, recipe_type: str) -> list[dict]:
    """Extract item page names from a recipe table section.

    Column 2 in each row is the item transclusion: {{:ItemPage|style=iconmini}}
    Column 1 is the recipe transclusion: {{:RecipePage|style=iconmini}}
    """
    items: list[dict] = []
    seen: set[str] = set()

    # Find each row — rows have at least 3 cells (recipe, item, material)
    # Each row in the recipe table looks like:
    #   |{{:Recipe Page|style=iconmini}}
    #   |{{:Item Page|style=iconmini}}
    #   |{{:Material|style=iconmini}} (N)
    lines = wikitext.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        # Look for a recipe transclusion (first cell contains "Recipe")
        m = re.match(r"\|\s*\{\{:([^|]+Recipe[^|]*)\|style=iconmini\}\}", line)
        if m:
            recipe_page = m.group(1).strip()
            # Next cell should be the item
            if i + 1 < len(lines):
                item_line = lines[i + 1].strip()
                mi = re.match(r"\|\s*\{\{:([^|]+)\|style=iconmini\}\}", item_line)
                if mi:
                    item_page = mi.group(1).strip()
                    if item_page not in seen:
                        seen.add(item_page)
                        items.append({
                            "item_page": item_page,
                            "recipe_page": recipe_page,
                            "type": recipe_type,
                        })
        i += 1
    return items


def fetch_item_pages(item_list: list[dict]) -> list[dict]:
    """Fetch wikitext for each recipe item page."""
    results: list[dict] = []
    n = len(item_list)
    for i, item in enumerate(item_list, 1):
        page = item["item_page"]
        print(f"  [{i}/{n}] {page}")
        try:
            wt = get_wikitext(page)
        except Exception as e:
            print(f"    WARNING: {e}", file=sys.stderr)
            wt = ""
        time.sleep(SLEEP)
        results.append({**item, "wikitext": wt})
    return results


def fetch_herbs_sections() -> list[dict]:
    """Fetch each upgrade cost section from the Herbs page."""
    results: list[dict] = []
    for section_idx, potion_name in HERBS_UPGRADE_SECTIONS:
        print(f"  Fetching herbs section {section_idx}: {potion_name}...")
        wt = get_section_wikitext(HERBS_PAGE, section_idx)
        time.sleep(SLEEP)
        results.append({"name": potion_name, "wikitext": wt})
    return results


# ─── Entry point ──────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Scrape DAI potion/tonic/grenade data from the Fandom wiki"
    )
    ap.add_argument("output", help="Path to write dai_potions_raw.json")
    args = ap.parse_args()

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print("\n=== Recipe Sections ===")
    recipe_sections = fetch_recipe_sections()

    # Parse item page names from all recipe sections
    all_item_info: list[dict] = []
    for section in recipe_sections:
        items = extract_item_pages_from_recipe_table(section["wikitext"], section["type"])
        all_item_info.extend(items)
    print(f"\nFound {len(all_item_info)} recipe items total")

    print("\n=== Item Pages ===")
    item_pages = fetch_item_pages(all_item_info)

    print("\n=== Herbs Upgrade Sections ===")
    herbs_sections = fetch_herbs_sections()

    raw = {
        "recipe_sections": recipe_sections,
        "item_pages": item_pages,
        "herbs_sections": herbs_sections,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)

    print(
        f"\nSaved {len(recipe_sections)} recipe sections, {len(item_pages)} item pages,"
        f" {len(herbs_sections)} herb sections → {out_path}"
    )


if __name__ == "__main__":
    main()
