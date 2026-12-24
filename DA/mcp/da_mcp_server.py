"""DA GameTools MCP server — Dragon Age: Origins through The Veilguard."""
import json
import sqlite3
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.pool import NullPool

_SCRIPT_DIR = Path(__file__).parent
_DA_DB  = (_SCRIPT_DIR.parent / 'database' / 'gametools.sqlite3').resolve()
_AWK_DB = (_SCRIPT_DIR.parent / 'Awakening' / 'database' / 'gametools.sqlite3').resolve()

# Two read-only engines: main DA DB and Awakening DB
_da_engine = create_engine(
    "sqlite+pysqlite://",
    creator=lambda: sqlite3.connect(f"file:{_DA_DB}?mode=ro", uri=True),
    poolclass=NullPool,
)
_awk_engine = create_engine(
    "sqlite+pysqlite://",
    creator=lambda: sqlite3.connect(f"file:{_AWK_DB}?mode=ro", uri=True),
    poolclass=NullPool,
)

mcp = FastMCP("DA GameTools")


def _query(sql: str, params: dict | None = None, *, db: str = "da") -> list[dict]:
    """Execute a read-only SQL query and return rows as plain dicts.
    db='da' uses the main DA database; db='awk' uses the Awakening database."""
    engine = _da_engine if db == "da" else _awk_engine
    with engine.connect() as conn:
        result = conn.execute(text(sql), params or {})
        return [dict(row._mapping) for row in result]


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
    """Extract ingredient/quantity pairs from a wide recipe row (ingredient1..4 / quantity1..4)."""
    items = []
    for i in range(1, 5):
        ing = row.get(f"ingredient{i}")
        qty = row.get(f"quantity{i}")
        if ing:
            items.append({"ingredient": ing, "quantity": qty})
    return items


# ─── general ────────────────────────────────────────────────────────────────

@mcp.resource("gametools://da/rules")
def da_general_rules() -> str:
    """Cross-game DA query conventions: two DBs, crafting system evolution, absence rule."""
    return (_SCRIPT_DIR / 'da_general.md').read_text()


@mcp.tool()
def list_tables() -> dict[str, list[str]]:
    """List all tables in both DA databases (main DA DB and Awakening DB)."""
    da  = [r['name'] for r in _query(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", db="da")]
    awk = [r['name'] for r in _query(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", db="awk")]
    return {"da_database": da, "awakening_database": awk}


# ─── Origins — Herbalism ────────────────────────────────────────────────────

@mcp.resource("gametools://da/origins/crafting")
def origins_crafting_rules() -> str:
    """DAO crafting mechanics: herbalism, poison-making, trap-making, tier system."""
    return (_SCRIPT_DIR / 'origins_crafting.md').read_text()


@mcp.tool()
def origins_herbalism_recipe(name: str) -> list[dict]:
    """Look up Origins herbalism recipes by partial name. Returns recipe details with ingredients,
    tier, effects (type, power, description), and unlimited supply sources."""
    recipes = _query(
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
    result = []
    for row in recipes:
        supply = _query(
            "SELECT vendor, location, note FROM origins_herbalism_unlimited_supply "
            "WHERE LOWER(ingredient) = LOWER(:ing)",
            {"ing": row["name"]},
        )
        result.append({
            "name": row["name"],
            "result": row["result"],
            "description": row["description"],
            "tier": row["tier"],
            "ingredients": _ingredients_from_wide(row),
            "effect_type": row["effect_type"],
            "power": row["power"],
            "effects": row["effects"],
        })
    return result


@mcp.tool()
def origins_herbalism_ingredient_recipes(ingredient: str) -> list[dict]:
    """Return all Origins herbalism recipes that use a given ingredient (partial match)."""
    return _query(
        "SELECT ir.ingredient, ir.recipe, r.tier "
        "FROM origins_herbalism_ingredient_recipes ir "
        "JOIN origins_herbalism_recipes r ON r.name = ir.recipe "
        "WHERE LOWER(ir.ingredient) LIKE LOWER(:pattern) "
        "ORDER BY r.tier, ir.recipe",
        {"pattern": f"%{ingredient}%"},
    )


@mcp.tool()
def origins_herbalism_supply(ingredient: str | None = None) -> list[dict]:
    """Return unlimited supply vendors for Origins herbalism ingredients.
    Optional partial ingredient name filter. Returns ingredient, vendor, location, note."""
    if ingredient:
        return _query(
            "SELECT ingredient, vendor, location, note "
            "FROM origins_herbalism_unlimited_supply "
            "WHERE LOWER(ingredient) LIKE LOWER(:pattern) "
            "ORDER BY ingredient, vendor",
            {"pattern": f"%{ingredient}%"},
        )
    return _query(
        "SELECT ingredient, vendor, location, note "
        "FROM origins_herbalism_unlimited_supply ORDER BY ingredient, vendor"
    )


# ─── Origins — Poisons & Grenades ───────────────────────────────────────────

@mcp.tool()
def origins_poisons_grenades_recipe(
    name: str | None = None,
    type: str | None = None,
) -> list[dict]:
    """Look up Origins poison-making recipes by partial name and/or type ('poison' or 'grenade').
    Returns ingredients, tier, damage type, power, and side effect."""
    where = ["1=1"]
    params: dict = {}
    if name:
        where.append("(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))")
        params["name"] = f"%{name}%"
    if type:
        where.append("LOWER(r.type) = LOWER(:type)")
        params["type"] = type
    rows = _query(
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


@mcp.tool()
def origins_poisons_grenades_ingredient_recipes(ingredient: str) -> list[dict]:
    """Return all Origins poison/grenade recipes that use a given ingredient (partial match)."""
    return _query(
        "SELECT ir.ingredient, ir.recipe, r.type, r.tier "
        "FROM origins_poisons_grenades_ingredient_recipes ir "
        "JOIN origins_poisons_grenades_recipes r ON r.name = ir.recipe "
        "WHERE LOWER(ir.ingredient) LIKE LOWER(:pattern) "
        "ORDER BY r.tier, ir.recipe",
        {"pattern": f"%{ingredient}%"},
    )


# ─── Origins — Trap-Making ──────────────────────────────────────────────────

@mcp.tool()
def origins_trap_making_recipe(name: str | None = None) -> list[dict]:
    """Look up Origins trap-making recipes by partial plan name or trap result name.
    Returns ingredients, tier, and trap effects."""
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query(
        f"SELECT r.name, r.result, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4 "
        f"FROM origins_trap_making_recipes r "
        f"WHERE {where} ORDER BY r.tier, r.name",
        params,
    )
    result = []
    for row in rows:
        effects = _query(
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


@mcp.tool()
def origins_trap_making_ingredient_recipes(ingredient: str) -> list[dict]:
    """Return all Origins trap-making recipes that use a given ingredient (partial match)."""
    return _query(
        "SELECT ir.ingredient, ir.recipe, r.tier "
        "FROM origins_trap_making_ingredient_recipes ir "
        "JOIN origins_trap_making_recipes r ON r.name = ir.recipe "
        "WHERE LOWER(ir.ingredient) LIKE LOWER(:pattern) "
        "ORDER BY r.tier, ir.recipe",
        {"pattern": f"%{ingredient}%"},
    )


# ─── Awakening — Extended Crafting ──────────────────────────────────────────

@mcp.resource("gametools://da/awakening/crafting")
def awakening_crafting_rules() -> str:
    """DAO:A crafting: Tier 4 extensions + runecrafting binary-tree system."""
    return (_SCRIPT_DIR / 'awakening_crafting.md').read_text()


@mcp.tool()
def awakening_herbalism_recipe(name: str | None = None) -> list[dict]:
    """Look up Awakening herbalism recipes by partial name. All are Tier 4.
    Returns ingredients and effects."""
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query(
        f"SELECT r.name, r.result, r.description, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4, "
        f"       e.type AS effect_type, e.power, e.effects "
        f"FROM awakening_herbalism_recipes r "
        f"LEFT JOIN awakening_herbalism_potion_effects e ON e.name = r.result "
        f"WHERE {where} ORDER BY r.name",
        params, db="awk",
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


@mcp.tool()
def awakening_poisons_grenades_recipe(name: str | None = None) -> list[dict]:
    """Look up Awakening poison/grenade recipes by partial name. All Tier 4."""
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query(
        f"SELECT r.name, r.result, r.type, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4, "
        f"       e.damage_type, e.power, e.effect "
        f"FROM awakening_poisons_grenades_recipes r "
        f"LEFT JOIN awakening_poisons_grenades_effects e ON e.name = r.result "
        f"WHERE {where} ORDER BY r.type, r.name",
        params, db="awk",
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


@mcp.tool()
def awakening_trap_making_recipe(name: str | None = None) -> list[dict]:
    """Look up Awakening trap-making recipes by partial plan name or trap result name. All Tier 4."""
    where = "1=1"
    params: dict = {}
    if name:
        where = "(LOWER(r.name) LIKE LOWER(:name) OR LOWER(r.result) LIKE LOWER(:name))"
        params["name"] = f"%{name}%"
    rows = _query(
        f"SELECT r.name, r.result, r.tier, "
        f"       r.ingredient1, r.quantity1, r.ingredient2, r.quantity2, "
        f"       r.ingredient3, r.quantity3, r.ingredient4, r.quantity4 "
        f"FROM awakening_trap_making_recipes r "
        f"WHERE {where} ORDER BY r.name",
        params, db="awk",
    )
    result = []
    for row in rows:
        effects = _query(
            "SELECT damage_type, power, effect FROM awakening_trap_making_effects "
            "WHERE LOWER(name) = LOWER(:result)",
            {"result": row["result"]}, db="awk",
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

@mcp.tool()
def awakening_runecrafting_skill() -> list[dict]:
    """Return Awakening runecrafting skill tiers: character level required and rune levels unlocked."""
    rows = _query(
        "SELECT level, character_level, rune_levels "
        "FROM awakening_runecrafting_skill ORDER BY character_level",
        db="awk",
    )
    return [{
        "skill_level": r["level"],
        "character_level": r["character_level"],
        "rune_levels_unlocked": _parse_json(r["rune_levels"]).get("rune_levels", []),
    } for r in rows]


@mcp.tool()
def awakening_runecrafting_rune(
    name: str | None = None,
    type: str | None = None,
) -> list[dict]:
    """Return Awakening rune effects by partial name and/or type (Armor or Weapon).
    Returns all levels for matching runes. Hybrid runes have level=NULL."""
    armor_where: list[str] = []
    weapon_where: list[str] = []
    params: dict = {}
    if name:
        armor_where.append("LOWER(name) LIKE LOWER(:name)")
        weapon_where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"

    def _fetch(table: str, rune_type: str, where_clauses: list[str]) -> list[dict]:
        w = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        rows = _query(
            f"SELECT name, level, effect, description FROM {table} {w} "
            f"ORDER BY name, CASE level WHEN 'Novice' THEN 1 WHEN 'Journeyman' THEN 2 "
            f"WHEN 'Expert' THEN 3 WHEN 'Master' THEN 4 WHEN 'Grandmaster' THEN 5 "
            f"WHEN 'Masterpiece' THEN 6 WHEN 'Paragon' THEN 7 ELSE 8 END",
            params, db="awk",
        )
        return [{**r, "type": rune_type, "effect": _parse_json(r["effect"])} for r in rows]

    if type and type.lower() == "armor":
        return _fetch("awakening_runecrafting_armor_runes", "Armor", armor_where)
    if type and type.lower() == "weapon":
        return _fetch("awakening_runecrafting_weapon_runes", "Weapon", weapon_where)
    # Also fetch hybrid runes
    hybrid_where = list(armor_where)
    armor = _fetch("awakening_runecrafting_armor_runes", "Armor", armor_where)
    weapon = _fetch("awakening_runecrafting_weapon_runes", "Weapon", weapon_where)
    hybrid_a = _fetch("awakening_runecrafting_hybrid_tracing_acquisition",
                      "Hybrid (Armor)", hybrid_where) if not type else []
    return armor + weapon


@mcp.tool()
def awakening_runecrafting_tracing(
    name: str | None = None,
    type: str | None = None,
) -> list[dict]:
    """Return Awakening rune tracing acquisition sources by partial name and/or type (Armor/Weapon).
    Returns one row per tracing with per-level source lists (journeyman through paragon)."""
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(tracing) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if type:
        where.append("LOWER(type) = LOWER(:type)")
        params["type"] = type
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = _query(
        f"SELECT tracing, type, journeyman, expert, master, grandmaster, masterpiece, paragon "
        f"FROM awakening_runecrafting_tracing_acquisition {w} ORDER BY type, tracing",
        params, db="awk",
    )
    result = []
    for r in rows:
        entry = {"tracing": r["tracing"], "type": r["type"], "sources": {}}
        for level in ("journeyman", "expert", "master", "grandmaster", "masterpiece", "paragon"):
            parsed = _parse_json(r[level])
            if parsed:
                entry["sources"][level] = parsed.get("sources", [])
        result.append(entry)
    return result


@mcp.tool()
def awakening_runecrafting_costs(name: str | None = None) -> list[dict]:
    """Return Awakening rune and support-item sell values (Novice runes + Blank Runestone + Etching Agent).
    Buy price from Yuriah = sell value × 1.1. Optional partial name filter."""
    if name:
        return _query(
            "SELECT name, gold, silver, bronze FROM awakening_runecrafting_costs "
            "WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name",
            {"pattern": f"%{name}%"}, db="awk",
        )
    return _query(
        "SELECT name, gold, silver, bronze FROM awakening_runecrafting_costs ORDER BY name",
        db="awk",
    )


# ─── DA2 — Crafting ─────────────────────────────────────────────────────────

@mcp.resource("gametools://da/da2/crafting")
def da2_crafting_rules() -> str:
    """DA2 node-discovery crafting: ingredient counters, act-based node loss, crafting fees."""
    return (_SCRIPT_DIR / 'da2_crafting.md').read_text()


_DA2_INGREDIENTS = [
    "Ambrosia", "Deathroot", "Deep Mushroom", "Dragon's Blood",
    "Elfroot", "Embrium", "Felandaris", "Glitterdust",
    "Lyrium", "Orichalcum", "Silverite", "Spindleweed",
]


@mcp.tool()
def da2_crafting_recipe(name: str | None = None) -> list[dict]:
    """Look up DA2 crafting recipes by partial name. Returns ingredients needed (node counts),
    crafting fee, acquisition location, and item effects."""
    where = "1=1"
    params: dict = {}
    if name:
        where = "LOWER(r.name) LIKE LOWER(:name)"
        params["name"] = f"%{name}%"
    # Use quoted column names for ingredients with spaces/apostrophes
    ing_cols = ", ".join(f'r."{c}"' for c in _DA2_INGREDIENTS)
    rows = _query(
        f"SELECT r.name, {ing_cols}, r.Gold, r.Silver, r.Bronze, "
        f"       l.act, e.effects "
        f"FROM da2_crafting_recipes r "
        f"LEFT JOIN da2_crafting_recipe_locations l ON l.name = r.name "
        f"LEFT JOIN da2_crafting_item_effects e ON e.name = r.name "
        f"WHERE {where} ORDER BY r.name",
        params,
    )
    result = []
    for row in rows:
        ingredients = {
            ing: row[ing] for ing in _DA2_INGREDIENTS if row.get(ing, 0)
        }
        result.append({
            "name": row["name"],
            "ingredients": ingredients,
            "gold": row["Gold"],
            "silver": row["Silver"],
            "bronze": row["Bronze"],
            "act": _parse_json(row["act"]),
            "effects": row["effects"],
        })
    return result


@mcp.tool()
def da2_crafting_find_by_resource(resource: str) -> list[dict]:
    """Return all DA2 recipes that require a given resource (partial name match).
    Shows the quantity of nodes needed for each matching recipe."""
    matches = []
    for ing in _DA2_INGREDIENTS:
        if resource.lower() in ing.lower():
            rows = _query(
                f'SELECT name, "{ing}" AS qty FROM da2_crafting_recipes '
                f'WHERE "{ing}" > 0 ORDER BY name',
            )
            for r in rows:
                matches.append({"recipe": r["name"], "ingredient": ing, "nodes_needed": r["qty"]})
    return matches


@mcp.tool()
def da2_crafting_resource_locations(resource: str | None = None) -> list[dict]:
    """Return DA2 resource node locations. Optional partial resource name filter.
    Returns name, location, description, and act for each node."""
    if resource:
        return _query(
            "SELECT name, location, description, act "
            "FROM da2_crafting_resources "
            "WHERE LOWER(name) LIKE LOWER(:pattern) "
            "ORDER BY name, act, location",
            {"pattern": f"%{resource}%"},
        )
    return _query(
        "SELECT name, location, description, act "
        "FROM da2_crafting_resources ORDER BY name, act, location"
    )


# ─── Inquisition — Schematics & Materials ───────────────────────────────────

@mcp.resource("gametools://da/inquisition/crafting")
def inquisition_crafting_rules() -> str:
    """DAI slot-based crafting: schematics, material tiers, stat formulas, masterwork/critical."""
    return (_SCRIPT_DIR / 'inquisition_crafting.md').read_text()


@mcp.tool()
def inquisition_armor_schematics(
    name: str | None = None,
    tier: str | None = None,
    class_restriction: str | None = None,
) -> list[dict]:
    """Return DAI armor schematics with slot breakdown and acquisition.
    Optional filters: partial name, tier (Tier 1–4), class restriction (Mage/Rogue/Warrior/None).
    Slots returned as parsed list of {slot_type, qty, material_type}."""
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
    rows = _query(
        f"SELECT name, schematic_type, tier, class_restriction, slots, acquisition, requires "
        f"FROM inquisition_armor_schematics {w} ORDER BY tier, name",
        params,
    )
    return [{**r, "slots": _parse_json(r["slots"])} for r in rows]


@mcp.tool()
def inquisition_weapon_schematics(
    name: str | None = None,
    weapon_type: str | None = None,
    tier: str | None = None,
) -> list[dict]:
    """Return DAI weapon schematics with slot breakdown and acquisition.
    Optional filters: partial name, weapon_type (Staff/Sword/Bow/Dagger/etc.), tier (Tier 1–4).
    Slots returned as parsed list of {slot_type, qty, material_type}."""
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
    rows = _query(
        f"SELECT name, weapon_type, tier, slots, acquisition, requires "
        f"FROM inquisition_weapon_schematics {w} ORDER BY weapon_type, tier, name",
        params,
    )
    return [{**r, "slots": _parse_json(r["slots"])} for r in rows]


@mcp.tool()
def inquisition_rune_schematics(name: str | None = None) -> list[dict]:
    """Return DAI rune schematics with materials, rune name, and effect.
    Optional partial name filter."""
    where = "1=1"
    params: dict = {}
    if name:
        where = "LOWER(name) LIKE LOWER(:name)"
        params["name"] = f"%{name}%"
    rows = _query(
        f"SELECT name, tier, rune_name, rune_effect, materials, acquisition "
        f"FROM inquisition_rune_schematics WHERE {where} ORDER BY tier, name",
        params,
    )
    return [{**r, "materials": _parse_json(r["materials"])} for r in rows]


@mcp.tool()
def inquisition_crafting_materials(
    name: str | None = None,
    material_type: str | None = None,
    tier: int | None = None,
) -> list[dict]:
    """Return DAI standard crafting materials (Cloth/Leather/Metal) with tier and primary rating.
    Optional filters: partial name, material_type, tier (1–4)."""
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
    return _query(
        f'SELECT name, material_type, tier, "primary", staff_damage_type, acquisition, value '
        f'FROM inquisition_crafting_materials {w} ORDER BY material_type, tier, name',
        params,
    )


@mcp.tool()
def inquisition_masterwork_materials(
    name: str | None = None,
    material_type: str | None = None,
    effect: str | None = None,
) -> list[dict]:
    """Return DAI masterwork materials with their guaranteed special effects.
    Optional filters: partial name, material_type, partial effect text."""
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
    return _query(
        f"SELECT name, material_type, tier, effect, location, acquisition, value "
        f"FROM inquisition_masterwork_materials {w} ORDER BY material_type, tier, name",
        params,
    )


@mcp.tool()
def inquisition_critical_materials() -> list[dict]:
    """Return all DAI critical crafting materials with their amplification chance and acquisition."""
    return _query(
        "SELECT name, chance, acquisition FROM inquisition_critical_materials ORDER BY chance DESC, name"
    )


@mcp.tool()
def inquisition_potions(name: str | None = None) -> list[dict]:
    """Return DAI potions with effects, crafting recipe, and all upgrade costs.
    Optional partial name filter. The Healing Potion has no recipe (auto-restocked)."""
    where = "1=1"
    params: dict = {}
    if name:
        where = "LOWER(e.name) LIKE LOWER(:name)"
        params["name"] = f"%{name}%"
    effects_rows = _query(
        f"SELECT e.name, e.type, e.effect, r.gold, r.ingredients "
        f"FROM inquisition_potion_effects e "
        f"LEFT JOIN inquisition_potion_recipes r ON r.name = e.name "
        f"WHERE {where} ORDER BY e.name",
        params,
    )
    result = []
    for row in effects_rows:
        upgrades = _query(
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

@mcp.resource("gametools://da/veilguard/crafting")
def veilguard_crafting_rules() -> str:
    """DAV crafting: Caretaker upgrades, enchanting pools, merchants, rune slots."""
    return (_SCRIPT_DIR / 'veilguard_crafting.md').read_text()


@mcp.tool()
def veilguard_runes(name: str | None = None) -> list[dict]:
    """Return DAV runes for Solas's Lyrium Dagger. Each rune has an active ability,
    a passive ability, and an acquisition location. Optional partial name filter."""
    if name:
        return _query(
            "SELECT name, active_ability, passive_ability, location "
            "FROM veilguard_runes WHERE LOWER(name) LIKE LOWER(:pattern) ORDER BY name",
            {"pattern": f"%{name}%"},
        )
    return _query(
        "SELECT name, active_ability, passive_ability, location "
        "FROM veilguard_runes ORDER BY name"
    )


# ─── Veilguard — Caretaker ──────────────────────────────────────────────────

@mcp.tool()
def veilguard_caretaker_ranks() -> list[dict]:
    """Return DAV Caretaker rank thresholds: rank name and Caretaker Power needed to reach it."""
    return _query(
        "SELECT rank, caretaker_power_needed FROM veilguard_caretaker_ranks ORDER BY caretaker_power_needed"
    )


@mcp.tool()
def veilguard_mementos(
    name: str | None = None,
    location: str | None = None,
) -> list[dict]:
    """Return DAV mementos (Caretaker Power sources). Each grants 100 CP.
    Optional partial name and/or location filter."""
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if location:
        where.append("LOWER(location) LIKE LOWER(:loc)")
        params["loc"] = f"%{location}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query(
        f"SELECT name, location, power FROM veilguard_mementos {w} ORDER BY name",
        params,
    )


@mcp.tool()
def veilguard_materials(material: str | None = None) -> list[dict]:
    """Return DAV upgrade materials with rarity and merchant exchange rates.
    Optional partial material name filter. The merchants field is a JSON dict:
    {MerchantName: [[exchange_material, exchange_amount, received_amount], ...]}"""
    if material:
        rows = _query(
            "SELECT material, rarity, merchants FROM veilguard_materials "
            "WHERE LOWER(material) LIKE LOWER(:pattern) ORDER BY rarity, material",
            {"pattern": f"%{material}%"},
        )
    else:
        rows = _query(
            "SELECT material, rarity, merchants FROM veilguard_materials ORDER BY rarity, material"
        )
    return [{**r, "merchants": _parse_json(r["merchants"])} for r in rows]


# ─── Veilguard — Enchanting ─────────────────────────────────────────────────

@mcp.tool()
def veilguard_object_enchantments(
    pool: str | None = None,
    shop_rank: int | None = None,
) -> list[dict]:
    """Return DAV object enchantments with pool (Rook or Companions) and shop rank gate.
    Optional pool filter ('Rook' or 'Companions'). Optional max shop_rank filter."""
    where: list[str] = []
    params: dict = {}
    if pool:
        where.append("LOWER(pool) = LOWER(:pool)")
        params["pool"] = pool
    if shop_rank is not None:
        where.append("shop_rank <= :rank")
        params["rank"] = shop_rank
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query(
        f"SELECT enchantment, shop_rank, pool, notes "
        f"FROM veilguard_object_enchantments {w} ORDER BY pool, shop_rank, enchantment",
        params,
    )


@mcp.tool()
def veilguard_ability_enchantments(ability_name: str | None = None) -> list[dict]:
    """Return DAV ability enchantments. Optional partial ability name filter.
    Use ability_name='Universal' for enchantments that apply to any ability.
    Returns ability_name, enchantment_1, enchantment_2 (nullable), shop_rank."""
    if ability_name:
        return _query(
            "SELECT ability_name, enchantment_1, enchantment_2, shop_rank "
            "FROM veilguard_ability_enchantments "
            "WHERE LOWER(ability_name) LIKE LOWER(:pattern) ORDER BY shop_rank, ability_name",
            {"pattern": f"%{ability_name}%"},
        )
    return _query(
        "SELECT ability_name, enchantment_1, enchantment_2, shop_rank "
        "FROM veilguard_ability_enchantments ORDER BY shop_rank, ability_name"
    )


# ─── Veilguard — Items ──────────────────────────────────────────────────────

@mcp.tool()
def veilguard_weapons(
    name: str | None = None,
    owner: str | None = None,
    type: str | None = None,
) -> list[dict]:
    """Return DAV weapons with stats and effects. Optional filters: partial name,
    owner (Rook/Davrin/Taash/Lace/Lucanis/Bellara/Emmrich/Neve), weapon type.
    Effects and acquisition returned as parsed JSON."""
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
    rows = _query(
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


@mcp.tool()
def veilguard_armor(
    name: str | None = None,
    owner: str | None = None,
    type: str | None = None,
) -> list[dict]:
    """Return DAV armor with stats and effects. Optional filters: partial name,
    owner, armor type (Light/Medium/Heavy). Defense stats are NULL for companion armor.
    Effects and acquisition returned as parsed JSON."""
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
    rows = _query(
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


@mcp.tool()
def veilguard_accessories(
    name: str | None = None,
    type: str | None = None,
    owner: str | None = None,
) -> list[dict]:
    """Return DAV accessories (Amulet/Belt/Ring/Keepsake/Trinket).
    Optional filters: partial name, type, owner.
    Amulets with class-specific effects return mage/rogue/warrior_effects; others return all_effects.
    maximum_healing is populated for Belts only."""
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
    rows = _query(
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

@mcp.tool()
def veilguard_merchants(
    name: str | None = None,
    region: str | None = None,
) -> list[dict]:
    """Return DAV merchant directory (all faction and general merchants).
    Optional partial name and/or region filter.
    Returns name, region, location, prerequisite."""
    where: list[str] = []
    params: dict = {}
    if name:
        where.append("LOWER(name) LIKE LOWER(:name)")
        params["name"] = f"%{name}%"
    if region:
        where.append("LOWER(region) LIKE LOWER(:region)")
        params["region"] = f"%{region}%"
    w = ("WHERE " + " AND ".join(where)) if where else ""
    return _query(
        f"SELECT name, region, location, prerequisite FROM veilguard_merchants {w} ORDER BY region, name",
        params,
    )


@mcp.tool()
def veilguard_merchant_inventory(merchant_name: str | None = None) -> list[dict]:
    """Return DAV merchant inventory. Optional partial merchant name filter.
    Returns merchant_name, item name, category, type, and cost (up to two currency components)."""
    if merchant_name:
        return _query(
            "SELECT merchant_name, name, category, type, "
            "       amount_1, currency_type_1, amount_2, currency_type_2 "
            "FROM veilguard_merchant_inventory "
            "WHERE LOWER(merchant_name) LIKE LOWER(:pattern) "
            "ORDER BY merchant_name, category, name",
            {"pattern": f"%{merchant_name}%"},
        )
    return _query(
        "SELECT merchant_name, name, category, type, "
        "       amount_1, currency_type_1, amount_2, currency_type_2 "
        "FROM veilguard_merchant_inventory ORDER BY merchant_name, category, name"
    )


@mcp.tool()
def veilguard_merchant_shop_ranks(merchant_name: str | None = None) -> list[dict]:
    """Return DAV faction merchant shop rank upgrade costs. Optional partial merchant name filter.
    Returns merchant_name, faction, shop_rank, allied_strength, gold_cost, and material costs."""
    if merchant_name:
        return _query(
            "SELECT merchant_name, faction, shop_rank, allied_strength, gold_cost, "
            "       primary_material, secondary_material, rare_material "
            "FROM veilguard_merchant_shop_ranks "
            "WHERE LOWER(merchant_name) LIKE LOWER(:pattern) "
            "ORDER BY merchant_name, shop_rank",
            {"pattern": f"%{merchant_name}%"},
        )
    return _query(
        "SELECT merchant_name, faction, shop_rank, allied_strength, gold_cost, "
        "       primary_material, secondary_material, rare_material "
        "FROM veilguard_merchant_shop_ranks ORDER BY merchant_name, shop_rank"
    )


if __name__ == "__main__":
    mcp.run()
