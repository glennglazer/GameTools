"""Load DAO:A Trap-Making JSON records into the DAO:A SQLite database.

Creates or upserts five tables:
  awakening_trap_making_recipes            — wide recipe table (plan name → result trap)
  awakening_trap_making_ingredient_recipes — ingredient → recipe reverse-lookup
  awakening_trap_making_tiers              — recipe → required tier (all 4)
  awakening_trap_making_unlimited_supply   — vendor/location (always empty for Awakening)
  awakening_trap_making_effects            — trap name → damage_type/power/effect

Unlike the Origins trap_making_effects table (which uses a composite key on
(name, power, damage_type) to handle Poisoned Caltrop Trap's two rows),
the Awakening effects table is keyed on name alone — no Awakening trap has
dual damage types.

Usage:
    python3 create_or_update_awakening_trap_making.py \\
        <recipes_json> <ingredient_recipes_json> <tiers_json> <supply_json> \\
        <effects_json> <db>
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd

_SCRIPT_DIR = Path(__file__).parent.resolve()
# 2 parent calls: trap_making_sql/ → trap_making/ → Awakening/
_FAMILY_ROOT = _SCRIPT_DIR.parent.parent
_JSON_DIR = _SCRIPT_DIR.parent / "trap_making_json"

_DEFAULT_RECIPES = str(_JSON_DIR / "awakening_trap_making_recipes.json")
_DEFAULT_ING_REC = str(_JSON_DIR / "awakening_trap_making_ingredient_recipes.json")
_DEFAULT_TIERS   = str(_JSON_DIR / "awakening_trap_making_tiers.json")
_DEFAULT_SUPPLY  = str(_JSON_DIR / "awakening_trap_making_unlimited_supply.json")
_DEFAULT_EFFECTS = str(_JSON_DIR / "awakening_trap_making_effects.json")
_DEFAULT_DB      = str(_FAMILY_ROOT / "database" / "gametools.sqlite3")

RECIPES_TABLE = "awakening_trap_making_recipes"
ING_REC_TABLE = "awakening_trap_making_ingredient_recipes"
TIERS_TABLE   = "awakening_trap_making_tiers"
SUPPLY_TABLE  = "awakening_trap_making_unlimited_supply"
EFFECTS_TABLE = "awakening_trap_making_effects"

_SUPPLY_COLUMNS = ["ingredient", "vendor", "location", "note"]


def table_exists(cur: sqlite3.Cursor, name: str) -> bool:
    return cur.execute(
        f"SELECT name FROM sqlite_master WHERE type='table' AND name='{name}'"
    ).fetchone() is not None


def load_json(path: str, label: str) -> list[dict]:
    p = Path(path)
    if not p.exists():
        print(f"ERROR: {label} JSON not found: {p}", file=sys.stderr)
        sys.exit(1)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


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


def _rows_by_key(df: pd.DataFrame, key_col: str) -> dict:
    """Return {key_value: row_tuple} for per-key diff comparison."""
    result = {}
    for _, row in df.iterrows():
        result[row[key_col]] = tuple(_normalise(v) for v in row)
    return result


def upsert_by_key(
    conn: sqlite3.Connection,
    cur: sqlite3.Cursor,
    df: pd.DataFrame,
    table: str,
    key_col: str,
) -> None:
    """Upsert only rows that differ from current DB content; skip if unchanged."""
    exists = table_exists(cur, table)
    if not exists:
        df.to_sql(table, conn, if_exists="replace", method="multi", index=False)
        cur.execute(f"CREATE UNIQUE INDEX idx_{table}_{key_col} ON {table}({key_col})")
        conn.commit()
        print(f"  {len(df):4d} rows \u2192 {table} (new table)")
        return

    df_old = pd.read_sql_query(f"SELECT * FROM {table}", conn)
    df_old = df_old.reindex(columns=df.columns)
    old_by_key = _rows_by_key(df_old, key_col)
    new_by_key = _rows_by_key(df, key_col)

    added   = {k for k in new_by_key if k not in old_by_key}
    deleted = {k for k in old_by_key if k not in new_by_key}
    changed = {k for k in old_by_key if k in new_by_key and old_by_key[k] != new_by_key[k]}

    if not added and not deleted and not changed:
        print(f"     0 changes \u2192 {table} ({len(df)} rows unchanged)")
        return

    to_write = added | changed
    cur.executemany(
        f"DELETE FROM {table} WHERE {key_col} = ?",
        [(k,) for k in deleted | to_write],
    )
    conn.commit()
    if to_write:
        df[df[key_col].isin(to_write)].to_sql(
            table, conn, if_exists="append", method="multi", index=False
        )
        conn.commit()

    parts = []
    if added:   parts.append(f"+{len(added)} added")
    if changed: parts.append(f"~{len(changed)} changed")
    if deleted: parts.append(f"-{len(deleted)} deleted")
    print(f"  {len(to_write) + len(deleted):4d} rows \u2192 {table} ({', '.join(parts)})")



def upsert_ingredient_recipes(
    conn: sqlite3.Connection,
    cur: sqlite3.Cursor,
    df: pd.DataFrame,
) -> None:
    """Upsert ingredient-recipe rows; compare whole-table before writing."""
    table = ING_REC_TABLE
    exists = table_exists(cur, table)
    if not exists:
        df.to_sql(table, conn, if_exists="replace", method="multi", index=False)
        cur.execute(
            f"CREATE UNIQUE INDEX idx_{table}_ing_rec "
            f"ON {table}(ingredient, recipe)"
        )
        conn.commit()
        print(f"  {len(df):4d} rows \u2192 {table} (new table)")
        return

    df_old = pd.read_sql_query(f"SELECT * FROM {table}", conn)
    old_rows = _to_row_set(df_old.reindex(columns=df.columns))
    new_rows = _to_row_set(df)

    if old_rows == new_rows:
        print(f"     0 changes \u2192 {table} ({len(df)} rows unchanged)")
        return

    # Rewrite only the recipes whose rows changed
    old_by_recipe: dict[str, set] = {}
    for r in df_old.itertuples(index=False):
        old_by_recipe.setdefault(r.recipe, set()).add(tuple(_normalise(v) for v in r))
    new_by_recipe: dict[str, set] = {}
    for r in df.itertuples(index=False):
        new_by_recipe.setdefault(r.recipe, set()).add(tuple(_normalise(v) for v in r))
    all_recipes = set(old_by_recipe) | set(new_by_recipe)
    dirty = {r for r in all_recipes if old_by_recipe.get(r) != new_by_recipe.get(r)}

    cur.executemany(f"DELETE FROM {table} WHERE recipe = ?", [(r,) for r in dirty])
    conn.commit()
    df[df["recipe"].isin(dirty)].to_sql(
        table, conn, if_exists="append", method="multi", index=False
    )
    conn.commit()

    added   = len(new_rows - old_rows)
    deleted = len(old_rows - new_rows)
    parts = []
    if added:   parts.append(f"+{added} added")
    if deleted: parts.append(f"-{deleted} deleted")
    print(f"  {added + deleted:4d} rows \u2192 {table} ({', '.join(parts)})")



def full_replace(
    conn: sqlite3.Connection,
    cur: sqlite3.Cursor,
    df: pd.DataFrame,
    table: str,
) -> None:
    """Replace supply-table rows only if content differs from current DB."""
    exists = table_exists(cur, table)
    if not exists:
        df.to_sql(table, conn, if_exists="replace", method="multi", index=False)
        cur.execute(
            f"CREATE UNIQUE INDEX idx_{table}_key "
            f"ON {table}(ingredient, vendor, location)"
        )
        conn.commit()
        print(f"  {len(df):4d} rows \u2192 {table} (new table)")
        return

    df_old = pd.read_sql_query(f"SELECT * FROM {table}", conn)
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



def main() -> None:
    ap = argparse.ArgumentParser(
        description="Load DAO:A Trap-Making data into the DAO:A GameTools SQLite database"
    )
    ap.add_argument("recipes_json",           nargs="?", default=_DEFAULT_RECIPES)
    ap.add_argument("ingredient_recipes_json", nargs="?", default=_DEFAULT_ING_REC)
    ap.add_argument("tiers_json",             nargs="?", default=_DEFAULT_TIERS)
    ap.add_argument("supply_json",            nargs="?", default=_DEFAULT_SUPPLY)
    ap.add_argument("effects_json",           nargs="?", default=_DEFAULT_EFFECTS)
    ap.add_argument("db",                     nargs="?", default=_DEFAULT_DB)
    args = ap.parse_args()

    print("Starting database update for DAO:A Trap-Making")

    db_path = Path(args.db)
    if not db_path.parent.exists():
        print(f"ERROR: DB directory not found: {db_path.parent}", file=sys.stderr)
        sys.exit(1)

    recipes  = load_json(args.recipes_json, "recipes")
    ing_recs = load_json(args.ingredient_recipes_json, "ingredient_recipes")
    tiers    = load_json(args.tiers_json, "tiers")
    supply   = load_json(args.supply_json, "unlimited supply")
    effects  = load_json(args.effects_json, "effects")

    df_recipes  = pd.DataFrame(recipes)
    df_ing_recs = pd.DataFrame(ing_recs)
    df_tiers    = pd.DataFrame(tiers)
    # Guard against empty supply → DataFrame with no columns
    df_supply   = (pd.DataFrame(supply, columns=_SUPPLY_COLUMNS) if supply
                   else pd.DataFrame(columns=_SUPPLY_COLUMNS))
    df_effects  = pd.DataFrame(effects)

    conn = sqlite3.connect(str(args.db))
    cur  = conn.cursor()

    try:
        upsert_by_key(conn, cur, df_recipes, RECIPES_TABLE, "name")

        upsert_ingredient_recipes(conn, cur, df_ing_recs)

        upsert_by_key(conn, cur, df_tiers, TIERS_TABLE, "recipe")

        full_replace(conn, cur, df_supply, SUPPLY_TABLE)

        # Effects: keyed on name only (no dual-damage traps in Awakening)
        upsert_by_key(conn, cur, df_effects, EFFECTS_TABLE, "name")

    except Exception as exc:
        print(f"Database error: {exc}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        conn.close()
        sys.exit(1)

    conn.close()
    print("Database update complete for DAO:A Trap-Making (5 tables).")


if __name__ == "__main__":
    main()
