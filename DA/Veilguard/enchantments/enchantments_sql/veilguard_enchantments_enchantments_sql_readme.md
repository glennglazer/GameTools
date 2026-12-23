# veilguard enchantments – enchantments_sql

Loads enchantment JSON files into `DA/database/gametools.sqlite3`.

**Script**: `create_or_update_dav_enchantments.py`  
**Tables**: `veilguard_object_enchantments`, `veilguard_ability_enchantments`

Unique indexes: `idx_dav_obj_enc` on `(enchantment, pool)`;
`idx_dav_abil_enc` on `(ability_name, enchantment_1)`.
Both tables use full-replace with diff detection.
