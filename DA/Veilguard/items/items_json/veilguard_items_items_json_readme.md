# veilguard items – items_json

Parses raw items JSON into 3 target JSON files.

**Script**: `dav_parse_items.py`  
**Input**: `items_raw.json`  
**Outputs**: `veilguard_weapons.json`, `veilguard_armor.json`, `veilguard_accessories.json`

## Schemas

**weapons**: `name, type, owner, unique, base_rarity, damage_start, damage_per_rarity, damage_per_level, maximum_damage, stagger_start, stagger_per_rarity, stagger_per_level, maximum_stagger, effects JSON, acquisition JSON`

**armor**: same as weapons but `defense_start/per_rarity/per_level/maximum` (nullable for companions) + `ab_damage_start/per_rarity/per_level/maximum`. Type is Light/Medium/Heavy.

**accessories**: `name, type (Amulet/Belt/Ring/Keepsake/Trinket), owner, base_rarity, maximum_healing (INT nullable – belts only), all_effects JSON nullable, mage_effects JSON nullable, rogue_effects JSON nullable, warrior_effects JSON nullable, acquisition JSON`

Records sorted by (owner, name). Owner values: Rook, Davrin, Taash, Lace, Lucanis, Bellara, Emmrich, Neve.
