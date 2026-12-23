#!/usr/bin/env python3
"""create_or_update_dav_items.py
Loads DAV items JSON files into DA/database/gametools.sqlite3.

Tables (3):
  veilguard_weapons      – weapons for Rook and companions
  veilguard_armor        – armor for Rook and companions
  veilguard_accessories  – accessories for Rook and companions

Usage:
    python3 create_or_update_dav_items.py \\
        [<weapons_json> <armor_json> <accessories_json> [<db_path>]]
"""
import argparse
import json
import pandas as pd
import sqlite3
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).parent.resolve()
_JSON_DIR   = _SCRIPT_DIR.parent / "items_json"
_DEFAULT_DB = _SCRIPT_DIR.parent.parent.parent / "database" / "gametools.sqlite3"

_DEFAULTS = {
    "weapons_json":     _JSON_DIR / "veilguard_weapons.json",
    "armor_json":       _JSON_DIR / "veilguard_armor.json",
    "accessories_json": _JSON_DIR / "veilguard_accessories.json",
}


def _normalise(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _to_row_set(df: pd.DataFrame) -> frozenset:
    return frozenset(tuple(_normalise(v) for v in row) for row in df.itertuples(index=False))


def _prep_df(records: list[dict], json_cols: list[str]) -> pd.DataFrame:
    """Serialize any dict/list columns to JSON strings for SQLite storage."""
    df = pd.DataFrame(records)
    for col in json_cols:
        if col in df.columns:
            df[col] = df[col].apply(
                lambda v: json.dumps(v, ensure_ascii=False) if v is not None else None
            )
    return df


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
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_weapon_name "
        "ON veilguard_weapons (name)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_armor_name "
        "ON veilguard_armor (name)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_accessory_name "
        "ON veilguard_accessories (name)",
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
    print("Starting database update for DAV Items")
    if not db_path.exists():
        print(f"ERROR: database not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA journal_mode=MEMORY")

    df_weapons = _prep_df(
        _load_json(paths["weapons_json"]),
        json_cols=["effects", "acquisition"],
    )
    df_armor = _prep_df(
        _load_json(paths["armor_json"]),
        json_cols=["effects", "acquisition"],
    )
    df_accessories = _prep_df(
        _load_json(paths["accessories_json"]),
        json_cols=["all_effects", "mage_effects", "rogue_effects", "warrior_effects", "acquisition"],
    )

    full_replace(df_weapons,     "veilguard_weapons",     conn)
    full_replace(df_armor,       "veilguard_armor",       conn)
    full_replace(df_accessories, "veilguard_accessories", conn)

    create_indexes(conn)
    conn.close()
    print("Database update complete for DAV Items (3 tables).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Load DAV items JSON into SQLite")
    ap.add_argument("weapons_json",     nargs="?", default=str(_DEFAULTS["weapons_json"]))
    ap.add_argument("armor_json",       nargs="?", default=str(_DEFAULTS["armor_json"]))
    ap.add_argument("accessories_json", nargs="?", default=str(_DEFAULTS["accessories_json"]))
    ap.add_argument("db",               nargs="?", default=str(_DEFAULT_DB))
    args = ap.parse_args()

    paths = {
        "weapons_json":     Path(args.weapons_json),
        "armor_json":       Path(args.armor_json),
        "accessories_json": Path(args.accessories_json),
    }
    run_loader(paths, Path(args.db))


if __name__ == "__main__":
    main()
