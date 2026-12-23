# veilguard caretaker – caretaker_sql

Loads caretaker JSON files into `DA/database/gametools.sqlite3`.

**Script**: `create_or_update_dav_caretaker.py`  
**Tables**: `veilguard_caretaker_ranks`, `veilguard_mementos`, `veilguard_materials`

## Notes

The `merchants` column in `veilguard_materials` is stored as a JSON text string.
All three tables use full-replace with diff detection.
Unique indexes: `idx_dav_caretaker_rank` on `rank`, `idx_dav_memento_name` on `name`,
`idx_dav_material_name` on `material`.
