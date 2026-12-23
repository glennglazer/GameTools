#!/usr/bin/python3
"""
DA data pipeline driver.

Runs the full update pipeline for all implemented Dragon Age game/system combinations:
  - DAO   — Origins herbalism, poisons/grenades, and trap-making (standalone; DAO DB only)
  - DAO:A — Awakening chains (bootstrap DAO:A DB → sync Origins → scrape → JSON → SQL)
            plus Awakening runecrafting (standalone Awakening-only system)
  - DA2   — DA2 crafting (standalone; 4 tables in DA/database/gametools.sqlite3)
  - DAI   — DAI crafting (standalone; 10 tables in DA/database/gametools.sqlite3; ~985 HTTP calls)
  - DAV   — Veilguard crafting (standalone; 12 tables in DA/database/gametools.sqlite3)
            subsystems: runes, caretaker (ranks+mementos+materials), enchantments (object+ability),
            merchants (directory+shop_ranks+inventory), items (weapons+armor+accessories)

Usage:
    python3 update_da.py                    # run all pipelines (DAO:A, DA2, DAI, DAV)
    python3 update_da.py DAV                # run only DAV crafting
    python3 update_da.py DAI DAV            # run DAI then DAV
    python3 update_da.py DAO DAO:A          # run Origins standalone then full Awakening chain

Valid pipeline names: DAO, DAO:A, DA2, DAI, DAV
Default (no args):    DAO:A, DA2, DAI, DAV  — DAO is omitted since it runs inside the DAO:A chain

Note: DAO:A internally re-runs Origins as step 1 of each chain. Specifying both DAO and DAO:A
runs Origins twice, which is correct but slightly redundant.

Halts immediately on any subprocess failure.
"""

import argparse
import logging
import os
import shutil
import sys
import subprocess
from pathlib import Path

_SCRIPT_DIR = Path(__file__).parent.resolve()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger('update_da')

_DB = _SCRIPT_DIR / 'database' / 'gametools.sqlite3'


def _ensure_daa_db(dao_db: Path, daa_db: Path) -> None:
    """Bootstrap the DAO:A DB from the DAO DB if absent, then ensure it is writable.

    SQLite needs write access to both the DB file and its parent directory (for journal
    and WAL files).  A previous Docker run may have left the file owned by a different
    uid (e.g. host root under user-namespace remapping), making chmod impossible.

    Strategy:
    1. Try chmod on directory (silently skip if we don't own it).
    2. Try chmod on file; if that fails (not the owner), delete the file and re-copy
       from dao_db so the replacement is owned by the current user.  Deleting only
       requires write access on the parent directory, not on the file itself.
    3. If the parent directory is also not writable, raise with actionable instructions.
    """
    if not daa_db.exists():
        daa_db.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(dao_db), str(daa_db))
        log.info('Bootstrapped DAO:A DB from %s → %s', dao_db, daa_db)
        return

    # Make directory writable (needed for journal/WAL creation); skip if not the owner.
    try:
        daa_db.parent.chmod(0o775)
    except PermissionError:
        pass

    # Make file writable; if we don't own it, re-create it so we do.
    try:
        daa_db.chmod(0o664)
    except PermissionError:
        if not os.access(daa_db.parent, os.W_OK):
            raise PermissionError(
                f'Cannot write to DAO:A database or its parent directory.\n'
                f'From the host machine run:\n'
                f'  sudo chmod 775 {daa_db.parent}\n'
                f'  sudo chmod 664 {daa_db}'
            ) from None
        log.info(
            'DAO:A DB not writable (owned by another user); re-creating writable copy from %s',
            dao_db,
        )
        daa_db.unlink()
        shutil.copy2(str(dao_db), str(daa_db))
        daa_db.chmod(0o664)
        log.info('Re-created DAO:A DB at %s', daa_db)


def _clear_unwritable_outputs(cmd: list) -> None:
    """Delete any existing but non-writable file arguments in cmd.

    Previous Docker runs may have left output files (raw JSON, parsed JSON)
    owned by a different uid.  Scripts will fail trying to overwrite them.
    Deleting only requires write access to the parent directory, not to the
    file itself, so this works even when we can't chmod the file.
    """
    for arg in cmd:
        p = Path(str(arg))
        try:
            if p.is_file() and not os.access(p, os.W_OK):
                if os.access(p.parent, os.W_OK):
                    log.info('Removing non-writable output file: %s', p)
                    p.unlink()
                else:
                    log.warning(
                        'Cannot remove non-writable output file '
                        '(parent directory also not writable): %s', p
                    )
        except OSError:
            pass  # best-effort; let the script fail with its own error if needed


def run_step(label: str, cmd: list) -> None:
    """Run one pipeline step; relay its output; halt the process on failure."""
    _clear_unwritable_outputs(cmd)
    log.info('[%s] starting', label)
    result = subprocess.run(
        [sys.executable] + [str(c) for c in cmd],
        capture_output=True,
        text=True,
    )
    for line in result.stdout.splitlines():
        log.info('  %s', line)
    for line in result.stderr.splitlines():
        log.info('  %s', line)
    if result.returncode != 0:
        log.error('[%s] failed with exit code %d — aborting', label, result.returncode)
        sys.exit(1)
    log.info('[%s] done', label)


# ─── Origins ──────────────────────────────────────────────────────────────────

def update_origins_herbalism() -> None:
    """Scrape → JSON → SQL for DAO Herbalism."""
    herbalism_dir = _SCRIPT_DIR / 'Origins' / 'herbalism'
    parse_dir = herbalism_dir / 'herbalism_parse'
    json_dir  = herbalism_dir / 'herbalism_json'
    sql_dir   = herbalism_dir / 'herbalism_sql'

    raw_json      = parse_dir / 'herbalism_raw.json'
    recipes_json  = json_dir  / 'origins_herbalism_recipes.json'
    ing_rec_json  = json_dir  / 'origins_herbalism_ingredient_recipes.json'
    tiers_json    = json_dir  / 'origins_herbalism_tiers.json'
    supply_json   = json_dir  / 'origins_herbalism_unlimited_supply.json'
    effects_json  = json_dir  / 'origins_herbalism_potion_effects.json'

    # 1. Scrape
    run_step(
        'Origins herbalism scrape',
        [parse_dir / 'origins_scrape_herbalism.py', raw_json],
    )

    # 2. Parse JSON
    run_step(
        'Origins herbalism JSON parse',
        [
            json_dir / 'origins_parse_herbalism.py',
            raw_json, recipes_json, ing_rec_json, tiers_json, supply_json, effects_json,
        ],
    )

    # 3. SQL load
    run_step(
        'Origins herbalism SQL load',
        [
            sql_dir / 'create_or_update_origins_herbalism.py',
            recipes_json, ing_rec_json, tiers_json, supply_json, effects_json, _DB,
        ],
    )


def update_origins_poisons_grenades() -> None:
    """Scrape → JSON → SQL for DAO Poisons & Grenades."""
    pg_dir    = _SCRIPT_DIR / 'Origins' / 'poisons_grenades'
    parse_dir = pg_dir / 'poisons_grenades_parse'
    json_dir  = pg_dir / 'poisons_grenades_json'
    sql_dir   = pg_dir / 'poisons_grenades_sql'

    raw_json      = parse_dir / 'poisons_grenades_raw.json'
    recipes_json  = json_dir  / 'origins_poisons_grenades_recipes.json'
    ing_rec_json  = json_dir  / 'origins_poisons_grenades_ingredient_recipes.json'
    tiers_json    = json_dir  / 'origins_poisons_grenades_tiers.json'
    supply_json   = json_dir  / 'origins_poisons_grenades_unlimited_supply.json'
    effects_json  = json_dir  / 'origins_poisons_grenades_effects.json'

    # 1. Scrape
    run_step(
        'Origins poisons/grenades scrape',
        [parse_dir / 'origins_scrape_poisons_grenades.py', raw_json],
    )

    # 2. Parse JSON
    run_step(
        'Origins poisons/grenades JSON parse',
        [
            json_dir / 'origins_parse_poisons_grenades.py',
            raw_json, recipes_json, ing_rec_json, tiers_json, supply_json, effects_json,
        ],
    )

    # 3. SQL load
    run_step(
        'Origins poisons/grenades SQL load',
        [
            sql_dir / 'create_or_update_origins_poisons_grenades.py',
            recipes_json, ing_rec_json, tiers_json, supply_json, effects_json, _DB,
        ],
    )


def update_origins_trap_making() -> None:
    """Scrape → JSON → SQL for DAO Trap-Making."""
    tm_dir    = _SCRIPT_DIR / 'Origins' / 'trap_making'
    parse_dir = tm_dir / 'trap_making_parse'
    json_dir  = tm_dir / 'trap_making_json'
    sql_dir   = tm_dir / 'trap_making_sql'

    raw_json      = parse_dir / 'trap_making_raw.json'
    recipes_json  = json_dir  / 'origins_trap_making_recipes.json'
    ing_rec_json  = json_dir  / 'origins_trap_making_ingredient_recipes.json'
    tiers_json    = json_dir  / 'origins_trap_making_tiers.json'
    supply_json   = json_dir  / 'origins_trap_making_unlimited_supply.json'
    effects_json  = json_dir  / 'origins_trap_making_effects.json'

    # 1. Scrape
    run_step(
        'Origins trap-making scrape',
        [parse_dir / 'origins_scrape_trap_making.py', raw_json],
    )

    # 2. Parse JSON
    run_step(
        'Origins trap-making JSON parse',
        [
            json_dir / 'origins_parse_trap_making.py',
            raw_json, recipes_json, ing_rec_json, tiers_json, supply_json, effects_json,
        ],
    )

    # 3. SQL load
    run_step(
        'Origins trap-making SQL load',
        [
            sql_dir / 'create_or_update_origins_trap_making.py',
            recipes_json, ing_rec_json, tiers_json, supply_json, effects_json, _DB,
        ],
    )


# ─── Awakening ────────────────────────────────────────────────────────────────

def update_awakening_herbalism() -> None:
    """Chain: bootstrap DAO:A DB → sync Origins herbalism → run Awakening herbalism pipeline.

    Step 0: If the DAO:A database does not yet exist, copy the DAO DB to DA/Awakening/database/.
    Step 1: Run the full DAO herbalism pipeline (scrape → JSON → SQL against the DAO DB).
    Step 2: Re-run the DAO herbalism SQL loader against the DAO:A DB so any Origins changes
            are reflected there (the loader is idempotent via the upsert pattern).
    Step 3: Scrape, parse, and load Awakening-exclusive herbalism data into the DAO:A DB.
    """
    dao_db  = _SCRIPT_DIR / 'database' / 'gametools.sqlite3'
    daa_dir = _SCRIPT_DIR / 'Awakening'
    daa_db  = daa_dir / 'database' / 'gametools.sqlite3'

    # Step 0 ── bootstrap DAO:A DB (and ensure it is writable)
    _ensure_daa_db(dao_db, daa_db)

    # Step 1 ── run the full DAO herbalism pipeline (updates DAO DB)
    update_origins_herbalism()

    # Step 2 ── sync Origins herbalism into the DAO:A DB
    origins_herb_dir = _SCRIPT_DIR / 'Origins' / 'herbalism'
    origins_herb_sql = origins_herb_dir / 'herbalism_sql' / 'create_or_update_origins_herbalism.py'
    origins_herb_json = origins_herb_dir / 'herbalism_json'
    run_step('Origins herbalism SQL → DAO:A DB', [
        origins_herb_sql,
        origins_herb_json / 'origins_herbalism_recipes.json',
        origins_herb_json / 'origins_herbalism_ingredient_recipes.json',
        origins_herb_json / 'origins_herbalism_tiers.json',
        origins_herb_json / 'origins_herbalism_unlimited_supply.json',
        origins_herb_json / 'origins_herbalism_potion_effects.json',
        daa_db,
    ])

    # Step 3 ── Awakening-exclusive herbalism pipeline
    aw_herb_dir = daa_dir / 'herbalism'
    parse_dir   = aw_herb_dir / 'herbalism_parse'
    json_dir    = aw_herb_dir / 'herbalism_json'
    sql_dir     = aw_herb_dir / 'herbalism_sql'

    raw_json      = parse_dir / 'herbalism_raw.json'
    recipes_json  = json_dir  / 'awakening_herbalism_recipes.json'
    ing_rec_json  = json_dir  / 'awakening_herbalism_ingredient_recipes.json'
    tiers_json    = json_dir  / 'awakening_herbalism_tiers.json'
    supply_json   = json_dir  / 'awakening_herbalism_unlimited_supply.json'
    effects_json  = json_dir  / 'awakening_herbalism_potion_effects.json'

    run_step('Awakening herbalism scrape', [
        parse_dir / 'awakening_scrape_herbalism.py', raw_json,
    ])
    run_step('Awakening herbalism JSON parse', [
        json_dir / 'awakening_parse_herbalism.py',
        raw_json, recipes_json, ing_rec_json, tiers_json, supply_json, effects_json,
    ])
    run_step('Awakening herbalism SQL load', [
        sql_dir / 'create_or_update_awakening_herbalism.py',
        recipes_json, ing_rec_json, tiers_json, supply_json, effects_json, daa_db,
    ])


# ─── Awakening (continued) ────────────────────────────────────────────────────

def update_awakening_poisons_grenades() -> None:
    """Chain: bootstrap DAO:A DB → sync Origins poisons/grenades → run Awakening pipeline.

    Step 0: If the DAO:A database does not yet exist, copy the DAO DB to DA/Awakening/database/.
    Step 1: Run the full DAO poisons/grenades pipeline (scrape → JSON → SQL against the DAO DB).
    Step 2: Re-run the DAO poisons/grenades SQL loader against the DAO:A DB so any Origins
            changes are reflected there.
    Step 3: Scrape, parse, and load Awakening-exclusive poisons/grenades data into the DAO:A DB.
    """
    dao_db  = _SCRIPT_DIR / 'database' / 'gametools.sqlite3'
    daa_dir = _SCRIPT_DIR / 'Awakening'
    daa_db  = daa_dir / 'database' / 'gametools.sqlite3'

    # Step 0 ── bootstrap DAO:A DB (and ensure it is writable)
    _ensure_daa_db(dao_db, daa_db)

    # Step 1 ── run the full DAO poisons/grenades pipeline (updates DAO DB)
    update_origins_poisons_grenades()

    # Step 2 ── sync Origins poisons/grenades into the DAO:A DB
    origins_pg_dir  = _SCRIPT_DIR / 'Origins' / 'poisons_grenades'
    origins_pg_sql  = origins_pg_dir / 'poisons_grenades_sql' / 'create_or_update_origins_poisons_grenades.py'
    origins_pg_json = origins_pg_dir / 'poisons_grenades_json'
    run_step('Origins poisons/grenades SQL → DAO:A DB', [
        origins_pg_sql,
        origins_pg_json / 'origins_poisons_grenades_recipes.json',
        origins_pg_json / 'origins_poisons_grenades_ingredient_recipes.json',
        origins_pg_json / 'origins_poisons_grenades_tiers.json',
        origins_pg_json / 'origins_poisons_grenades_unlimited_supply.json',
        origins_pg_json / 'origins_poisons_grenades_effects.json',
        daa_db,
    ])

    # Step 3 ── Awakening-exclusive poisons/grenades pipeline
    aw_pg_dir = daa_dir / 'poisons_grenades'
    parse_dir = aw_pg_dir / 'poisons_grenades_parse'
    json_dir  = aw_pg_dir / 'poisons_grenades_json'
    sql_dir   = aw_pg_dir / 'poisons_grenades_sql'

    raw_json     = parse_dir / 'poisons_grenades_raw.json'
    recipes_json = json_dir  / 'awakening_poisons_grenades_recipes.json'
    ing_rec_json = json_dir  / 'awakening_poisons_grenades_ingredient_recipes.json'
    tiers_json   = json_dir  / 'awakening_poisons_grenades_tiers.json'
    supply_json  = json_dir  / 'awakening_poisons_grenades_unlimited_supply.json'
    effects_json = json_dir  / 'awakening_poisons_grenades_effects.json'

    run_step('Awakening poisons/grenades scrape', [
        parse_dir / 'awakening_scrape_poisons_grenades.py', raw_json,
    ])
    run_step('Awakening poisons/grenades JSON parse', [
        json_dir / 'awakening_parse_poisons_grenades.py',
        raw_json, recipes_json, ing_rec_json, tiers_json, supply_json, effects_json,
    ])
    run_step('Awakening poisons/grenades SQL load', [
        sql_dir / 'create_or_update_awakening_poisons_grenades.py',
        recipes_json, ing_rec_json, tiers_json, supply_json, effects_json, daa_db,
    ])


# ─── Awakening (continued) ────────────────────────────────────────────────────

def update_awakening_trap_making() -> None:
    """Chain: bootstrap DAO:A DB → sync Origins trap-making → run Awakening pipeline.

    Step 0: If the DAO:A database does not yet exist, copy the DAO DB to DA/Awakening/database/.
    Step 1: Run the full DAO trap-making pipeline (scrape → JSON → SQL against the DAO DB).
    Step 2: Re-run the DAO trap-making SQL loader against the DAO:A DB so any Origins
            changes are reflected there.
    Step 3: Scrape, parse, and load Awakening-exclusive trap-making data into the DAO:A DB.
    """
    dao_db  = _SCRIPT_DIR / 'database' / 'gametools.sqlite3'
    daa_dir = _SCRIPT_DIR / 'Awakening'
    daa_db  = daa_dir / 'database' / 'gametools.sqlite3'

    # Step 0 ── bootstrap DAO:A DB (and ensure it is writable)
    _ensure_daa_db(dao_db, daa_db)

    # Step 1 ── run the full DAO trap-making pipeline (updates DAO DB)
    update_origins_trap_making()

    # Step 2 ── sync Origins trap-making into the DAO:A DB
    origins_tm_dir  = _SCRIPT_DIR / 'Origins' / 'trap_making'
    origins_tm_sql  = origins_tm_dir / 'trap_making_sql' / 'create_or_update_origins_trap_making.py'
    origins_tm_json = origins_tm_dir / 'trap_making_json'
    run_step('Origins trap-making SQL → DAO:A DB', [
        origins_tm_sql,
        origins_tm_json / 'origins_trap_making_recipes.json',
        origins_tm_json / 'origins_trap_making_ingredient_recipes.json',
        origins_tm_json / 'origins_trap_making_tiers.json',
        origins_tm_json / 'origins_trap_making_unlimited_supply.json',
        origins_tm_json / 'origins_trap_making_effects.json',
        daa_db,
    ])

    # Step 3 ── Awakening-exclusive trap-making pipeline
    aw_tm_dir = daa_dir / 'trap_making'
    parse_dir = aw_tm_dir / 'trap_making_parse'
    json_dir  = aw_tm_dir / 'trap_making_json'
    sql_dir   = aw_tm_dir / 'trap_making_sql'

    raw_json     = parse_dir / 'trap_making_raw.json'
    recipes_json = json_dir  / 'awakening_trap_making_recipes.json'
    ing_rec_json = json_dir  / 'awakening_trap_making_ingredient_recipes.json'
    tiers_json   = json_dir  / 'awakening_trap_making_tiers.json'
    supply_json  = json_dir  / 'awakening_trap_making_unlimited_supply.json'
    effects_json = json_dir  / 'awakening_trap_making_effects.json'

    run_step('Awakening trap-making scrape', [
        parse_dir / 'awakening_scrape_trap_making.py', raw_json,
    ])
    run_step('Awakening trap-making JSON parse', [
        json_dir / 'awakening_parse_trap_making.py',
        raw_json, recipes_json, ing_rec_json, tiers_json, supply_json, effects_json,
    ])
    run_step('Awakening trap-making SQL load', [
        sql_dir / 'create_or_update_awakening_trap_making.py',
        recipes_json, ing_rec_json, tiers_json, supply_json, effects_json, daa_db,
    ])


def update_awakening_runecrafting() -> None:
    """Scrape → JSON → SQL for DAO:A Runecrafting.

    Runecrafting is an entirely new Awakening system with no Origins equivalent,
    so no chained Origins sync step is needed.  The DAO:A DB is bootstrapped
    from the DAO DB if it does not yet exist, then the three pipeline stages run
    directly against the DAO:A DB.
    """
    dao_db  = _SCRIPT_DIR / 'database' / 'gametools.sqlite3'
    daa_dir = _SCRIPT_DIR / 'Awakening'
    daa_db  = daa_dir / 'database' / 'gametools.sqlite3'

    # Bootstrap DAO:A DB (and ensure it is writable)
    _ensure_daa_db(dao_db, daa_db)

    aw_rc_dir = daa_dir / 'runecrafting'
    parse_dir = aw_rc_dir / 'runecrafting_parse'
    json_dir  = aw_rc_dir / 'runecrafting_json'
    sql_dir   = aw_rc_dir / 'runecrafting_sql'

    raw_json    = parse_dir / 'runecrafting_raw.json'
    skill_json  = json_dir  / 'awakening_runecrafting_skill.json'
    tracing_json = json_dir / 'awakening_runecrafting_tracing_acquisition.json'
    hybrid_json  = json_dir / 'awakening_runecrafting_hybrid_tracing_acquisition.json'
    armor_json   = json_dir / 'awakening_runecrafting_armor_runes.json'
    weapon_json  = json_dir / 'awakening_runecrafting_weapon_runes.json'
    costs_json   = json_dir / 'awakening_runecrafting_costs.json'

    run_step('Awakening runecrafting scrape', [
        parse_dir / 'awakening_scrape_runecrafting.py', raw_json,
    ])
    run_step('Awakening runecrafting JSON parse', [
        json_dir / 'awakening_parse_runecrafting.py',
        raw_json, skill_json, tracing_json, hybrid_json,
        armor_json, weapon_json, costs_json,
    ])
    run_step('Awakening runecrafting SQL load', [
        sql_dir / 'create_or_update_awakening_runecrafting.py',
        skill_json, tracing_json, hybrid_json,
        armor_json, weapon_json, costs_json, daa_db,
    ])


# ─── DA2 ─────────────────────────────────────────────────────────────────────

def update_da2_crafting() -> None:
    """Scrape → JSON → SQL for DA2 Crafting. Standalone; uses DA/database/gametools.sqlite3."""
    da2_dir   = _SCRIPT_DIR / 'DA2' / 'crafting'
    parse_dir = da2_dir / 'crafting_parse'
    json_dir  = da2_dir / 'crafting_json'
    sql_dir   = da2_dir / 'crafting_sql'

    raw_json       = parse_dir / 'da2_crafting_raw.json'
    locations_json = json_dir  / 'da2_crafting_recipe_locations.json'
    resources_json = json_dir  / 'da2_crafting_resources.json'
    recipes_json   = json_dir  / 'da2_crafting_recipes.json'
    effects_json   = json_dir  / 'da2_crafting_item_effects.json'

    run_step('DA2 crafting scrape', [
        parse_dir / 'da2_scrape_crafting.py', raw_json,
    ])
    run_step('DA2 crafting JSON parse', [
        json_dir / 'da2_parse_crafting.py',
        raw_json, locations_json, resources_json, recipes_json, effects_json,
    ])
    run_step('DA2 crafting SQL load', [
        sql_dir / 'create_or_update_da2_crafting.py',
        locations_json, resources_json, recipes_json, effects_json, _DB,
    ])


# ─── DAI ──────────────────────────────────────────────────────────────────────

def update_dai_crafting() -> None:
    """Scrape → JSON → SQL for DAI Crafting. Standalone; uses DA/database/gametools.sqlite3.

    Three scrapers run sequentially (~985 HTTP calls total at 0.3 s each ≈ ~5 min):
      1. dai_scrape_schematics.py — armor/weapon/rune schematics (~785 pages)
      2. dai_scrape_materials.py  — regular/masterwork/critical materials (~182 pages)
      3. dai_scrape_potions.py    — recipe table sections + 14 item pages + 15 herb sections

    Three parsers then produce 10 JSON files, and one SQL loader writes 10 tables.
    """
    dai_dir   = _SCRIPT_DIR / 'Inquisition' / 'crafting'
    parse_dir = dai_dir / 'crafting_parse'
    json_dir  = dai_dir / 'crafting_json'
    sql_dir   = dai_dir / 'crafting_sql'

    # Scraper outputs
    schematics_raw   = parse_dir / 'dai_schematics_raw.json'
    materials_raw    = parse_dir / 'dai_materials_raw.json'
    potions_raw      = parse_dir / 'dai_potions_raw.json'

    # Parser outputs
    armor_json        = json_dir / 'inquisition_armor_schematics.json'
    weapon_json       = json_dir / 'inquisition_weapon_schematics.json'
    rune_json         = json_dir / 'inquisition_rune_schematics.json'
    materials_json    = json_dir / 'inquisition_crafting_materials.json'
    masterwork_json   = json_dir / 'inquisition_masterwork_materials.json'
    critical_json     = json_dir / 'inquisition_critical_materials.json'
    recipes_json      = json_dir / 'inquisition_potion_recipes.json'
    upgrade_costs_json= json_dir / 'inquisition_potion_upgrade_costs.json'
    effects_json      = json_dir / 'inquisition_potion_effects.json'
    dependencies_json = json_dir / 'inquisition_potion_dependencies.json'

    # ── Scrapers ──────────────────────────────────────────────────────────────
    run_step('DAI schematics scrape', [
        parse_dir / 'dai_scrape_schematics.py', schematics_raw,
    ])
    run_step('DAI materials scrape', [
        parse_dir / 'dai_scrape_materials.py', materials_raw,
    ])
    run_step('DAI potions scrape', [
        parse_dir / 'dai_scrape_potions.py', potions_raw,
    ])

    # ── Parsers ───────────────────────────────────────────────────────────────
    run_step('DAI schematics JSON parse', [
        json_dir / 'dai_parse_schematics.py',
        schematics_raw, armor_json, weapon_json, rune_json,
    ])
    run_step('DAI materials JSON parse', [
        json_dir / 'dai_parse_materials.py',
        materials_raw, materials_json, masterwork_json, critical_json,
    ])
    run_step('DAI potions JSON parse', [
        json_dir / 'dai_parse_potions.py',
        potions_raw, recipes_json, upgrade_costs_json, effects_json, dependencies_json,
    ])

    # ── SQL loader ────────────────────────────────────────────────────────────
    run_step('DAI crafting SQL load', [
        sql_dir / 'create_or_update_dai_crafting.py',
        armor_json, weapon_json, rune_json,
        materials_json, masterwork_json, critical_json,
        recipes_json, upgrade_costs_json, effects_json, dependencies_json,
        _DB,
    ])


# ─── DAV (Veilguard) ──────────────────────────────────────────────────────────

def update_dav_runes() -> None:
    """Scrape → JSON → SQL for DAV Runes. Standalone; uses DA/database/gametools.sqlite3."""
    runes_dir = _SCRIPT_DIR / 'Veilguard' / 'runes'
    parse_dir = runes_dir / 'runes_parse'
    json_dir  = runes_dir / 'runes_json'
    sql_dir   = runes_dir / 'runes_sql'

    raw_json   = json_dir / 'runes_raw.json'
    runes_json = json_dir / 'veilguard_runes.json'

    run_step('DAV runes scrape', [parse_dir / 'dav_scrape_runes.py', raw_json])
    run_step('DAV runes JSON parse', [json_dir / 'dav_parse_runes.py', raw_json, runes_json])
    run_step('DAV runes SQL load', [sql_dir / 'create_or_update_dav_runes.py', runes_json, _DB])


def update_dav_caretaker() -> None:
    """Scrape → JSON → SQL for DAV Caretaker (ranks, mementos, materials)."""
    care_dir  = _SCRIPT_DIR / 'Veilguard' / 'caretaker'
    parse_dir = care_dir / 'caretaker_parse'
    json_dir  = care_dir / 'caretaker_json'
    sql_dir   = care_dir / 'caretaker_sql'

    raw_json      = json_dir / 'caretaker_raw.json'
    ranks_json    = json_dir / 'veilguard_caretaker_ranks.json'
    mementos_json = json_dir / 'veilguard_mementos.json'
    materials_json = json_dir / 'veilguard_materials.json'

    run_step('DAV caretaker scrape', [parse_dir / 'dav_scrape_caretaker.py', raw_json])
    run_step('DAV caretaker JSON parse', [
        json_dir / 'dav_parse_caretaker.py', raw_json, json_dir,
    ])
    run_step('DAV caretaker SQL load', [
        sql_dir / 'create_or_update_dav_caretaker.py',
        ranks_json, mementos_json, materials_json, _DB,
    ])


def update_dav_enchantments() -> None:
    """Scrape → JSON → SQL for DAV Enchantments (object + ability)."""
    enc_dir   = _SCRIPT_DIR / 'Veilguard' / 'enchantments'
    parse_dir = enc_dir / 'enchantments_parse'
    json_dir  = enc_dir / 'enchantments_json'
    sql_dir   = enc_dir / 'enchantments_sql'

    raw_json    = json_dir / 'enchantments_raw.json'
    obj_json    = json_dir / 'veilguard_object_enchantments.json'
    ability_json = json_dir / 'veilguard_ability_enchantments.json'

    run_step('DAV enchantments scrape', [parse_dir / 'dav_scrape_enchantments.py', raw_json])
    run_step('DAV enchantments JSON parse', [
        json_dir / 'dav_parse_enchantments.py', raw_json, json_dir,
    ])
    run_step('DAV enchantments SQL load', [
        sql_dir / 'create_or_update_dav_enchantments.py',
        obj_json, ability_json, _DB,
    ])


def update_dav_merchants() -> None:
    """Scrape → JSON → SQL for DAV Merchants (directory, shop ranks, inventory)."""
    merch_dir = _SCRIPT_DIR / 'Veilguard' / 'merchants'
    parse_dir = merch_dir / 'merchants_parse'
    json_dir  = merch_dir / 'merchants_json'
    sql_dir   = merch_dir / 'merchants_sql'

    raw_json      = json_dir / 'merchants_raw.json'
    merch_json    = json_dir / 'veilguard_merchants.json'
    ranks_json    = json_dir / 'veilguard_merchant_shop_ranks.json'
    inv_json      = json_dir / 'veilguard_merchant_inventory.json'

    run_step('DAV merchants scrape', [parse_dir / 'dav_scrape_merchants.py', raw_json])
    run_step('DAV merchants JSON parse', [
        json_dir / 'dav_parse_merchants.py', raw_json, json_dir,
    ])
    run_step('DAV merchants SQL load', [
        sql_dir / 'create_or_update_dav_merchants.py',
        merch_json, ranks_json, inv_json, _DB,
    ])


def update_dav_items() -> None:
    """Scrape → JSON → SQL for DAV Items (weapons, armor, accessories).

    Network-intensive: ~200–400 HTTP calls for weapons, ~100 for armor, ~100 for accessories.
    """
    items_dir = _SCRIPT_DIR / 'Veilguard' / 'items'
    parse_dir = items_dir / 'items_parse'
    json_dir  = items_dir / 'items_json'
    sql_dir   = items_dir / 'items_sql'

    raw_json        = json_dir / 'items_raw.json'
    weapons_json    = json_dir / 'veilguard_weapons.json'
    armor_json      = json_dir / 'veilguard_armor.json'
    accessories_json = json_dir / 'veilguard_accessories.json'

    run_step('DAV items scrape', [parse_dir / 'dav_scrape_items.py', raw_json])
    run_step('DAV items JSON parse', [
        json_dir / 'dav_parse_items.py', raw_json, json_dir,
    ])
    run_step('DAV items SQL load', [
        sql_dir / 'create_or_update_dav_items.py',
        weapons_json, armor_json, accessories_json, _DB,
    ])


def _run_dav() -> None:
    """Run all DAV (Veilguard) pipelines: runes, caretaker, enchantments, merchants, items."""
    update_dav_runes()
    update_dav_caretaker()
    update_dav_enchantments()
    update_dav_merchants()
    update_dav_items()


# ─── Pipeline dispatch ────────────────────────────────────────────────────────

def _run_dao() -> None:
    """Run DAO (Origins) pipelines standalone — updates DA/database/ only, no DAO:A sync."""
    update_origins_herbalism()
    update_origins_poisons_grenades()
    update_origins_trap_making()


def _run_daa() -> None:
    """Run full Awakening chains (bootstrap + Origins sync + Awakening pipelines)."""
    update_awakening_herbalism()
    update_awakening_poisons_grenades()
    update_awakening_trap_making()
    update_awakening_runecrafting()


# Maps CLI name → callable; order defines the default run sequence.
_PIPELINES: dict[str, callable] = {
    'DAO':   _run_dao,
    'DAO:A': _run_daa,
    'DA2':   update_da2_crafting,
    'DAI':   update_dai_crafting,
    'DAV':   _run_dav,
}

# Default order (no args): DAO:A chains already include Origins sync, so standalone DAO is omitted.
_DEFAULT_PIPELINES = ['DAO:A', 'DA2', 'DAI', 'DAV']


# ─── Entry point ──────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description='DA data pipeline driver.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            'Valid pipeline names: ' + ', '.join(_PIPELINES) + '\n'
            'Default (no args):    ' + ', '.join(_DEFAULT_PIPELINES) + '\n'
            '\n'
            'Note: DAO:A internally re-runs Origins as step 1 of each chain.\n'
            'Specifying both DAO and DAO:A runs Origins twice (correct but redundant).'
        ),
    )
    ap.add_argument(
        'pipelines',
        nargs='*',
        metavar='PIPELINE',
        help='Pipelines to run in order (default: all). Valid: ' + ', '.join(_PIPELINES),
    )
    args = ap.parse_args()

    to_run = args.pipelines or _DEFAULT_PIPELINES

    invalid = [p for p in to_run if p not in _PIPELINES]
    if invalid:
        ap.error(
            f'Unknown pipeline(s): {invalid!r}. '
            f'Valid names: {list(_PIPELINES)}'
        )

    log.info('=== DA pipeline starting: %s ===', ', '.join(to_run))
    for name in to_run:
        _PIPELINES[name]()
    log.info('=== DA pipeline complete ===')


if __name__ == '__main__':
    main()
