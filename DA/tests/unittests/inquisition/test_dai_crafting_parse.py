"""
Unit tests for the DAI crafting parsers:
  dai_parse_schematics.py
  dai_parse_materials.py
  dai_parse_potions.py

Covers:
  - extract_template_block / parse_template_fields (shared logic)
  - parse_slots: armor/weapon slot parsing from ItemTransformer stats field
  - extract_tier: tier extraction from schematic names
  - parse_armor_schematic / parse_weapon_schematic
  - parse_primary: crafting material primary field (armor rating + staff type)
  - parse_critical_materials: table row extraction
  - parse_crafting_material / parse_masterwork_material
  - parse_herbs_section: upgrade cost pivot table (rows=herbs, cols=upgrades)
  - parse_item_effects: ItemTransformer effects for potions
  - parse_recipe_section: recipe ingredient + cost extraction
  - Empty-field regression: [ \\t]*=[ \\t]* guard
"""
import json
import pytest
from conftest import load_module

schematics = load_module(
    "DA/Inquisition/crafting/crafting_json/dai_parse_schematics.py",
    "dai_parse_schematics",
)
materials = load_module(
    "DA/Inquisition/crafting/crafting_json/dai_parse_materials.py",
    "dai_parse_materials",
)
potions = load_module(
    "DA/Inquisition/crafting/crafting_json/dai_parse_potions.py",
    "dai_parse_potions",
)

# ── shared helpers from schematics module ─────────────────────────────────────
extract_template_block = schematics.extract_template_block
parse_template_fields  = schematics.parse_template_fields
parse_slots            = schematics.parse_slots
extract_tier           = schematics.extract_tier
parse_armor_schematic  = schematics.parse_armor_schematic
parse_weapon_schematic = schematics.parse_weapon_schematic

# ── materials module helpers ───────────────────────────────────────────────────
parse_primary             = materials.parse_primary
parse_critical_materials  = materials.parse_critical_materials
parse_crafting_material   = materials.parse_crafting_material
parse_masterwork_material = materials.parse_masterwork_material

# ── potions module helpers ────────────────────────────────────────────────────
parse_herbs_section  = potions.parse_herbs_section
parse_item_effects   = potions.parse_item_effects


# ═══════════════════════════════════════════════════════════════════════════════
#  Fixture wikitext
# ═══════════════════════════════════════════════════════════════════════════════

# ── Armor schematic ────────────────────────────────────────────────────────────
_ARMOR_SCHEMATIC_WT = """\
<onlyinclude>{{ItemTransformer
|style       = {{{style|}}}
|name        = Battlemaster Armor Schematic
|supertitle  = Armor Schematic
|icon        = battlemaster.png
|image       =
|px          =
|type        = Medium Armor
|requires    = [[Warrior]]
|restriction =
|stats       = '''Primary:''' 4 Metal <br>'''Utility:''' 2 Leather <br>'''Defense:''' 1 Metal <br>'''Masterwork:''' 1 (any)
|acquisition = Purchased from the [[Merchant]] in [[Val Royeaux]]
}}</onlyinclude>
"""

# ── Mage armor (no masterwork, class restricted) ──────────────────────────────
_MAGE_ARMOR_WT = """\
<onlyinclude>{{ItemTransformer
|style    = {{{style|}}}
|name     = Enchanter Vestments Schematic
|type     = Light Armor
|requires = [[Mage]]
|stats    = '''Primary:''' 6 Cloth <br>'''Utility:''' 2 Cloth <br>'''Offense:''' 2 Cloth
|acquisition = Looted from [[Envy Demon]] in [[In Your Heart Shall Burn]]
}}</onlyinclude>
"""

# ── Weapon schematic (dagger) ─────────────────────────────────────────────────
_DAGGER_SCHEMATIC_WT = """\
<onlyinclude>{{ItemTransformer
|style    = {{{style|}}}
|name     = Venatori Dagger Schematic
|type     = Dagger
|stats    = '''Primary:''' 3 Metal <br>'''Utility:''' 2 Metal <br>'''Offense:''' 1 Leather
|acquisition = Sold by [[Merchant]] in [[Skyhold]]
}}</onlyinclude>
"""

# ── Crafting material (Cloth) ─────────────────────────────────────────────────
_COTTON_WT = """\
<onlyinclude>{{CraftingMaterialTransformer
|style    = {{{style|}}}
|name     = Cotton
|type     = Cloth
|tier     = 1
|primary  = Low armor rating
|value    = {{CurrencyInquisition|4}}
|acquisition = Looted from [[Mage]]s in [[The Hinterlands]]
}}</onlyinclude>
"""

# ── Cloth material with staff damage type ─────────────────────────────────────
_SILK_BROCADE_WT = """\
<onlyinclude>{{CraftingMaterialTransformer
|style    = {{{style|}}}
|name     = Silk Brocade
|type     = Cloth
|tier     = 3
|primary  = High armor rating (staff damage type: lightning)
|value    = {{CurrencyInquisition|42}}
|acquisition = Purchased from various merchants
}}</onlyinclude>
"""

# ── Masterwork material ───────────────────────────────────────────────────────
_FADE_TOUCHED_WT = """\
<onlyinclude>{{MasterworkMaterialTransformer
|style    = {{{style|}}}
|name     = Fade-Touched Cotton (Heal)
|type     = Cloth (masterwork)
|effect   = {{ColorPositiveStat|5% chance to cast Heal on a hit}}
|tier     = 3
|location = [[The Hinterlands]]
|acquisition = Random loot
|value    = {{CurrencyInquisition|80}}
}}</onlyinclude>
"""

# ── Critical materials page wikitext ─────────────────────────────────────────
_CRITICAL_WT = """\
{| class="sortable daotable" width="100%"
! Name
! <small>Tier</small>
! <small>Critical Chance</small>
! <small>Location</small>
! Acquisition
|-
|{{:Dragon's Tooth|style=iconmini}}
|3
|40%
|Various
|
* Obtained from [[high dragon]]s ''(up to four can be randomly looted)''.
|-
|{{:Rashvine Nettle|style=iconmini}}
|1
|20%
|[[Skyhold]]
|
* Randomly available for purchase from [[Bonny Sims]] in [[Skyhold]].
|-
|{{:Heartwood (Inquisition)|Heartwood|style=iconmini}}
|3
|40%
|[[Still Ruins]]
|
* Three can be looted within the [[Still Ruins]].
|}
"""

# ── Herbs upgrade cost section (pivot table: rows=herbs, cols=upgrades) ───────
# Real DAI format: per-line cells, !style=...|Header format, Totals column at end.
# Herb name cells use {{:HerbPage|style=iconmini}} transclusion (disambiguation
# stripped by _page_to_display_name so "Spindleweed (Inquisition)" → "Spindleweed").
_COLD_RESIST_HERBS_WT = """\
=== Cold Resistance Tonic ===
{| class="daotable sortable collapsible" width="63%"
!style="text-align:center; width: 23%;"|Upgrade
!style="text-align:center; width: 15%;"|Duration I
!style="text-align:center; width: 15%;"|Duration II
!style="text-align:center; width: 15%;"|Power I
!style="text-align:center; width: 10%;"|Totals
|-
| {{:Spindleweed (Inquisition)|style=iconmini}}
| 5
| <!--None-->
| <!--None-->
| 5
|-
| {{:Rashvine|style=iconmini}}
| <!--None-->
| 5
| <!--None-->
| 5
|-
| {{:Witherstalk|style=iconmini}}
| <!--None-->
| <!--None-->
| 5
| 5
|}
"""

# ── Potion item page (effects) ────────────────────────────────────────────────
_COLD_RESIST_ITEM_WT = """\
<onlyinclude>{{ItemTransformer
|style    = {{{style|}}}
|name     = Cold Resistance Tonic
|type     = Tonic
|image    =
|px       =
|stats    = {{ColorPositiveStat|Cold resistance: +75%}} <br> {{ColorPositiveStat|Duration: 60 seconds}}
|restriction =
|acquisition = Crafted at the [[Apothecary]] using the recipe
}}</onlyinclude>
"""

# ── Potion with empty fields before stats (regression guard) ─────────────────
_POTION_EMPTY_FIELDS_WT = """\
<onlyinclude>{{ItemTransformer
|style       = {{{style|}}}
|name        = Lyrium Potion
|type        = Potion
|icon        = lyrium.png
|image       =
|px          =
|restriction =
|stats       = {{ColorPositiveStat|Mana restored: 50%}} <br> {{ColorPositiveStat|Duration: immediate}}
|location    =
|value       = {{CurrencyInquisition|30}}
}}</onlyinclude>
"""


# ═══════════════════════════════════════════════════════════════════════════════
#  TestExtractTemplateBlock
# ═══════════════════════════════════════════════════════════════════════════════

class TestExtractTemplateBlock:
    def test_finds_item_transformer(self):
        block = extract_template_block(_ARMOR_SCHEMATIC_WT, "ItemTransformer")
        assert "stats" in block
        assert "Primary" in block

    def test_handles_triple_brace_style(self):
        """The {{{style|}}} triple-brace arg must not terminate the block early."""
        block = extract_template_block(_ARMOR_SCHEMATIC_WT, "ItemTransformer")
        assert "acquisition" in block

    def test_finds_crafting_material_transformer(self):
        block = extract_template_block(_COTTON_WT, "CraftingMaterialTransformer")
        assert "primary" in block
        assert "value" in block

    def test_finds_masterwork_transformer(self):
        block = extract_template_block(_FADE_TOUCHED_WT, "MasterworkMaterialTransformer")
        assert "effect" in block

    def test_missing_template_returns_empty(self):
        block = extract_template_block("no template here", "ItemTransformer")
        assert block == ""


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseTemplateFields
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseTemplateFields:
    def test_parses_known_fields(self):
        block = extract_template_block(_ARMOR_SCHEMATIC_WT, "ItemTransformer")
        fields = parse_template_fields(block)
        assert "name" in fields
        assert "type" in fields
        assert "stats" in fields
        assert "acquisition" in fields

    def test_empty_fields_not_swallowed(self):
        """Fields with empty values (|image =\\n) must not consume the trailing \\n,
        which would cause (.*?) to match the next field's name as the value.
        Regression for the \\s*=\\s* → [ \\t]*=[ \\t]* fix."""
        block = extract_template_block(_COLD_RESIST_ITEM_WT, "ItemTransformer")
        fields = parse_template_fields(block)
        # 'image' is empty; its value should not contain the name of the next field
        assert "stats" not in fields.get("image", "")
        assert "px" not in fields.get("image", "")

    def test_stats_field_found_after_empty_fields(self):
        """stats must be found even when preceded by |image = \\n|px = \\n."""
        block = extract_template_block(_POTION_EMPTY_FIELDS_WT, "ItemTransformer")
        fields = parse_template_fields(block)
        assert "stats" in fields
        assert "ColorPositiveStat" in fields["stats"]

    def test_restriction_empty_not_polluted(self):
        block = extract_template_block(_COLD_RESIST_ITEM_WT, "ItemTransformer")
        fields = parse_template_fields(block)
        # restriction is empty; it must not capture the following stats field
        assert not fields.get("restriction", "").strip()


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseSlots
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseSlots:
    def test_four_slots_armor(self):
        stats = "'''Primary:''' 4 Metal <br>'''Utility:''' 2 Leather <br>'''Defense:''' 1 Metal <br>'''Masterwork:''' 1 (any)"
        slots = parse_slots(stats)
        assert len(slots) == 4

    def test_primary_qty_and_type(self):
        stats = "'''Primary:''' 4 Metal <br>'''Utility:''' 2 Leather"
        slots = parse_slots(stats)
        primary = next(s for s in slots if s["slot_type"] == "Primary")
        assert primary["qty"] == 4
        assert primary["material_type"] == "Metal"

    def test_masterwork_type_any(self):
        stats = "'''Primary:''' 3 Metal <br>'''Masterwork:''' 1 (any)"
        slots = parse_slots(stats)
        mw = next(s for s in slots if s["slot_type"] == "Masterwork")
        assert mw["qty"] == 1
        assert mw["material_type"] == "any"

    def test_offense_slot_parsed(self):
        stats = "'''Primary:''' 6 Cloth <br>'''Utility:''' 2 Cloth <br>'''Offense:''' 2 Cloth"
        slots = parse_slots(stats)
        offense = next(s for s in slots if s["slot_type"] == "Offense")
        assert offense["qty"] == 2
        assert offense["material_type"] == "Cloth"

    def test_empty_stats_returns_empty_list(self):
        assert parse_slots("") == []


# ═══════════════════════════════════════════════════════════════════════════════
#  TestExtractTier
# ═══════════════════════════════════════════════════════════════════════════════

class TestExtractTier:
    def test_tier_from_description_field(self):
        fields = {"description": "A Tier 2 warrior armor schematic."}
        assert extract_tier("Some Schematic", fields) == 2

    def test_tier_from_name(self):
        assert extract_tier("Battlemaster Armor Schematic Tier 3", {}) == 3

    def test_roman_numeral_tier_ii(self):
        fields = {"description": "Tier II mage armor."}
        assert extract_tier("Some Schematic", fields) == 2

    def test_roman_numeral_tier_iv(self):
        fields = {"description": "Tier IV heavy armor."}
        assert extract_tier("Some Schematic", fields) == 4

    def test_no_tier_returns_none(self):
        assert extract_tier("Basic Armor Schematic", {}) is None


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseArmorSchematic
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseArmorSchematic:
    @pytest.fixture(scope="class")
    def record(self):
        return parse_armor_schematic(
            "Battlemaster Armor Schematic",
            "Medium Armor",
            _ARMOR_SCHEMATIC_WT,
        )

    def test_name(self, record):
        assert record["name"] == "Battlemaster Armor Schematic"

    def test_schematic_type(self, record):
        assert record["schematic_type"] == "Medium Armor"

    def test_class_restriction_warrior(self, record):
        assert record["class_restriction"] == "Warrior"

    def test_slots_json_parseable(self, record):
        slots = json.loads(record["slots"])
        assert isinstance(slots, list)
        assert len(slots) == 4

    def test_primary_slot_4_metal(self, record):
        slots = json.loads(record["slots"])
        primary = next(s for s in slots if s["slot_type"] == "Primary")
        assert primary["qty"] == 4
        assert primary["material_type"] == "Metal"

    def test_masterwork_present(self, record):
        slots = json.loads(record["slots"])
        mw_slots = [s for s in slots if s["slot_type"] == "Masterwork"]
        assert len(mw_slots) == 1

    def test_acquisition_not_none(self, record):
        assert record["acquisition"] is not None
        assert "Val Royeaux" in record["acquisition"]


class TestParseArmorSchematicMage:
    @pytest.fixture(scope="class")
    def record(self):
        return parse_armor_schematic(
            "Enchanter Vestments Schematic",
            "Light Armor",
            _MAGE_ARMOR_WT,
        )

    def test_class_restriction_mage(self, record):
        assert record["class_restriction"] == "Mage"

    def test_no_masterwork_slot(self, record):
        slots = json.loads(record["slots"])
        mw_slots = [s for s in slots if s["slot_type"] == "Masterwork"]
        assert len(mw_slots) == 0

    def test_three_slots_total(self, record):
        slots = json.loads(record["slots"])
        assert len(slots) == 3


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseWeaponSchematic
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseWeaponSchematic:
    @pytest.fixture(scope="class")
    def record(self):
        return parse_weapon_schematic(
            "Venatori Dagger Schematic",
            "Dagger",
            _DAGGER_SCHEMATIC_WT,
        )

    def test_name(self, record):
        assert record["name"] == "Venatori Dagger Schematic"

    def test_weapon_type(self, record):
        assert record["weapon_type"] == "Dagger"

    def test_slots_json_parseable(self, record):
        slots = json.loads(record["slots"])
        assert isinstance(slots, list)
        assert len(slots) == 3

    def test_primary_3_metal(self, record):
        slots = json.loads(record["slots"])
        primary = next(s for s in slots if s["slot_type"] == "Primary")
        assert primary["qty"] == 3
        assert primary["material_type"] == "Metal"

    def test_requires_empty(self, record):
        # Dagger has no class restriction
        assert record.get("requires") in (None, "")


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParsePrimary
# ═══════════════════════════════════════════════════════════════════════════════

class TestParsePrimary:
    def test_low_armor_rating(self):
        primary, staff = parse_primary("Low armor rating")
        assert primary == "Low armor rating"
        assert staff is None

    def test_medium_armor_rating(self):
        primary, staff = parse_primary("Medium armor rating")
        assert primary == "Medium armor rating"
        assert staff is None

    def test_high_with_staff_lightning(self):
        primary, staff = parse_primary("High armor rating (staff damage type: lightning)")
        assert primary == "High armor rating"
        assert staff == "lightning"

    def test_staff_cold(self):
        primary, staff = parse_primary("Low armor rating (staff damage type: cold)")
        assert staff == "cold"

    def test_empty_returns_none_pair(self):
        primary, staff = parse_primary("")
        assert primary is None
        assert staff is None


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseCraftingMaterial
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseCraftingMaterial:
    @pytest.fixture(scope="class")
    def cotton(self):
        return parse_crafting_material("Cotton", "Cloth", _COTTON_WT)

    @pytest.fixture(scope="class")
    def silk(self):
        return parse_crafting_material("Silk Brocade", "Cloth", _SILK_BROCADE_WT)

    def test_cotton_name(self, cotton):
        assert cotton["name"] == "Cotton"

    def test_cotton_material_type(self, cotton):
        assert cotton["material_type"] == "Cloth"

    def test_cotton_tier(self, cotton):
        assert cotton["tier"] == 1

    def test_cotton_primary_low(self, cotton):
        assert cotton["primary"] == "Low armor rating"
        assert cotton["staff_damage_type"] is None

    def test_cotton_value(self, cotton):
        assert cotton["value"] == 4

    def test_silk_tier_3(self, silk):
        assert silk["tier"] == 3

    def test_silk_high_armor_rating(self, silk):
        assert silk["primary"] == "High armor rating"

    def test_silk_staff_lightning(self, silk):
        assert silk["staff_damage_type"] == "lightning"


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseMasterworkMaterial
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseMasterworkMaterial:
    @pytest.fixture(scope="class")
    def record(self):
        return parse_masterwork_material("Fade-Touched Cotton (Heal)", "Cloth", _FADE_TOUCHED_WT)

    def test_name(self, record):
        assert "Fade-Touched Cotton" in record["name"]

    def test_material_type(self, record):
        assert record["material_type"] == "Cloth"

    def test_effect_not_none(self, record):
        assert record["effect"] is not None
        assert "Heal" in record["effect"]

    def test_no_template_markup_in_effect(self, record):
        assert "{{" not in record["effect"]
        assert "ColorPositiveStat" not in record["effect"]

    def test_tier_3(self, record):
        assert record["tier"] == 3

    def test_location(self, record):
        assert record["location"] is not None
        assert "Hinterlands" in record["location"]

    def test_value_80(self, record):
        assert record["value"] == 80


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseCriticalMaterials
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseCriticalMaterials:
    @pytest.fixture(scope="class")
    def records(self):
        return parse_critical_materials(_CRITICAL_WT)

    def test_count(self, records):
        assert len(records) == 3

    def test_dragons_tooth_chance(self, records):
        rec = next(r for r in records if "Dragon's Tooth" in r["name"])
        assert rec["chance"] == 40

    def test_rashvine_nettle_20_pct(self, records):
        rec = next(r for r in records if "Rashvine Nettle" in r["name"])
        assert rec["chance"] == 20

    def test_acquisition_not_none(self, records):
        rec = next(r for r in records if "Dragon's Tooth" in r["name"])
        assert rec["acquisition"] is not None

    def test_sorted_by_name(self, records):
        names = [r["name"] for r in records]
        assert names == sorted(names)


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParseHerbsSection
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseHerbsSection:
    @pytest.fixture(scope="class")
    def records(self):
        section = {"name": "Cold Resistance Tonic", "wikitext": _COLD_RESIST_HERBS_WT}
        return parse_herbs_section(section)

    def test_count_three_upgrades_each_one_herb(self, records):
        # Each upgrade column has exactly one herb with a non-None value
        assert len(records) == 3

    def test_potion_name_set(self, records):
        for r in records:
            assert r["potion"] == "Cold Resistance Tonic"

    def test_duration_i_spindleweed_5(self, records):
        rec = next(r for r in records if r["upgrade_name"] == "Duration I")
        ing = json.loads(rec["ingredients"])
        assert ing.get("Spindleweed") == 5

    def test_duration_ii_rashvine_5(self, records):
        rec = next(r for r in records if r["upgrade_name"] == "Duration II")
        ing = json.loads(rec["ingredients"])
        assert ing.get("Rashvine") == 5

    def test_power_i_witherstalk_5(self, records):
        rec = next(r for r in records if r["upgrade_name"] == "Power I")
        ing = json.loads(rec["ingredients"])
        assert ing.get("Witherstalk") == 5

    def test_none_comment_excluded(self, records):
        rec = next(r for r in records if r["upgrade_name"] == "Duration I")
        ing = json.loads(rec["ingredients"])
        # Rashvine is <!--None--> in Duration I column
        assert "Rashvine" not in ing

    def test_ingredients_are_json(self, records):
        for r in records:
            assert isinstance(json.loads(r["ingredients"]), dict)


# ═══════════════════════════════════════════════════════════════════════════════
#  TestParsePotionItemEffects
# ═══════════════════════════════════════════════════════════════════════════════

class TestParsePotionItemEffects:
    @pytest.fixture(scope="class")
    def records(self):
        pages = [
            {
                "item_page": "Cold Resistance Tonic",
                "type": "Tonic",
                "wikitext": _COLD_RESIST_ITEM_WT,
            },
            {
                "item_page": "Lyrium Potion",
                "type": "Potion",
                "wikitext": _POTION_EMPTY_FIELDS_WT,
            },
        ]
        return parse_item_effects(pages)

    def test_count(self, records):
        assert len(records) == 2

    def test_tonic_effect_extracted(self, records):
        rec = next(r for r in records if r["type"] == "Tonic")
        assert rec["effect"] is not None
        assert "Cold resistance" in rec["effect"]

    def test_lyrium_effect_after_empty_fields(self, records):
        """Regression: empty |image=|px=|restriction= must not swallow |stats=."""
        rec = next(r for r in records if r["name"] == "Lyrium Potion")
        assert rec["effect"] is not None
        assert "Mana restored" in rec["effect"]

    def test_no_color_template_markup_in_effect(self, records):
        for r in records:
            if r["effect"]:
                assert "ColorPositiveStat" not in r["effect"]
                assert "{{" not in r["effect"]

    def test_effect_joins_multiple_with_semicolon(self, records):
        rec = next(r for r in records if r["type"] == "Tonic")
        # Stats field has two ColorPositiveStat parts
        assert ";" in rec["effect"]
