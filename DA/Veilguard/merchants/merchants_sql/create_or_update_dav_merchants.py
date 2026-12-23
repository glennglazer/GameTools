#!/usr/bin/env python3
"""create_or_update_dav_merchants.py
Loads DAV merchant JSON files into DA/database/gametools.sqlite3.

Tables (3):
  veilguard_merchants            – name, region, location, prerequisite
  veilguard_merchant_shop_ranks  – merchant_name, faction, shop_rank, allied_strength,
                                    gold_cost, primary_material, secondary_material, rare_material
  veilguard_merchant_inventory   – merchant_name, name, category, type,
                                    amount_1, currency_type_1, amount_2, currency_type_2

Usage:
    python3 create_or_update_dav_merchants.py \\
        [<merchants_json> <shop_ranks_json> <inventory_json> [<db_path>]]
"""
import argparse
import json
import pandas as pd
import sqlite3
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).parent.resolve()
_JSON_DIR   = _SCRIPT_DIR.parent / "merchants_json"
_DEFAULT_DB = _SCRIPT_DIR.parent.parent.parent / "database" / "gametools.sqlite3"

_DEFAULTS = {
    "merchants_json":   _JSON_DIR / "veilguard_merchants.json",
    "shop_ranks_json":  _JSON_DIR / "veilguard_merchant_shop_ranks.json",
    "inventory_json":   _JSON_DIR / "veilguard_merchant_inventory.json",
}


def _normalise(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _to_row_set(df: pd.DataFrame) -> frozenset:
    return frozenset(tuple(_normalise(v) for v in row) for row in df.itertuples(index=False))


def full_replace(df: pd.DataFrame, table: str, conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    exists = cur.execute(
        f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'"
    ).fetchone()

    if exists is None:
        if df.empty:
            print(f"     0 rows → {table} (skipped, no data)")
            return
        df.to_sql(table, conn, if_exists="append", method="multi", index=False)
        conn.commit()
        print(f"  {len(df):4d} rows → {table} (new table)")
        return

    df_old = pd.read_sql_query(f"SELECT * FROM {table}", conn)
    old_rows = _to_row_set(df_old.reindex(columns=df.columns))
    new_rows = _to_row_set(df)

    if old_rows == new_rows:
        print(f"     0 changes → {table} ({len(df)} rows unchanged)")
        return

    added   = len(new_rows - old_rows)
    deleted = len(old_rows - new_rows)
    cur.execute(f"DELETE FROM {table}")
    conn.commit()
    df.to_sql(table, conn, if_exists="append", method="multi", index=False)
    conn.commit()

    parts = []
    if added:   parts.append(f"+{added} added")
    if deleted: parts.append(f"-{deleted} deleted")
    print(f"  {len(df):4d} rows → {table} ({', '.join(parts)})")


def _load_json(path: Path) -> list[dict]:
    if not path.exists():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        sys.exit(1)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def create_indexes(conn: sqlite3.Connection) -> None:
    import re as _re
    statements = [
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_merchant_name "
        "ON veilguard_merchants (name)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_merchant_rank "
        "ON veilguard_merchant_shop_ranks (merchant_name, shop_rank)",
        "CREATE INDEX IF NOT EXISTS idx_dav_inv_merchant "
        "ON veilguard_merchant_inventory (merchant_name)",
    ]
    cur = conn.cursor()
    for ddl in statements:
        m = _re.search(r'\bON\s+(\w+)\s*\(', ddl)
        if m:
            tbl = m.group(1)
            if not cur.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
            ).fetchone():
                continue
        cur.execute(ddl)
    conn.commit()


def run_loader(paths: dict, db_path: Path) -> None:
    print("Starting database update for DAV Merchants")
    if not db_path.exists():
        print(f"ERROR: database not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA journal_mode=MEMORY")

    df_merchants  = pd.DataFrame(_load_json(paths["merchants_json"]))
    df_shop_ranks = pd.DataFrame(_load_json(paths["shop_ranks_json"]))
    df_inventory  = pd.DataFrame(_load_json(paths["inventory_json"]))

    full_replace(df_merchants,  "veilguard_merchants",           conn)
    full_replace(df_shop_ranks, "veilguard_merchant_shop_ranks", conn)
    full_replace(df_inventory,  "veilguard_merchant_inventory",  conn)

    create_indexes(conn)
    conn.close()
    print("Database update complete for DAV Merchants (3 tables).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Load DAV merchants JSON into SQLite")
    ap.add_argument("merchants_json",  nargs="?", default=str(_DEFAULTS["merchants_json"]))
    ap.add_argument("shop_ranks_json", nargs="?", default=str(_DEFAULTS["shop_ranks_json"]))
    ap.add_argument("inventory_json",  nargs="?", default=str(_DEFAULTS["inventory_json"]))
    ap.add_argument("db",              nargs="?", default=str(_DEFAULT_DB))
    args = ap.parse_args()

    paths = {
        "merchants_json":  Path(args.merchants_json),
        "shop_ranks_json": Path(args.shop_ranks_json),
        "inventory_json":  Path(args.inventory_json),
    }
    run_loader(paths, Path(args.db))


if __name__ == "__main__":
    main()
