"""Parse DAI potion/tonic/grenade raw JSON into four structured JSON files.

Reads dai_potions_raw.json (from dai_scrape_potions.py) and produces:
  inquisition_potion_recipes.json       — 14 rows (no Healing Potion)
  inquisition_potion_upgrade_costs.json — upgrade herb costs per potion × upgrade
  inquisition_potion_effects.json       — 15 rows (incl. Healing Potion)
  inquisition_potion_dependencies.json  — prerequisite potion pairs

Data sources:
  recipe_sections: recipe table wikitext from Recipes_(Inquisition)
  item_pages:      individual potion item page wikitext + type + names
  herbs_sections:  upgrade cost table wikitext from Herbs_(Inquisition)

Currency: {{CurrencyInquisition|N}} → N Gold (already in gold, no conversion needed)

Healing Potion exception:
  - Not in recipe_sections (auto-restocked, no crafting cost)
  - IS in herbs_sections (has upgrade costs)
  - Effects come from item_pages when available; records still created without effects

Usage:
    python3 dai_parse_potions.py <raw_json> \\
        <recipes_json> <upgrade_costs_json> <effects_json> <dependencies_json>
"""
import argparse
import json
import re
import sys
from pathlib import Path


# ── wiki-markup helpers ──────────────────────────────────────────────────────

def strip_links(text: str) -> str:
    """Flatten or remove wiki links."""
    text = re.sub(r"\[\[File:[^\]]+\]\]", "", text)
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"'{2,3}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def clean_cell(text: str) -> str:
    """Strip wiki markup from a table cell."""
    # Expand currency template: N Gold
    text = re.sub(
        r"\{\{CurrencyInquisition\|(\d+)\}\}", lambda m: f"{m.group(1)} Gold", text
    )
    # Remove color templates, keeping text
    text = re.sub(
        r"\{\{Color\w+\|([^}]+)\}\}", r"\1", text
    )
    # Remove remaining {{...}}
    text = re.sub(r"\{\{[^{}]+\}\}", "", text)
    text = strip_links(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def html_comment_is_none(text: str) -> bool:
    """Return True if cell value is an HTML <!--None--> comment."""
    return bool(re.match(r"<!--\s*[Nn]one\s*-->$", text.strip()))


# ── depth-counting template extractor ───────────────────────────────────────

def extract_template_block(wikitext: str, template_name: str) -> str:
    """Return the inner content of {{template_name ...}} using depth-counting."""
    marker = "{{" + template_name
    start = wikitext.find(marker)
    if start < 0:
        return ""
    pos = start + 2
    depth = 1
    length = len(wikitext)
    while pos < length:
        two = wikitext[pos: pos + 2]
        if two == "{{":
            depth += 1
            pos += 2
        elif two == "}}":
            depth -= 1
            if depth == 0:
                break
            pos += 2
        else:
            pos += 1
    if depth != 0:
        return ""
    return wikitext[start + len(marker): pos]


def parse_template_fields(block: str) -> dict[str, str]:
    """Parse |key = value pairs from inside a template block.

    Uses [ \\t]* (not \\s*) around = to avoid consuming trailing newlines on
    empty-value fields (see feedback_regex_whitespace_equals memory).
    """
    fields: dict[str, str] = {}
    for m in re.finditer(
        r"\|[ \t]*(\w+)[ \t]*=[ \t]*(.*?)(?=\n[ \t]*\|[a-zA-Z]|\Z)", block, re.DOTALL
    ):
        fields[m.group(1).strip()] = m.group(2).strip()
    return fields


# ── per-line wikitable cell splitter ─────────────────────────────────────────

def _parse_per_line_cells(block: str) -> list[str]:
    """Split a per-line wikitable row block into cell content strings.

    DAI wikitables use vertical format — each cell starts with a lone '|' line;
    subsequent non-'|' lines (e.g. bullet-list items) belong to the same cell.
    Skips '|}' (table end), '|-' (row separator), and table-level '|class'/
    '|style' attributes.
    """
    cells: list[list[str]] = []
    for line in block.splitlines():
        stripped = line.strip()
        if (
            stripped.startswith("|")
            and not stripped.startswith("|}")
            and not stripped.startswith("|-")
            and not stripped.startswith("|class")
            and not stripped.startswith("|style")
        ):
            cells.append([stripped[1:]])   # strip leading '|'
        elif cells and stripped:
            cells[-1].append(stripped)
    return ["\n".join(c).strip() for c in cells]


# ── recipe section parser ────────────────────────────────────────────────────

def _page_to_display_name(page: str) -> str:
    """Convert a wiki page name to a display name (strip disambiguation suffixes)."""
    name = page.replace("_", " ")
    name = re.sub(r"\s*\(Inquisition\)\s*$", "", name).strip()
    name = re.sub(r"\s*\(Dragon Age:.*?\)\s*$", "", name).strip()
    return name


# Matches {{:PageName|...}} to capture the page name
_TRANSCLUSION_NAME_RE = re.compile(r"\{\{:([^|{}]+)")


def parse_recipe_section(section: dict) -> list[dict]:
    """Parse one recipe table section into recipe records.

    DAI recipe tables use per-line cell format (vertical wikitable style):
      |-
      |{{:FooRecipe|style=iconmini}}          ← cell 0: recipe icon
      |{{:FooItem|style=iconmini}}            ← cell 1: item icon
      |{{:Herb1 (Inquisition)|style=iconmini}} (N)  ← cell 2: base ingredients
      |                                       ← cell 3: upgraded ingredients
      * {{:Herb1|style=iconmini}} (N)
      * {{:Herb2|style=iconmini}} (N)
      |                                       ← cell 4: location (ignored)
      * ...

    Only the base ingredients (cell 2) are stored.
    No gold cost: DAI potions cost only herbs; the CurrencyInquisition in the
    Location cell is the purchase price for the *recipe*, not the crafting cost.

    Returns list of {name, type, gold, ingredients (JSON)} dicts.
    """
    recipe_type = section["type"]
    wikitext = section["wikitext"]
    records: list[dict] = []

    for row_block in re.split(r"(?m)^\|-+\s*$", wikitext):
        cells = _parse_per_line_cells(row_block)
        if len(cells) < 3:
            continue

        # Cell 0: recipe icon — page name must contain "Recipe"
        m0 = _TRANSCLUSION_NAME_RE.match(cells[0].strip())
        if not m0 or "Recipe" not in m0.group(1):
            continue

        # Cell 1: item icon — any non-Recipe transclusion
        m1 = _TRANSCLUSION_NAME_RE.match(cells[1].strip())
        if not m1:
            continue
        item_page = m1.group(1).strip()
        name = _page_to_display_name(item_page)

        # Cell 2: base ingredients — {{:HerbPage|style=iconmini}} (N)
        ingredients: dict[str, int] = {}
        for m in re.finditer(
            r"\{\{:([^|{}]+)\|style=iconmini\}\}\s*\((\d+)\)", cells[2]
        ):
            herb_page = m.group(1).strip()
            qty = int(m.group(2))
            herb_name = _page_to_display_name(herb_page)
            if herb_name and qty > 0:
                ingredients[herb_name] = qty

        if not ingredients:
            continue

        records.append({
            "name": name,
            "type": recipe_type,
            "gold": 0,
            "ingredients": json.dumps(ingredients),
        })

    return records


# ── herb upgrade section parser ───────────────────────────────────────────────

def parse_herbs_section(section: dict) -> list[dict]:
    """Parse one potion's upgrade cost table from the herbs page.

    DAI herbs tables also use per-line cell format.  Headers use the
    !style="..."|HeaderName pattern (one header per line); data rows have
    one cell per line starting with '|'.

    Table layout (rows=herbs, columns=upgrades):
      ! Upgrade                      ← col 0: herb name
      ! Increase Healing I           ← col 1: upgrade name
      ! Increase Healing II          ← col 2: upgrade name
      ! Totals                       ← last col: sum, excluded
      |-
      | {{:DawnLotus|style=iconmini}}
      | 1
      | <!--None-->
      | 1                            ← Totals cell, excluded

    Returns list of {potion, upgrade_name, ingredients (JSON)} per upgrade
    column that has at least one herb.
    """
    potion_name = section["name"]
    wikitext = section["wikitext"]
    records: list[dict] = []

    # Parse headers: each !-prefixed line holds one header name
    headers: list[str] = []
    for line in wikitext.splitlines():
        stripped = line.strip()
        if stripped.startswith("!") and not stripped.startswith("!-"):
            text = stripped.lstrip("!")
            # Handle !style="..."|HeaderName format — take text after last |
            if "|" in text:
                text = text.rsplit("|", 1)[1]
            h = clean_cell(text)
            if h:
                headers.append(h)

    if not headers:
        print(f"  WARNING: no table headers found in herbs section '{potion_name}'",
              file=sys.stderr)
        return records

    # Col 0 = herb name; last col = "Totals" (skip); middle cols = upgrade names
    upgrade_cols = headers[1:-1] if len(headers) > 2 else headers[1:]
    if not upgrade_cols:
        print(f"  WARNING: no upgrade columns in herbs section '{potion_name}'",
              file=sys.stderr)
        return records

    # Build dict: upgrade_col → {herb: qty}
    upgrade_ingredients: dict[str, dict[str, int]] = {col: {} for col in upgrade_cols}

    for row_block in re.split(r"(?m)^\|-+\s*$", wikitext):
        cells = _parse_per_line_cells(row_block)
        if len(cells) < 2:
            continue

        # Cell 0: herb icon {{:HerbPage|style=iconmini}}
        m0 = _TRANSCLUSION_NAME_RE.search(cells[0])
        if not m0:
            continue
        herb_page = m0.group(1).strip()
        herb_name = _page_to_display_name(herb_page)
        if not herb_name:
            continue

        # Cells 1..len(upgrade_cols): one quantity per upgrade (skip Totals at end)
        for col_idx, upgrade_name in enumerate(upgrade_cols):
            cell_idx = col_idx + 1
            if cell_idx >= len(cells):
                continue
            cell_val = cells[cell_idx].strip()
            if not cell_val or html_comment_is_none(cell_val):
                continue
            if cell_val.isdigit():
                qty = int(cell_val)
                if qty > 0:
                    upgrade_ingredients[upgrade_name][herb_name] = qty

    # Emit one record per upgrade that has any ingredients
    for upgrade_name, ingredients in upgrade_ingredients.items():
        if ingredients:
            records.append({
                "potion": potion_name,
                "upgrade_name": upgrade_name,
                "ingredients": json.dumps(ingredients),
            })

    return records


# ── item page effects parser ──────────────────────────────────────────────────

def parse_item_effects(item_pages: list[dict]) -> list[dict]:
    """Parse potion item pages for base effects text.

    Returns list of {name, type, effect} dicts.
    """
    records: list[dict] = []
    for entry in item_pages:
        item_page = entry.get("item_page", "")
        item_type = entry.get("type", "")
        wikitext = entry.get("wikitext", "")
        name = _page_to_display_name(item_page)

        if not wikitext:
            print(f"  WARNING: no wikitext for '{name}'", file=sys.stderr)
            records.append({"name": name, "type": item_type, "effect": None})
            continue

        block = extract_template_block(wikitext, "ItemTransformer")
        if not block:
            print(f"  WARNING: no ItemTransformer in '{name}'", file=sys.stderr)
            records.append({"name": name, "type": item_type, "effect": None})
            continue

        fields = parse_template_fields(block)

        # Use the actual name from the template if present
        template_name = fields.get("name", "")
        if template_name:
            name = clean_cell(template_name)

        # Effect is in stats field
        raw_stats = fields.get("stats", "") or fields.get("effects", "")
        # Extract text from {{ColorPositiveStat|...}} calls
        effect_parts = re.findall(r"\{\{Color\w+Stat\|([^}]+)\}\}", raw_stats)
        if effect_parts:
            effect = "; ".join(p.strip() for p in effect_parts)
        else:
            effect = clean_cell(raw_stats) or None

        records.append({"name": name, "type": item_type, "effect": effect})

    return records


def clean_cell_for_name(text: str) -> str:
    """Clean a template field value to get a display name."""
    text = re.sub(r"\{\{[^{}]+\}\}", "", text)
    text = strip_links(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


# ── dependency parser ─────────────────────────────────────────────────────────

def parse_dependencies(item_pages: list[dict]) -> list[dict]:
    """Parse prerequisite potion dependencies from item pages.

    Some potions require another potion to be unlocked first.
    Looks for 'requires' or 'prerequisite' fields in ItemTransformer.
    """
    records: list[dict] = []
    seen: set[tuple[str, str]] = set()

    for entry in item_pages:
        item_page = entry.get("item_page", "")
        wikitext = entry.get("wikitext", "")
        name = _page_to_display_name(item_page)

        if not wikitext:
            continue

        block = extract_template_block(wikitext, "ItemTransformer")
        if not block:
            continue

        fields = parse_template_fields(block)

        template_name = fields.get("name", "")
        if template_name:
            name = clean_cell(template_name)

        requires_raw = fields.get("requires", "") or fields.get("prerequisite", "")
        if not requires_raw:
            continue

        required = clean_cell(requires_raw)
        if required and (name, required) not in seen:
            seen.add((name, required))
            records.append({"potion": name, "required_potion": required})

    records.sort(key=lambda r: r["potion"])
    return records


# ── entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Parse DAI potion raw JSON into structured JSON files"
    )
    ap.add_argument("raw_json",           help="Input: dai_potions_raw.json")
    ap.add_argument("recipes_json",       help="Output: inquisition_potion_recipes.json")
    ap.add_argument("upgrade_costs_json", help="Output: inquisition_potion_upgrade_costs.json")
    ap.add_argument("effects_json",       help="Output: inquisition_potion_effects.json")
    ap.add_argument("dependencies_json",  help="Output: inquisition_potion_dependencies.json")
    args = ap.parse_args()

    raw_path = Path(args.raw_json)
    if not raw_path.exists():
        print(f"ERROR: raw JSON not found: {raw_path}", file=sys.stderr)
        sys.exit(1)

    with open(raw_path, encoding="utf-8") as f:
        raw = json.load(f)

    recipe_sections = raw.get("recipe_sections", [])
    item_pages = raw.get("item_pages", [])
    herbs_sections = raw.get("herbs_sections", [])

    # ── Potion recipes (14 rows, no Healing Potion) ───────────────────────────
    recipe_records: list[dict] = []
    seen_recipes: set[str] = set()
    for section in recipe_sections:
        for rec in parse_recipe_section(section):
            if rec["name"] not in seen_recipes:
                seen_recipes.add(rec["name"])
                recipe_records.append(rec)
    recipe_records.sort(key=lambda r: (r["type"], r["name"]))
    print(f"  Recipes parsed: {len(recipe_records)} (expected 14)")

    # ── Potion upgrade costs ──────────────────────────────────────────────────
    upgrade_records: list[dict] = []
    for section in herbs_sections:
        upgrade_records.extend(parse_herbs_section(section))
    upgrade_records.sort(key=lambda r: (r["potion"], r["upgrade_name"]))
    print(f"  Upgrade cost rows: {len(upgrade_records)}")

    # ── Potion effects ────────────────────────────────────────────────────────
    effects_records = parse_item_effects(item_pages)
    # Healing Potion might not be in item_pages — add placeholder if absent
    hp_names = {r["name"] for r in effects_records}
    for section in herbs_sections:
        if section["name"] not in hp_names:
            # No item page for this potion; create a minimal record
            print(f"  NOTE: '{section['name']}' not in item_pages; adding effects placeholder")
            effects_records.append({
                "name": section["name"],
                "type": "Potion",
                "effect": None,
            })
            hp_names.add(section["name"])
    effects_records.sort(key=lambda r: r["name"])
    print(f"  Effects records: {len(effects_records)} (expected 15)")

    # ── Potion dependencies ───────────────────────────────────────────────────
    dep_records = parse_dependencies(item_pages)
    print(f"  Dependencies: {len(dep_records)}")

    # ── Write output ──────────────────────────────────────────────────────────
    outputs = [
        (args.recipes_json,       recipe_records,  "Potion recipes"),
        (args.upgrade_costs_json, upgrade_records, "Upgrade costs"),
        (args.effects_json,       effects_records, "Potion effects"),
        (args.dependencies_json,  dep_records,     "Dependencies"),
    ]
    for path_str, records, label in outputs:
        p = Path(path_str)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        print(f"  {label:18s}: {len(records):4d} → {p}")


if __name__ == "__main__":
    main()
