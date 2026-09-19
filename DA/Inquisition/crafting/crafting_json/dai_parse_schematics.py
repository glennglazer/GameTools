"""Parse DAI schematic raw JSON into three structured JSON files.

Reads dai_schematics_raw.json (from dai_scrape_schematics.py) and produces:
  inquisition_armor_schematics.json
  inquisition_weapon_schematics.json
  inquisition_rune_schematics.json

Schematic pages use the {{ItemTransformer|...}} template.
Rune schematic pages have a full wikitext body with == sections ==.

Usage:
    python3 dai_parse_schematics.py <raw_json> \\
        <armor_json> <weapon_json> <rune_json>
"""
import argparse
import json
import re
import sys
from pathlib import Path


# ── wiki-markup helpers ──────────────────────────────────────────────────────

def strip_links(text: str) -> str:
    """Remove File links; flatten [[Page|Display]] → Display, [[Page]] → Page."""
    text = re.sub(r"\[\[File:[^\]]+\]\]", "", text)
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"'{2,3}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def strip_templates(text: str) -> str:
    """Remove {{Template|...}} invocations, leaving inner text for simple cases."""
    # Remove color/icon templates: {{ColorPositiveStat|text}} → text
    text = re.sub(r"\{\{(?:ColorPositiveStat|ColorNegativeStat|ColorNeutralStat)\|([^}]+)\}\}", r"\1", text)
    # Remove currency templates
    text = re.sub(r"\{\{CurrencyInquisition\|([^}]+)\}\}", lambda m: f"{m.group(1)} Gold", text)
    # Strip remaining {{...}} calls
    text = re.sub(r"\{\{[^{}]+\}\}", "", text)
    return text.strip()


def clean_text(text: str) -> str:
    """Strip wiki markup, collapse whitespace."""
    text = strip_links(text)
    text = strip_templates(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or ""


# ── depth-counting template extractor ───────────────────────────────────────

def extract_template_block(wikitext: str, template_name: str) -> str:
    """Return the inner content of {{template_name ...}} using depth-counting.

    Handles nested templates (including {{{style|}}} triple-brace parameters)
    by tracking {{ / }} depth rather than a simple non-greedy regex.
    """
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


# ── slot parser ───────────────────────────────────────────────────────────────

# Matches: '''Primary:''' 4 Metal or '''Masterwork:''' 1 (any)
_SLOT_RE = re.compile(
    r"'''(Primary|Utility|Offense|Defense|Masterwork):'''\s*(\d+)\s*([\w\s\-/()]+?)(?=<br|'''|$)",
    re.IGNORECASE,
)


def parse_slots(stats: str) -> list[dict]:
    """Parse the stats field into a list of {slot_type, qty, material_type} dicts.

    Input example:
        '''Primary:''' 4 Metal <br>'''Utility:''' 2 Cloth <br>'''Masterwork:''' 1 (any)
    """
    slots = []
    for m in _SLOT_RE.finditer(stats):
        slot_type = m.group(1).strip().capitalize()
        qty = int(m.group(2))
        material_type = m.group(3).strip().rstrip(".")
        # Normalize "any" for masterwork
        if material_type.lower() in ("", "any", "(any)"):
            material_type = "any"
        slots.append({"slot_type": slot_type, "qty": qty, "material_type": material_type})
    return slots


# ── tier extraction ───────────────────────────────────────────────────────────

def extract_tier(name: str, fields: dict[str, str]) -> int | None:
    """Try to extract tier from schematic name or template fields."""
    # E.g. "Prowler Armor Schematic" (Tier 2 hidden in description or requires)
    for source in (name, fields.get("description", ""), fields.get("requires", "")):
        m = re.search(r"[Tt]ier\s*(\d)", source)
        if m:
            return int(m.group(1))
    # Roman numeral in description: Tier I..IV
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4}
    for source in (name, fields.get("description", ""), fields.get("requires", "")):
        m = re.search(r"[Tt]ier\s*(IV|III|II|I)\b", source)
        if m:
            return roman[m.group(1)]
    return None


# ── class restriction ─────────────────────────────────────────────────────────

def extract_class_restriction(requires: str) -> str | None:
    """Return class restriction from |requires field, or None."""
    if not requires:
        return None
    for cls in ("Mage", "Rogue", "Warrior"):
        if cls in requires:
            return cls
    return None


# ── acquisition parser ────────────────────────────────────────────────────────

def parse_acquisition(fields: dict[str, str]) -> str | None:
    """Return clean acquisition text, or None."""
    raw = fields.get("acquisition", "") or fields.get("location", "")
    if not raw:
        return None
    return clean_text(raw) or None


# ── armor schematic parser ────────────────────────────────────────────────────

def parse_armor_schematic(page: str, schematic_type: str, wikitext: str) -> dict | None:
    """Parse one armor schematic page → dict for DB row."""
    # Try <onlyinclude> first, then full wikitext
    m = re.search(r"<onlyinclude>(.*?)</onlyinclude>", wikitext, re.DOTALL)
    search_wt = m.group(1) if m else wikitext
    block = extract_template_block(search_wt, "ItemTransformer")
    if not block:
        block = extract_template_block(wikitext, "ItemTransformer")
    if not block:
        print(f"  WARNING: no ItemTransformer in armor page '{page}'", file=sys.stderr)
        return None

    fields = parse_template_fields(block)
    name = clean_text(fields.get("name", "")) or page
    stats_raw = fields.get("stats", "")
    slots = parse_slots(stats_raw)
    tier = extract_tier(name, fields)
    requires_raw = fields.get("requires", "")
    class_restriction = extract_class_restriction(requires_raw)
    acquisition = parse_acquisition(fields)

    return {
        "name": name,
        "schematic_type": schematic_type,
        "tier": tier,
        "class_restriction": class_restriction,
        "slots": json.dumps(slots),
        "acquisition": acquisition,
        "requires": clean_text(requires_raw) or None,
    }


# ── weapon schematic parser ───────────────────────────────────────────────────

def parse_weapon_schematic(page: str, weapon_type: str, wikitext: str) -> dict | None:
    """Parse one weapon schematic page → dict for DB row."""
    m = re.search(r"<onlyinclude>(.*?)</onlyinclude>", wikitext, re.DOTALL)
    search_wt = m.group(1) if m else wikitext
    block = extract_template_block(search_wt, "ItemTransformer")
    if not block:
        block = extract_template_block(wikitext, "ItemTransformer")
    if not block:
        print(f"  WARNING: no ItemTransformer in weapon page '{page}'", file=sys.stderr)
        return None

    fields = parse_template_fields(block)
    name = clean_text(fields.get("name", "")) or page
    stats_raw = fields.get("stats", "")
    slots = parse_slots(stats_raw)
    tier = extract_tier(name, fields)
    acquisition = parse_acquisition(fields)
    requires_raw = fields.get("requires", "")

    return {
        "name": name,
        "weapon_type": weapon_type,
        "tier": tier,
        "slots": json.dumps(slots),
        "acquisition": acquisition,
        "requires": clean_text(requires_raw) or None,
    }


# ── rune schematic parser ─────────────────────────────────────────────────────

_MATERIAL_ROW_RE = re.compile(
    r"\|\s*\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*\|\|\s*(\d+)"
)


def parse_rune_schematic(
    page: str, schematic_wt: str, rune_page: str, rune_wt: str
) -> dict | None:
    """Parse one rune schematic page and its associated rune item page."""
    # Find schematic name from ItemTransformer or page title
    m = re.search(r"<onlyinclude>(.*?)</onlyinclude>", schematic_wt, re.DOTALL)
    search_wt = m.group(1) if m else schematic_wt
    block = extract_template_block(search_wt, "ItemTransformer")
    if not block:
        block = extract_template_block(schematic_wt, "ItemTransformer")

    name = page  # fallback
    tier = None
    acquisition = None
    if block:
        fields = parse_template_fields(block)
        name = clean_text(fields.get("name", "")) or page
        tier = extract_tier(name, fields)
        acquisition = parse_acquisition(fields)

    # Extract materials from "== Materials required ==" section
    materials = []
    mat_section_m = re.search(
        r"== Materials required ==\s*\n(.*?)(?:\n==|\Z)", schematic_wt, re.DOTALL
    )
    if mat_section_m:
        mat_section = mat_section_m.group(1)
        for rm in _MATERIAL_ROW_RE.finditer(mat_section):
            mat_name = rm.group(1).strip()
            qty = int(rm.group(2))
            materials.append({"material": mat_name, "qty": qty})

    # Extract rune name and effect from rune item page
    rune_name = rune_page or ""
    rune_effect = None
    rune_type = None
    if rune_wt:
        rune_block = extract_template_block(rune_wt, "ItemTransformer")
        if rune_block:
            rune_fields = parse_template_fields(rune_block)
            rune_name = clean_text(rune_fields.get("name", "")) or rune_page
            # Effect is in the stats field for rune items
            raw_stats = rune_fields.get("stats", "")
            rune_effect = clean_text(raw_stats) or None
            # Rune type from item type field or description
            rune_type_raw = rune_fields.get("type", "") or rune_fields.get("itemtype", "")
            rune_type = clean_text(rune_type_raw) or None

    return {
        "name": name,
        "rune_name": rune_name,
        "rune_type": rune_type,
        "tier": tier,
        "materials": json.dumps(materials),
        "rune_effect": rune_effect,
        "acquisition": acquisition,
    }


# ── entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Parse DAI schematic raw JSON into structured JSON files"
    )
    ap.add_argument("raw_json",    help="Input: dai_schematics_raw.json")
    ap.add_argument("armor_json",  help="Output: inquisition_armor_schematics.json")
    ap.add_argument("weapon_json", help="Output: inquisition_weapon_schematics.json")
    ap.add_argument("rune_json",   help="Output: inquisition_rune_schematics.json")
    args = ap.parse_args()

    raw_path = Path(args.raw_json)
    if not raw_path.exists():
        print(f"ERROR: raw JSON not found: {raw_path}", file=sys.stderr)
        sys.exit(1)

    with open(raw_path, encoding="utf-8") as f:
        raw = json.load(f)

    # ── Armor schematics ──────────────────────────────────────────────────────
    armor_records: list[dict] = []
    seen_armor: set[str] = set()
    for entry in raw.get("armor_schematics", []):
        rec = parse_armor_schematic(entry["page"], entry["type"], entry["wikitext"])
        if rec and rec["name"] not in seen_armor:
            seen_armor.add(rec["name"])
            armor_records.append(rec)
    armor_records.sort(key=lambda r: r["name"])

    # ── Weapon schematics ─────────────────────────────────────────────────────
    weapon_records: list[dict] = []
    seen_weapon: set[str] = set()
    for entry in raw.get("weapon_schematics", []):
        rec = parse_weapon_schematic(entry["page"], entry["type"], entry["wikitext"])
        if rec and rec["name"] not in seen_weapon:
            seen_weapon.add(rec["name"])
            weapon_records.append(rec)
    weapon_records.sort(key=lambda r: r["name"])

    # ── Rune schematics ───────────────────────────────────────────────────────
    rune_records: list[dict] = []
    seen_rune: set[str] = set()
    for entry in raw.get("rune_schematics", []):
        rec = parse_rune_schematic(
            entry["page"], entry["wikitext"],
            entry.get("rune_page", ""), entry.get("rune_wikitext", ""),
        )
        if rec and rec["name"] not in seen_rune:
            seen_rune.add(rec["name"])
            rune_records.append(rec)
    rune_records.sort(key=lambda r: r["name"])

    # ── Write output ──────────────────────────────────────────────────────────
    outputs = [
        (args.armor_json,  armor_records,  "Armor schematics"),
        (args.weapon_json, weapon_records, "Weapon schematics"),
        (args.rune_json,   rune_records,   "Rune schematics"),
    ]
    for path_str, records, label in outputs:
        p = Path(path_str)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        print(f"  {label:20s}: {len(records):4d} → {p}")


if __name__ == "__main__":
    main()
