# veilguard merchants – merchants_json

Parses raw merchants JSON into 3 target JSON files.

**Script**: `dav_parse_merchants.py`  
**Input**: `merchants_raw.json`  
**Outputs**: `veilguard_merchants.json`, `veilguard_merchant_shop_ranks.json`, `veilguard_merchant_inventory.json`

## Schemas

**merchants**: `name TEXT, region TEXT, location TEXT, prerequisite TEXT`

**merchant_shop_ranks**: `merchant_name TEXT, faction TEXT, shop_rank INT, allied_strength INT, gold_cost INT, primary_material TEXT, secondary_material TEXT nullable, rare_material TEXT nullable`

**merchant_inventory**: `merchant_name TEXT, name TEXT, category TEXT, type TEXT, amount_1 INT, currency_type_1 TEXT, amount_2 INT nullable, currency_type_2 TEXT nullable`

Currency parsed from `{{DATVCurrency|type=X|N}}` templates; dual-currency entries (e.g., gold + material) are supported.
