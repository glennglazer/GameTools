# veilguard items – items_parse

Scrapes weapons, armor, and accessories from individual item pages on the wiki.

**Script**: `dav_scrape_items.py`  
**Strategy**: iterates over item subcategories via `action=query&list=categorymembers`,
fetches each item page's wikitext, and parses the `ItemInfoBoxVeilguard` template.

**Output**: `../items_json/items_raw.json` with keys `weapons`, `armor`, `accessories`

## Weapon subcategories (17 non-unique + unique)

Axes, Broadswords, Companion weapons, Daggers, Mageknives and spellblades, Scepters,
Great axes, Heaters, Longbows, Longswords, Mauls, Orbs, Rapiers, Sabers, Shortbows,
Staves, Targes, Unique weapons.

## Owner detection

- If `|companion = [[Name]]` is present in the infobox → companion name (short form)
- Otherwise → "Rook"

## Unique flag

An item is marked unique if it appears in `Category:Dragon_Age:_The_Veilguard_unique_weapons`
or if the damage field has a bare `N Physical` format (no Start/Per rarity/Per level).

## Stat format

Regular: `Start: N.NN TypeName\nPer rarity: +N.NN\nPer level: +N.NN\nMaximum: N`  
Unique: `N TypeName (base damage)` (single base value, no per-rarity progression)

**Must run in Docker** — host Python 3.13 lacks `_ssl`. Network calls: ~200–400 per run.
