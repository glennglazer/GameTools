# Dragon Age: Inquisition — Crafting Rules and Mechanics

DAI uses a **slot-based schematic** model. Items are not found complete — you craft them
from schematics by filling typed material slots. Use alongside the `inquisition_*` tools.
All DLCs (Jaws of Hakkon, The Descent, Trespasser) are assumed installed.

---

## Schematics

A schematic defines:
- The item's base properties and type
- A set of **typed material slots** (Primary, Utility, Offense, Defense, Masterwork)
- A class restriction (some light/medium/heavy armor is class-restricted)

The `slots` column is JSON: `[{"slot_type": "Primary", "qty": 4, "material_type": "Metal"}, ...]`

### Slot Types

| Slot | Effect |
|---|---|
| Primary | Governs armor rating (armor) or base damage (weapons) |
| Utility | Adds moderate stats |
| Offense | Boosts offensive stats |
| Defense | Boosts defensive stats |
| Masterwork | Accepts masterwork or critical material |

### Schematic Tables

| Table | Contents |
|---|---|
| `inquisition_armor_schematics` | ~219 helmets, light/medium/heavy armor |
| `inquisition_weapon_schematics` | ~291 swords, staves, bows, daggers, etc. |
| `inquisition_rune_schematics` | ~24 rune schematics |

---

## Armor Stats Formula

**Armor rating = Primary_qty × Tier_Multiplier**

| Tier | Multiplier |
|---|---|
| 1 | 5.5 |
| 2 | 7.5 |
| 3 | 11.0 |
| 4 | 13.5 |

A Tier 4 armor schematic with 10 Primary slots yields 10 × 13.5 = 135 armor rating.

### Class Restrictions

- Light armor → Mage only
- Medium armor → Rogue only
- Heavy armor → Warrior only

**Exception**: using Silverite, Snoufleur Skin, or Dales Loden Wool in a Primary slot
removes the class restriction entirely.

---

## Weapon Stats Formula

**Base damage = Primary_qty × WeaponType_TierValue** (rounded to nearest integer)

**DPS display = Base_Damage × UI_DPS_Multiplier**

| Weapon category | DPS Multiplier |
|---|---|
| Single-Blade Dagger | 1.40 |
| Dual-Blade AoE | 1.20 |
| Bow, Bianca, Staff, One-Handed | 1.00 |
| Greatsword | 0.80 |
| Maul, Greataxe | 0.70 |

---

## Materials

### Crafting Materials

Standard materials (Cloth, Leather, Metal) fill non-Masterwork slots.

The `inquisition_crafting_materials` table stores:
- `material_type` — Cloth / Leather / Metal
- `tier` — 1–4
- `primary` — "Low/Medium/High armor rating" per primary slot unit
- `staff_damage_type` — Cloth only: what element the staff deals (NULL for non-staves)
- `acquisition` — where to find or purchase

### Masterwork Materials

Masterwork materials fill the Masterwork slot and grant a **guaranteed special effect**
(e.g., "Abilities cost 7.5% less Mana/Stamina").

The `inquisition_masterwork_materials` table stores:
- `material_type`, `tier`, `effect`, `location`, `acquisition`, `value`

### Critical Materials

Critical materials also fill the Masterwork slot but work differently:
- `chance`% probability that **all stats** are amplified by 10%
- On a miss: the critical material AND all crafting materials are consumed; item still created
  without the bonus

The `inquisition_critical_materials` table: `name, chance, acquisition`.

---

## Potions

Potions are crafted separately from gear. Crafting a potion requires herbs (not materials).

- `inquisition_potion_recipes` — base cost (gold + herb JSON) per craft
- `inquisition_potion_effects` — effect text; includes the Healing Potion (auto-restocked; no recipe)
- `inquisition_potion_upgrade_costs` — one-time herb cost to unlock a permanent upgrade level

**Healing Potion** is auto-restocked at Inquisition bases and camps. It has no recipe in
`inquisition_potion_recipes` but does appear in effects and upgrade_costs tables.

---

## Key Tools

- `inquisition_armor_schematics(name, tier, class_restriction)` — armor lookup
- `inquisition_weapon_schematics(name, weapon_type, tier)` — weapon lookup
- `inquisition_rune_schematics(name)` — rune schematic lookup
- `inquisition_crafting_materials(name, material_type, tier)` — standard material lookup
- `inquisition_masterwork_materials(name, material_type, effect)` — masterwork lookup
- `inquisition_critical_materials()` — all critical crafting materials
- `inquisition_potions(name)` — potion effects + crafting cost + upgrade costs
