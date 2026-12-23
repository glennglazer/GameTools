# veilguard merchants – merchants_sql

Loads merchants JSON files into `DA/database/gametools.sqlite3`.

**Script**: `create_or_update_dav_merchants.py`  
**Tables**: `veilguard_merchants`, `veilguard_merchant_shop_ranks`, `veilguard_merchant_inventory`

Indexes: `idx_dav_merchant_name` (unique on `name`);
`idx_dav_merchant_rank` (unique on `(merchant_name, shop_rank)`);
`idx_dav_inv_merchant` (non-unique on `merchant_name` for inventory).
All tables use full-replace with diff detection.
