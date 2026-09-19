# dai_crafting_parse — DAI Crafting Scrapers

Three scraper scripts that fetch raw wikitext from `dragonage.fandom.com` and write
local JSON files for the downstream parsers. Run these first when bootstrapping or
refreshing the DAI crafting database.

## Scripts

### `dai_scrape_schematics.py`

Fetches all armor, weapon, and rune schematic pages.

```
python3 dai_scrape_schematics.py <output_json>
```

**Output**: `dai_schematics_raw.json`

| Key | Content |
|-----|---------|
| `armor_schematics` | list of `{page, type, wikitext}` — ~450 pages across 10 armor sections |
| `weapon_schematics` | list of `{page, type, wikitext}` — ~310 pages across 21 weapon sections |
| `rune_schematics` | list of `{page, wikitext, rune_page, rune_wikitext}` — ~24 schematic + 24 rune item pages |

Enumerates schematic page names via `{{:PageName|style=...}}` transclusions in each
section of the `Armor_schematics` and `Weapon_schematics` index pages. Rune schematic
names are extracted from `[[PageName]]` links on `Rune_schematics` (section 1).

Rate-limited to 0.3 s per request (`SLEEP = 0.3`).

---

### `dai_scrape_materials.py`

Fetches all regular, masterwork, and critical crafting material pages.

```
python3 dai_scrape_materials.py <output_json>
```

**Output**: `dai_materials_raw.json`

| Key | Content |
|-----|---------|
| `materials` | list of `{page, material_type, wikitext}` — ~72 pages (Cloth/Leather/Metal) |
| `masterwork_materials` | list of `{page, material_type, wikitext}` — ~109 pages |
| `critical_wikitext` | raw wikitext of `Crafting_materials_(critical)` (table format) |

Regular materials are enumerated from sections 2-4 (Cloth/Leather/Metal) of the
`Crafting_materials` index page via `{{:PageName|style=...}}` transclusions.

Masterwork materials are enumerated from the full `Crafting_materials_(masterwork)` page.
Subsection headers (`=== Cloth (masterwork) ===` etc.) assign the `material_type` for
transclusions that follow in that section.

Critical materials have no individual pages — the table on `Crafting_materials_(critical)`
is fetched as a single wikitext block for table-level parsing downstream.

Rate-limited to 0.3 s per request.

---

### `dai_scrape_potions.py`

Fetches recipe table sections, individual potion/tonic/grenade item pages, and herb
upgrade cost sections.

```
python3 dai_scrape_potions.py <output_json>
```

**Output**: `dai_potions_raw.json`

| Key | Content |
|-----|---------|
| `recipe_sections` | list of `{type, wikitext}` — 3 sections (Potion/Tonic/Grenade) from `Recipes_(Inquisition)` |
| `item_pages` | list of `{item_page, recipe_page, type, wikitext}` — 14 item pages (no Healing Potion) |
| `herbs_sections` | list of `{name, wikitext}` — 15 upgrade tables from `Herbs_(Inquisition)` |

Recipe item pages are extracted from `{{:ItemPage|style=iconmini}}` transclusions in the
recipe table (column 2 of each data row). The Healing Potion is **not** in the recipe
sections (it is auto-restocked and has no recipe) but IS included in `herbs_sections`.

Sections scraped from `Herbs_(Inquisition)`:

| Section | Potion |
|---------|--------|
| 9 | Healing Potion |
| 10 | Lyrium Potion |
| 11 | Regeneration Potion |
| 13–17 | Antivan Fire, Confusion Grenade, Healing Mist, Jar of Bees, Pitch Grenade |
| 19–25 | Cold Resistance Tonic, Electrical Resistance Tonic, Fire Resistance Tonic, Mighty Offense Tonic, Rock Armor Tonic, Spirit Resistance Tonic, Tears of the Dead |

Rate-limited to 0.3 s per request (~32 HTTP calls total).

## Expected Record Counts

| Source | Count |
|--------|-------|
| Armor schematics | ~450 |
| Weapon schematics | ~310 |
| Rune schematics | ~24 |
| Regular materials | ~72 |
| Masterwork materials | ~109 |
| Critical materials | 1 page |
| Recipe items | 14 |
| Herbs upgrade sections | 15 |

## Notes

- All scraper scripts use `urllib.request` (no third-party HTTP library) and the
  MediaWiki `action=parse` API with `User-Agent: GameTools-Scraper/1.0`.
- If the wiki returns an error for a page, the script logs a WARNING and stores an
  empty `wikitext` string; downstream parsers handle empty wikitext gracefully.
- DLC assumption: all DLCs (Jaws of Hakkon, The Descent, Trespasser) are assumed
  installed. Skyhold upgrades (logging stands, quarries) are excluded.
