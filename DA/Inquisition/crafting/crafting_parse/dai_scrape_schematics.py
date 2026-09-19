"""Scrape DAI armor, weapon, and rune schematic pages from the Fandom wiki.

Enumerates all schematic page names from the armor_schematics and weapon_schematics
wiki index pages (via section wikitext transclusion patterns), then fetches each
individual schematic page. For rune schematics, also fetches the associated rune
item pages for effects and value.

Produces dai_schematics_raw.json with three top-level keys:
  armor_schematics:  list of {page, type, wikitext}
  weapon_schematics: list of {page, type, wikitext}
  rune_schematics:   list of {page, wikitext, rune_page, rune_wikitext}

Usage:
    python3 dai_scrape_schematics.py <output_json>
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
SLEEP = 0.3  # seconds between requests

# (section_index, clean_type_name) for Armor_schematics page
ARMOR_SECTIONS = [
    (1,  "Helmet"),
    (2,  "Light Armor"),
    (3,  "Light Armor Arms"),
    (4,  "Light Armor Legs"),
    (5,  "Medium Armor"),
    (6,  "Medium Armor Arms"),
    (7,  "Medium Armor Legs"),
    (8,  "Heavy Armor"),
    (9,  "Heavy Armor Arms"),
    (10, "Heavy Armor Legs"),
]

# (section_index, clean_type_name) for Weapon_schematics page
WEAPON_SECTIONS = [
    (1,  "One-Handed"),
    (2,  "One-Handed Grips"),
    (3,  "One-Handed Hafts"),
    (4,  "Two-Handed"),
    (5,  "Two-Handed Grips"),
    (6,  "Two-Handed Hafts"),
    (7,  "Two-Handed Pommels"),
    (8,  "Staff"),
    (9,  "Staff Blades"),
    (10, "Staff Grips"),
    (11, "Dagger"),
    (12, "Dagger Grips"),
    (13, "Dual-Blade Dagger"),
    (14, "Dual-Blade Dagger Grips"),
    (15, "Bow"),
    (16, "Bow Grips"),
    (17, "Bianca"),
    (18, "Bianca Aiming Modules"),
    (19, "Bianca Arms"),
    (20, "Bianca Grips"),
    (21, "Shield"),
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


# ─── Enumeration helpers ──────────────────────────────────────────────────────

def extract_transclusion_pages(wikitext: str) -> list[str]:
    """Extract page names from {{:PageName|style=...}} transclusion patterns."""
    return [m.group(1).strip() for m in re.finditer(r"\{\{:([^|]+)\|style=", wikitext)]


def enumerate_schematic_list(index_page: str, sections: list[tuple[int, str]]) -> list[dict]:
    """Fetch each section of an index page and collect schematic names with type labels."""
    pages: list[dict] = []
    seen: set[str] = set()
    for section_idx, type_name in sections:
        print(f"  Enumerating section {section_idx}: {type_name}...")
        wt = get_section_wikitext(index_page, section_idx)
        time.sleep(SLEEP)
        for name in extract_transclusion_pages(wt):
            if name not in seen:
                seen.add(name)
                pages.append({"page": name, "type": type_name})
    return pages


def fetch_pages(schematic_list: list[dict]) -> list[dict]:
    """Fetch the full wikitext for each schematic page."""
    results: list[dict] = []
    n = len(schematic_list)
    for i, item in enumerate(schematic_list, 1):
        page = item["page"]
        print(f"  [{i:3d}/{n}] {page}")
        try:
            wt = get_wikitext(page)
        except Exception as e:
            print(f"    WARNING: failed '{page}': {e}", file=sys.stderr)
            wt = ""
        time.sleep(SLEEP)
        results.append({"page": page, "type": item["type"], "wikitext": wt})
    return results


def fetch_rune_schematics() -> list[dict]:
    """Enumerate and fetch all rune schematic pages plus their associated rune item pages."""
    print("  Enumerating rune schematics from Rune_schematics page...")
    wt = get_section_wikitext("Rune_schematics", 1)
    time.sleep(SLEEP)

    # Extract [[PageName]] links that contain "Schematic" and are not File: links
    schematic_names = [
        m.group(1).strip()
        for m in re.finditer(r"\[\[([^\]|#]+)\]\]", wt)
        if "Schematic" in m.group(1) and not m.group(1).startswith("File:")
    ]
    print(f"  Found {len(schematic_names)} rune schematic pages")

    results: list[dict] = []
    n = len(schematic_names)
    for i, name in enumerate(schematic_names, 1):
        print(f"  [{i:2d}/{n}] {name}")
        try:
            schematic_wt = get_wikitext(name)
        except Exception as e:
            print(f"    WARNING: {e}", file=sys.stderr)
            schematic_wt = ""
        time.sleep(SLEEP)

        # Find "Rune created" section in the body to get the rune item page name
        rune_page = ""
        rune_wt = ""
        m = re.search(
            r"== Rune created ==\s*\n:?\s*\{\{:([^|]+)\|style=iconmini\}\}",
            schematic_wt,
        )
        if m:
            rune_page = m.group(1).strip()
            print(f"       → rune page: {rune_page}")
            try:
                rune_wt = get_wikitext(rune_page)
            except Exception as e:
                print(f"    WARNING: {e}", file=sys.stderr)
                rune_wt = ""
            time.sleep(SLEEP)

        results.append({
            "page": name,
            "wikitext": schematic_wt,
            "rune_page": rune_page,
            "rune_wikitext": rune_wt,
        })

    return results


# ─── Entry point ──────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Scrape DAI armor, weapon, and rune schematic pages from the Fandom wiki"
    )
    ap.add_argument("output", help="Path to write dai_schematics_raw.json")
    args = ap.parse_args()

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # ── Armor schematics ──────────────────────────────────────────────────────
    print("\n=== Armor Schematics ===")
    armor_list = enumerate_schematic_list("Armor_schematics", ARMOR_SECTIONS)
    print(f"Fetching {len(armor_list)} armor schematic pages...")
    armor_schematics = fetch_pages(armor_list)

    # ── Weapon schematics ─────────────────────────────────────────────────────
    print("\n=== Weapon Schematics ===")
    weapon_list = enumerate_schematic_list("Weapon_schematics", WEAPON_SECTIONS)
    print(f"Fetching {len(weapon_list)} weapon schematic pages...")
    weapon_schematics = fetch_pages(weapon_list)

    # ── Rune schematics ───────────────────────────────────────────────────────
    print("\n=== Rune Schematics ===")
    rune_schematics = fetch_rune_schematics()

    raw = {
        "armor_schematics": armor_schematics,
        "weapon_schematics": weapon_schematics,
        "rune_schematics": rune_schematics,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)

    print(
        f"\nSaved {len(armor_schematics)} armor + {len(weapon_schematics)} weapon"
        f" + {len(rune_schematics)} rune schematic pages → {out_path}"
    )


if __name__ == "__main__":
    main()
