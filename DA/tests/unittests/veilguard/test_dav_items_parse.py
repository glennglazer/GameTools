"""Unit tests for dav_scrape_items.py and dav_parse_items.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from conftest import load_module

scraper = load_module(
    "DA/Veilguard/items/items_parse/dav_scrape_items.py",
    "dav_scrape_items",
)
parser = load_module(
    "DA/Veilguard/items/items_json/dav_parse_items.py",
    "dav_parse_items",
)

_parse_stat_field  = scraper._parse_stat_field
_parse_infobox     = scraper._parse_infobox
_get_owner         = scraper._get_owner
_strip_wiki_links  = scraper._strip_wiki_links

parse_weapons      = parser.parse_weapons
parse_armor        = parser.parse_armor
parse_accessories  = parser.parse_accessories


# ── _strip_wiki_links ─────────────────────────────────────────────────────────

def test_strip_basic_link():
    assert _strip_wiki_links("[[Bellara Lutare]]") == "Bellara Lutare"


def test_strip_piped_link():
    assert _strip_wiki_links("[[Bellara Lutare|Bellara]]") == "Bellara"


def test_strip_bold():
    assert _strip_wiki_links("'''Bold'''") == "Bold"


# ── _parse_stat_field ─────────────────────────────────────────────────────────

def test_parse_stat_regular():
    raw = "Start: 70.65\nPer rarity: +9.08\nPer level: +6.88\nMaximum: 181"
    result = _parse_stat_field(raw)
    assert result == {"start": 70.65, "per_rarity": 9.08, "per_level": 6.88, "maximum": 181.0}


def test_parse_stat_unique():
    raw = "179 Physical (base damage)"
    result = _parse_stat_field(raw)
    assert "base" in result
    assert result["base"] == 179.0


def test_parse_stat_empty():
    assert _parse_stat_field("") == {}


def test_parse_stat_missing_max():
    raw = "Start: 10.5\nPer rarity: +2.0\nPer level: +1.0"
    result = _parse_stat_field(raw)
    assert result["start"] == 10.5
    assert result["maximum"] is None


# ── _parse_infobox ────────────────────────────────────────────────────────────

def test_parse_infobox_basic():
    wikitext = """\
{{ItemInfoBoxVeilguard
|name = Antivan Rapier
|type = Rapier
|base_rarity = Common
|weapon_damage = Start: 60\nPer rarity: +8\nPer level: +5\nMaximum: 150
}}"""
    fields = _parse_infobox(wikitext)
    assert fields.get("name") == "Antivan Rapier"
    assert fields.get("type") == "Rapier"
    assert fields.get("base_rarity") == "Common"


def test_parse_infobox_companion_field():
    wikitext = """\
{{ItemInfoBoxVeilguard
|name = Concentration
|companion = Bellara Lutare
}}"""
    fields = _parse_infobox(wikitext)
    assert fields.get("companion") == "Bellara Lutare"


def test_parse_infobox_no_match():
    assert _parse_infobox("{{SomeOtherTemplate|foo=bar}}") == {}


# ── _get_owner ────────────────────────────────────────────────────────────────

def test_get_owner_no_companion_is_rook():
    assert _get_owner({}) == "Rook"


def test_get_owner_bellara():
    assert _get_owner({"companion": "Bellara Lutare"}) == "Bellara"


def test_get_owner_lace():
    assert _get_owner({"companion": "Lace Harding"}) == "Lace"


def test_get_owner_lucanis():
    assert _get_owner({"companion": "Lucanis Dellamorte"}) == "Lucanis"


def test_get_owner_emmrich():
    assert _get_owner({"companion": "Emmrich Volkarin"}) == "Emmrich"


def test_get_owner_neve():
    assert _get_owner({"companion": "Neve Gallus"}) == "Neve"


def test_get_owner_single_name():
    assert _get_owner({"companion": "Davrin"}) == "Davrin"
    assert _get_owner({"companion": "Taash"}) == "Taash"


# ── parse_weapons ─────────────────────────────────────────────────────────────

def test_parse_weapons_basic():
    raw = [{
        "name": "Antivan Rapier", "type": "Rapier", "owner": "Rook",
        "unique": False, "base_rarity": "Common",
        "damage_start": 60.0, "damage_per_rarity": 8.0, "damage_per_level": 5.0,
        "maximum_damage": 150.0, "stagger_start": 10.0, "stagger_per_rarity": 2.0,
        "stagger_per_level": 1.0, "maximum_stagger": 30.0,
        "effects": {"Effect 1": "Fire on hit", "Effect 2": None, "Effect 3": None, "Effect 4": None},
        "acquisition": ["Found in Rivain"],
    }]
    result = parse_weapons(raw)
    assert len(result) == 1
    assert result[0]["name"] == "Antivan Rapier"
    assert result[0]["owner"] == "Rook"


def test_parse_weapons_sorted_by_owner_then_name():
    raw = [
        {"name": "Z Sword", "type": "T", "owner": "Rook", "unique": False, "base_rarity": "Common",
         "damage_start": 1.0, "damage_per_rarity": None, "damage_per_level": None,
         "maximum_damage": None, "stagger_start": None, "stagger_per_rarity": None,
         "stagger_per_level": None, "maximum_stagger": None,
         "effects": {}, "acquisition": []},
        {"name": "A Blade", "type": "T", "owner": "Bellara", "unique": False, "base_rarity": "Common",
         "damage_start": 1.0, "damage_per_rarity": None, "damage_per_level": None,
         "maximum_damage": None, "stagger_start": None, "stagger_per_rarity": None,
         "stagger_per_level": None, "maximum_stagger": None,
         "effects": {}, "acquisition": []},
    ]
    result = parse_weapons(raw)
    assert result[0]["owner"] == "Bellara"
    assert result[1]["owner"] == "Rook"


def test_parse_weapons_skips_empty_name():
    raw = [{"name": "", "type": "T", "owner": "Rook", "unique": False, "base_rarity": "Common",
            "damage_start": None, "damage_per_rarity": None, "damage_per_level": None,
            "maximum_damage": None, "stagger_start": None, "stagger_per_rarity": None,
            "stagger_per_level": None, "maximum_stagger": None,
            "effects": {}, "acquisition": []}]
    assert parse_weapons(raw) == []


# ── parse_armor ───────────────────────────────────────────────────────────────

def test_parse_armor_companion_has_null_defense():
    raw = [{
        "name": "Concentration Armor", "type": "Light", "owner": "Bellara",
        "unique": False, "base_rarity": "Common",
        "defense_start": None, "defense_per_rarity": None,
        "defense_per_level": None, "maximum_defense": None,
        "ab_damage_start": 50.0, "ab_damage_per_rarity": 5.0,
        "ab_damage_per_level": 2.0, "maximum_ab_damage": 100.0,
        "effects": {}, "acquisition": [],
    }]
    result = parse_armor(raw)
    assert result[0]["defense_start"] is None
    assert result[0]["ab_damage_start"] == 50.0


# ── parse_accessories ─────────────────────────────────────────────────────────

def test_parse_accessories_belt_healing():
    raw = [{
        "name": "Belt of Vitality", "type": "Belt", "owner": "Rook",
        "base_rarity": "Common", "maximum_healing": 200,
        "all_effects": {"Effect 1": "+20% healing received", "Effect 2": None, "Effect 3": None, "Effect 4": None},
        "mage_effects": None, "rogue_effects": None, "warrior_effects": None,
        "acquisition": ["Shop"],
    }]
    result = parse_accessories(raw)
    assert result[0]["maximum_healing"] == 200
    assert result[0]["type"] == "Belt"


def test_parse_accessories_amulet_class_effects():
    raw = [{
        "name": "Amulet of Might", "type": "Amulet", "owner": "Rook",
        "base_rarity": "Rare", "maximum_healing": None,
        "all_effects": None,
        "mage_effects":    {"Effect 1": "+20% Blast Ability damage", "Effect 2": None, "Effect 3": None, "Effect 4": None},
        "rogue_effects":   {"Effect 1": "+20% Tool Ability damage",  "Effect 2": None, "Effect 3": None, "Effect 4": None},
        "warrior_effects": {"Effect 1": "+20% Smash Ability damage", "Effect 2": None, "Effect 3": None, "Effect 4": None},
        "acquisition": [],
    }]
    result = parse_accessories(raw)
    assert result[0]["all_effects"] is None
    assert result[0]["mage_effects"]["Effect 1"] == "+20% Blast Ability damage"


def test_parse_accessories_keepsake_owner_companion():
    raw = [{
        "name": "Davrin's Token", "type": "Keepsake", "owner": "Davrin",
        "base_rarity": "Common", "maximum_healing": None,
        "all_effects": {"Effect 1": "+5% spirit", "Effect 2": None, "Effect 3": None, "Effect 4": None},
        "mage_effects": None, "rogue_effects": None, "warrior_effects": None,
        "acquisition": [],
    }]
    result = parse_accessories(raw)
    assert result[0]["owner"] == "Davrin"
    assert result[0]["type"] == "Keepsake"
