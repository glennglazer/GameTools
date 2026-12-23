# veilguard runes – runes_sql

Loads runes JSON into `DA/database/gametools.sqlite3`.

**Script**: `create_or_update_dav_runes.py`  
**Input**: `../runes_json/veilguard_runes.json`  
**Table**: `veilguard_runes` — unique index on `name`

## Diff detection

Compares incoming rows against the database using `_normalise` + `_to_row_set`.
Skips writes if data is unchanged; otherwise full-replaces and prints `+added/-deleted` summary.
