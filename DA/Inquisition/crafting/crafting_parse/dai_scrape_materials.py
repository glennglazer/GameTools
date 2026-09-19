"""Scrape DAI crafting material pages from the Fandom wiki.

Enumerates cloth, leather, and metal materials from the Crafting_materials page,
plus masterwork materials from the Crafting_materials_(masterwork) page.
Also fetches the full Crafting_materials_(critical) page (table format, no individual pages).

Produces dai_materials_raw.json with three top-level keys:
  materials:            list of {page, material_type, wikitext}
  masterwork_materials: list of {page, material_type, wikitext}
  critical_wikitext:    raw wikitext of the critical materials page

Usage:
    python3 dai_scrape_materials.py <output_json>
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

# (section_index, material_type) for Crafting_materials page
MATERIAL_SECTIONS = [
    (2, "Cloth"),
    (3, "Leather"),
    (4, "Metal"),
]

# Masterwork page: single full-page fetch (contains all material types in subsections)
MASTERWORK_PAGE = "Crafting_materials_(masterwork)"
# Within masterwork, subsection headers tell us the type:
MASTERWORK_TYPE_MAP = {
    "Cloth (masterwork)": "Cloth",
    "Leather (masterwork)": "Leather",
    "Metal (masterwork)": "Metal",
}

CRITICAL_PAGE = "Crafting_materials_(critical)"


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


def extract_transclusion_pages(wikitext: str) -> list[str]:
    """Extract page names from {{:PageName|style=...}} transclusion patterns."""
    return [m.group(1).strip() for m in re.finditer(r"\{\{:([^|]+)\|style=", wikitext)]


# ─── Fetchers ─────────────────────────────────────────────────────────────────

def fetch_regular_materials() -> list[dict]:
    """Enumerate and fetch all cloth/leather/metal material pages."""
    results: list[dict] = []
    seen: set[str] = set()
    for section_idx, mat_type in MATERIAL_SECTIONS:
        print(f"  Enumerating {mat_type} materials (section {section_idx})...")
        wt = get_section_wikitext("Crafting_materials", section_idx)
        time.sleep(SLEEP)
        pages = extract_transclusion_pages(wt)
        print(f"    Found {len(pages)} {mat_type} materials")
        for page in pages:
            if page in seen:
                continue
            seen.add(page)
            print(f"    Fetching: {page}")
            try:
                page_wt = get_wikitext(page)
            except Exception as e:
                print(f"      WARNING: {e}", file=sys.stderr)
                page_wt = ""
            time.sleep(SLEEP)
            results.append({"page": page, "material_type": mat_type, "wikitext": page_wt})
    return results


def fetch_masterwork_materials() -> list[dict]:
    """Enumerate and fetch all masterwork material pages."""
    print("  Fetching masterwork materials index page...")
    full_wt = get_wikitext(MASTERWORK_PAGE)
    time.sleep(SLEEP)

    # The masterwork page uses subsections for Cloth/Leather/Metal.
    # We need to assign type from the subsection context.
    # Strategy: find each subsection header and collect the transclusions that follow.
    results: list[dict] = []
    seen: set[str] = set()
    current_type = "Unknown"
    for line in full_wt.splitlines():
        # Subsection headers like "=== Cloth (masterwork) ===" or "=== Leather (masterwork) ==="
        m_header = re.match(r"===\s*(.+?)\s*===", line)
        if m_header:
            header = m_header.group(1).strip()
            current_type = MASTERWORK_TYPE_MAP.get(header, current_type)
            continue
        # Transclusion lines: {{:Fade-Touched Cotton (Heal)|style=table}}
        m_trans = re.search(r"\{\{:([^|]+)\|style=", line)
        if m_trans:
            page = m_trans.group(1).strip()
            if page not in seen:
                seen.add(page)
                results.append({"page": page, "material_type": current_type})

    print(f"  Found {len(results)} masterwork material pages total")
    n = len(results)
    fetched: list[dict] = []
    for i, item in enumerate(results, 1):
        page = item["page"]
        print(f"  [{i:3d}/{n}] {page}")
        try:
            wt = get_wikitext(page)
        except Exception as e:
            print(f"    WARNING: {e}", file=sys.stderr)
            wt = ""
        time.sleep(SLEEP)
        fetched.append({"page": page, "material_type": item["material_type"], "wikitext": wt})

    return fetched


def fetch_critical_materials() -> str:
    """Fetch the critical materials page (parsed as a table, no individual pages)."""
    print("  Fetching critical materials page...")
    wt = get_wikitext(CRITICAL_PAGE)
    time.sleep(SLEEP)
    return wt


# ─── Entry point ──────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Scrape DAI crafting material pages from the Fandom wiki"
    )
    ap.add_argument("output", help="Path to write dai_materials_raw.json")
    args = ap.parse_args()

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print("\n=== Regular Materials (Cloth / Leather / Metal) ===")
    materials = fetch_regular_materials()

    print("\n=== Masterwork Materials ===")
    masterwork_materials = fetch_masterwork_materials()

    print("\n=== Critical Materials ===")
    critical_wikitext = fetch_critical_materials()

    raw = {
        "materials": materials,
        "masterwork_materials": masterwork_materials,
        "critical_wikitext": critical_wikitext,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)

    print(
        f"\nSaved {len(materials)} regular + {len(masterwork_materials)} masterwork"
        f" materials + critical page → {out_path}"
    )


if __name__ == "__main__":
    main()
