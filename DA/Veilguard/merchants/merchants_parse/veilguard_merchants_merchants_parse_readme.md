# veilguard merchants – merchants_parse

Scrapes all merchant data from the wiki.

**Script**: `dav_scrape_merchants.py`  
**Sources**:
- `Merchants_(The_Veilguard)`: faction and general merchant directory, organized by region sections
- Individual faction merchant pages (Amylia, Fletcher, Lorelei, Vorgoth, Mateo, Holden)

**Output**: `../merchants_json/merchants_raw.json`

## RAG note

After completing quest "A Warden's Best Friend", Rook chooses to save Minrathous or Treviso:
- Save Minrathous → Fletcher (Antivan Crows) becomes permanently unavailable
- Save Treviso → Lorelei (Shadow Dragons) becomes permanently unavailable

The same applies to several general merchants noted on the Merchants_(The_Veilguard) wiki page.

**Must run in Docker** — host Python 3.13 lacks `_ssl`.
