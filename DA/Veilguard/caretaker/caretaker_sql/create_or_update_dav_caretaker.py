#!/usr/bin/env python3
"""create_or_update_dav_caretaker.py
Loads DAV caretaker JSON files into DA/database/gametools.sqlite3.

Tables (3):
  veilguard_caretaker_ranks  – rank, caretaker_power_needed
  veilguard_mementos         – name, location, power
  veilguard_materials        – material, rarity, merchants (JSON text)

Usage:
    python3 create_or_update_dav_caretaker.py \\
        [<ranks_json> <mementos_json> <materials_json> [<db_path>]]
"""
import argparse
import json
import pandas as pd
import sqlite3
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).parent.resolve()
_JSON_DIR   = _SCRIPT_DIR.parent / "caretaker_json"
_DEFAULT_DB = _SCRIPT_DIR.parent.parent.parent / "database" / "gametools.sqlite3"

_DEFAULTS = {
    "ranks_json":     _JSON_DIR / "veilguard_caretaker_ranks.json",
    "mementos_json":  _JSON_DIR / "veilguard_mementos.json",
    "materials_json": _JSON_DIR / "veilguard_materials.json",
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


def _serialize_merchants(records: list[dict]) -> list[dict]:
    """Convert merchants dict to JSON text for SQLite storage."""
    result = []
    for r in records:
        row = dict(r)
        if isinstance(row.get("merchants"), dict):
            row["merchants"] = json.dumps(row["merchants"], ensure_ascii=False)
        result.append(row)
    return result


def create_indexes(conn: sqlite3.Connection) -> None:
    import re as _re
    statements = [
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_caretaker_rank "
        "ON veilguard_caretaker_ranks (rank)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_memento_name "
        "ON veilguard_mementos (name)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_material_name "
        "ON veilguard_materials (material)",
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
    print("Starting database update for DAV Caretaker")
    if not db_path.exists():
        print(f"ERROR: database not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA journal_mode=MEMORY")

    df_ranks     = pd.DataFrame(_load_json(paths["ranks_json"]))
    df_mementos  = pd.DataFrame(_load_json(paths["mementos_json"]))
    df_materials = pd.DataFrame(_serialize_merchants(_load_json(paths["materials_json"])))

    full_replace(df_ranks,     "veilguard_caretaker_ranks", conn)
    full_replace(df_mementos,  "veilguard_mementos",        conn)
    full_replace(df_materials, "veilguard_materials",       conn)

    create_indexes(conn)
    conn.close()
    print("Database update complete for DAV Caretaker (3 tables).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Load DAV caretaker JSON into SQLite")
    ap.add_argument("ranks_json",     nargs="?", default=str(_DEFAULTS["ranks_json"]))
    ap.add_argument("mementos_json",  nargs="?", default=str(_DEFAULTS["mementos_json"]))
    ap.add_argument("materials_json", nargs="?", default=str(_DEFAULTS["materials_json"]))
    ap.add_argument("db",             nargs="?", default=str(_DEFAULT_DB))
    args = ap.parse_args()

    paths = {
        "ranks_json":     Path(args.ranks_json),
        "mementos_json":  Path(args.mementos_json),
        "materials_json": Path(args.materials_json),
    }
    run_loader(paths, Path(args.db))


if __name__ == "__main__":
    main()
