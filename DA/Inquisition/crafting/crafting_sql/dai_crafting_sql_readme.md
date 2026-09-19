# dai_crafting_sql — DAI Crafting SQL Loader

One loader script that reads all 10 structured JSON files and writes them to the
DA family SQLite database (`DA/database/gametools.sqlite3`). Run after the parsers.

## Script

### `create_or_update_dai_crafting.py`

```
python3 create_or_update_dai_crafting.py \
    [armor_json weapon_json rune_json \
     materials_json masterwork_json critical_json \
     recipes_json upgrade_costs_json effects_json dependencies_json \
     db_path]
```

All arguments are optional. Defaults point to sibling JSON files in `../crafting_json/`
and to `DA/database/gametools.sqlite3` (computed as 3 `.parent` calls up from the script:
`crafting_sql/` → `crafting/` → `Inquisition/` → `DA/`).

All 10 tables use **full-replace** (DELETE all rows, then re-insert) so the pipeline
is idempotent and safe to re-run.

## Tables Created

### Schematic tables

| Table | Key | Expected rows | Description |
|-------|-----|---------------|-------------|
| `inquisition_armor_schematics` | `name` | ~450 | Armor schematics with slot JSON |
| `inquisition_weapon_schematics` | `name` | ~310 | Weapon schematics with slot JSON |
| `inquisition_rune_schematics` | `name` | ~24 | Rune schematics with materials JSON |

### Material tables

| Table | Key | Expected rows | Description |
|-------|-----|---------------|-------------|
| `inquisition_crafting_materials` | `name` | ~72 | Cloth/Leather/Metal materials |
| `inquisition_masterwork_materials` | `name` | ~109 | Masterwork materials with effects |
| `inquisition_critical_materials` | `name` | ~10 | Critical materials with amplification % |

### Potion tables

| Table | Key | Expected rows | Description |
|-------|-----|---------------|-------------|
| `inquisition_potion_recipes` | `name` | 14 | Base crafting cost + ingredients (no Healing Potion) |
| `inquisition_potion_upgrade_costs` | `(potion, upgrade_name)` | varies | Herb costs per upgrade level |
| `inquisition_potion_effects` | `name` | 15 | Effects text (includes Healing Potion) |
| `inquisition_potion_dependencies` | `(potion, required_potion)` | 0+ | Potion prerequisite pairs |

## Column Details

### Slots JSON format

`inquisition_armor_schematics.slots` and `inquisition_weapon_schematics.slots` store a
JSON list of slot objects:

```json
[
  {"slot_type": "Primary",    "qty": 4, "material_type": "Metal"},
  {"slot_type": "Utility",    "qty": 2, "material_type": "Leather"},
  {"slot_type": "Defense",    "qty": 1, "material_type": "Metal"},
  {"slot_type": "Masterwork", "qty": 1, "material_type": "any"}
]
```

Slot types: `Primary`, `Utility`, `Offense`, `Defense`, `Masterwork`.
`material_type = "any"` for Masterwork slots (accepts masterwork or critical materials).

### Ingredients JSON format

`inquisition_potion_recipes.ingredients` and `inquisition_potion_upgrade_costs.ingredients`
store a JSON dict:

```json
{"Spindleweed": 2, "Rashvine": 1}
```

### Armor rating formula (for query builders)

`Armor Rating = Primary_slot_qty × Tier_Multiplier`

| Tier | Multiplier |
|------|-----------|
| 1 | 5.5 |
| 2 | 7.5 |
| 3 | 11.0 |
| 4 | 13.5 |

### Weapon damage formula

`Base Damage = Primary_slot_qty × Weapon_Type_Tier_Value` (rounded to integer)

### Healing Potion exception

The Healing Potion is auto-restocked at bases/camps and requires no recipe. It is
absent from `inquisition_potion_recipes` but present in `inquisition_potion_effects`
and `inquisition_potion_upgrade_costs`.

## Currency

All gold values are stored as `INTEGER` (Gold only). The in-game `{{CurrencyInquisition|N}}`
template represents amounts already in gold — no silver/bronze conversion applies.
(Compare: DA2 uses `{{Currency|N}}` in bronze, requiring `/10000`/`/100`/`%100` splits.)
