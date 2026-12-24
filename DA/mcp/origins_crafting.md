# Dragon Age: Origins — Crafting Rules and Mechanics

This document covers the three crafting skills in DAO: Herbalism, Poison-Making, and
Trap-Making. Use it alongside the `origins_*` tool functions, which query the live database.

---

## Common Mechanics (all three skills)

### Skill Tiers

Each craft has four tiers (1–4). To use a recipe, the character's skill must meet or exceed
the recipe's required tier. Recipes are found as purchasable books or looted items.

| Tier | Typical requirement |
|---|---|
| 1 | Basic skill rank |
| 2 | Journeyman rank |
| 3 | Expert rank |
| 4 | Master rank |

The `origins_*_tiers` tables map each recipe name to its minimum required tier.

### Ingredient Counting

Ingredients are **physical inventory items**. Crafting consumes the listed quantities.
"Unlimited supply" vendors sell an ingredient indefinitely — once found, those crafting
costs are free to repeat. The `origins_*_unlimited_supply` tables list these sources.

### Wide Recipe Table

All three `origins_*_recipes` tables are **wide-format**: up to four ingredient/quantity
column pairs (`ingredient1`/`quantity1` … `ingredient4`/`quantity4`). Unused slots are NULL.

---

## Herbalism

### What It Produces

Health potions, mana potions, stat buffs (sustained effects), injury kits, and the Mabari
Crunch — a consumable that buffs the dog companion. 27 recipes total.

### Effects

The `origins_herbalism_potion_effects` table stores:
- `type` — Health / Mana / Mabari / Injury / Cold/Fire/Nature/Spirit/Electricity Resistance;
  NULL for buff items
- `power` — numeric value at skill point 0; NULL for Mabari and buffs
- `effects` — verbatim wiki description

Health and Mana potions follow the formula `(50 + SP) × N` where SP is the character's
skill points invested and N is a recipe-specific multiplier.

### Key Tools

- `origins_herbalism_recipe(name)` — lookup by exact or partial name; returns ingredients
- `origins_herbalism_ingredient_recipes(ingredient)` — reverse lookup: what can I make?
- `origins_herbalism_supply(ingredient)` — which vendors sell this without limit?

---

## Poison-Making

### What It Produces

Poisons (applied to weapons for on-hit damage/effects) and grenades (thrown AoE items).
25 recipes total: 20 poisons + 5 grenades.

### Type Column

Each recipe has a `type` field: `"poison"` or `"grenade"`. All five DAO grenades are Tier 2.
Awakening-exclusive Tier 4 grenades are in the Awakening database, not here.

### Effects

The `origins_poisons_grenades_effects` table stores:
- `damage_type` — nature, fire, frost, electricity, spirit, mana drain, stamina drain
- `power` — fixed damage per hit (not formula-based, unlike herbalism)
- `effect` — nullable side effect description (NULL stored as NULL, not "None")

### Key Tools

- `origins_poisons_grenades_recipe(name, type)` — lookup; `type` can be "poison" or "grenade"
- `origins_poisons_grenades_ingredient_recipes(ingredient)` — reverse lookup

---

## Trap-Making

### What It Produces

Single-use placed traps. Plans are items crafted into deployable trap objects.
25 recipes total.

### Name Convention

The `name` column in `origins_trap_making_recipes` is the **plan** name (e.g. "Fire Trap Plans").
The `result` column is the crafted item name (e.g. "Fire Trap"). The effects table uses the
result name — always join on `result`, not `name`.

### Effects

The `origins_trap_making_effects` table uses a composite key `(name, power, damage_type)`
because the Poisoned Caltrop Trap has two rows (8 physical + 8 nature damage simultaneously).
Traps with only a debuff have NULL `damage_type` and NULL `power`; their description is in `effect`.

### Key Tools

- `origins_trap_making_recipe(name)` — lookup by plan name or partial match
- `origins_trap_making_ingredient_recipes(ingredient)` — reverse lookup

---

## Acquisition Sources

All three crafting skills share the same acquisition model:
- Recipes/plans/formulae are found as loot or purchased from vendors
- Ingredients are looted from creatures/containers or purchased from vendors
- Bodahn Feddic at Party Camp is the most broadly available unlimited vendor across all three skills
