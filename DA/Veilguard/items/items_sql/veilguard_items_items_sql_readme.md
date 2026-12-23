# veilguard items – items_sql

Loads items JSON files into `DA/database/gametools.sqlite3`.

**Script**: `create_or_update_dav_items.py`  
**Tables**: `veilguard_weapons`, `veilguard_armor`, `veilguard_accessories`

`effects` and `acquisition` columns are stored as JSON text strings.
Accessory effect columns (`all_effects`, `mage_effects`, `rogue_effects`, `warrior_effects`)
are also stored as JSON text strings (NULL when not applicable).

Indexes: `idx_dav_weapon_name` (unique on `name`);
`idx_dav_armor_name` (unique on `name`);
`idx_dav_accessory_name` (unique on `name`).
All three tables use full-replace with diff detection.
