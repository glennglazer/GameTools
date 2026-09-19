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


# ── wikitable parser ─────────────────────────────────────────────────────────

def parse_wikitable_rows(wikitext: str) -> tuple[list[str], list[list[str]]]:
    """Parse a wikitable into (header_cells, data_rows).

    Returns:
      headers: list of cleaned header cell strings
      rows:    list of rows, each a list of cleaned cell strings
    """
    headers: list[str] = []
    rows: list[list[str]] = []

    for line in wikitext.splitlines():
        stripped = line.strip()
        # Header row: starts with ! (may be ! A !! B !! C or ! A\n! B...)
        if stripped.startswith("!") and not stripped.startswith("!-"):
            raw_headers = re.split(r"\s*!!\s*", stripped.lstrip("!").strip())
            headers = [clean_cell(h) for h in raw_headers]
        # Data row: starts with | (single row with || separators)
        elif stripped.startswith("|") and not stripped.startswith("|-") \
                and not stripped.startswith("|+") and not stripped.startswith("|}") \
                and not stripped.startswith("|class") and not stripped.startswith("|style"):
            raw_cells = re.split(r"\s*\|\|\s*", stripped.lstrip("|").strip())
            cells = [clean_cell(c) for c in raw_cells]
            if cells:
                rows.append(cells)

    return headers, rows


# ── recipe section parser ────────────────────────────────────────────────────

# Matches: {{:PageName|style=iconmini}} to get page name
_TRANSCLUSION_RE = re.compile(r"\{\{:([^|]+)\|style=iconmini\}\}")
# Matches: (N) for ingredient quantity
_QTY_PARENS_RE = re.compile(r"\((\d+)\)")
# Matches: N at start for ingredient quantity before transclusion
_QTY_PREFIX_RE = re.compile(r"^(\d+)\s*\{")
# Matches currency template
_CURRENCY_RE = re.compile(r"\{\{CurrencyInquisition\|(\d+)\}\}")


def _extract_page_name(cell_raw: str) -> str | None:
    """Extract the wiki page name from {{:PageName|style=iconmini}}."""
    m = _TRANSCLUSION_RE.search(cell_raw)
    if m:
        return m.group(1).strip()
    # Fallback: wiki link [[Page|Display]]
    m2 = re.search(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", cell_raw)
    if m2:
        return m2.group(1).strip()
    return None


def _extract_ingredient_qty(cell_raw: str) -> int | None:
    """Extract ingredient quantity from a cell (e.g., '2' or '(2)')."""
    # Pattern: N before transclusion
    m = _QTY_PREFIX_RE.search(cell_raw)
    if m:
        return int(m.group(1))
    # Pattern: (N) anywhere
    m2 = _QTY_PARENS_RE.search(cell_raw)
    if m2:
        return int(m2.group(1))
    # Plain integer cell
    stripped = cell_raw.strip()
    if stripped.isdigit():
        return int(stripped)
    return None


def _page_to_display_name(page: str) -> str:
    """Convert a wiki page name to a display name (strip disambiguation suffixes)."""
    name = page.replace("_", " ")
    # Strip (Inquisition) disambiguation
    name = re.sub(r"\s*\(Inquisition\)\s*$", "", name).strip()
    # Strip (Dragon Age: Inquisition) disambiguation
    name = re.sub(r"\s*\(Dragon Age:.*?\)\s*$", "", name).strip()
    return name


def parse_recipe_section(section: dict) -> list[dict]:
    """Parse one recipe table section into recipe records.

    Tries to parse the standard DAI recipe table which has columns:
      Recipe Icon | Item Icon | Herb1 (qty) | Herb2 (qty) | ... | Cost

    Or the alternate column-per-herb format:
      Recipe | Item | Herb1 | Herb2 | ... | Gold
      where column headers are herb names and cell values are quantities.

    Returns list of {name, type, gold, ingredients (JSON)} dicts.
    """
    recipe_type = section["type"]
    wikitext = section["wikitext"]
    records: list[dict] = []

    # Parse table headers and rows
    headers, rows = parse_wikitable_rows(wikitext)

    if headers and rows:
        # Check if this is a column-per-herb format (headers contain herb names)
        # Header 0 = Recipe, Header 1 = Item, middle = herbs, last = Gold/Cost
        herb_col_indices: list[tuple[int, str]] = []
        gold_col_idx = -1
        item_col_idx = -1

        for i, h in enumerate(headers):
            h_clean = h.strip()
            if i == 0:
                continue  # recipe column
            elif i == 1 or "potion" in h_clean.lower() or "tonic" in h_clean.lower() or "grenade" in h_clean.lower():
                item_col_idx = i
            elif "gold" in h_clean.lower() or "cost" in h_clean.lower() or "currency" in h_clean.lower():
                gold_col_idx = i
            elif h_clean:
                # Assume it's a herb column
                herb_col_indices.append((i, h_clean))

        if herb_col_indices:
            # Column-per-herb format
            for row in rows:
                if len(row) < 2:
                    continue
                item_page = _extract_page_name(row[item_col_idx]) if item_col_idx >= 0 and item_col_idx < len(row) else None
                if not item_page:
                    # Try first non-recipe cell with transclusion
                    for cell in row[1:3]:
                        p = _extract_page_name(cell)
                        if p and "Recipe" not in p:
                            item_page = p
                            break
                if not item_page:
                    continue
                name = _page_to_display_name(item_page)
                ingredients: dict[str, int] = {}
                for idx, herb_name in herb_col_indices:
                    if idx < len(row):
                        qty_str = row[idx].strip()
                        if qty_str and not html_comment_is_none(qty_str) and qty_str.isdigit():
                            qty = int(qty_str)
                            if qty > 0:
                                ingredients[herb_name] = qty
                gold = 0
                if gold_col_idx >= 0 and gold_col_idx < len(row):
                    m = _CURRENCY_RE.search(section["wikitext"])
                    if m:
                        gold = int(m.group(1))
                records.append({
                    "name": name,
                    "type": recipe_type,
                    "gold": gold,
                    "ingredients": json.dumps(ingredients),
                })
            return records

    # Fallback: scan for rows with transclusion patterns
    # Row format: | {{:RecipePage|...}} || {{:ItemPage|...}} || qty_herb_cells || {{CurrencyInquisition|N}}
    lines = wikitext.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        # Look for rows that start a recipe row (recipe transclusion with "Recipe" in name)
        m_recipe = re.match(r"\|\s*\{\{:([^|]+Recipe[^|]*)\|style=iconmini\}\}", line)
        if m_recipe:
            recipe_pg = m_recipe.group(1).strip()
            # Collect the rest of the row (may be on next lines until next |- or |})
            row_lines = [line]
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if nxt.startswith("|-") or nxt.startswith("|}") or (
                    nxt.startswith("|") and re.match(r"\|\s*\{\{:", nxt)
                ):
                    break
                row_lines.append(nxt)
                j += 1

            # Split all row content by ||
            full_row = " ".join(row_lines)
            cells = [c.strip() for c in re.split(r"\|\|", full_row.lstrip("|"))]

            # Find item page (first cell with transclusion not containing "Recipe")
            item_page = None
            for cell in cells:
                p = _extract_page_name(cell)
                if p and "Recipe" not in p:
                    item_page = p
                    break

            if not item_page:
                i += 1
                continue

            name = _page_to_display_name(item_page)

            # Find ingredients: cells that have both a page name and a quantity
            ingredients: dict[str, int] = {}
            for cell in cells[2:]:  # skip recipe and item cells
                # Try currency template first (cost cell)
                if _CURRENCY_RE.search(cell):
                    continue
                p = _extract_page_name(cell)
                if p:
                    herb_name = _page_to_display_name(p)
                    qty = _extract_ingredient_qty(cell)
                    if qty and qty > 0:
                        ingredients[herb_name] = qty
                else:
                    # Could be "N [[Herb]]" style
                    m_qty_link = re.search(r"(\d+)\s+\[\[([^\]|]+)", cell)
                    if m_qty_link:
                        qty = int(m_qty_link.group(1))
                        herb_name = _page_to_display_name(m_qty_link.group(2))
                        if qty > 0:
                            ingredients[herb_name] = qty

            # Find gold cost
            gold = 0
            for cell in cells:
                mc = _CURRENCY_RE.search(cell)
                if mc:
                    gold = int(mc.group(1))
                    break

            records.append({
                "name": name,
                "type": recipe_type,
                "gold": gold,
                "ingredients": json.dumps(ingredients),
            })
            i = j
            continue
        i += 1

    return records


# ── herb upgrade section parser ───────────────────────────────────────────────

def parse_herbs_section(section: dict) -> list[dict]:
    """Parse one potion's upgrade cost table from the herbs page.

    The table format (pivot: rows=herbs, columns=upgrades):
      ! Ingredient !! Upgrade I !! Upgrade II !! Upgrade III
      |-
      | [[Spindleweed]] || 5 || <!--None--> || <!--None-->
      | [[Rashvine]] || <!--None--> || 5 || <!--None-->

    Returns list of {upgrade_name, ingredients (JSON)} per upgrade column that
    has at least one herb.
    """
    potion_name = section["name"]
    wikitext = section["wikitext"]
    records: list[dict] = []

    headers, rows = parse_wikitable_rows(wikitext)
    if not headers:
        print(f"  WARNING: no table headers found in herbs section '{potion_name}'", file=sys.stderr)
        return records

    # First column is herb name; remaining columns are upgrade names
    upgrade_cols = headers[1:] if len(headers) > 1 else []
    if not upgrade_cols:
        print(f"  WARNING: no upgrade columns in herbs section '{potion_name}'", file=sys.stderr)
        return records

    # Build dict: upgrade_col → {herb: qty}
    upgrade_ingredients: dict[str, dict[str, int]] = {col: {} for col in upgrade_cols}

    for row in rows:
        if len(row) < 2:
            continue
        herb_name = strip_links(row[0]).strip()
        if not herb_name:
            continue
        # Strip (Inquisition) disambiguation
        herb_name = re.sub(r"\s*\(Inquisition\)\s*$", "", herb_name).strip()
        herb_name = re.sub(r"\s*\(Dragon Age:.*?\)\s*$", "", herb_name).strip()

        for col_idx, upgrade_name in enumerate(upgrade_cols):
            cell_idx = col_idx + 1  # offset by herb column
            if cell_idx >= len(row):
                continue
            cell_val = row[cell_idx].strip()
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
