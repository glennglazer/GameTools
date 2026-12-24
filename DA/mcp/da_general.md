# DA GameTools — General Query Rules

This document covers cross-game conventions that apply to all five Dragon Age games (Origins,
Awakening, DA2, Inquisition, Veilguard) and all crafting systems. Game-specific mechanics are
in the individual RAG docs for each game.

---

## Two Databases

The DA family uses two SQLite files:

| Database path | Tables |
|---|---|
| `DA/database/gametools.sqlite3` | `origins_*`, `da2_*`, `inquisition_*`, `veilguard_*` |
| `DA/Awakening/database/gametools.sqlite3` | `awakening_*` (also contains copies of `origins_*` and `da2_*` rows) |

When answering questions about DAO:A content, the `awakening_*` tools query the Awakening DB.
All other tools query the main DA DB. Never mix the two for a single calculation without noting it.

---

## Crafting System Evolution

Each game uses a fundamentally different crafting model:

| Game | Model | Key mechanic |
|---|---|---|
| Dragon Age: Origins | Ingredient-based | Collect physical items; combine at a crafting station |
| Awakening | Ingredient-based + Runecrafting | Same as DAO plus a binary-tree rune system |
| Dragon Age 2 | Node-discovery | Finding a resource node unlocks unlimited uses for that ingredient count |
| Inquisition | Slot-based schematics | Choose a schematic, fill typed material slots; material tier determines stats |
| Veilguard | Find-and-upgrade | Items are looted/purchased; upgraded at the Caretaker; enchanted at the Enchanter |

---

## Cross-Game Queries — Explicit Absence Rule

When a question spans multiple games, **address every game explicitly**, even when the answer
for one or more games is that the system does not exist.

**Do not silently omit a game.** A missing section is indistinguishable from an oversight.

Example:
> **DA2 — Traps**: Dragon Age 2 has no trap-making system. Rogue abilities replace that role.

This rule applies to:
- Crafting systems that exist in some games but not others (runes in DAO:A only;
  schematics only in DAI; Caretaker only in DAV)
- Item stats that differ structurally across games
- Mechanic differences that make a cross-game comparison misleading without context

---

## Partial Data — NULL Fields

Some fields are NULL when the scraper returned no data for a given item. When a query returns
NULL for a field expected to have a value, note it explicitly rather than silently omitting the
field or guessing a value.

---

## Mechanic Doesn't Exist vs. Data Missing

Distinguish clearly:

1. **The mechanic doesn't exist in this game.** Example: DA2 has no trap-making.
   State this as a game design fact.

2. **The mechanic exists but the data hasn't been loaded yet.** Example: if a table is empty.
   State this as a data gap, not a game design fact.

---

## Table Prefixes at a Glance

| Prefix | Game |
|---|---|
| `origins_` | Dragon Age: Origins |
| `awakening_` | Dragon Age: Origins — Awakening |
| `da2_` | Dragon Age 2 |
| `inquisition_` | Dragon Age: Inquisition |
| `veilguard_` | Dragon Age: The Veilguard |
