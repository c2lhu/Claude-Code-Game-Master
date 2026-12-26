"""AD&D 2e edition: calculator, low-first initiative, Death's Door, per-class XP."""

import json
from pathlib import Path

import pytest

from lib import adnd2e
from lib.combat_manager import CombatManager
from lib.game_core import hp_state
from lib.player_manager import PlayerManager
from lib.session_manager import SessionManager


class Dice:
    """rng.randint that returns the given faces in order."""

    def __init__(self, *faces):
        self.faces = list(faces)

    def randint(self, a, b):
        face = self.faces.pop(0)
        assert a <= face <= b
        return face


# --- calculator ---------------------------------------------------------------

def test_attack_needs_thac0_minus_ac_even_below_zero():
    assert adnd2e.attack(14, 6, "1d8", rng=Dice(8, 5))["hits"] == 1       # PHB: needs 8
    assert adnd2e.attack(14, 6, "1d8", rng=Dice(7))["hits"] == 0
    assert adnd2e.attack(10, -5, "1d8", rng=Dice(14))["hits"] == 0        # needs 15
    assert adnd2e.attack(10, -5, "1d8", hit=1, rng=Dice(14, 3))["hits"] == 1


def test_natural_20_hits_and_1_misses():
    assert adnd2e.attack(20, -10, "1d6", rng=Dice(20, 2))["hits"] == 1
    assert adnd2e.attack(1, 10, "1d6", rng=Dice(1))["hits"] == 0


def test_backstab_multiplies_dice_not_bonuses():
    r = adnd2e.attack(20, 10, "1d6+3", mult=3, rng=Dice(15, 4, 5, 6))
    assert r["damage"] == 4 + 5 + 6 + 3


def test_natural_20_house_rules():
    assert adnd2e.attack(10, 5, "1d8+2", natural_20="double", rng=Dice(20, 3, 4))["damage"] == 9
    r = adnd2e.attack(10, 5, "1d8", natural_20="extra", rng=Dice(20, 3, 2))
    assert len(r["attacks"]) == 2 and r["hits"] == 1
    assert adnd2e.attack(10, 5, "1d8+2", rng=Dice(20, 3))["damage"] == 5   # the book: nothing extra


@pytest.mark.parametrize("group,level,expected", [
    ("fighter", 7, 14), ("cleric", 5, 18), ("thief", 17, 12), ("mage", 11, 17), ("warrior", 0, 20)])
def test_thac0_by_class(group, level, expected):
    assert adnd2e.thac0(group, level) == expected


@pytest.mark.parametrize("hd,expected", [
    ("1/2", 20), ("1-1", 20), ("1", 19), ("2", 19), ("3+3", 17), ("8+4", 11), ("5+6", 15), ("16", 5), ("20", 5)])
def test_monster_thac0(hd, expected):
    assert adnd2e.monster_thac0(hd) == expected


def test_monster_saves_use_hit_dice_and_mindless_ones_halve_them():
    # DMG example: 5+6 saves as 7th level; mindless as 4th, except against poison
    assert adnd2e.monster_save_level("5+6", "spell") == 7
    assert adnd2e.monster_save_level("5+6", "spell", mindless=True) == 4
    assert adnd2e.monster_save_level("5+6", "death", mindless=True) == 7
    assert adnd2e.save_target("hd 5+6", "spell") == (13, 0)


def test_save_specs():
    assert adnd2e.save_target("fighter 10 +3", "death") == (8, 3)
    assert adnd2e.save_target("14", "spell") == (14, 0)
    assert adnd2e.save_target("14 -2", "spell") == (14, -2)
    assert adnd2e.save_target("mage 6", "wand") == (9, 0)
    for bad in ("fighter", "wibble 3", "hd", "hd 4 clever", ""):
        with pytest.raises(ValueError):
            adnd2e.save_target(bad, "spell")


def test_initiative_low_first_and_sides_share_a_die():
    order = adnd2e.initiative([("Party/Thora", 5), ("Foes/Troll", 6), ("Party/Mage", 3)], rng=Dice(6, 2))
    assert [(e["name"], e["initiative"]) for e in order] == [("Troll", 8), ("Mage", 9), ("Thora", 11)]


def test_build_multiclass_and_exceptional_strength():
    b = adnd2e.build("fighter 5/mage 5", {"str": "18/76", "dex": "16", "con": "15"})
    assert b["thac0"] == 16
    assert b["saves"] == {"death": 11, "wand": 11, "petrification": 12, "breath": 13, "spell": 12}
    assert b["strength"] == {"hit": 2, "damage": 4} and b["dexterity"] == {"missile": 1, "ac": -2}
    assert b["hp_average"] == 25 and b["xp"]["mage"]["next"] == 40000
    assert adnd2e.build("fighter 1", {"str": "18/00"})["strength"] == {"hit": 3, "damage": 6}
    assert adnd2e.build("fighter 7", {}, specialist=True)["attacks_per_round"] == "2"
    assert adnd2e.build("mage 12", {}, specialist=True)["attacks_per_round"] == "1"


def test_thief_skills():
    s = adnd2e.thief_skills(17, "elf", "none")
    assert (s["pick pockets"], s["open locks"], s["hide in shadows"], s["climb walls"]) == (30, 15, 25, 70)


# --- kit wiring ---------------------------------------------------------------

@pytest.fixture
def world2e(dcc_world):
    active = (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    folder = Path(dcc_world) / "campaigns" / active
    rs = json.loads((folder / "ruleset.json").read_text())
    rs.update(kit="adnd2e", progression={"model": "xp-levels"})
    rs.pop("lethality", None)
    (folder / "ruleset.json").write_text(json.dumps(rs))
    return dcc_world


def _sheet(world, **fields):
    pm = PlayerManager(world)
    char = pm._load_character()
    char.update(fields)
    pm._save_character(char["name"], char)
    return PlayerManager(world), char["name"]


def test_heroes_hover_at_deaths_door_and_enemies_die_at_zero(world2e):
    pm, name = _sheet(world2e, hp={"current": 5, "max": 20})
    r = pm.modify_hp(name, -5)
    assert (r["current_hp"], r["status"], r["unconscious"]) == (0, "dying", True)
    assert pm.modify_hp(name, -30)["current_hp"] == -10

    cm = CombatManager(world2e)
    cm.start()
    cm.add_combatant("Orc", 5)
    cm.add_combatant("Squire", 5, side="party")
    assert cm.modify_hp("Orc", -9)["hp_current"] == 0
    assert cm.modify_hp("Squire", -9)["hp_current"] == -4
    header = cm.header()
    assert "Orc: 0/5 HP, AC 10 💀" in header and "Squire: -4/5 HP, AC 10 [dying]" in header


def test_gritty_is_death_at_zero():
    assert hp_state(0, {"model": "gritty"}) == "dead"


def test_combat_order_is_low_first_and_can_be_rerolled(world2e):
    cm = CombatManager(world2e)
    cm.start()
    for name, init in (("Slow", 12), ("Quick", 3), ("Middle", 7)):
        cm.add_combatant(name, 5, initiative=init)
    order = lambda: [c["name"] for c in cm._load()["combatants"]]
    assert order() == ["Quick", "Middle", "Slow"]
    cm.next_turn()
    data = cm.set_initiative({"Quick": 14, "slow": 2})
    assert order() == ["Slow", "Middle", "Quick"] and data["turn_index"] == 0
    assert cm.set_initiative({"Nobody": 1}) is None
    assert "lowest initiative first" in cm.header()


def test_other_kits_keep_high_first(dcc_world):
    cm = CombatManager(dcc_world)
    cm.start()
    cm.add_combatant("Slow", 5, initiative=2)
    cm.add_combatant("Quick", 5, initiative=15)
    assert [c["name"] for c in cm._load()["combatants"]] == ["Quick", "Slow"]
    assert "lowest" not in cm.header()


def test_xp_table_follows_the_class(world2e, capsys):
    pm, name = _sheet(world2e, **{"class": "Thief", "level": 1, "xp": 0})
    assert pm.award_xp(name, 1250)["new_level"] == 2
    pm, name = _sheet(world2e, **{"class": "Fighter", "level": 1, "xp": 0})
    assert pm.award_xp(name, 1250)["new_level"] == 1
    pm, name = _sheet(world2e, **{"class": "Astronaut", "level": 3, "xp": 0})
    assert not pm.award_xp(name, 999999)["level_up"]
    assert "no XP table" in capsys.readouterr().out


def test_multiclass_award_is_divided_and_each_class_levels_alone(world2e, capsys):
    pm, name = _sheet(world2e, **{"class": "Fighter/Mage/Thief", "level": 1, "xp": 0, "classes": None})
    r = pm.award_xp(name, 6000)                       # 2,000 each: fighter 2, mage 1, thief 2
    assert {n: (c["level"], c["xp"]) for n, c in r["classes"].items()} == {
        "fighter": (2, 2000), "mage": (1, 2000), "thief": (2, 2000)}
    assert "rose to Fighter 2, Thief 2" in capsys.readouterr().out
    # 500 short in two classes (mage 2,500, thief 2,500): 1,500 in all
    assert r["next_level_xp"] == 7500
    assert not pm.award_xp(name, 1200)["level_up"]
    r = PlayerManager(world2e).award_xp(name, 300)    # state survives a reload
    assert [c["level"] for c in r["classes"].values()] == [2, 2, 3]
    assert r["new_level"] == 3 and r["current_xp"] == 7500


def test_multiclass_starts_from_levels_written_in_the_class(world2e):
    pm, name = _sheet(world2e, **{"class": "Fighter 5/Mage 4", "level": 5, "xp": 38000, "classes": None})
    r = pm.award_xp(name, 2000)                       # 19,000 + 1,000 each
    assert r["classes"] == {"fighter": {"level": 5, "xp": 20000}, "mage": {"level": 5, "xp": 20000}}
    assert pm._load_character()["class"] == "Fighter 5/Mage 5"


def test_context_names_the_edition(world2e):
    ctx = SessionManager(world2e).get_full_context()
    assert "gm-adnd2e" in ctx and "resolution: THAC0" in ctx
