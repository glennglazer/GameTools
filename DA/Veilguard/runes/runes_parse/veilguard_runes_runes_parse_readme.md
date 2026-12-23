# veilguard runes – runes_parse

Scrapes the runes table from the Dragon Age: The Veilguard wiki.

**Script**: `dav_scrape_runes.py`  
**Source page**: `Runes_(The_Veilguard)` — rendered HTML via `prop=text` (DPL-rendered; not wikitext)  
**Output**: `../runes_json/runes_raw.json`

## Notes

The Runes page uses Dynamic Page Lists (DPL) which render at HTML time, not in wikitext.
The scraper fetches `prop=text` (rendered HTML) and parses the resulting `<table>` rows.
Rows may be 4-column (name, active, passive, location) or 5-column (image + name + active + passive + location).

**Must run in Docker** — host Python 3.13 lacks `_ssl`; Docker image has SSL support.
