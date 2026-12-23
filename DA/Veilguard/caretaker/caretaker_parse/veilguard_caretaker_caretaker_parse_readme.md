# veilguard caretaker – caretaker_parse

Scrapes caretaker ranks, mementos, and materials from the wiki.

**Script**: `dav_scrape_caretaker.py`  
**Sources**:
- `Caretaker` page section 4 (Shop Rank table)
- `Mementos` page (mementos table)
- `Materials_(The_Veilguard)` page (materials list + per-material merchant exchange text)

**Output**: `../caretaker_json/caretaker_raw.json` with keys `caretaker_ranks`, `mementos`, `materials`

**Must run in Docker** — host Python 3.13 lacks `_ssl`.
