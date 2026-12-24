# Dragon Age: The Veilguard — Crafting Rules and Mechanics

DAV has no traditional crafting: items are **found or purchased**, then improved at the
Caretaker (level/rarity upgrades) and the Enchanter (enchantments). Use alongside the
`veilguard_*` tools.

---

## Items

### Owners

Every item is tied to exactly one character:
- **Rook** — the player character (Mage, Rogue, or Warrior)
- **Companions** — Davrin, Taash, Lace, Lucanis, Bellara, Emmrich, Neve

Rook's items and companion items cannot be swapped. Companion items are
companion-specific — an item for Davrin cannot be used by Emmrich.

### Item Tables

| Table | Key columns |
|---|---|
| `veilguard_weapons` | name, type, owner, unique, base_rarity, damage stats (8 REAL), effects JSON, acquisition JSON |
| `veilguard_armor` | name, type (Light/Medium/Heavy), owner, unique, base_rarity, defense stats nullable, ab_damage stats, effects JSON, acquisition JSON |
| `veilguard_accessories` | name, type (Amulet/Belt/Ring/Keepsake/Trinket), owner, base_rarity, maximum_healing (Belt only), all_effects / mage_effects / rogue_effects / warrior_effects JSON |

### Rarity Levels

Common · Uncommon · Rare · Epic · Legendary · Unique

Unique items have only base damage stats (no per-rarity progression).

### Accessories — Class-Specific Effects

Some Rook amulets have different effects per class. These use `mage_effects`,
`rogue_effects`, `warrior_effects` JSON columns (all with the same `{"Effect 1": ..., "Effect 2": ..., "Effect 3": null, "Effect 4": null}` format). Items with class-uniform effects use `all_effects`.

Non-amulet accessories always use `all_effects`.

### Disambiguation Names

A small number of items share an in-game name but are distinct items (different wiki pages
and different stats). These are stored with their wiki disambiguation suffix, e.g.:
- "Dark Shard (rogue)" and "Dark Shard (warrior)" are different items
- "Reinforced Longbow (The Veilguard)" is a namespace disambiguation

---

## Caretaker — Upgrades

### Caretaker Power

Caretaker Power (CP) determines what level and rarity cap the Caretaker can apply to items.
The `veilguard_caretaker_ranks` table maps rank name → CP threshold.

| Rank | CP needed |
|---|---|
| Rank 1 | 0 |
| Rank 2 | varies |
| Rank 3 | varies |
| Rank 4 | varies |
(query the table for exact values)

### Sources of Caretaker Power

- **Mementos** — the primary source; 183 total. Each grants 100 CP.
  Found in the world or purchased from merchants.
- **Quest completions** — completing "Regrets of the Dread Wolf", "The Heart of Corruption",
  and "Sea of Blood" each grants CP.

The `veilguard_mementos` table: `name, location, power`.

### Upgrade Materials

Upgrading item level or rarity requires materials.
The `veilguard_materials` table: `material, rarity, merchants` (JSON: `{MerchantName: [[exchange_material, exchange_amount, received_amount], ...]}`).

---

## Enchanting

### Object Enchantments

Object enchantments slot into weapons, armor, helms/vitaar, amulets, rings, and companion weapons/armor.

The `veilguard_object_enchantments` table: `enchantment, shop_rank, pool, notes`.

**Pool** determines who can use the enchantment:
- `Rook` — only Rook's gear
- `Companions` — only companion gear

**Shop Rank** (1–10 roughly) gates when the enchantment becomes available at the Enchanter's shop.
Higher shop rank = stronger enchantment.

### Ability Enchantments

Ability enchantments modify Rook's specific abilities. Companions cannot use ability enchantments.

The `veilguard_ability_enchantments` table: `ability_name, enchantment_1, enchantment_2 (nullable), shop_rank`.
`ability_name = "Universal"` for enchantments that apply to any ability.

---

## Runes

Runes slot into **Solas's Lyrium Dagger**, which has exactly 3 rune slots.
Unlike DAO:A runecrafting, DAV runes are found or purchased — not crafted from components.

The `veilguard_runes` table: `name, active_ability, passive_ability, location`.

Rune swapping can be done at any time outside of combat or cooldown — no Caretaker needed.

---

## Merchants

### Faction Merchants (6)

Amylia (Veil Jumpers), Fletcher (Antivan Crows), Lorelei (Shadow Dragons),
Vorgoth (Mourn Watch), Mateo (Lords of Fortune), Holden (Grey Wardens).

Faction merchants start at Rank 2 and can be upgraded to Rank 4. Each upgrade
requires a specific allied strength level plus gold and materials.

**Story note**: after "A Warden's Best Friend", Rook chooses Minrathous (→ Fletcher shop
destroyed) or Treviso (→ Lorelei shop destroyed). Query `veilguard_merchant_shop_ranks`
for upgrade costs.

### General Merchants

Non-faction shops scattered across the game world. Some are gated by quest completion.

### Merchant Tables

| Table | Contents |
|---|---|
| `veilguard_merchants` | name, region, location, prerequisite (all merchants) |
| `veilguard_merchant_shop_ranks` | merchant_name, faction, shop_rank, allied_strength, gold_cost, materials (faction only) |
| `veilguard_merchant_inventory` | merchant_name, name, category, type, amount_1, currency_type_1, amount_2 (nullable), currency_type_2 (nullable) |

Currency types include `gold` and material names like `pure ore`, `flawless crystal`, etc.

---

## Key Tools

- `veilguard_runes(name)` — rune lookup
- `veilguard_caretaker_ranks()` — CP thresholds per rank
- `veilguard_mementos(name, location)` — memento search
- `veilguard_materials(material)` — upgrade material + merchant exchange rates
- `veilguard_object_enchantments(pool, shop_rank)` — object enchantment listing
- `veilguard_ability_enchantments(ability_name)` — ability enchantment lookup
- `veilguard_weapons(name, owner, type)` — weapon search
- `veilguard_armor(name, owner, type)` — armor search
- `veilguard_accessories(name, type, owner)` — accessory search
- `veilguard_merchants(name, region)` — merchant directory
- `veilguard_merchant_inventory(merchant_name)` — what a merchant sells
- `veilguard_merchant_shop_ranks(merchant_name)` — faction shop upgrade costs
