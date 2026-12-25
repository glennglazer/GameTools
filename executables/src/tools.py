"""Standalone tool implementations for GameTools (TES + Dragon Age).

Set the three DB paths before calling any tool:
  TES_DB_PATH — TES/database/gametools.sqlite3
  DA_DB_PATH  — DA/database/gametools.sqlite3
  AWK_DB_PATH — DA/Awakening/database/gametools.sqlite3
"""
import json
import math
import sqlite3
from pathlib import Path
from typing import Any

# Set by server.configure() at startup
TES_DB_PATH: Path | None = None
DA_DB_PATH:  Path | None = None
AWK_DB_PATH: Path | None = None


# ─── DB helpers ─────────────────────────────────────────────────────────────

def _conn_tes() -> sqlite3.Connection:
    if TES_DB_PATH is None:
        raise RuntimeError("TES_DB_PATH not set")
    conn = sqlite3.connect(f"file:{TES_DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _conn_da() -> sqlite3.Connection:
    if DA_DB_PATH is None:
        raise RuntimeError("DA_DB_PATH not set")
    conn = sqlite3.connect(f"file:{DA_DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _conn_awk() -> sqlite3.Connection:
    if AWK_DB_PATH is None:
        raise RuntimeError("AWK_DB_PATH not set")
    conn = sqlite3.connect(f"file:{AWK_DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _query(sql: str, params: dict | None = None) -> list[dict]:
    """Query TES DB."""
    with _conn_tes() as conn:
        cur = conn.execute(sql, params or {})
        return [dict(r) for r in cur.fetchall()]


def _query_list(sql: str, key: str, values: list, extra_params: dict | None = None) -> list[dict]:
    """Execute TES SQL with one IN clause."""
    params = dict(extra_params or {})
    placeholders = ', '.join(f':__v{i}' for i in range(len(values)))
    expanded = sql.replace(f':{key}', f'({placeholders})')
    for i, v in enumerate(values):
        params[f'__v{i}'] = v
    return _query(expanded, params)


def _query_da(sql: str, params: dict | None = None) -> list[dict]:
    """Query DA (Origins / DA2 / DAI / DAV) DB."""
    with _conn_da() as conn:
        cur = conn.execute(sql, params or {})
        return [dict(r) for r in cur.fetchall()]


def _query_awk(sql: str, params: dict | None = None) -> list[dict]:
    """Query Awakening DB."""
    with _conn_awk() as conn:
        cur = conn.execute(sql, params or {})
        return [dict(r) for r in cur.fetchall()]


def _parse_json(value: str | None) -> object:
    """Safely parse a JSON column value; return as-is if already decoded or None."""
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return value


def _ingredients_from_wide(row: dict) -> list[dict]:
    """Extract ingredient/qty pairs from a wide recipe row (ingredient1..4 / quantity1..4)."""
    items = []
    for i in range(1, 5):
        ing = row.get(f"ingredient{i}")
        qty = row.get(f"quantity{i}")
        if ing:
            items.append({"ingredient": ing, "quantity": qty})
    return items


# ─── Combined utility ───────────────────────────────────────────────────────

def list_tables() -> dict[str, list[str]]:
    """List all tables in all three GameTools databases."""
    _sql = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    tes  = [r['name'] for r in _query(_sql)]
    da   = [r['name'] for r in _query_da(_sql)]
    awk  = [r['name'] for r in _query_awk(_sql)]
    return {"tes_database": tes, "da_database": da, "awakening_database": awk}


# ════════════════════════════════════════════════════════════════════════════
# TES TOOLS
# ════════════════════════════════════════════════════════════════════════════

# ─── Skyrim alchemy ─────────────────────────────────────────────────────────

def skyrim_alchemy_ingredient(name: str) -> dict | None:
    rows = _query(
        "SELECT name, weight, value FROM skyrim_alchemy_ingredients "
        "WHERE LOWER(name) = LOWER(:name)",
        {"name": name},
    )
    if not rows:
        return None
    ing = rows[0]
    effects = _query(
        "SELECT effect FROM skyrim_alchemy_effects "
        "WHERE LOWER(name) = LOWER(:name) ORDER BY rowid",
        {"name": ing["name"]},
    )
    ing["effects"] = [r["effect"] for r in effects]
    return ing


def skyrim_alchemy_search(query: str) -> list[dict]:
    return _query(
        "SELECT name, weight, value FROM skyrim_alchemy_ingredients "
        "WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name",
        {"pattern": f"%{query}%"},
    )


def skyrim_alchemy_find_by_effect(effect: str) -> list[dict]:
    return _query(
        "SELECT DISTINCT name, base_magnitude, base_cost FROM skyrim_alchemy_effects "
        "WHERE LOWER(effect) LIKE LOWER(:pattern) ORDER BY name",
        {"pattern": f"%{effect}%"},
    )


def skyrim_alchemy_combos(ingredients: list[str]) -> list[dict]:
    if len(ingredients) < 2:
        return []
    n = len(ingredients)
    ph = ', '.join(f':__v{i}' for i in range(n))
    params = {f'__v{i}': v for i, v in enumerate(ingredients)}
    sql = (
        "SELECT e1.name AS ingredient_1, e2.name AS ingredient_2, e1.effect AS shared_effect "
        "FROM skyrim_alchemy_effects e1 "
        "JOIN skyrim_alchemy_effects e2 ON e1.effect = e2.effect AND e1.name < e2.name "
        f"WHERE e1.name IN ({ph}) AND e2.name IN ({ph}) "
        "ORDER BY e1.name, e2.name, e1.effect"
    )
    return _query(sql, params)


def skyrim_alchemy_list_effects() -> list[str]:
    rows = _query("SELECT DISTINCT effect FROM skyrim_alchemy_effects ORDER BY effect")
    return [r["effect"] for r in rows]


def skyrim_alchemy_list_ingredients() -> list[dict]:
    ingredients = _query(
        "SELECT name, weight, value FROM skyrim_alchemy_ingredients ORDER BY name"
    )
    effects_rows = _query(
        "SELECT name, effect FROM skyrim_alchemy_effects ORDER BY name, rowid"
    )
    effects_map: dict[str, list[str]] = {}
    for r in effects_rows:
        effects_map.setdefault(r["name"], []).append(r["effect"])
    for ing in ingredients:
        ing["effects"] = effects_map.get(ing["name"], [])
    return ingredients


def skyrim_alchemy_perfect_overlaps(min_shared: int = 4) -> list[dict]:
    effects_rows = _query(
        "SELECT name, effect FROM skyrim_alchemy_effects ORDER BY name"
    )
    effects_map: dict[str, set[str]] = {}
    for r in effects_rows:
        effects_map.setdefault(r["name"], set()).add(r["effect"])
    names = sorted(effects_map)
    result = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            shared = effects_map[names[i]] & effects_map[names[j]]
            if len(shared) >= min_shared:
                result.append({
                    "ingredient_1": names[i],
                    "ingredient_2": names[j],
                    "shared_effects": sorted(shared),
                    "shared_count": len(shared),
                })
    result.sort(key=lambda r: (-r["shared_count"], r["ingredient_1"], r["ingredient_2"]))
    return result


def skyrim_alchemy_perks() -> list[dict]:
    return _query(
        "SELECT name, skill_level, prerequisite, description "
        "FROM skyrim_alchemy_perks ORDER BY skill_level, name"
    )


# ─── Oblivion alchemy ───────────────────────────────────────────────────────

def oblivion_alchemy_ingredient(name: str) -> dict | None:
    rows = _query(
        "SELECT name, weight, value FROM oblivion_alchemy_ingredients "
        "WHERE LOWER(name) = LOWER(:name)",
        {"name": name},
    )
    if not rows:
        return None
    ing = rows[0]
    effects = _query(
        "SELECT effect FROM oblivion_alchemy_effects "
        "WHERE LOWER(name) = LOWER(:name) AND effect IS NOT NULL ORDER BY rowid",
        {"name": ing["name"]},
    )
    ing["effects"] = [r["effect"] for r in effects]
    return ing


def oblivion_alchemy_search(query: str) -> list[dict]:
    return _query(
        "SELECT name, weight, value FROM oblivion_alchemy_ingredients "
        "WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name",
        {"pattern": f"%{query}%"},
    )


def oblivion_alchemy_find_by_effect(effect: str) -> list[str]:
    rows = _query(
        "SELECT DISTINCT name FROM oblivion_alchemy_effects "
        "WHERE effect IS NOT NULL AND LOWER(effect) LIKE LOWER(:pattern) ORDER BY name",
        {"pattern": f"%{effect}%"},
    )
    return [r["name"] for r in rows]


def oblivion_alchemy_combos(ingredients: list[str]) -> list[dict]:
    if len(ingredients) < 2:
        return []
    n = len(ingredients)
    ph = ', '.join(f':__v{i}' for i in range(n))
    params = {f'__v{i}': v for i, v in enumerate(ingredients)}
    sql = (
        "SELECT e1.name AS ingredient_1, e2.name AS ingredient_2, e1.effect AS shared_effect "
        "FROM oblivion_alchemy_effects e1 "
        "JOIN oblivion_alchemy_effects e2 ON e1.effect = e2.effect AND e1.name < e2.name "
        f"WHERE e1.effect IS NOT NULL AND e1.name IN ({ph}) AND e2.name IN ({ph}) "
        "ORDER BY e1.name, e2.name, e1.effect"
    )
    return _query(sql, params)


def oblivion_alchemy_list_effects() -> list[str]:
    rows = _query(
        "SELECT DISTINCT effect FROM oblivion_alchemy_effects "
        "WHERE effect IS NOT NULL ORDER BY effect"
    )
    return [r["effect"] for r in rows]


def oblivion_alchemy_list_ingredients() -> list[dict]:
    ingredients = _query(
        "SELECT name, weight, value FROM oblivion_alchemy_ingredients ORDER BY name"
    )
    effects_rows = _query(
        "SELECT name, effect FROM oblivion_alchemy_effects "
        "WHERE effect IS NOT NULL ORDER BY name, rowid"
    )
    effects_map: dict[str, list[str]] = {}
    for r in effects_rows:
        effects_map.setdefault(r["name"], []).append(r["effect"])
    for ing in ingredients:
        ing["effects"] = effects_map.get(ing["name"], [])
    return ingredients


def oblivion_alchemy_perfect_overlaps(min_shared: int = 4) -> list[dict]:
    effects_rows = _query(
        "SELECT name, effect FROM oblivion_alchemy_effects "
        "WHERE effect IS NOT NULL ORDER BY name"
    )
    effects_map: dict[str, set[str]] = {}
    for r in effects_rows:
        effects_map.setdefault(r["name"], set()).add(r["effect"])
    names = sorted(effects_map)
    result = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            shared = effects_map[names[i]] & effects_map[names[j]]
            if len(shared) >= min_shared:
                result.append({
                    "ingredient_1": names[i],
                    "ingredient_2": names[j],
                    "shared_effects": sorted(shared),
                    "shared_count": len(shared),
                })
    result.sort(key=lambda r: (-r["shared_count"], r["ingredient_1"], r["ingredient_2"]))
    return result


def oblivion_alchemy_apparatus(apparatus_type: str | None = None) -> list[dict]:
    if apparatus_type:
        return _query(
            "SELECT name, grade, weight, cost, strength FROM oblivion_alchemy_apparatus "
            "WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name, strength",
            {"pattern": f"%{apparatus_type}%"},
        )
    return _query(
        "SELECT name, grade, weight, cost, strength FROM oblivion_alchemy_apparatus "
        "ORDER BY name, strength"
    )


# ─── Morrowind alchemy ──────────────────────────────────────────────────────

def morrowind_alchemy_ingredient(name: str) -> dict | None:
    rows = _query(
        "SELECT name, weight, value FROM morrowind_alchemy_ingredients "
        "WHERE LOWER(name) = LOWER(:name)",
        {"name": name},
    )
    if not rows:
        return None
    ing = rows[0]
    effects = _query(
        "SELECT effect FROM morrowind_alchemy_effects "
        "WHERE LOWER(name) = LOWER(:name) AND effect IS NOT NULL ORDER BY rowid",
        {"name": ing["name"]},
    )
    ing["effects"] = [r["effect"] for r in effects]
    return ing


def morrowind_alchemy_search(query: str) -> list[dict]:
    return _query(
        "SELECT name, weight, value FROM morrowind_alchemy_ingredients "
        "WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name",
        {"pattern": f"%{query}%"},
    )


def morrowind_alchemy_find_by_effect(effect: str) -> list[str]:
    rows = _query(
        "SELECT DISTINCT name FROM morrowind_alchemy_effects "
        "WHERE effect IS NOT NULL AND LOWER(effect) LIKE LOWER(:pattern) ORDER BY name",
        {"pattern": f"%{effect}%"},
    )
    return [r["name"] for r in rows]


def morrowind_alchemy_combos(ingredients: list[str]) -> list[dict]:
    if len(ingredients) < 2:
        return []
    n = len(ingredients)
    ph = ', '.join(f':__v{i}' for i in range(n))
    params = {f'__v{i}': v for i, v in enumerate(ingredients)}
    sql = (
        "SELECT e1.name AS ingredient_1, e2.name AS ingredient_2, e1.effect AS shared_effect "
        "FROM morrowind_alchemy_effects e1 "
        "JOIN morrowind_alchemy_effects e2 ON e1.effect = e2.effect AND e1.name < e2.name "
        f"WHERE e1.effect IS NOT NULL AND e1.name IN ({ph}) AND e2.name IN ({ph}) "
        "ORDER BY e1.name, e2.name, e1.effect"
    )
    return _query(sql, params)


def morrowind_alchemy_list_effects() -> list[str]:
    rows = _query(
        "SELECT DISTINCT effect FROM morrowind_alchemy_effects "
        "WHERE effect IS NOT NULL ORDER BY effect"
    )
    return [r["effect"] for r in rows]


def morrowind_alchemy_list_ingredients() -> list[dict]:
    ingredients = _query(
        "SELECT name, weight, value FROM morrowind_alchemy_ingredients ORDER BY name"
    )
    effects_rows = _query(
        "SELECT name, effect FROM morrowind_alchemy_effects "
        "WHERE effect IS NOT NULL ORDER BY name, rowid"
    )
    effects_map: dict[str, list[str]] = {}
    for r in effects_rows:
        effects_map.setdefault(r["name"], []).append(r["effect"])
    for ing in ingredients:
        ing["effects"] = effects_map.get(ing["name"], [])
    return ingredients


def morrowind_alchemy_perfect_overlaps(min_shared: int = 4) -> list[dict]:
    effects_rows = _query(
        "SELECT name, effect FROM morrowind_alchemy_effects "
        "WHERE effect IS NOT NULL ORDER BY name"
    )
    effects_map: dict[str, set[str]] = {}
    for r in effects_rows:
        effects_map.setdefault(r["name"], set()).add(r["effect"])
    names = sorted(effects_map)
    result = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            shared = effects_map[names[i]] & effects_map[names[j]]
            if len(shared) >= min_shared:
                result.append({
                    "ingredient_1": names[i],
                    "ingredient_2": names[j],
                    "shared_effects": sorted(shared),
                    "shared_count": len(shared),
                })
    result.sort(key=lambda r: (-r["shared_count"], r["ingredient_1"], r["ingredient_2"]))
    return result


def morrowind_alchemy_apparatus(apparatus_type: str | None = None) -> list[dict]:
    if apparatus_type:
        return _query(
            "SELECT name, weight, value, quality FROM morrowind_alchemy_apparatus "
            "WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY quality, name",
            {"pattern": f"%{apparatus_type}%"},
        )
    return _query(
        "SELECT name, weight, value, quality FROM morrowind_alchemy_apparatus "
        "ORDER BY name, quality"
    )


# ─── Morrowind enchanting ───────────────────────────────────────────────────

_MW_SCHOOLS = ('Alteration', 'Conjuration', 'Destruction', 'Illusion', 'Mysticism', 'Restoration')


def morrowind_enchant_magic_effects(
    name: str | None = None,
    school: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}

    if school:
        matched = next((s for s in _MW_SCHOOLS if s.lower() == school.lower()), None)
        if not matched:
            return [{"error": f"Unknown school '{school}'. Choose from: {', '.join(_MW_SCHOOLS)}"}]
        school_id = _MW_SCHOOLS.index(matched)
        where.append("School = :school_id")
        params["school_id"] = school_id

    if name:
        where.append("LOWER(Name) LIKE LOWER('%' || :name || '%')")
        params["name"] = name

    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query(
        f"SELECT Name AS name, [Base Cost] AS base_cost, School AS school_id, "
        f"Description AS description "
        f"FROM morrowind_enchant_magic_effects {w} ORDER BY School, Name",
        params,
    )
    for r in rows:
        sid = r.pop("school_id", None)
        try:
            r["school"] = _MW_SCHOOLS[int(sid)]
        except (TypeError, ValueError, IndexError):
            r["school"] = str(sid)
    return rows


def morrowind_enchant_souls(name: str | None = None) -> list[dict]:
    if name:
        return _query(
            "SELECT name, soul_size FROM morrowind_enchant_souls "
            "WHERE LOWER(name) LIKE LOWER('%' || :name || '%') ORDER BY soul_size, name",
            {"name": name},
        )
    return _query("SELECT name, soul_size FROM morrowind_enchant_souls ORDER BY soul_size, name")


def morrowind_enchant_soul_gems() -> list[dict]:
    return _query(
        "SELECT Name AS name, Weight AS weight, Value AS value, Capacity AS capacity "
        "FROM morrowind_enchant_soul_gems ORDER BY Capacity"
    )


def morrowind_enchant_item(
    name: str | None = None,
    item_type: str | None = None,
    min_enchant_pts: float | None = None,
) -> list[dict]:
    where_w, where_a, where_c = [], [], []
    params: dict = {}

    if name:
        pattern = f"%{name}%"
        where_w.append("LOWER(w.Name) LIKE LOWER(:name)")
        where_a.append("LOWER(a.Name) LIKE LOWER(:name)")
        where_c.append("LOWER(c.Name) LIKE LOWER(:name)")
        params["name"] = pattern

    if item_type:
        tp = f"%{item_type}%"
        where_w.append("LOWER(w.Type) LIKE LOWER(:itype)")
        where_a.append("LOWER(a.Type) LIKE LOWER(:itype)")
        where_c.append("LOWER(c.Type) LIKE LOWER(:itype)")
        params["itype"] = tp

    if min_enchant_pts is not None:
        raw = min_enchant_pts * 10
        where_w.append("CAST(w.Enchantment AS REAL) >= :minraw")
        where_a.append("CAST(a.Enchantment AS REAL) >= :minraw")
        where_c.append("CAST(c.Enchantment AS REAL) >= :minraw")
        params["minraw"] = raw

    def _wc(clauses: list[str]) -> str:
        return ("WHERE " + " AND ".join(clauses)) if clauses else ""

    sql = (
        f"SELECT Name AS name, 'weapon' AS category, Type AS item_type, "
        f"CAST(Enchantment AS REAL)/10 AS enchant_pts "
        f"FROM morrowind_enchant_weapons w {_wc(where_w)} "
        f"UNION ALL "
        f"SELECT Name, 'armor', Type, CAST(Enchantment AS REAL)/10 "
        f"FROM morrowind_enchant_armor a {_wc(where_a)} "
        f"UNION ALL "
        f"SELECT Name, 'clothing', Type, CAST(Enchantment AS REAL)/10 "
        f"FROM morrowind_enchant_clothing c {_wc(where_c)} "
        f"ORDER BY enchant_pts DESC, name"
    )
    return _query(sql, params)


# ─── Oblivion enchanting ────────────────────────────────────────────────────

_OB_SCHOOLS = ('Alteration', 'Conjuration', 'Destruction', 'Illusion', 'Mysticism', 'Restoration')
_SIGIL_LEVELS = ('descendent', 'subjacent', 'latent', 'ascendent', 'transcendent')


def oblivion_enchant_effects(
    school: str | None = None,
    name: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}

    if school:
        matched = next((s for s in _OB_SCHOOLS if s.lower() == school.lower()), None)
        if not matched:
            return [{"error": f"Unknown school '{school}'. Choose from: {', '.join(_OB_SCHOOLS)}"}]
        where.append("school = :school")
        params["school"] = matched

    if name:
        where.append("LOWER(name) LIKE LOWER('%' || :name || '%')")
        params["name"] = name

    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query(
        f"SELECT name, effect_id, base_cost, barter_factor, school, description "
        f"FROM oblivion_enchant_effects {w} ORDER BY school, name",
        params,
    )


def oblivion_enchant_souls(name: str | None = None) -> list[dict]:
    if name:
        return _query(
            "SELECT name, soul_size FROM oblivion_enchant_souls "
            "WHERE LOWER(name) LIKE LOWER('%' || :name || '%') ORDER BY soul_size, name",
            {"name": name},
        )
    return _query("SELECT name, soul_size FROM oblivion_enchant_souls ORDER BY soul_size, name")


def oblivion_sigil_stone(
    weapon_effect: str | None = None,
    armor_effect: str | None = None,
    level: str | None = None,
) -> list[dict]:
    if level and level.lower() not in _SIGIL_LEVELS:
        return [{"error": f"Unknown level '{level}'. Choose from: {', '.join(_SIGIL_LEVELS)}"}]

    where: list[str] = []
    params: dict = {}

    if weapon_effect:
        where.append("LOWER(s.weapon_effect) LIKE LOWER('%' || :wfx || '%')")
        params["wfx"] = weapon_effect
    if armor_effect:
        where.append("LOWER(s.armor_effect) LIKE LOWER('%' || :afx || '%')")
        params["afx"] = armor_effect
    if level:
        col = f"wm.{level.lower()}_magnitude"
        where.append(f"{col} IS NOT NULL")

    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query(
        f"SELECT s.form_id, s.weapon_effect, s.armor_effect, "
        f"wm.descendent_magnitude, wm.descendent_charges, "
        f"wm.subjacent_magnitude, wm.subjacent_charges, "
        f"wm.latent_magnitude, wm.latent_charges, "
        f"wm.ascendent_magnitude, wm.ascendent_charges, "
        f"wm.transcendent_magnitude, wm.transcendent_charges, "
        f"am.descendent_magnitude AS descendent_armor_magnitude, "
        f"am.subjacent_magnitude AS subjacent_armor_magnitude, "
        f"am.latent_magnitude AS latent_armor_magnitude, "
        f"am.ascendent_magnitude AS ascendent_armor_magnitude, "
        f"am.transcendent_magnitude AS transcendent_armor_magnitude "
        f"FROM oblivion_sigil_stone s "
        f"JOIN oblivion_sigil_stone_weapon_magnitudes wm ON s.form_id = wm.form_id "
        f"JOIN oblivion_sigil_stone_armor_magnitudes am ON s.form_id = am.form_id "
        f"{w} ORDER BY s.weapon_effect, s.armor_effect, s.form_id",
        params,
    )


# ─── Skyrim enchanting ──────────────────────────────────────────────────────

def skyrim_enchant_perks() -> list[dict]:
    return _query(
        "SELECT name, skill_level, prerequisite, description "
        "FROM skyrim_enchant_perks ORDER BY skill_level, name"
    )


def skyrim_enchant_weapon_effects(name: str | None = None) -> list[dict]:
    if name:
        return _query(
            "SELECT name, school, base_cost FROM skyrim_enchant_weapons "
            "WHERE LOWER(name) LIKE LOWER('%' || :name || '%') ORDER BY name",
            {"name": name},
        )
    return _query("SELECT name, school, base_cost FROM skyrim_enchant_weapons ORDER BY name")


def skyrim_enchant_apparel_effects(
    slot: str | None = None,
    name: str | None = None,
) -> list[dict]:
    valid_slots = ('head', 'chest', 'hands', 'feet', 'shield', 'amulet', 'ring')
    where_clauses = []
    params: dict = {}

    if slot:
        slot = slot.lower()
        if slot not in valid_slots:
            return [{"error": f"Invalid slot '{slot}'. Choose from: {', '.join(valid_slots)}"}]
        where_clauses.append(f"{slot} = 1")

    if name:
        where_clauses.append("LOWER(enchantment) LIKE LOWER('%' || :name || '%')")
        params["name"] = name

    where = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    return _query(
        f"SELECT enchantment, head, chest, hands, feet, shield, amulet, ring, base_cost "
        f"FROM skyrim_enchant_apparel {where} ORDER BY enchantment",
        params,
    )


def skyrim_enchant_soul_gems() -> list[dict]:
    return _query(
        "SELECT name, weight, value, capacity, trappable_souls "
        "FROM skyrim_enchant_soulgems ORDER BY capacity, name"
    )


def skyrim_enchant_souls(name: str | None = None) -> list[dict]:
    if name:
        return _query(
            "SELECT name, soul_size FROM skyrim_enchant_souls "
            "WHERE LOWER(name) LIKE LOWER('%' || :name || '%') ORDER BY soul_size, name",
            {"name": name},
        )
    return _query("SELECT name, soul_size FROM skyrim_enchant_souls ORDER BY soul_size, name")


def skyrim_enchant_disenchant(effect: str) -> list[dict]:
    params = {"effect": f"%{effect}%"}
    apparel = _query(
        "SELECT effect, item, note, 'apparel' AS type "
        "FROM skyrim_enchant_disenchant_apparel "
        "WHERE LOWER(effect) LIKE LOWER(:effect) ORDER BY effect, item",
        params,
    )
    weapons = _query(
        "SELECT effect, item, note, 'weapon' AS type "
        "FROM skyrim_enchant_disenchant_weapons "
        "WHERE LOWER(effect) LIKE LOWER(:effect) ORDER BY effect, item",
        params,
    )
    return apparel + weapons


# ─── Skyrim smithing ────────────────────────────────────────────────────────

_ARMOR_FIXED  = frozenset({'piece', 'material_perk', 'armor_rating', 'weight', 'value', 'id'})
_WEAPON_FIXED = frozenset({'piece', 'material_perk', 'damage',       'weight', 'value', 'id'})


def _col_display(col: str) -> str:
    return col.replace('_', ' ').title()


def _materialize(row: dict, fixed_cols: frozenset) -> dict:
    base = {k: v for k, v in row.items() if k in fixed_cols}
    base['materials'] = {
        _col_display(k): v
        for k, v in row.items()
        if k not in fixed_cols and v
    }
    return base


def skyrim_smithing_perks() -> list[dict]:
    return _query(
        "SELECT name, skill_level, prerequisite, description "
        "FROM skyrim_smithing_perks ORDER BY skill_level, name"
    )


def skyrim_smithing_armor(
    name: str | None = None,
    perk: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(piece) LIKE LOWER(:name)")
        params['name'] = f'%{name}%'
    if perk:
        where.append("LOWER(material_perk) LIKE LOWER(:perk)")
        params['perk'] = f'%{perk}%'
    w = ('WHERE ' + ' AND '.join(where)) if where else ''
    rows = _query(f"SELECT * FROM skyrim_smithing_armor {w} ORDER BY material_perk, piece", params)
    return [_materialize(r, _ARMOR_FIXED) for r in rows]


def skyrim_smithing_weapons(
    name: str | None = None,
    perk: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(piece) LIKE LOWER(:name)")
        params['name'] = f'%{name}%'
    if perk:
        where.append("LOWER(material_perk) LIKE LOWER(:perk)")
        params['perk'] = f'%{perk}%'
    w = ('WHERE ' + ' AND '.join(where)) if where else ''
    weapons = _query(
        f"SELECT * FROM skyrim_smithing_weapons {w} ORDER BY material_perk, piece", params
    )
    ammo = _query(
        f"SELECT * FROM skyrim_smithing_ammo {w} ORDER BY material_perk, piece", params
    )
    return [_materialize(r, _WEAPON_FIXED) for r in weapons + ammo]


def skyrim_smithing_improvement() -> list[dict]:
    rows = _query(
        "SELECT quality, skill_without_perk, skill_with_perk, armor_effect, weapon_effect "
        "FROM skyrim_smithing_improvement ORDER BY skill_without_perk"
    )
    for i, r in enumerate(rows, 1):
        r['quality_number'] = i
    return rows


def skyrim_tempering_materials(smithing_category: str | None = None) -> list[dict]:
    if smithing_category:
        return _query(
            "SELECT smithing_category, crafting_material FROM skyrim_tempering_materials "
            "WHERE LOWER(smithing_category) LIKE LOWER(:cat) ORDER BY smithing_category",
            {"cat": f'%{smithing_category}%'},
        )
    return _query(
        "SELECT smithing_category, crafting_material "
        "FROM skyrim_tempering_materials ORDER BY smithing_category"
    )


def skyrim_smelting(
    source: str | None = None,
    ingot: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if source:
        where.append("LOWER(Source_Name) LIKE LOWER(:src)")
        params['src'] = f'%{source}%'
    if ingot:
        where.append("LOWER(Ingot_Name) LIKE LOWER(:ing)")
        params['ing'] = f'%{ingot}%'
    w = ('WHERE ' + ' AND '.join(where)) if where else ''
    return _query(
        f"SELECT Source_Name, Source_Weight, Source_Value, Source_To_Ingot, "
        f"Ingot_Name, Ingots_Produced, Ingot_Weight, Ingot_Value, Note "
        f"FROM skyrim_smelting {w} ORDER BY Ingot_Name, Source_Name",
        params,
    )


# ─── Skyrim homestead ───────────────────────────────────────────────────────

_BUILD_MAT_COLS = [
    'sawn_log', 'quarried_stone', 'nails', 'clay', 'iron_fittings', 'lock', 'hinge',
    'iron_ingot', 'steel_ingot', 'glass', 'quicksilver_ingot', 'refined_moonstone',
    'filled_grand_soul_gem', 'gold_ingot', 'leather_strips', 'straw', 'goat_horns',
    'vampire_dust', 'deer_hide', 'large_antlers', 'small_antlers', 'goat_hide',
    'horker_tusk', 'mudcrab_chitin', 'slaughterfish_scales', 'wolf_pelt',
    'sabre_cat_pelt', 'sabre_cat_tooth', 'sabre_cat_snow_pelt', 'bear_pelt',
    'amulet_of_akatosh', 'amulet_of_arkay', 'amulet_of_dibella', 'amulet_of_julianos',
    'amulet_of_kynareth', 'amulet_of_mara', 'amulet_of_stendarr', 'amulet_of_talos',
    'amulet_of_zenithar', 'flawless_amethyst', 'flawless_sapphire',
    'corundum_ingot', 'orichalcum_ingot', 'silver_ingot', 'ebony_ingot',
    'refined_malachite', 'dragon_bone', 'dragon_scales',
]

_INGOT_TO_ORE: dict[str, dict[str, int]] = {
    'iron_ingot':        {'Iron Ore':          1},
    'corundum_ingot':    {'Corundum Ore':       2},
    'steel_ingot':       {'Iron Ore':           1, 'Corundum Ore': 1},
    'quicksilver_ingot': {'Quicksilver Ore':    2},
    'refined_moonstone': {'Moonstone Ore':      2},
    'gold_ingot':        {'Gold Ore':           2},
    'orichalcum_ingot':  {'Orichalcum Ore':     2},
    'silver_ingot':      {'Silver Ore':         2},
    'ebony_ingot':       {'Ebony Ore':          2},
    'refined_malachite': {'Malachite Ore':      2},
}


def skyrim_homestead_locations() -> list[str]:
    rows = _query("SELECT DISTINCT location FROM skyrim_homestead_build ORDER BY location")
    return [r['location'] for r in rows]


def skyrim_homestead_build(location: str | None = None) -> list[dict]:
    if location:
        prefix = location.replace(' ', '_')
        rows = _query(
            "SELECT * FROM skyrim_homestead_build "
            "WHERE location LIKE :loc ORDER BY location, section",
            {"loc": f"{prefix}%"},
        )
    else:
        rows = _query("SELECT * FROM skyrim_homestead_build ORDER BY location, section")
    result = []
    for row in rows:
        mats = {k: row[k] for k in _BUILD_MAT_COLS if row.get(k)}
        result.append({'section': row['section'], 'location': row['location'], 'materials': mats})
    return result


def skyrim_homestead_crafted_components() -> list[dict]:
    return _query(
        "SELECT name, batch_size, iron_ingot, corundum_ingot "
        "FROM skyrim_homestead_crafted_components ORDER BY name"
    )


def skyrim_homestead_steward_cost(room: str | None = None) -> list[dict]:
    if room:
        return _query(
            "SELECT room, gold_cost FROM skyrim_homestead_steward_cost "
            "WHERE LOWER(room) LIKE LOWER(:room) ORDER BY room",
            {"room": f"%{room}%"},
        )
    return _query("SELECT room, gold_cost FROM skyrim_homestead_steward_cost ORDER BY room")


def skyrim_homestead_manifest(
    locations: str | None = None,
    level: int = 1,
) -> dict:
    if level not in (1, 2, 3):
        return {"error": "level must be 1, 2, or 3"}

    location_list = [loc.strip() for loc in (locations or '').split(',') if loc.strip()]

    auto_included: list[str] = []
    if location_list:
        has_main_hall = any(
            loc.lower().startswith('main hall') or loc.lower().startswith('main_hall')
            for loc in location_list
        )
        has_small_house = any(loc.lower().startswith('small house') for loc in location_list)
        if has_main_hall and not has_small_house:
            location_list = ['Small House'] + location_list
            auto_included.append('Small House (prerequisite for Main Hall)')

    if location_list:
        conds = ' OR '.join(f"location LIKE :loc{i}" for i in range(len(location_list)))
        q_params: dict = {f'loc{i}': f'{p.replace(" ", "_")}%' for i, p in enumerate(location_list)}
        where = f"WHERE ({conds})"
    else:
        q_params = {}
        where = ""

    col_list = ', '.join(_BUILD_MAT_COLS)
    rows = _query(
        f"SELECT section, location, {col_list} FROM skyrim_homestead_build "
        f"{where} ORDER BY location, section",
        q_params,
    )

    if not rows:
        return {
            "level": level,
            "locations_queried": location_list or ["(all)"],
            "row_count": 0,
            "materials": {},
            "note": "No rows matched. Verify location prefix with skyrim_homestead_locations().",
        }

    totals: dict[str, int] = {}
    for row in rows:
        for col in _BUILD_MAT_COLS:
            v = row.get(col) or 0
            if v:
                totals[col] = totals.get(col, 0) + v

    _LEVEL_DESC = {
        1: "Component level — raw build quantities; crafted components listed as-is",
        2: "Ingot level — crafted components expanded to ingots via forge batch recipes",
        3: "Ore/base level — ingots converted to raw ores; leather strips folded into leather",
    }

    result: dict = {
        "level": level,
        "description": _LEVEL_DESC[level],
        "locations_queried": location_list or ["(all)"],
        "row_count": len(rows),
    }
    if auto_included:
        result["auto_included"] = auto_included

    if level == 1:
        result["materials"] = {k: v for k, v in totals.items() if v}
        return result

    comp_rows = _query(
        "SELECT name, batch_size, iron_ingot, corundum_ingot "
        "FROM skyrim_homestead_crafted_components"
    )
    recipes = {r['name'].replace(' ', '_'): r for r in comp_rows}
    craftable = ('nails', 'hinge', 'iron_fittings', 'lock')

    batch_info: dict[str, dict] = {}
    extra_iron = 0
    extra_corundum = 0

    for comp in craftable:
        needed = totals.pop(comp, 0)
        if not needed:
            continue
        rec = recipes.get(comp)
        if not rec:
            continue
        bs = rec['batch_size']
        batches = math.ceil(needed / bs)
        produced = batches * bs
        waste = produced - needed
        iron_used = batches * rec['iron_ingot']
        corundum_used = batches * rec['corundum_ingot']
        extra_iron += iron_used
        extra_corundum += corundum_used
        batch_info[comp] = {
            'needed': needed,
            'batches': batches,
            'produced': produced,
            'waste': waste,
            'iron_ingot_consumed': iron_used,
            'corundum_ingot_consumed': corundum_used,
        }

    if extra_iron:
        totals['iron_ingot'] = totals.get('iron_ingot', 0) + extra_iron
    if extra_corundum:
        totals['corundum_ingot'] = totals.get('corundum_ingot', 0) + extra_corundum

    result["materials"] = {k: v for k, v in totals.items() if v}
    if batch_info:
        result["batch_info"] = batch_info
        result["note"] = (
            "Ceiling division applied: forge actions rounded up to whole batches. "
            "'waste' shows excess components produced beyond what is needed."
        )

    if level == 2:
        return result

    steel_count = totals.get('steel_ingot', 0)
    ore_notes: list[str] = []

    for col, ore_map in _INGOT_TO_ORE.items():
        qty = totals.pop(col, 0)
        if not qty:
            continue
        for ore_name, mult in ore_map.items():
            totals[ore_name] = totals.get(ore_name, 0) + qty * mult

    if steel_count:
        ore_notes.append(
            f"Steel Ingot: each of the {steel_count} steel ingots contributes "
            f"1 Iron Ore and 1 Corundum Ore — both ore totals above include this."
        )

    strips = totals.pop('leather_strips', 0)
    if strips:
        leather = math.ceil(strips / 4)
        waste_strips = leather * 4 - strips
        totals['leather'] = totals.get('leather', 0) + leather
        ore_notes.append(
            f"Leather strips: {strips} strips → {leather} leather "
            f"(4 strips per leather at the tanning rack"
            + (f"; {waste_strips} extra strip(s) produced" if waste_strips else "")
            + ")"
        )

    result["materials"] = {k: v for k, v in totals.items() if v}
    if ore_notes:
        result["ore_notes"] = ore_notes

    return result


# ════════════════════════════════════════════════════════════════════════════
# DRAGON AGE TOOLS
# ════════════════════════════════════════════════════════════════════════════

# ─── Origins — Herbalism ────────────────────────────────────────────────────

def origins_herbalism_recipe(name: str) -> list[dict]:
    rows = _query_da(
        "SELECT r.name, r.result, r.description, r.tier, "
        "       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        "       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4, "
        "       e.type AS effect_type, e.power, e.effects "
        "FROM origins_herbalism_recipes r "
        "LEFT JOIN origins_herbalism_potion_effects e ON e.name = r.result "
        "WHERE LOWER(r.name) LIKE LOWER(:pattern) OR LOWER(r.result) LIKE LOWER(:pattern) "
        "ORDER BY r.tier, r.name",
        {"pattern": f"%{name}%"},
    )
    return [{
        "name": row["name"],
        "result": row["result"],
        "description": row["description"],
        "tier": row["tier"],
        "ingredients": _ingredients_from_wide(row),
        "effect_type": row["effect_type"],
        "power": row["power"],
        "effects": row["effects"],
    } for row in rows]


def origins_herbalism_ingredient_recipes(ingredient: str) -> list[dict]:
    return _query_da(
        "SELECT ir.ingredient, ir.recipe, r.tier "
        "FROM origins_herbalism_ingredient_recipes ir "
        "JOIN origins_herbalism_recipes r ON r.name = ir.recipe "
        "WHERE LOWER(ir.ingredient) LIKE LOWER(:pattern) "
        "ORDER BY r.tier, ir.recipe",
        {"pattern": f"%{ingredient}%"},
    )


def origins_herbalism_supply(ingredient: str | None = None) -> list[dict]:
    if ingredient:
        return _query_da(
            "SELECT ingredient, vendor, location, note "
            "FROM origins_herbalism_unlimited_supply "
            "WHERE LOWER(ingredient) LIKE LOWER(:pattern) "
            "ORDER BY ingredient, vendor",
            {"pattern": f"%{ingredient}%"},
        )
    return _query_da(
        "SELECT ingredient, vendor, location, note "
        "FROM origins_herbalism_unlimited_supply ORDER BY ingredient, vendor"
    )


# ─── Origins — Poisons & Grenades ───────────────────────────────────────────

def origins_poisons_grenades_recipe(
    name: str | None = None,
    type: str | None = None,
) -> list[dict]:
    where = ["1=1"]
    params: dict = {}
    if name:
        where.append("(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))")
        params["name"] = f"%{name}%"
    if type:
        where.append("LOWER(r.type) = LOWER(:type)")
        params["type"] = type
    rows = _query_da(
        f"SELECT r.name, r.result, r.type, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4, "
        f"       e.damage_type, e.power, e.effect "
        f"FROM origins_poisons_grenades_recipes r "
        f"LEFT JOIN origins_poisons_grenades_effects e ON e.name = r.result "
        f"WHERE {' AND '.join(where)} ORDER BY r.tier, r.type, r.name",
        params,
    )
    return [{
        "name": row["name"],
        "result": row["result"],
        "type": row["type"],
        "tier": row["tier"],
        "ingredients": _ingredients_from_wide(row),
        "damage_type": row["damage_type"],
        "power": row["power"],
        "effect": row["effect"],
    } for row in rows]


def origins_poisons_grenades_ingredient_recipes(ingredient: str) -> list[dict]:
    return _query_da(
        "SELECT ir.ingredient, ir.recipe, r.type, r.tier "
        "FROM origins_poisons_grenades_ingredient_recipes ir "
        "JOIN origins_poisons_grenades_recipes r ON r.name = ir.recipe "
        "WHERE LOWER(ir.ingredient) LIKE LOWER(:pattern) "
        "ORDER BY r.tier, ir.recipe",
        {"pattern": f"%{ingredient}%"},
    )


# ─── Origins — Trap-Making ──────────────────────────────────────────────────

def origins_trap_making_recipe(name: str | None = None) -> list[dict]:
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query_da(
        f"SELECT r.name, r.result, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4 "
        f"FROM origins_trap_making_recipes r "
        f"WHERE {where} ORDER BY r.tier, r.name",
        params,
    )
    result = []
    for row in rows:
        effects = _query_da(
            "SELECT damage_type, power, effect FROM origins_trap_making_effects "
            "WHERE LOWER(name) = LOWER(:result)",
            {"result": row["result"]},
        )
        result.append({
            "plan_name": row["name"],
            "result": row["result"],
            "tier": row["tier"],
            "ingredients": _ingredients_from_wide(row),
            "effects": effects,
        })
    return result


def origins_trap_making_ingredient_recipes(ingredient: str) -> list[dict]:
    return _query_da(
        "SELECT ir.ingredient, ir.recipe, r.tier "
        "FROM origins_trap_making_ingredient_recipes ir "
        "JOIN origins_trap_making_recipes r ON r.name = ir.recipe "
        "WHERE LOWER(ir.ingredient) LIKE LOWER(:pattern) "
        "ORDER BY r.tier, ir.recipe",
        {"pattern": f"%{ingredient}%"},
    )


# ─── Awakening — Extended Crafting ──────────────────────────────────────────

def awakening_herbalism_recipe(name: str | None = None) -> list[dict]:
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query_awk(
        f"SELECT r.name, r.result, r.description, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4, "
        f"       e.type AS effect_type, e.power, e.effects "
        f"FROM awakening_herbalism_recipes r "
        f"LEFT JOIN awakening_herbalism_potion_effects e ON e.name = r.result "
        f"WHERE {where} ORDER BY r.name",
        params,
    )
    return [{
        "name": row["name"],
        "result": row["result"],
        "description": row["description"],
        "tier": row["tier"],
        "ingredients": _ingredients_from_wide(row),
        "effect_type": row["effect_type"],
        "power": row["power"],
        "effects": row["effects"],
    } for row in rows]


def awakening_poisons_grenades_recipe(name: str | None = None) -> list[dict]:
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query_awk(
        f"SELECT r.name, r.result, r.type, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4, "
        f"       e.damage_type, e.power, e.effect "
        f"FROM awakening_poisons_grenades_recipes r "
        f"LEFT JOIN awakening_poisons_grenades_effects e ON e.name = r.result "
        f"WHERE {where} ORDER BY r.type, r.name",
        params,
    )
    return [{
        "name": row["name"],
        "result": row["result"],
        "type": row["type"],
        "tier": row["tier"],
        "ingredients": _ingredients_from_wide(row),
        "damage_type": row["damage_type"],
        "power": row["power"],
        "effect": row["effect"],
    } for row in rows]


def awakening_trap_making_recipe(name: str | None = None) -> list[dict]:
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query_awk(
        f"SELECT r.name, r.result, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4 "
        f"FROM awakening_trap_making_recipes r "
        f"WHERE {where} ORDER BY r.name",
        params,
    )
    result = []
    for row in rows:
        effects = _query_awk(
            "SELECT damage_type, power, effect FROM awakening_trap_making_effects "
            "WHERE LOWER(name) = LOWER(:result)",
            {"result": row["result"]},
        )
        result.append({
            "plan_name": row["name"],
            "result": row["result"],
            "tier": row["tier"],
            "ingredients": _ingredients_from_wide(row),
            "effects": effects,
        })
    return result


# ─── Awakening — Runecrafting ────────────────────────────────────────────────

def awakening_runecrafting_skill() -> list[dict]:
    rows = _query_awk(
        "SELECT level, character_level, rune_levels "
        "FROM awakening_runecrafting_skill ORDER BY character_level",
    )
    return [{
        "skill_level": r["level"],
        "character_level": r["character_level"],
        "rune_levels_unlocked": (_parse_json(r["rune_levels"]) or {}).get("rune_levels", []),
    } for r in rows]


def awakening_runecrafting_rune(
    name: str | None = None,
    type: str | None = None,
) -> list[dict]:
    armor_where: list[str] = []
    weapon_where: list[str] = []
    params: dict = {}
    if name:
        armor_where.append("LOWER(name) LIKE LOWER(:name)")
        weapon_where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"

    def _fetch(table: str, rune_type: str, where_clauses: list[str]) -> list[dict]:
        w = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        rows = _query_awk(
            f"SELECT name, level, effect, description FROM {table} {w} "
            f"ORDER BY name, CASE level WHEN 'Novice' THEN 1 WHEN 'Journeyman' THEN 2 "
            f"WHEN 'Expert' THEN 3 WHEN 'Master' THEN 4 WHEN 'Grandmaster' THEN 5 "
            f"WHEN 'Masterpiece' THEN 6 WHEN 'Paragon' THEN 7 ELSE 8 END",
            params,
        )
        return [{**r, "type": rune_type, "effect": _parse_json(r["effect"])} for r in rows]

    if type and type.lower() == "armor":
        return _fetch("awakening_runecrafting_armor_runes", "Armor", armor_where)
    if type and type.lower() == "weapon":
        return _fetch("awakening_runecrafting_weapon_runes", "Weapon", weapon_where)
    armor = _fetch("awakening_runecrafting_armor_runes", "Armor", armor_where)
    weapon = _fetch("awakening_runecrafting_weapon_runes", "Weapon", weapon_where)
    return armor + weapon


def awakening_runecrafting_tracing(
    name: str | None = None,
    type: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(tracing) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if type:
        where.append("LOWER(type) = LOWER(:type)")
        params["type"] = type
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query_awk(
        f"SELECT tracing, type, journeyman, expert, master, grandmaster, masterpiece, paragon "
        f"FROM awakening_runecrafting_tracing_acquisition {w} ORDER BY type, tracing",
        params,
    )
    result = []
    for r in rows:
        entry: dict = {"tracing": r["tracing"], "type": r["type"], "sources": {}}
        for level in ("journeyman", "expert", "master", "grandmaster", "masterpiece", "paragon"):
            parsed = _parse_json(r[level])
            if parsed:
                entry["sources"][level] = (parsed or {}).get("sources", [])
        result.append(entry)
    return result


def awakening_runecrafting_costs(name: str | None = None) -> list[dict]:
    if name:
        return _query_awk(
            "SELECT name, gold, silver, bronze FROM awakening_runecrafting_costs "
            "WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name",
            {"pattern": f"%{name}%"},
        )
    return _query_awk(
        "SELECT name, gold, silver, bronze FROM awakening_runecrafting_costs ORDER BY name"
    )


# ─── DA2 — Crafting ─────────────────────────────────────────────────────────

_DA2_INGREDIENTS = [
    "Ambrosia", "Deathroot", "Deep Mushroom", "Dragon's Blood",
    "Elfroot", "Embrium", "Felandaris", "Glitterdust",
    "Lyrium", "Orichalcum", "Silverite", "Spindleweed",
]


def da2_crafting_recipe(name: str | None = None) -> list[dict]:
    where = "1=1"
    params: dict = {}
    if name:
        where = "LOWER(r.name) LIKE LOWER(:name)"
        params["name"] = f"%{name}%"
    ing_cols = ", ".join(f'r."{c}"' for c in _DA2_INGREDIENTS)
    rows = _query_da(
        f"SELECT r.name, {ing_cols}, r.Gold, r.Silver, r.Bronze, "
        f"       l.act, e.effects "
        f"FROM da2_crafting_recipes r "
        f"LEFT JOIN da2_crafting_recipe_locations l ON l.name = r.name "
        f"LEFT JOIN da2_crafting_item_effects e ON e.name = r.name "
        f"WHERE {where} ORDER BY r.name",
        params,
    )
    return [{
        "name": row["name"],
        "ingredients": {ing: row[ing] for ing in _DA2_INGREDIENTS if row.get(ing, 0)},
        "gold": row["Gold"],
        "silver": row["Silver"],
        "bronze": row["Bronze"],
        "act": _parse_json(row["act"]),
        "effects": row["effects"],
    } for row in rows]


def da2_crafting_find_by_resource(resource: str) -> list[dict]:
    matches = []
    for ing in _DA2_INGREDIENTS:
        if resource.lower() in ing.lower():
            rows = _query_da(
                f'SELECT name, "{ing}" AS qty FROM da2_crafting_recipes '
                f'WHERE "{ing}" > 0 ORDER BY name',
            )
            for r in rows:
                matches.append({"recipe": r["name"], "ingredient": ing, "nodes_needed": r["qty"]})
    return matches


def da2_crafting_resource_locations(resource: str | None = None) -> list[dict]:
    if resource:
        return _query_da(
            "SELECT name, location, description, act "
            "FROM da2_crafting_resources "
            "WHERE LOWER(name) LIKE LOWER(:pattern) "
            "ORDER BY name, act, location",
            {"pattern": f"%{resource}%"},
        )
    return _query_da(
        "SELECT name, location, description, act "
        "FROM da2_crafting_resources ORDER BY name, act, location"
    )


# ─── Inquisition — Schematics & Materials ───────────────────────────────────

def inquisition_armor_schematics(
    name: str | None = None,
    tier: str | None = None,
    class_restriction: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if tier:
        where.append("LOWER(tier) LIKE LOWER(:tier)")
        params["tier"] = f"%{tier}%"
    if class_restriction:
        where.append("LOWER(COALESCE(class_restriction,'')) LIKE LOWER(:cr)")
        params["cr"] = f"%{class_restriction}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query_da(
        f"SELECT name, schematic_type, tier, class_restriction, slots, acquisition, requires "
        f"FROM inquisition_armor_schematics {w} ORDER BY tier, name",
        params,
    )
    return [{**r, "slots": _parse_json(r["slots"])} for r in rows]


def inquisition_weapon_schematics(
    name: str | None = None,
    weapon_type: str | None = None,
    tier: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if weapon_type:
        where.append("LOWER(weapon_type) LIKE LOWER(:wt)")
        params["wt"] = f"%{weapon_type}%"
    if tier:
        where.append("LOWER(COALESCE(tier,'')) LIKE LOWER(:tier)")
        params["tier"] = f"%{tier}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query_da(
        f"SELECT name, weapon_type, tier, slots, acquisition, requires "
        f"FROM inquisition_weapon_schematics {w} ORDER BY weapon_type, tier, name",
        params,
    )
    return [{**r, "slots": _parse_json(r["slots"])} for r in rows]


def inquisition_rune_schematics(name: str | None = None) -> list[dict]:
    where = "1=1"
    params: dict = {}
    if name:
        where = "LOWER(name) LIKE LOWER(:name)"
        params["name"] = f"%{name}%"
    rows = _query_da(
        f"SELECT name, tier, rune_name, rune_effect, materials, acquisition "
        f"FROM inquisition_rune_schematics WHERE {where} ORDER BY tier, name",
        params,
    )
    return [{**r, "materials": _parse_json(r["materials"])} for r in rows]


def inquisition_crafting_materials(
    name: str | None = None,
    material_type: str | None = None,
    tier: int | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if material_type:
        where.append("LOWER(material_type) LIKE LOWER(:mt)")
        params["mt"] = f"%{material_type}%"
    if tier is not None:
        where.append("tier = :tier")
        params["tier"] = tier
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query_da(
        f'SELECT name, material_type, tier, "primary", staff_damage_type, acquisition, value '
        f'FROM inquisition_crafting_materials {w} ORDER BY material_type, tier, name',
        params,
    )


def inquisition_masterwork_materials(
    name: str | None = None,
    material_type: str | None = None,
    effect: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if material_type:
        where.append("LOWER(material_type) LIKE LOWER(:mt)")
        params["mt"] = f"%{material_type}%"
    if effect:
        where.append("LOWER(effect) LIKE LOWER(:effect)")
        params["effect"] = f"%{effect}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query_da(
        f"SELECT name, material_type, tier, effect, location, acquisition, value "
        f"FROM inquisition_masterwork_materials {w} ORDER BY material_type, tier, name",
        params,
    )


def inquisition_critical_materials() -> list[dict]:
    return _query_da(
        "SELECT name, chance, acquisition FROM inquisition_critical_materials ORDER BY chance DESC, name"
    )


def inquisition_potions(name: str | None = None) -> list[dict]:
    where = "1=1"
    params: dict = {}
    if name:
        where = "LOWER(e.name) LIKE LOWER(:name)"
        params["name"] = f"%{name}%"
    effects_rows = _query_da(
        f"SELECT e.name, e.type, e.effect, r.gold, r.ingredients "
        f"FROM inquisition_potion_effects e "
        f"LEFT JOIN inquisition_potion_recipes r ON r.name = e.name "
        f"WHERE {where} ORDER BY e.name",
        params,
    )
    result = []
    for row in effects_rows:
        upgrades = _query_da(
            "SELECT upgrade_name, ingredients FROM inquisition_potion_upgrade_costs "
            "WHERE LOWER(potion) = LOWER(:potion) ORDER BY rowid",
            {"potion": row["name"]},
        )
        result.append({
            "name": row["name"],
            "type": row["type"],
            "effect": row["effect"],
            "recipe": {
                "gold": row["gold"],
                "ingredients": _parse_json(row["ingredients"]),
            } if row["gold"] is not None else None,
            "upgrades": [{
                "upgrade_name": u["upgrade_name"],
                "ingredients": _parse_json(u["ingredients"]),
            } for u in upgrades],
        })
    return result


# ─── Veilguard — Runes ──────────────────────────────────────────────────────

def veilguard_runes(name: str | None = None) -> list[dict]:
    if name:
        return _query_da(
            "SELECT name, active_ability, passive_ability, location "
            "FROM veilguard_runes WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name",
            {"pattern": f"%{name}%"},
        )
    return _query_da(
        "SELECT name, active_ability, passive_ability, location "
        "FROM veilguard_runes ORDER BY name"
    )


# ─── Veilguard — Caretaker ──────────────────────────────────────────────────

def veilguard_caretaker_ranks() -> list[dict]:
    return _query_da(
        "SELECT rank, caretaker_power_needed FROM veilguard_caretaker_ranks "
        "ORDER BY caretaker_power_needed"
    )


def veilguard_mementos(
    name: str | None = None,
    location: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if location:
        where.append("LOWER(location) LIKE LOWER(:loc)")
        params["loc"] = f"%{location}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query_da(
        f"SELECT name, location, power FROM veilguard_mementos {w} ORDER BY name",
        params,
    )


def veilguard_materials(material: str | None = None) -> list[dict]:
    if material:
        rows = _query_da(
            "SELECT material, rarity, merchants FROM veilguard_materials "
            "WHERE LOWER(material) LIKE LOWER(:pattern) ORDER BY rarity, material",
            {"pattern": f"%{material}%"},
        )
    else:
        rows = _query_da(
            "SELECT material, rarity, merchants FROM veilguard_materials ORDER BY rarity, material"
        )
    return [{**r, "merchants": _parse_json(r["merchants"])} for r in rows]


# ─── Veilguard — Enchanting ─────────────────────────────────────────────────

def veilguard_object_enchantments(
    pool: str | None = None,
    shop_rank: int | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if pool:
        where.append("LOWER(pool) = LOWER(:pool)")
        params["pool"] = pool
    if shop_rank is not None:
        where.append("shop_rank <= :rank")
        params["rank"] = shop_rank
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query_da(
        f"SELECT enchantment, shop_rank, pool, notes "
        f"FROM veilguard_object_enchantments {w} ORDER BY pool, shop_rank, enchantment",
        params,
    )


def veilguard_ability_enchantments(ability_name: str | None = None) -> list[dict]:
    if ability_name:
        return _query_da(
            "SELECT ability_name, enchantment_1, enchantment_2, shop_rank "
            "FROM veilguard_ability_enchantments "
            "WHERE LOWER(ability_name) LIKE LOWER(:pattern) ORDER BY shop_rank, ability_name",
            {"pattern": f"%{ability_name}%"},
        )
    return _query_da(
        "SELECT ability_name, enchantment_1, enchantment_2, shop_rank "
        "FROM veilguard_ability_enchantments ORDER BY shop_rank, ability_name"
    )


# ─── Veilguard — Items ──────────────────────────────────────────────────────

def veilguard_weapons(
    name: str | None = None,
    owner: str | None = None,
    type: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if owner:
        where.append("LOWER(owner) LIKE LOWER(:owner)")
        params["owner"] = f"%{owner}%"
    if type:
        where.append("LOWER(type) LIKE LOWER(:type)")
        params["type"] = f"%{type}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query_da(
        f'SELECT name, type, owner, "unique", base_rarity, '
        f'       damage_start, damage_per_rarity, damage_per_level, maximum_damage, '
        f'       stagger_start, stagger_per_rarity, stagger_per_level, maximum_stagger, '
        f'       effects, acquisition '
        f'FROM veilguard_weapons {w} ORDER BY owner, name',
        params,
    )
    return [{**r,
             "unique": bool(r["unique"]),
             "effects": _parse_json(r["effects"]),
             "acquisition": _parse_json(r["acquisition"])} for r in rows]


def veilguard_armor(
    name: str | None = None,
    owner: str | None = None,
    type: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if owner:
        where.append("LOWER(owner) LIKE LOWER(:owner)")
        params["owner"] = f"%{owner}%"
    if type:
        where.append("LOWER(type) LIKE LOWER(:type)")
        params["type"] = f"%{type}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query_da(
        f'SELECT name, type, owner, "unique", base_rarity, '
        f'       defense_start, defense_per_rarity, defense_per_level, maximum_defense, '
        f'       ab_damage_start, ab_damage_per_rarity, ab_damage_per_level, maximum_ab_damage, '
        f'       effects, acquisition '
        f'FROM veilguard_armor {w} ORDER BY owner, name',
        params,
    )
    return [{**r,
             "unique": bool(r["unique"]),
             "effects": _parse_json(r["effects"]),
             "acquisition": _parse_json(r["acquisition"])} for r in rows]


def veilguard_accessories(
    name: str | None = None,
    type: str | None = None,
    owner: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if type:
        where.append("LOWER(type) LIKE LOWER(:type)")
        params["type"] = f"%{type}%"
    if owner:
        where.append("LOWER(owner) LIKE LOWER(:owner)")
        params["owner"] = f"%{owner}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query_da(
        f"SELECT name, type, owner, base_rarity, maximum_healing, "
        f"       all_effects, mage_effects, rogue_effects, warrior_effects, acquisition "
        f"FROM veilguard_accessories {w} ORDER BY type, owner, name",
        params,
    )
    return [{**r,
             "all_effects": _parse_json(r["all_effects"]),
             "mage_effects": _parse_json(r["mage_effects"]),
             "rogue_effects": _parse_json(r["rogue_effects"]),
             "warrior_effects": _parse_json(r["warrior_effects"]),
             "acquisition": _parse_json(r["acquisition"])} for r in rows]


# ─── Veilguard — Merchants ──────────────────────────────────────────────────

def veilguard_merchants(
    name: str | None = None,
    region: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if region:
        where.append("LOWER(region) LIKE LOWER(:region)")
        params["region"] = f"%{region}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query_da(
        f"SELECT name, region, location, prerequisite FROM veilguard_merchants "
        f"{w} ORDER BY region, name",
        params,
    )


def veilguard_merchant_inventory(merchant_name: str | None = None) -> list[dict]:
    if merchant_name:
        return _query_da(
            "SELECT merchant_name, name, category, type, "
            "       amount_1, currency_type_1, amount_2, currency_type_2 "
            "FROM veilguard_merchant_inventory "
            "WHERE LOWER(merchant_name) LIKE LOWER(:pattern) "
            "ORDER BY merchant_name, category, name",
            {"pattern": f"%{merchant_name}%"},
        )
    return _query_da(
        "SELECT merchant_name, name, category, type, "
        "       amount_1, currency_type_1, amount_2, currency_type_2 "
        "FROM veilguard_merchant_inventory ORDER BY merchant_name, category, name"
    )


def veilguard_merchant_shop_ranks(merchant_name: str | None = None) -> list[dict]:
    if merchant_name:
        return _query_da(
            "SELECT merchant_name, faction, shop_rank, allied_strength, gold_cost, "
            "       primary_material, secondary_material, rare_material "
            "FROM veilguard_merchant_shop_ranks "
            "WHERE LOWER(merchant_name) LIKE LOWER(:pattern) "
            "ORDER BY merchant_name, shop_rank",
            {"pattern": f"%{merchant_name}%"},
        )
    return _query_da(
        "SELECT merchant_name, faction, shop_rank, allied_strength, gold_cost, "
        "       primary_material, secondary_material, rare_material "
        "FROM veilguard_merchant_shop_ranks ORDER BY merchant_name, shop_rank"
    )


# ════════════════════════════════════════════════════════════════════════════
# TOOL REGISTRY
# ════════════════════════════════════════════════════════════════════════════

TOOL_MAP: dict[str, tuple[Any, dict]] = {
    "list_tables": (list_tables, {
        "type": "object", "properties": {}, "required": []
    }),
    # ── TES: Skyrim alchemy
    "skyrim_alchemy_ingredient": (skyrim_alchemy_ingredient, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }),
    "skyrim_alchemy_search": (skyrim_alchemy_search, {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    }),
    "skyrim_alchemy_find_by_effect": (skyrim_alchemy_find_by_effect, {
        "type": "object",
        "properties": {"effect": {"type": "string"}},
        "required": ["effect"],
    }),
    "skyrim_alchemy_combos": (skyrim_alchemy_combos, {
        "type": "object",
        "properties": {"ingredients": {"type": "array", "items": {"type": "string"}}},
        "required": ["ingredients"],
    }),
    "skyrim_alchemy_list_effects": (skyrim_alchemy_list_effects, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_alchemy_list_ingredients": (skyrim_alchemy_list_ingredients, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_alchemy_perfect_overlaps": (skyrim_alchemy_perfect_overlaps, {
        "type": "object",
        "properties": {"min_shared": {"type": "integer", "default": 4}},
        "required": [],
    }),
    "skyrim_alchemy_perks": (skyrim_alchemy_perks, {
        "type": "object", "properties": {}, "required": []
    }),
    # ── TES: Oblivion alchemy
    "oblivion_alchemy_ingredient": (oblivion_alchemy_ingredient, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }),
    "oblivion_alchemy_search": (oblivion_alchemy_search, {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    }),
    "oblivion_alchemy_find_by_effect": (oblivion_alchemy_find_by_effect, {
        "type": "object",
        "properties": {"effect": {"type": "string"}},
        "required": ["effect"],
    }),
    "oblivion_alchemy_combos": (oblivion_alchemy_combos, {
        "type": "object",
        "properties": {"ingredients": {"type": "array", "items": {"type": "string"}}},
        "required": ["ingredients"],
    }),
    "oblivion_alchemy_list_effects": (oblivion_alchemy_list_effects, {
        "type": "object", "properties": {}, "required": []
    }),
    "oblivion_alchemy_list_ingredients": (oblivion_alchemy_list_ingredients, {
        "type": "object", "properties": {}, "required": []
    }),
    "oblivion_alchemy_perfect_overlaps": (oblivion_alchemy_perfect_overlaps, {
        "type": "object",
        "properties": {"min_shared": {"type": "integer", "default": 4}},
        "required": [],
    }),
    "oblivion_alchemy_apparatus": (oblivion_alchemy_apparatus, {
        "type": "object",
        "properties": {"apparatus_type": {"type": "string"}},
        "required": [],
    }),
    # ── TES: Morrowind alchemy
    "morrowind_alchemy_ingredient": (morrowind_alchemy_ingredient, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }),
    "morrowind_alchemy_search": (morrowind_alchemy_search, {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    }),
    "morrowind_alchemy_find_by_effect": (morrowind_alchemy_find_by_effect, {
        "type": "object",
        "properties": {"effect": {"type": "string"}},
        "required": ["effect"],
    }),
    "morrowind_alchemy_combos": (morrowind_alchemy_combos, {
        "type": "object",
        "properties": {"ingredients": {"type": "array", "items": {"type": "string"}}},
        "required": ["ingredients"],
    }),
    "morrowind_alchemy_list_effects": (morrowind_alchemy_list_effects, {
        "type": "object", "properties": {}, "required": []
    }),
    "morrowind_alchemy_list_ingredients": (morrowind_alchemy_list_ingredients, {
        "type": "object", "properties": {}, "required": []
    }),
    "morrowind_alchemy_perfect_overlaps": (morrowind_alchemy_perfect_overlaps, {
        "type": "object",
        "properties": {"min_shared": {"type": "integer", "default": 4}},
        "required": [],
    }),
    "morrowind_alchemy_apparatus": (morrowind_alchemy_apparatus, {
        "type": "object",
        "properties": {"apparatus_type": {"type": "string"}},
        "required": [],
    }),
    # ── TES: Morrowind enchanting
    "morrowind_enchant_magic_effects": (morrowind_enchant_magic_effects, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "school": {"type": "string"},
        },
        "required": [],
    }),
    "morrowind_enchant_souls": (morrowind_enchant_souls, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    "morrowind_enchant_soul_gems": (morrowind_enchant_soul_gems, {
        "type": "object", "properties": {}, "required": []
    }),
    "morrowind_enchant_item": (morrowind_enchant_item, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "item_type": {"type": "string"},
            "min_enchant_pts": {"type": "number"},
        },
        "required": [],
    }),
    # ── TES: Oblivion enchanting
    "oblivion_enchant_effects": (oblivion_enchant_effects, {
        "type": "object",
        "properties": {
            "school": {"type": "string"},
            "name": {"type": "string"},
        },
        "required": [],
    }),
    "oblivion_enchant_souls": (oblivion_enchant_souls, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    "oblivion_sigil_stone": (oblivion_sigil_stone, {
        "type": "object",
        "properties": {
            "weapon_effect": {"type": "string"},
            "armor_effect": {"type": "string"},
            "level": {"type": "string"},
        },
        "required": [],
    }),
    # ── TES: Skyrim enchanting
    "skyrim_enchant_perks": (skyrim_enchant_perks, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_enchant_weapon_effects": (skyrim_enchant_weapon_effects, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    "skyrim_enchant_apparel_effects": (skyrim_enchant_apparel_effects, {
        "type": "object",
        "properties": {
            "slot": {"type": "string"},
            "name": {"type": "string"},
        },
        "required": [],
    }),
    "skyrim_enchant_soul_gems": (skyrim_enchant_soul_gems, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_enchant_souls": (skyrim_enchant_souls, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    "skyrim_enchant_disenchant": (skyrim_enchant_disenchant, {
        "type": "object",
        "properties": {"effect": {"type": "string"}},
        "required": ["effect"],
    }),
    # ── TES: Skyrim smithing
    "skyrim_smithing_perks": (skyrim_smithing_perks, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_smithing_armor": (skyrim_smithing_armor, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "perk": {"type": "string"},
        },
        "required": [],
    }),
    "skyrim_smithing_weapons": (skyrim_smithing_weapons, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "perk": {"type": "string"},
        },
        "required": [],
    }),
    "skyrim_smithing_improvement": (skyrim_smithing_improvement, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_tempering_materials": (skyrim_tempering_materials, {
        "type": "object",
        "properties": {"smithing_category": {"type": "string"}},
        "required": [],
    }),
    "skyrim_smelting": (skyrim_smelting, {
        "type": "object",
        "properties": {
            "source": {"type": "string"},
            "ingot": {"type": "string"},
        },
        "required": [],
    }),
    # ── TES: Skyrim homestead
    "skyrim_homestead_locations": (skyrim_homestead_locations, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_homestead_build": (skyrim_homestead_build, {
        "type": "object",
        "properties": {"location": {"type": "string"}},
        "required": [],
    }),
    "skyrim_homestead_crafted_components": (skyrim_homestead_crafted_components, {
        "type": "object", "properties": {}, "required": []
    }),
    "skyrim_homestead_steward_cost": (skyrim_homestead_steward_cost, {
        "type": "object",
        "properties": {"room": {"type": "string"}},
        "required": [],
    }),
    "skyrim_homestead_manifest": (skyrim_homestead_manifest, {
        "type": "object",
        "properties": {
            "locations": {"type": "string"},
            "level": {"type": "integer", "enum": [1, 2, 3]},
        },
        "required": [],
    }),
    # ── DA: Origins herbalism
    "origins_herbalism_recipe": (origins_herbalism_recipe, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }),
    "origins_herbalism_ingredient_recipes": (origins_herbalism_ingredient_recipes, {
        "type": "object",
        "properties": {"ingredient": {"type": "string"}},
        "required": ["ingredient"],
    }),
    "origins_herbalism_supply": (origins_herbalism_supply, {
        "type": "object",
        "properties": {"ingredient": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Origins poisons & grenades
    "origins_poisons_grenades_recipe": (origins_poisons_grenades_recipe, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "type": {"type": "string", "description": "'poison' or 'grenade'"},
        },
        "required": [],
    }),
    "origins_poisons_grenades_ingredient_recipes": (origins_poisons_grenades_ingredient_recipes, {
        "type": "object",
        "properties": {"ingredient": {"type": "string"}},
        "required": ["ingredient"],
    }),
    # ── DA: Origins trap-making
    "origins_trap_making_recipe": (origins_trap_making_recipe, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    "origins_trap_making_ingredient_recipes": (origins_trap_making_ingredient_recipes, {
        "type": "object",
        "properties": {"ingredient": {"type": "string"}},
        "required": ["ingredient"],
    }),
    # ── DA: Awakening herbalism
    "awakening_herbalism_recipe": (awakening_herbalism_recipe, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Awakening poisons & grenades
    "awakening_poisons_grenades_recipe": (awakening_poisons_grenades_recipe, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Awakening trap-making
    "awakening_trap_making_recipe": (awakening_trap_making_recipe, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Awakening runecrafting
    "awakening_runecrafting_skill": (awakening_runecrafting_skill, {
        "type": "object", "properties": {}, "required": []
    }),
    "awakening_runecrafting_rune": (awakening_runecrafting_rune, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "type": {"type": "string", "description": "'Armor' or 'Weapon'"},
        },
        "required": [],
    }),
    "awakening_runecrafting_tracing": (awakening_runecrafting_tracing, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "type": {"type": "string", "description": "'Armor' or 'Weapon'"},
        },
        "required": [],
    }),
    "awakening_runecrafting_costs": (awakening_runecrafting_costs, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    # ── DA: DA2 crafting
    "da2_crafting_recipe": (da2_crafting_recipe, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    "da2_crafting_find_by_resource": (da2_crafting_find_by_resource, {
        "type": "object",
        "properties": {"resource": {"type": "string"}},
        "required": ["resource"],
    }),
    "da2_crafting_resource_locations": (da2_crafting_resource_locations, {
        "type": "object",
        "properties": {"resource": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Inquisition schematics & materials
    "inquisition_armor_schematics": (inquisition_armor_schematics, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "tier": {"type": "string"},
            "class_restriction": {"type": "string"},
        },
        "required": [],
    }),
    "inquisition_weapon_schematics": (inquisition_weapon_schematics, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "weapon_type": {"type": "string"},
            "tier": {"type": "string"},
        },
        "required": [],
    }),
    "inquisition_rune_schematics": (inquisition_rune_schematics, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    "inquisition_crafting_materials": (inquisition_crafting_materials, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "material_type": {"type": "string"},
            "tier": {"type": "integer"},
        },
        "required": [],
    }),
    "inquisition_masterwork_materials": (inquisition_masterwork_materials, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "material_type": {"type": "string"},
            "effect": {"type": "string"},
        },
        "required": [],
    }),
    "inquisition_critical_materials": (inquisition_critical_materials, {
        "type": "object", "properties": {}, "required": []
    }),
    "inquisition_potions": (inquisition_potions, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Veilguard runes
    "veilguard_runes": (veilguard_runes, {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Veilguard caretaker
    "veilguard_caretaker_ranks": (veilguard_caretaker_ranks, {
        "type": "object", "properties": {}, "required": []
    }),
    "veilguard_mementos": (veilguard_mementos, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "location": {"type": "string"},
        },
        "required": [],
    }),
    "veilguard_materials": (veilguard_materials, {
        "type": "object",
        "properties": {"material": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Veilguard enchanting
    "veilguard_object_enchantments": (veilguard_object_enchantments, {
        "type": "object",
        "properties": {
            "pool": {"type": "string", "description": "'Rook' or 'Companions'"},
            "shop_rank": {"type": "integer"},
        },
        "required": [],
    }),
    "veilguard_ability_enchantments": (veilguard_ability_enchantments, {
        "type": "object",
        "properties": {"ability_name": {"type": "string"}},
        "required": [],
    }),
    # ── DA: Veilguard items
    "veilguard_weapons": (veilguard_weapons, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "owner": {"type": "string"},
            "type": {"type": "string"},
        },
        "required": [],
    }),
    "veilguard_armor": (veilguard_armor, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "owner": {"type": "string"},
            "type": {"type": "string"},
        },
        "required": [],
    }),
    "veilguard_accessories": (veilguard_accessories, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "type": {"type": "string"},
            "owner": {"type": "string"},
        },
        "required": [],
    }),
    # ── DA: Veilguard merchants
    "veilguard_merchants": (veilguard_merchants, {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "region": {"type": "string"},
        },
        "required": [],
    }),
    "veilguard_merchant_inventory": (veilguard_merchant_inventory, {
        "type": "object",
        "properties": {"merchant_name": {"type": "string"}},
        "required": [],
    }),
    "veilguard_merchant_shop_ranks": (veilguard_merchant_shop_ranks, {
        "type": "object",
        "properties": {"merchant_name": {"type": "string"}},
        "required": [],
    }),
}

# Tool descriptions for the Anthropic API
_TOOL_DESCRIPTIONS: dict[str, str] = {
    "list_tables": "List all tables in all three GameTools databases (TES, DA, Awakening).",
    # TES
    "skyrim_alchemy_ingredient": "Return weight, value, and effects for a named Skyrim alchemy ingredient.",
    "skyrim_alchemy_search": "Search Skyrim alchemy ingredients by partial name.",
    "skyrim_alchemy_find_by_effect": "Return all Skyrim ingredients carrying a given effect.",
    "skyrim_alchemy_combos": "Given Skyrim ingredient names, return all pairs that share an effect.",
    "skyrim_alchemy_list_effects": "Return all 60 distinct Skyrim alchemy effects.",
    "skyrim_alchemy_list_ingredients": "Return all Skyrim alchemy ingredients with name, weight, value, and full effect list.",
    "skyrim_alchemy_perfect_overlaps": "Find all Skyrim ingredient pairs sharing at least min_shared effects (default 4).",
    "skyrim_alchemy_perks": "Return the Skyrim alchemy perk tree.",
    "oblivion_alchemy_ingredient": "Return weight, value, and effects for a named Oblivion alchemy ingredient.",
    "oblivion_alchemy_search": "Search Oblivion alchemy ingredients by partial name.",
    "oblivion_alchemy_find_by_effect": "Return all Oblivion ingredients carrying a given effect.",
    "oblivion_alchemy_combos": "Given Oblivion ingredient names, return all pairs that share an effect.",
    "oblivion_alchemy_list_effects": "Return all distinct Oblivion alchemy effects.",
    "oblivion_alchemy_list_ingredients": "Return all Oblivion alchemy ingredients with full effect list.",
    "oblivion_alchemy_perfect_overlaps": "Find all Oblivion ingredient pairs sharing at least min_shared effects.",
    "oblivion_alchemy_apparatus": "Return Oblivion alchemy apparatus with grade and strength.",
    "morrowind_alchemy_ingredient": "Return weight, value, and effects for a named Morrowind alchemy ingredient (hidden effects included).",
    "morrowind_alchemy_search": "Search Morrowind alchemy ingredients by partial name.",
    "morrowind_alchemy_find_by_effect": "Return all Morrowind ingredients carrying a given effect (hidden included).",
    "morrowind_alchemy_combos": "Given Morrowind ingredient names, return all pairs that share an effect.",
    "morrowind_alchemy_list_effects": "Return all distinct Morrowind alchemy effects.",
    "morrowind_alchemy_list_ingredients": "Return all Morrowind alchemy ingredients with full effect list (including hidden effects).",
    "morrowind_alchemy_perfect_overlaps": "Find all Morrowind ingredient pairs sharing at least min_shared effects (default 4).",
    "morrowind_alchemy_apparatus": "Return Morrowind alchemy apparatus with quality values.",
    "morrowind_enchant_magic_effects": "Return Morrowind magic effects with base_cost and school. Optional name/school filter.",
    "morrowind_enchant_souls": "Return Morrowind creature soul sizes. Optional partial name filter.",
    "morrowind_enchant_soul_gems": "Return Morrowind soul gem types with weight, value, and capacity.",
    "morrowind_enchant_item": "Search enchantable Morrowind items by name, type, or minimum enchantment capacity.",
    "oblivion_enchant_effects": "Return Oblivion enchantment effects with base_cost and barter_factor.",
    "oblivion_enchant_souls": "Return Oblivion creature soul sizes (150/300/800/1200/1600).",
    "oblivion_sigil_stone": "Return Oblivion sigil stones with weapon/armor effects and magnitudes.",
    "skyrim_enchant_perks": "Return the Skyrim enchanting perk tree.",
    "skyrim_enchant_weapon_effects": "Return Skyrim weapon enchantment effects with school and base_cost.",
    "skyrim_enchant_apparel_effects": "Return Skyrim apparel enchantments with equip-slot flags and base_cost.",
    "skyrim_enchant_soul_gems": "Return Skyrim soul gem types with capacity and trappable souls.",
    "skyrim_enchant_souls": "Return Skyrim creature soul sizes. Souls of 3000 are black souls.",
    "skyrim_enchant_disenchant": "Return items to disenchant to learn a given enchantment effect.",
    "skyrim_smithing_perks": "Return the Skyrim smithing perk tree.",
    "skyrim_smithing_armor": "Return Skyrim craftable armor pieces with material requirements.",
    "skyrim_smithing_weapons": "Return Skyrim craftable weapons and ammunition with material requirements.",
    "skyrim_smithing_improvement": "Return Skyrim quality levels with effective-skill thresholds.",
    "skyrim_tempering_materials": "Return the tempering material for each smithing category.",
    "skyrim_smelting": "Return Skyrim smelting recipes (ore or Dwemer scrap to ingot).",
    "skyrim_homestead_locations": "List all distinct location values in the Skyrim homestead build table.",
    "skyrim_homestead_build": "Return Skyrim homestead build rows with non-zero material quantities.",
    "skyrim_homestead_crafted_components": "Return Skyrim homestead forge recipes (nails, hinge, iron fittings, lock).",
    "skyrim_homestead_steward_cost": "Return gold cost to have the steward furnish each homestead room.",
    "skyrim_homestead_manifest": "Compute a Skyrim Hearthfire build manifest at component, ingot, or ore level.",
    # DA: Origins
    "origins_herbalism_recipe": "Look up Dragon Age: Origins herbalism recipes with ingredients, tier, and effects.",
    "origins_herbalism_ingredient_recipes": "Return all Origins herbalism recipes using a given ingredient.",
    "origins_herbalism_supply": "Return unlimited supply vendors for Origins herbalism ingredients.",
    "origins_poisons_grenades_recipe": "Look up Origins poison/grenade recipes with ingredients, tier, and damage.",
    "origins_poisons_grenades_ingredient_recipes": "Return all Origins poison/grenade recipes using a given ingredient.",
    "origins_trap_making_recipe": "Look up Origins trap-making recipes with ingredients and trap effects.",
    "origins_trap_making_ingredient_recipes": "Return all Origins trap-making recipes using a given ingredient.",
    # DA: Awakening
    "awakening_herbalism_recipe": "Look up Dragon Age: Origins - Awakening herbalism recipes (all Tier 4).",
    "awakening_poisons_grenades_recipe": "Look up Awakening poison/grenade recipes (all Tier 4).",
    "awakening_trap_making_recipe": "Look up Awakening trap-making recipes (all Tier 4).",
    "awakening_runecrafting_skill": "Return Awakening runecrafting skill tiers and character level requirements.",
    "awakening_runecrafting_rune": "Return Awakening rune effects by name and/or type (Armor or Weapon).",
    "awakening_runecrafting_tracing": "Return Awakening rune tracing acquisition sources by level.",
    "awakening_runecrafting_costs": "Return Awakening rune and support-item sell values.",
    # DA: DA2
    "da2_crafting_recipe": "Look up Dragon Age II crafting recipes with node counts, fees, and effects.",
    "da2_crafting_find_by_resource": "Return all DA2 recipes requiring a given resource.",
    "da2_crafting_resource_locations": "Return DA2 resource node locations by act.",
    # DA: Inquisition
    "inquisition_armor_schematics": "Return Dragon Age: Inquisition armor schematics with slot breakdown.",
    "inquisition_weapon_schematics": "Return DAI weapon schematics with slot breakdown and acquisition.",
    "inquisition_rune_schematics": "Return DAI rune schematics with materials and effects.",
    "inquisition_crafting_materials": "Return DAI standard crafting materials (Cloth/Leather/Metal) by tier.",
    "inquisition_masterwork_materials": "Return DAI masterwork materials with their guaranteed special effects.",
    "inquisition_critical_materials": "Return all DAI critical crafting materials with amplification chance.",
    "inquisition_potions": "Return DAI potions with effects, crafting recipe, and all upgrade costs.",
    # DA: Veilguard
    "veilguard_runes": "Return Dragon Age: The Veilguard runes for Solas's Lyrium Dagger.",
    "veilguard_caretaker_ranks": "Return DAV Caretaker rank thresholds and Caretaker Power needed.",
    "veilguard_mementos": "Return DAV mementos that grant Caretaker Power.",
    "veilguard_materials": "Return DAV upgrade materials with rarity and merchant exchange rates.",
    "veilguard_object_enchantments": "Return DAV object enchantments by pool (Rook or Companions).",
    "veilguard_ability_enchantments": "Return DAV ability enchantments by ability name.",
    "veilguard_weapons": "Return DAV weapons with stats, effects, and acquisition.",
    "veilguard_armor": "Return DAV armor with stats, effects, and acquisition.",
    "veilguard_accessories": "Return DAV accessories (Amulet/Belt/Ring/Keepsake/Trinket) with effects.",
    "veilguard_merchants": "Return DAV merchant directory with region and prerequisite.",
    "veilguard_merchant_inventory": "Return DAV merchant inventory with dual-currency costs.",
    "veilguard_merchant_shop_ranks": "Return DAV faction merchant shop rank upgrade costs.",
}

# Flat list of tool definitions for Anthropic API
TOOLS: list[dict] = []
for _name, (_fn, _schema) in TOOL_MAP.items():
    TOOLS.append({
        "name": _name,
        "description": _TOOL_DESCRIPTIONS.get(_name, _name.replace("_", " ")),
        "input_schema": _schema,
    })


def call_tool(name: str, arguments: dict) -> Any:
    """Dispatch a tool call by name with the given arguments."""
    entry = TOOL_MAP.get(name)
    if not entry:
        return {"error": f"Unknown tool: {name}"}
    fn, _ = entry
    try:
        return fn(**arguments)
    except Exception as exc:
        return {"error": str(exc)}
