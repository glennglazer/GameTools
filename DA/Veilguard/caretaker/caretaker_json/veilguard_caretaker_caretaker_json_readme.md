# veilguard caretaker – caretaker_json

Parses raw caretaker JSON into 3 target JSON files.

**Script**: `dav_parse_caretaker.py`  
**Input**: `caretaker_raw.json`  
**Outputs**: `veilguard_caretaker_ranks.json`, `veilguard_mementos.json`, `veilguard_materials.json`

## Schemas

**caretaker_ranks**: `rank INT, caretaker_power_needed INT`

**mementos**: `name TEXT, location TEXT, power INT`

**materials**: `material TEXT, rarity TEXT, merchants JSON`  
The `merchants` field is `{MerchantName: [[exchange_material, exchange_amount, received_amount], ...]}`.  
Exchange parsing handles `DATVCurrency` templates in the form `"N for {{DATVCurrency|type=X|M}}"`.
