# veilguard enchantments – enchantments_json

Parses raw enchantments JSON into 2 target JSON files.

**Script**: `dav_parse_enchantments.py`  
**Input**: `enchantments_raw.json`  
**Outputs**: `veilguard_object_enchantments.json`, `veilguard_ability_enchantments.json`

## Schemas

**object_enchantments**: `enchantment TEXT, shop_rank INT, pool TEXT (Rook|Companions), notes TEXT nullable`  
Deduplicated by (enchantment, shop_rank, pool); sorted by pool/shop_rank/enchantment.

**ability_enchantments**: `ability_name TEXT, enchantment_1 TEXT, enchantment_2 TEXT nullable, shop_rank INT`  
Grouped by ability; at most 2 enchantments per ability ordered by shop_rank ascending.
`enchantment_1` = lower rank; `enchantment_2` = higher rank (nullable if only one exists).
Universal enchantments use `ability_name = "Universal"`.
