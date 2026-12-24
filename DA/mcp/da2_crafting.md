# Dragon Age 2 — Crafting Rules and Mechanics

DA2 uses a **node-discovery** model fundamentally different from DAO's physical-inventory model.
Use alongside the `da2_crafting_*` tool functions.

---

## Node-Discovery Model

### How Ingredients Work

In DA2 you do not carry ingredient items. Instead, **finding a resource node** increments
a permanent counter for that ingredient. A recipe with `Elfroot: 2` requires that you have
found at least 2 distinct Elfroot nodes anywhere in the game.

**Once a node is discovered, it counts forever** — you never "spend" the node. But the act
maps are rewritten between acts, and nodes you did not discover before an act transition are
**permanently lost**. The Black Emporium DLC (assumed installed) provides catch-up for missed
nodes via their shop.

### Resource Node Locations

The `da2_crafting_resources` table maps each ingredient to its node locations by act.
The composite key is `(name, location, description, act)` — the same resource can appear
multiple times at the same location (distinct nodes), disambiguated by description.

### Crafting Fee

Each recipe has a gold/silver/bronze fee paid at the crafting station. Ingredients themselves
are free once discovered. The `da2_crafting_recipes` table has `Gold`, `Silver`, `Bronze` columns.

---

## Recipe Structure

The `da2_crafting_recipes` table is **wide-format**: one integer column per ingredient
(12 total: Ambrosia, Deathroot, Deep Mushroom, Dragon's Blood, Elfroot, Embrium, Felandaris,
Glitterdust, Lyrium, Orichalcum, Silverite, Spindleweed). Value = number of nodes needed;
0 = not used by this recipe.

### Ingredient Columns (in order)

Ambrosia · Deathroot · Deep Mushroom · Dragon's Blood · Elfroot · Embrium ·
Felandaris · Glitterdust · Lyrium · Orichalcum · Silverite · Spindleweed

---

## Recipe Acquisition

The `da2_crafting_recipe_locations` table stores where each recipe is obtained.
The `act` column is a JSON array of act numbers: `{"acts": [1]}`, `{"acts": [1, 2]}`, etc.

---

## Recipe Types

Recipes use different naming prefixes depending on category:
- Potions → `Recipe: <name>`
- Runes → `Design: <name>`
- Poisons/Grenades → `Formula: <name>`

The crafted item name in `da2_crafting_item_effects` drops the prefix
(e.g., "Recipe: Lyrium Potion" → "Lyrium Potion" in the effects table).

---

## Item Effects

The `da2_crafting_item_effects` table stores the effect text per crafted item.
Multiple effects are joined with `"; "`.

---

## Key Tools

- `da2_crafting_recipe(name)` — look up recipe ingredients and crafting fee
- `da2_crafting_find_by_resource(resource)` — what recipes can I craft given this resource?
- `da2_crafting_resource_locations(resource)` — where to find nodes for an ingredient
