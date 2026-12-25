"""Parse DAI crafting material raw JSON into three structured JSON files.

Reads dai_materials_raw.json (from dai_scrape_materials.py) and produces:
  inquisition_crafting_materials.json
  inquisition_masterwork_materials.json
  inquisition_critical_materials.json

Regular materials use {{CraftingMaterialTransformer|...}}.
Masterwork materials use {{MasterworkMaterialTransformer|...}}.
Critical materials come from a table on the critical page (no per-page template).

Usage:
    python3 dai_parse_materials.py <raw_json> \\
        <materials_json> <masterwork_json> <critical_json>
"""
import argparse
import json
import re
import sys
from pathlib import Path


# ── wiki-markup helpers ──────────────────────────────────────────────────────

def strip_links(text: str) -> str:
    text = re.sub(r"\[\[File:[^\]]+\]\]", "", text)
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"'{2,3}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def clean_text(text: str) -> str:
    """Strip wiki markup and collapse whitespace.

    Expands {{Color*Stat|inner text}} to just 'inner text' before stripping
    remaining templates, so effect/stat text is preserved.
    """
    text = strip_links(text)
    # Expand color stat templates: {{ColorPositiveStat|text}} → text
    text = re.sub(r"\{\{Color\w+Stat\|([^}]+)\}\}", r"\1", text)
    # Remove remaining {{...}} invocations
    text = re.sub(r"\{\{[^{}]+\}\}", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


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

    Uses [ \\t]* around = (not \\s*) to avoid consuming trailing newlines on
    empty-value fields (see feedback_regex_whitespace_equals memory).
    """
    fields: dict[str, str] = {}
    for m in re.finditer(
        r"\|[ \t]*(\w+)[ \t]*=[ \t]*(.*?)(?=\n[ \t]*\|[a-zA-Z]|\Z)", block, re.DOTALL
    ):
        fields[m.group(1).strip()] = m.group(2).strip()
    return fields


# ── tier extraction ───────────────────────────────────────────────────────────

def extract_tier(name: str, fields: dict[str, str]) -> int | None:
    """Extract tier number from material name or template fields.

    Handles:
      - Plain integer in |tier = N  (e.g. "1", "3")
      - "Tier N" pattern in name, description, or tier field
      - Roman numeral "Tier II" / "Tier IV" pattern
    """
    # Plain integer tier field takes priority
    tier_raw = fields.get("tier", "").strip()
    if tier_raw.isdigit():
        return int(tier_raw)

    for source in (name, fields.get("description", ""), tier_raw):
        m = re.search(r"[Tt]ier\s*(\d)", source)
        if m:
            return int(m.group(1))
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4}
    for source in (name, fields.get("description", ""), tier_raw):
        m = re.search(r"[Tt]ier\s*(IV|III|II|I)\b", source)
        if m:
            return roman[m.group(1)]
    return None


# ── primary field parser ──────────────────────────────────────────────────────

# CraftingMaterialTransformer |primary| examples:
#   "Low armor rating"
#   "Medium armor rating"
#   "High armor rating"
#   "Low armor rating (staff damage type: cold)"
#   "High armor rating (staff damage type: lightning)"
_PRIMARY_RE = re.compile(
    r"(Very High|High|Medium|Low) armor rating(?:\s*\(staff damage type:\s*(\w+)\))?",
    re.IGNORECASE,
)


def parse_primary(primary_raw: str) -> tuple[str | None, str | None]:
    """Return (primary_rating, staff_damage_type) from raw primary field."""
    if not primary_raw:
        return None, None
    m = _PRIMARY_RE.search(primary_raw)
    if m:
        rating = m.group(1).title() + " armor rating"
        staff_type = m.group(2) if m.group(2) else None
        return rating, staff_type
    return clean_text(primary_raw) or None, None


# ── value (gold) parser ────────────────────────────────────────────────────────

def parse_value(fields: dict[str, str]) -> float | None:
    """Extract numeric gold value from the value/cost field.

    CraftingMaterialTransformer stores value as a plain decimal in gold
    (e.g. '14.39'), NOT as a {{CurrencyInquisition|N}} template.  Stripping
    non-digits would turn '14.39' into 1439; we parse as float instead.
    """
    raw = fields.get("value", "") or fields.get("cost", "")
    if not raw:
        return None
    # {{CurrencyInquisition|N}} → N (some pages use this form)
    m = re.search(r"\{\{CurrencyInquisition\|(\d+(?:\.\d+)?)\}\}", raw)
    if m:
        return float(m.group(1))
    # Plain decimal / integer (e.g. "14.39" or "15")
    try:
        v = float(raw.strip())
        if v > 0:
            return round(v, 4)
    except ValueError:
        pass
    return None


# ── regular material parser ───────────────────────────────────────────────────

def parse_crafting_material(page: str, material_type: str, wikitext: str) -> dict | None:
    """Parse one crafting material page → dict for DB row."""
    m = re.search(r"<onlyinclude>(.*?)</onlyinclude>", wikitext, re.DOTALL)
    search_wt = m.group(1) if m else wikitext
    block = extract_template_block(search_wt, "CraftingMaterialTransformer")
    if not block:
        block = extract_template_block(wikitext, "CraftingMaterialTransformer")
    if not block:
        # Fall back to ItemTransformer (some material pages use it)
        block = extract_template_block(wikitext, "ItemTransformer")
    if not block:
        print(f"  WARNING: no CraftingMaterialTransformer in '{page}'", file=sys.stderr)
        return None

    fields = parse_template_fields(block)
    name = clean_text(fields.get("name", "")) or page
    tier = extract_tier(name, fields)
    primary_raw = fields.get("primary", "")
    primary, staff_damage_type = parse_primary(primary_raw)
    value = parse_value(fields)
    acquisition_raw = fields.get("acquisition", "") or fields.get("location", "")
    acquisition = clean_text(acquisition_raw) or None

    utility_slot = clean_text(fields.get("utility", "")) or None
    offense_slot = clean_text(fields.get("offense", "")) or None
    defense_slot = clean_text(fields.get("defense", "")) or None

    return {
        "name": name,
        "material_type": material_type,
        "tier": tier,
        "primary": primary,
        "staff_damage_type": staff_damage_type,
        "utility_slot": utility_slot,
        "offense_slot": offense_slot,
        "defense_slot": defense_slot,
        "acquisition": acquisition,
        "value": value,
    }


# ── masterwork material parser ────────────────────────────────────────────────

def parse_masterwork_material(page: str, material_type: str, wikitext: str) -> dict | None:
    """Parse one masterwork material page → dict for DB row."""
    m = re.search(r"<onlyinclude>(.*?)</onlyinclude>", wikitext, re.DOTALL)
    search_wt = m.group(1) if m else wikitext
    block = extract_template_block(search_wt, "MasterworkMaterialTransformer")
    if not block:
        block = extract_template_block(wikitext, "MasterworkMaterialTransformer")
    if not block:
        # Some masterwork pages use ItemTransformer
        block = extract_template_block(wikitext, "ItemTransformer")
    if not block:
        print(f"  WARNING: no MasterworkMaterialTransformer in '{page}'", file=sys.stderr)
        return None

    fields = parse_template_fields(block)
    name = clean_text(fields.get("name", "")) or page
    effect_raw = fields.get("effect", "") or fields.get("stats", "")
    effect = clean_text(effect_raw) or None
    tier = extract_tier(name, fields)  # handles plain int tier field
    location = clean_text(fields.get("location", "")) or None
    acquisition_raw = fields.get("acquisition", "")
    acquisition = clean_text(acquisition_raw) or None
    value = parse_value(fields)

    return {
        "name": name,
        "material_type": material_type,
        "effect": effect,
        "tier": tier,
        "location": location,
        "acquisition": acquisition,
        "value": value,
    }


# ── critical material parser ──────────────────────────────────────────────────

def _parse_wikitable_cells(row_block: str) -> list[str]:
    """Split one wikitable row block into a list of cell content strings.

    Each cell starts with a '|' line (not '|}'); subsequent non-'|' lines
    belong to the same cell (handles multi-line acquisition bullet lists).
    """
    cells: list[list[str]] = []
    for line in row_block.splitlines():
        if line.startswith('|') and not line.startswith('|}'):
            cells.append([line[1:]])   # strip the leading '|'
        elif cells:
            cells[-1].append(line)
    return ['\n'.join(c).strip() for c in cells]


def parse_critical_materials(wikitext: str) -> list[dict]:
    """Parse the critical materials wikitable into a list of dicts.

    The table uses {{:Name|style=iconmini}} transclusion cells with each
    column on its own line.  Columns (0-indexed):
      0 = Name  ({{:PageName|style=iconmini}} or {{:PageName|Display|style=…}})
      1 = Tier
      2 = Critical Chance%
      3 = Location
      4 = Acquisition (multi-line bullet list)
    Only name, chance, and acquisition are stored (tier/location dropped).
    """
    records: list[dict] = []
    seen: set[str] = set()

    for row_block in re.split(r'(?m)^\|-+\s*$', wikitext):
        cells = _parse_wikitable_cells(row_block)
        if len(cells) < 3:
            continue

        # Cell 0: extract page name from {{:PageName|…}} and strip disambiguation
        name_m = re.match(r'\{\{:([^|{}]+)', cells[0])
        if not name_m:
            continue
        name = re.sub(r'\s*\([^)]+\)\s*$', '', name_m.group(1).strip())
        if not name or name in seen:
            continue

        # Cell 2: chance percentage (columns: name, tier, chance%, location, acquisition)
        chance_m = re.match(r'(\d+)', cells[2].strip())
        if not chance_m:
            continue
        chance = int(chance_m.group(1))

        # Cell 4: acquisition text (bullet-pointed, possibly multi-line)
        acquisition: str | None = None
        if len(cells) >= 5:
            acq_lines = [
                ln.strip().lstrip('*').strip()
                for ln in cells[4].splitlines()
                if ln.strip() and ln.strip() != '*'
            ]
            acquisition = clean_text(' '.join(acq_lines)) or None

        seen.add(name)
        records.append({"name": name, "chance": chance, "acquisition": acquisition})

    return sorted(records, key=lambda r: r["name"])


# ── entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Parse DAI crafting material raw JSON into structured JSON files"
    )
    ap.add_argument("raw_json",       help="Input: dai_materials_raw.json")
    ap.add_argument("materials_json", help="Output: inquisition_crafting_materials.json")
    ap.add_argument("masterwork_json",help="Output: inquisition_masterwork_materials.json")
    ap.add_argument("critical_json",  help="Output: inquisition_critical_materials.json")
    args = ap.parse_args()

    raw_path = Path(args.raw_json)
    if not raw_path.exists():
        print(f"ERROR: raw JSON not found: {raw_path}", file=sys.stderr)
        sys.exit(1)

    with open(raw_path, encoding="utf-8") as f:
        raw = json.load(f)

    # ── Regular materials ─────────────────────────────────────────────────────
    mat_records: list[dict] = []
    seen_mat: set[str] = set()
    for entry in raw.get("materials", []):
        rec = parse_crafting_material(entry["page"], entry["material_type"], entry["wikitext"])
        if rec and rec["name"] not in seen_mat:
            seen_mat.add(rec["name"])
            mat_records.append(rec)
    mat_records.sort(key=lambda r: (r["material_type"], r["name"]))

    # ── Masterwork materials ──────────────────────────────────────────────────
    mw_records: list[dict] = []
    seen_mw: set[str] = set()
    for entry in raw.get("masterwork_materials", []):
        rec = parse_masterwork_material(entry["page"], entry["material_type"], entry["wikitext"])
        if rec and rec["name"] not in seen_mw:
            seen_mw.add(rec["name"])
            mw_records.append(rec)
    mw_records.sort(key=lambda r: r["name"])

    # ── Critical materials ────────────────────────────────────────────────────
    critical_wikitext = raw.get("critical_wikitext", "")
    crit_records = parse_critical_materials(critical_wikitext)

    # ── Write output ──────────────────────────────────────────────────────────
    outputs = [
        (args.materials_json,  mat_records,   "Crafting materials"),
        (args.masterwork_json, mw_records,    "Masterwork materials"),
        (args.critical_json,   crit_records,  "Critical materials"),
    ]
    for path_str, records, label in outputs:
        p = Path(path_str)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        print(f"  {label:22s}: {len(records):4d} → {p}")


if __name__ == "__main__":
    main()
