#!/usr/bin/env python3
"""create_or_update_dai_crafting.py
Loads DAI crafting JSON records into the DA family SQLite database.

Tables loaded (10 total):
  inquisition_armor_schematics      — armor schematic rows with slot JSON
  inquisition_weapon_schematics     — weapon schematic rows with slot JSON
  inquisition_rune_schematics       — rune schematics with materials JSON
  inquisition_crafting_materials    — regular cloth/leather/metal materials
  inquisition_masterwork_materials  — masterwork materials with effects
  inquisition_critical_materials    — critical materials with amplification %
  inquisition_potion_recipes        — 14 potion/tonic/grenade recipes
  inquisition_potion_upgrade_costs  — upgrade herb costs (one row per upgrade)
  inquisition_potion_effects        — 15 items including Healing Potion
  inquisition_potion_dependencies   — prerequisite potion pairs

Usage:
    python3 create_or_update_dai_crafting.py \\
        [<armor_json> <weapon_json> <rune_json> \\
         <materials_json> <masterwork_json> <critical_json> \\
         <recipes_json> <upgrade_costs_json> <effects_json> <dependencies_json> \\
         <db_path>]

All arguments are optional — defaults point to sibling JSON files and
DA/database/gametools.sqlite3.
"""
import argparse
import json
import pandas as pd
import sqlite3
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).parent.resolve()
# crafting_sql/ → crafting/ → Inquisition/ → DA/
_DEFAULT_DB = _SCRIPT_DIR.parent.parent.parent / "database" / "gametools.sqlite3"
_JSON_DIR = _SCRIPT_DIR.parent / "crafting_json"

_DEFAULTS = {
    "armor_json":        _JSON_DIR / "inquisition_armor_schematics.json",
    "weapon_json":       _JSON_DIR / "inquisition_weapon_schematics.json",
    "rune_json":         _JSON_DIR / "inquisition_rune_schematics.json",
    "materials_json":    _JSON_DIR / "inquisition_crafting_materials.json",
    "masterwork_json":   _JSON_DIR / "inquisition_masterwork_materials.json",
    "critical_json":     _JSON_DIR / "inquisition_critical_materials.json",
    "recipes_json":      _JSON_DIR / "inquisition_potion_recipes.json",
    "upgrade_costs_json":_JSON_DIR / "inquisition_potion_upgrade_costs.json",
    "effects_json":      _JSON_DIR / "inquisition_potion_effects.json",
    "dependencies_json": _JSON_DIR / "inquisition_potion_dependencies.json",
}


def load_json(path: Path) -> list[dict]:
    if not path.exists():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        sys.exit(1)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _normalise(v) -> str:
    """Canonical string for a scalar; handles None/NaN and integral floats.

    Integral floats (1.0, 2.0) are treated the same as their integer form so
    that round-trips through SQLite (INTEGER stored → read as int or float)
    don't produce false-positive diffs.
    """
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ''
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _to_row_set(df: pd.DataFrame) -> frozenset:
    """Order-independent frozenset of row tuples for whole-table comparison."""
    return frozenset(tuple(_normalise(v) for v in row) for row in df.itertuples(index=False))


def full_replace(df: pd.DataFrame, table: str, conn: sqlite3.Connection) -> None:
    """Replace table rows only if content differs from current DB.

    If the DataFrame's columns differ from the existing table schema (new columns
    added or removed), the table is dropped and recreated before reloading.
    """
    cur = conn.cursor()
    exists = cur.execute(
        f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'"
    ).fetchone()

    if exists is None:
        if df.empty:
            # An empty DataFrame has no columns; pandas would generate invalid DDL.
            # Skip table creation \u2014 it will be created on a future run when there is data.
            print(f"     0 rows \u2192 {table} (skipped, no data)")
            return
        df.to_sql(table, conn, if_exists="append", method="multi", index=False)
        print(f"  {len(df):4d} rows \u2192 {table} (new table)")
        return

    df_old = pd.read_sql_query(f"SELECT * FROM {table}", conn)

    # Schema changed \u2192 drop and recreate so pandas can apply the new DDL
    if set(df.columns) != set(df_old.columns):
        cur.execute(f"DROP TABLE {table}")
        conn.commit()
        df.to_sql(table, conn, if_exists="append", method="multi", index=False)
        added_cols = sorted(set(df.columns) - set(df_old.columns))
        removed_cols = sorted(set(df_old.columns) - set(df.columns))
        parts = []
        if added_cols:   parts.append(f"added cols: {', '.join(added_cols)}")
        if removed_cols: parts.append(f"removed cols: {', '.join(removed_cols)}")
        print(f"  {len(df):4d} rows \u2192 {table} (schema updated \u2014 {'; '.join(parts)})")
        return

    old_rows = _to_row_set(df_old.reindex(columns=df.columns))
    new_rows = _to_row_set(df)

    if old_rows == new_rows:
        print(f"     0 changes \u2192 {table} ({len(df)} rows unchanged)")
        return

    added   = len(new_rows - old_rows)
    deleted = len(old_rows - new_rows)
    cur.execute(f"DELETE FROM {table}")
    conn.commit()
    df.to_sql(table, conn, if_exists="append", method="multi", index=False)

    parts = []
    if added:   parts.append(f"+{added} added")
    if deleted: parts.append(f"-{deleted} deleted")
    print(f"  {len(df):4d} rows \u2192 {table} ({', '.join(parts)})")



def create_unique_indexes(conn: sqlite3.Connection) -> None:
    """Create unique indexes idempotently (IF NOT EXISTS), skipping absent tables."""
    import re as _re
    statements = [
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_armor_name "
        "ON inquisition_armor_schematics (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_weapon_name "
        "ON inquisition_weapon_schematics (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_rune_name "
        "ON inquisition_rune_schematics (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_mat_name "
        "ON inquisition_crafting_materials (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_mw_name "
        "ON inquisition_masterwork_materials (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_crit_name "
        "ON inquisition_critical_materials (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_recipe_name "
        "ON inquisition_potion_recipes (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_upgrade_pk "
        "ON inquisition_potion_upgrade_costs (potion, upgrade_name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_effect_name "
        "ON inquisition_potion_effects (name)",

        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dai_dep_pk "
        "ON inquisition_potion_dependencies (potion, required_potion)",
    ]
    cur = conn.cursor()
    for ddl in statements:
        # Skip index creation if the target table does not exist yet
        m = _re.search(r'\bON\s+(\w+)\s*\(', ddl)
        if m:
            tbl = m.group(1)
            exists = cur.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
            ).fetchone()
            if not exists:
                continue
        cur.execute(ddl)
    conn.commit()


def run_loader(paths: dict[str, Path], db_path: Path) -> None:
    print("Starting database update for DAI Crafting")
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA journal_mode=MEMORY")

    # ── Schematics ────────────────────────────────────────────────────────────
    df_armor = pd.DataFrame(load_json(paths["armor_json"]))
    full_replace(df_armor, "inquisition_armor_schematics", conn)

    df_weapon = pd.DataFrame(load_json(paths["weapon_json"]))
    full_replace(df_weapon, "inquisition_weapon_schematics", conn)

    df_rune = pd.DataFrame(load_json(paths["rune_json"]))
    full_replace(df_rune, "inquisition_rune_schematics", conn)

    # ── Materials ─────────────────────────────────────────────────────────────
    df_mat = pd.DataFrame(load_json(paths["materials_json"]))
    full_replace(df_mat, "inquisition_crafting_materials", conn)

    df_mw = pd.DataFrame(load_json(paths["masterwork_json"]))
    full_replace(df_mw, "inquisition_masterwork_materials", conn)

    df_crit = pd.DataFrame(load_json(paths["critical_json"]))
    full_replace(df_crit, "inquisition_critical_materials", conn)

    # ── Potions ───────────────────────────────────────────────────────────────
    df_rec = pd.DataFrame(load_json(paths["recipes_json"]))
    full_replace(df_rec, "inquisition_potion_recipes", conn)

    df_upg = pd.DataFrame(load_json(paths["upgrade_costs_json"]))
    full_replace(df_upg, "inquisition_potion_upgrade_costs", conn)

    df_eff = pd.DataFrame(load_json(paths["effects_json"]))
    full_replace(df_eff, "inquisition_potion_effects", conn)

    dep_data = load_json(paths["dependencies_json"])
    if dep_data:
        df_dep = pd.DataFrame(dep_data)
    else:
        df_dep = pd.DataFrame(columns=["potion", "required_potion"])
    full_replace(df_dep, "inquisition_potion_dependencies", conn)

    # ── Indexes ───────────────────────────────────────────────────────────────
    create_unique_indexes(conn)

    conn.close()
    print("Database update complete for DAI Crafting (10 tables).")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Load DAI Crafting JSON records into the DA family SQLite DB"
    )
    ap.add_argument("armor_json",        nargs="?", default=str(_DEFAULTS["armor_json"]))
    ap.add_argument("weapon_json",       nargs="?", default=str(_DEFAULTS["weapon_json"]))
    ap.add_argument("rune_json",         nargs="?", default=str(_DEFAULTS["rune_json"]))
    ap.add_argument("materials_json",    nargs="?", default=str(_DEFAULTS["materials_json"]))
    ap.add_argument("masterwork_json",   nargs="?", default=str(_DEFAULTS["masterwork_json"]))
    ap.add_argument("critical_json",     nargs="?", default=str(_DEFAULTS["critical_json"]))
    ap.add_argument("recipes_json",      nargs="?", default=str(_DEFAULTS["recipes_json"]))
    ap.add_argument("upgrade_costs_json",nargs="?", default=str(_DEFAULTS["upgrade_costs_json"]))
    ap.add_argument("effects_json",      nargs="?", default=str(_DEFAULTS["effects_json"]))
    ap.add_argument("dependencies_json", nargs="?", default=str(_DEFAULTS["dependencies_json"]))
    ap.add_argument("db",                nargs="?", default=str(_DEFAULT_DB))
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"ERROR: database not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    paths = {
        "armor_json":         Path(args.armor_json),
        "weapon_json":        Path(args.weapon_json),
        "rune_json":          Path(args.rune_json),
        "materials_json":     Path(args.materials_json),
        "masterwork_json":    Path(args.masterwork_json),
        "critical_json":      Path(args.critical_json),
        "recipes_json":       Path(args.recipes_json),
        "upgrade_costs_json": Path(args.upgrade_costs_json),
        "effects_json":       Path(args.effects_json),
        "dependencies_json":  Path(args.dependencies_json),
    }
    run_loader(paths, db_path)


if __name__ == "__main__":
    main()
