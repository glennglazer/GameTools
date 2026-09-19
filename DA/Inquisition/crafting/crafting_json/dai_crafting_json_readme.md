# dai_crafting_json — DAI Crafting Parsers

Three parser scripts that read the raw JSON files produced by the scrapers and write
structured JSON files ready to load into SQLite. Run after the scrapers.

## Scripts

### `dai_parse_schematics.py`

```
python3 dai_parse_schematics.py <dai_schematics_raw.json> \
    <inquisition_armor_schematics.json> \
    <inquisition_weapon_schematics.json> \
    <inquisition_rune_schematics.json>
```

Parses `{{ItemTransformer|...}}` templates from armor and weapon schematic pages.
For rune schematics, also parses the body sections (`== Materials required ==`,
`== Rune created ==`) and the associated rune item's `{{ItemTransformer|...}}`.

**Armor schematics schema**:

| Field | Type | Notes |
|-------|------|-------|
| `name` | TEXT | Schematic display name (from template) |
| `schematic_type` | TEXT | Section type (Helmet/Light Armor/Heavy Armor/etc.) |
| `tier` | INTEGER | Nullable; extracted from name or description |
| `class_restriction` | TEXT | Nullable; Mage/Rogue/Warrior |
| `slots` | TEXT | JSON list of `{slot_type, qty, material_type}` |
| `acquisition` | TEXT | Nullable; cleaned acquisition text |
| `requires` | TEXT | Nullable; full requires field text |

**Weapon schematics schema**: same as armor but `weapon_type` instead of `schematic_type`/`class_restriction`.

**Rune schematics schema**:

| Field | Type | Notes |
|-------|------|-------|
| `name` | TEXT | Schematic page name |
| `rune_name` | TEXT | Rune item produced |
| `rune_type` | TEXT | Nullable; type from rune item page |
| `tier` | INTEGER | Nullable |
| `materials` | TEXT | JSON list of `{material, qty}` |
| `rune_effect` | TEXT | Nullable; cleaned stats from rune item page |
| `acquisition` | TEXT | Nullable |

**Slot types** (in `slots` JSON): `Primary`, `Utility`, `Offense`, `Defense`, `Masterwork`.
`material_type` is `"any"` for Masterwork slots (accepts any masterwork or critical material).

---

### `dai_parse_materials.py`

```
python3 dai_parse_materials.py <dai_materials_raw.json> \
    <inquisition_crafting_materials.json> \
    <inquisition_masterwork_materials.json> \
    <inquisition_critical_materials.json>
```

Parses `{{CraftingMaterialTransformer|...}}` (regular) and `{{MasterworkMaterialTransformer|...}}`
(masterwork) templates. Critical materials are parsed from the wikitable on the critical
materials index page (no individual pages).

**Regular materials schema**:

| Field | Type | Notes |
|-------|------|-------|
| `name` | TEXT | Material name |
| `material_type` | TEXT | Cloth / Leather / Metal |
| `tier` | INTEGER | Nullable; 1–4 |
| `primary` | TEXT | Nullable; "Low/Medium/High armor rating" |
| `staff_damage_type` | TEXT | Nullable; e.g. "cold", "lightning" (Cloth staves only) |
| `acquisition` | TEXT | Nullable; how to obtain |
| `value` | INTEGER | Nullable; gold value from `{{CurrencyInquisition|N}}` |

**Masterwork materials schema**:

| Field | Type | Notes |
|-------|------|-------|
| `name` | TEXT | Material name (may include disambiguation: "Fade-Touched Cotton (Heal)") |
| `material_type` | TEXT | Cloth / Leather / Metal |
| `effect` | TEXT | Nullable; bonus effect description |
| `tier` | INTEGER | Nullable |
| `location` | TEXT | Nullable |
| `acquisition` | TEXT | Nullable |
| `value` | INTEGER | Nullable |

**Critical materials schema**:

| Field | Type | Notes |
|-------|------|-------|
| `name` | TEXT | Material name |
| `chance` | INTEGER | % chance to amplify all stats by 10% |
| `acquisition` | TEXT | Nullable; how to obtain |

---

### `dai_parse_potions.py`

```
python3 dai_parse_potions.py <dai_potions_raw.json> \
    <inquisition_potion_recipes.json> \
    <inquisition_potion_upgrade_costs.json> \
    <inquisition_potion_effects.json> \
    <inquisition_potion_dependencies.json>
```

Parses recipe table sections (ingredients + gold cost), item pages (effects), and
herbs upgrade cost tables (one-time upgrade costs per potion).

**Potion recipes schema** (14 rows — excludes Healing Potion):

| Field | Type | Notes |
|-------|------|-------|
| `name` | TEXT | Potion/tonic/grenade name |
| `type` | TEXT | Potion / Tonic / Grenade |
| `gold` | INTEGER | Base crafting cost in gold |
| `ingredients` | TEXT | JSON `{herb_name: qty, ...}` |

**Upgrade costs schema** (one row per upgrade per potion):

| Field | Type | Notes |
|-------|------|-------|
| `potion` | TEXT | Potion name (FK to effects table) |
| `upgrade_name` | TEXT | Upgrade name (Duration I / Power I / etc.) |
| `ingredients` | TEXT | JSON `{herb_name: qty, ...}` for this upgrade |

**Potion effects schema** (15 rows — includes Healing Potion):

| Field | Type | Notes |
|-------|------|-------|
| `name` | TEXT | Potion name |
| `type` | TEXT | Potion / Tonic / Grenade |
| `effect` | TEXT | Nullable; cleaned stats/effect text |

**Potion dependencies schema**:

| Field | Type | Notes |
|-------|------|-------|
| `potion` | TEXT | The dependent potion |
| `required_potion` | TEXT | The prerequisite that must be unlocked first |

## Parsing Details

### Template field extraction

All three parsers use `extract_template_block()` (depth-counting) to handle
`{{{style|}}}` triple-brace template parameters and `parse_template_fields()` with
`[ \t]*=[ \t]*` (not `\s*=\s*`) to avoid the newline-consumption bug where empty-value
fields like `|restriction =\n` would cause `(.*?)` to start at the next field's name.

### Currency

`{{CurrencyInquisition|N}}` → `N` (Gold). DAI uses a single currency (Gold) with no
silver/bronze conversion needed, unlike DA2 which uses `{{Currency|N}}` in bronze.

### Slot parsing

Stats fields in `{{ItemTransformer|...}}` use the format:
```
'''Primary:''' 4 Metal <br>'''Utility:''' 2 Cloth <br>'''Masterwork:''' 1 (any)
```

The `parse_slots()` function extracts each `(slot_type, qty, material_type)` triplet
using a regex that matches `'''SlotName:''' N MaterialType` patterns.
