# veilguard enchantments – enchantments_parse

Scrapes object and ability enchantments from the wiki.

**Script**: `dav_scrape_enchantments.py`  
**Source page**: `Enchantments_(The_Veilguard)`  
**Output**: `../enchantments_json/enchantments_raw.json`

## Sections

**Object enchantments** (sections 3–9):
- Sections 3–6: Rook pool (Weapon, Armor, Helm/Vitaar, Amulet/Ring)
- Sections 8–9: Companions pool (Weapon, Armor)

**Ability enchantments** (sections 11–14):
- Section 11: Universal enchantments (simple 2-column table)
- Sections 12–14: Warrior, Rogue, Mage class tables (rowspan-based for abilities with 2 enchantments)

**Must run in Docker** — host Python 3.13 lacks `_ssl`.
