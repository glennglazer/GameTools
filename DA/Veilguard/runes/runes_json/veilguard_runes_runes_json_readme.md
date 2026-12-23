# veilguard runes – runes_json

Parses raw runes JSON into the target schema.

**Script**: `dav_parse_runes.py`  
**Input**: `runes_raw.json`  
**Output**: `veilguard_runes.json`

## Schema

| Column | Type | Notes |
|--------|------|-------|
| `name` | TEXT | Primary key |
| `active_ability` | TEXT | Active ability description |
| `passive_ability` | TEXT | Always-on passive ability |
| `location` | TEXT | Where to obtain the rune |

Records are sorted by name.
