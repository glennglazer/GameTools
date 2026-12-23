#!/usr/bin/env python3
"""create_or_update_dav_runes.py
Loads veilguard_runes.json into DA/database/gametools.sqlite3.

Table: veilguard_runes
  name            TEXT PRIMARY KEY
  active_ability  TEXT NOT NULL
  passive_ability TEXT NOT NULL
  location        TEXT NOT NULL

Usage:
    python3 create_or_update_dav_runes.py [<runes_json> [<db_path>]]
"""
import argparse
import json
import pandas as pd
import sqlite3
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).parent.resolve()
_DEFAULT_DB  = _SCRIPT_DIR.parent.parent.parent / "database" / "gametools.sqlite3"
_DEFAULT_JSON = _SCRIPT_DIR.parent / "runes_json" / "veilguard_runes.json"
_TABLE = "veilguard_runes"


def _normalise(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _to_row_set(df: pd.DataFrame) -> frozenset:
    return frozenset(tuple(_normalise(v) for v in row) for row in df.itertuples(index=False))


def full_replace(df: pd.DataFrame, conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    exists = cur.execute(
        f"SELECT name FROM sqlite_master WHERE type='table' AND name='{_TABLE}'"
    ).fetchone()

    if exists is None:
        if df.empty:
            print(f"     0 rows → {_TABLE} (skipped, no data)")
            return
        df.to_sql(_TABLE, conn, if_exists="append", method="multi", index=False)
        cur.execute(
            f"CREATE UNIQUE INDEX IF NOT EXISTS idx_dav_rune_name "
            f"ON {_TABLE} (name)"
        )
        conn.commit()
        print(f"  {len(df):4d} rows → {_TABLE} (new table)")
        return

    df_old = pd.read_sql_query(f"SELECT * FROM {_TABLE}", conn)
    old_rows = _to_row_set(df_old.reindex(columns=df.columns))
    new_rows = _to_row_set(df)

    if old_rows == new_rows:
        print(f"     0 changes → {_TABLE} ({len(df)} rows unchanged)")
        return

    added   = len(new_rows - old_rows)
    deleted = len(old_rows - new_rows)
    cur.execute(f"DELETE FROM {_TABLE}")
    conn.commit()
    df.to_sql(_TABLE, conn, if_exists="append", method="multi", index=False)
    conn.commit()

    parts = []
    if added:   parts.append(f"+{added} added")
    if deleted: parts.append(f"-{deleted} deleted")
    print(f"  {len(df):4d} rows → {_TABLE} ({', '.join(parts)})")


def run_loader(json_path: Path, db_path: Path) -> None:
    print(f"Starting database update for DAV Runes")
    if not json_path.exists():
        print(f"ERROR: file not found: {json_path}", file=sys.stderr)
        sys.exit(1)
    if not db_path.exists():
        print(f"ERROR: database not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    with open(json_path, encoding="utf-8") as fh:
        records = json.load(fh)

    df = pd.DataFrame(records)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA journal_mode=MEMORY")

    full_replace(df, conn)
    conn.close()
    print("Database update complete for DAV Runes.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Load DAV runes JSON into SQLite")
    ap.add_argument("runes_json", nargs="?", default=str(_DEFAULT_JSON))
    ap.add_argument("db",         nargs="?", default=str(_DEFAULT_DB))
    args = ap.parse_args()
    run_loader(Path(args.runes_json), Path(args.db))


if __name__ == "__main__":
    main()
