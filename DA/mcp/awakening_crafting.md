# Dragon Age: Origins — Awakening Crafting Rules and Mechanics

Awakening extends all three DAO crafting skills with Tier 4 recipes and adds an entirely
new system: **Runecrafting**. All Awakening data is in the separate Awakening database
(`DA/Awakening/database/gametools.sqlite3`), queried by the `awakening_*` tools.

---

## Extended Crafting (Herbalism, Poison-Making, Trap-Making)

### Tier 4 Only

Awakening adds exactly 10 herbalism + 4 poison/grenade + 4 trap-making recipes, all at
Tier 4 (Master rank required). No lower-tier recipes are added; DAO Tiers 1–3 are unchanged.

### New Herbalism Type: Stamina

Awakening introduces **Stamina** draughts — a new type absent from DAO. Lesser through
Master Stamina Draught are among the 10 new herbalism recipes.

### Multi-Element Damage

Awakening's Elemental Coating / Elemental Grenade / Elemental Trap deal damage across
five elements simultaneously (cold, electricity, fire, nature, spirit). The DB stores
`damage_type` as a sorted comma-joined string and `power` as the total damage across all types.

| Item | damage_type | power |
|---|---|---|
| Elemental Coating | cold, electricity, fire, nature, spirit | 10 |
| Elemental Grenade | cold, electricity, fire, nature, spirit | 150 |
| Elemental Trap | cold, electricity, fire, nature, spirit | 200 |

Dispel items (Dispel Coating, Dispel Grenade, Dispel Trap) have NULL damage_type and NULL power.

---

## Runecrafting

Runecrafting is entirely new to Awakening. Runes slot into weapons and armor to add
persistent effects. Rook's runecrafting skill must be leveled to craft higher-tier runes.

### Rune Types

- **Weapon runes**: slot into weapons; modify on-hit damage, resist penetration, etc.
- **Armor runes**: slot into armor; modify resistances, defense, threat generation, etc.
- **Hybrid runes**: single-power, available from specific sources; not tiered

Non-hybrid runes have 7 levels: **Novice → Journeyman → Expert → Master → Grandmaster →
Masterpiece → Paragon**.

### Skill Tiers

| Skill Level | Character Level | Rune Levels Unlocked |
|---|---|---|
| Runecrafting | 20 | Journeyman, Expert |
| Apprentice | 23 | Master |
| Journeyman | 26 | Grandmaster |
| Expert | 30 | Masterpiece, Paragon |

The `awakening_runecrafting_skill` table stores these thresholds.

### Crafting — Binary Tree

Each level up the rune tree doubles the material required. At level n (n=1 at Journeyman,
n=7 at Paragon):

- **Novice runes needed**: 2^(n−1)
- **Blank Runestones needed**: 2^n − 1
- **Regular Etching Agents**: a(n) = 2·a(n−1) + n, seed a(3)=3
- **Dweomer Etching Agents**: a(n) = 2·a(n−1) + n, seed a(1)=1

The `awakening_runecrafting_costs` table stores Novice rune and support-item sell values.
**Buy price from Yuriah = sell value × 1.1** (round to nearest copper).

### Tracing Acquisition

A **tracing** is a template required to craft any level of a given rune type. Each tracing
is obtained from specific sources (looted, Yuriah upgrades, etc.). The
`awakening_runecrafting_tracing_acquisition` table has one row per tracing with a JSON column
per rune level (journeyman through paragon) listing sources.

Yuriah upgrade-gated sources appear as `"Yuriah (+N upgrade/upgrades)"` in the sources list.
The **Barrier rune** exists in the runes tables but has **no tracing entry** — its tracing is
unobtainable in normal play.

### Key Tools

- `awakening_runecrafting_rune(name, type)` — look up rune effects by name and/or type (Armor/Weapon)
- `awakening_runecrafting_tracing(name, type)` — where to get tracings for a rune type
- `awakening_runecrafting_costs(name)` — sell/buy prices for Novice runes and support items
- `awakening_runecrafting_skill()` — skill tier table with character-level requirements
