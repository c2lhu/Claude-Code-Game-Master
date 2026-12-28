"""AD&D 2e edition: calculator, low-first initiative, Death's Door, per-class XP."""

import sys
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


def test_proficiency_slots_and_bard_skills():
    slots = lambda cls, i: adnd2e.build(cls, {"int": i})["proficiencies"]
    assert slots("thief 1", "13") == {"weapon": 2, "penalty": -3, "nonweapon": 3, "intelligence": 3}
    assert slots("fighter 6", "11") == {"weapon": 6, "penalty": -2, "nonweapon": 5, "intelligence": 2}
    assert adnd2e.thief_skills(16, "half-elf", "leather", "bard") == {
        "pick pockets": 20, "detect noise": 20, "climb walls": 50, "read languages": 5}


def test_sheet_gaps():
    assert adnd2e.sheet_gaps({"class": "Bard"}) == [
        "weapon proficiencies", "nonweapon proficiencies", "thief skills"]
    assert adnd2e.sheet_gaps({"class": "Fighter/Thief", "features": ["Thief skills: Hide 40"]}, False) == []
    assert adnd2e.sheet_gaps({"class": "Astronaut"}) == []
    assert adnd2e.sheet_gaps({"class": "Cleric"}, False) == ["turn undead (a line in features)"]
    assert adnd2e.sheet_gaps({"class": "Cleric", "features": ["Turn undead"]}, False) == []
    assert adnd2e.sheet_gaps({"class": "Paladin", "level": 1}, False) == []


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
    assert "💀 Orc" in header and "Squire: -4/5 HP, AC 10 [dying]" in header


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


def test_context_names_unfinished_sheets(world2e):
    from session_manager import SessionManager
    done = {"weapon_proficiencies": ["dagger"], "nonweapon_proficiencies": {"tumbling": 19}}
    unfinished = lambda: SessionManager(world2e).get_full_context().partition("UNFINISHED SHEETS")[2]
    _, name = _sheet(world2e, **{"class": "Thief", "features": []}, **done)
    assert f"\n{name}: thief skills\n" in unfinished()
    assert "\nCarl: weapon proficiencies, nonweapon proficiencies\n" in unfinished()   # a companion
    _sheet(world2e, thief_skills={"climb walls": 60})
    assert f"\n{name}: " not in unfinished()


def test_standing_rules_reach_every_campaign_and_yield_key_by_key(world2e):
    from world_kit import WorldKit
    from session_manager import SessionManager
    ctx = SessionManager(world2e).get_full_context()
    assert "house rule: called shots = declared before initiative" in ctx
    assert "house rule: excluded sources = Player's Option, Dragon Magazine" in ctx
    path = WorldKit(world2e).campaign_dir / "ruleset.json"
    rules = json.loads(Path(path).read_text())
    rules["house_rules"] = {"called_shots": False, "notes": ["Elves are blue"]}
    Path(path).write_text(json.dumps(rules))
    house = WorldKit(world2e).house_rules()
    assert house["called_shots"] is False and house["notes"] == ["Elves are blue"]
    assert house["hp_reroll_percent"] == 30


def test_low_hit_dice_are_rolled_again():
    class Rolls:
        def __init__(self, *n): self.n = list(n)
        def randint(self, a, b): return self.n.pop(0)
    assert adnd2e.roll_hp("fighter", 16, 30, Rolls(3, 1, 4)) == {"die": 10, "rolls": [3, 1, 4], "bonus": 2, "hp": 6}
    assert adnd2e.roll_hp("mage", 10, 30, Rolls(2))["hp"] == 2
    assert adnd2e.roll_hp("thief", 10, 0, Rolls(1))["hp"] == 1
    assert adnd2e.build("thief 1", {"con": "10"})["system_shock"] == 70
    assert adnd2e.build("thief 1", {"con": "18"})["system_shock"] == 99


class _Dice:
    def __init__(self, *n): self.n = list(n)
    def randint(self, a, b): return self.n.pop(0)


def test_brawl_reads_the_modified_roll():
    r = adnd2e.brawl("punch", 20, 8, 2, 1, _Dice(12, 8))      # 14: uppercut, 8% KO
    assert (r["hit"], r["result"], r["damage"], r["ko"]) == (True, "uppercut", 2, True)
    assert not adnd2e.brawl("punch", 20, 5, 0, 0, _Dice(14))["hit"]
    w = adnd2e.brawl("wrestle", 20, 10, 0, 0, _Dice(20))
    assert (w["result"], w["hold"]) == ("bear hug", True)
    assert adnd2e.brawl("wrestle", 9, 10, -3, 0, _Dice(2))["result"] == "bear hug"   # below 1 still hits


@pytest.mark.parametrize("stance,dice,charisma,expected", [
    ("friendly", (3, 4), 0, "friendly"), ("indifferent", (3, 4), 0, "indifferent"),
    ("threatening", (5, 4), 0, "cautious"), ("hostile", (2, 3), 0, "flight"), ("hostile", (6, 6), 0, "threatening"),
    ("friendly", (10, 9), 0, "hostile"), ("indifferent", (8, 7), 7, "indifferent"), ("friendly", (4, 4), -3, "indifferent")])
def test_reaction_table(stance, dice, charisma, expected):
    assert adnd2e.reaction(stance, charisma, _Dice(*dice))["reaction"] == expected


def test_scroll_above_level():
    assert adnd2e.scroll(1, 18, _Dice(85, 30)) == {
        "chance_of_failure": 85, "roll": 85, "second_roll": 30, "result": "fizzles"}
    assert adnd2e.scroll(1, 18, _Dice(85, 31))["result"].startswith("reverse")
    assert adnd2e.scroll(1, 18, _Dice(86))["result"] == "works"
    assert adnd2e.scroll(5, 3, _Dice())["result"] == "works"


def test_shot_into_a_melee_is_weighted_by_size():
    crowd = [("Imp", "S"), ("Hero", "M"), ("Ogre", "L")]      # 1 + 2 + 4 halves
    assert [adnd2e.into_melee(crowd, _Dice(n))["target"] for n in (1, 2, 3, 4, 7)] == \
        ["Imp", "Hero", "Hero", "Ogre", "Ogre"]
    with pytest.raises(ValueError):
        adnd2e.into_melee([("Hero", "X")])


def test_called_shot_numbs_and_disables():
    assert [adnd2e.called_shot(10, d, "arm")["state"] for d in (2, 3, 4, 5)] == ["unhurt", "numbed", "numbed", "useless"]
    assert adnd2e.called_shot(1, 1, "leg")["useless_at"] == 2


def test_attack_on_a_tracked_target_never_prints_its_ac(world2e, monkeypatch, capsys):
    import combat_manager
    cm = CombatManager(world2e)
    cm.start()
    cm.add_combatant("Frog", 9, ac=7)
    assert cm.armor_class("frog") == 7
    cm.set_condition("Frog", "add", "Ward (+2 AC)")
    assert cm.armor_class("Frog") == 5
    monkeypatch.setattr(combat_manager, "CombatManager", lambda: cm)
    for argv in (["attack", "--thac0", "19", "--vs", "Frog", "--dmg", "1d6"], ["brawl", "punch", "--thac0", "19", "--vs", "Frog"]):
        monkeypatch.setattr(sys, "argv", ["adnd2e.py", *argv])
        adnd2e.main()
        out = capsys.readouterr().out
        assert "at Frog" in out and "AC" not in out and "needs 14" not in out
    monkeypatch.setattr(sys, "argv", ["adnd2e.py", "attack", "--thac0", "19", "--vs", "Nobody", "--dmg", "1d6"])
    with pytest.raises(SystemExit):
        adnd2e.main()


@pytest.mark.parametrize("level,kind,die,expected", [
    (1, "skeleton", 10, "turned"), (1, "zombie", 12, "unmoved"), (1, "zombie", 13, "turned"),
    (1, "ghoul", 15, "unmoved"), (1, "wight", 20, "turned"), (1, "ghast", 20, "unmoved"),
    (4, "skeleton", 1, "turned"), (6, "skeleton", 1, "destroyed"), (7, "vampire", 19, "turned"),
    (11, "mummy", 4, "turned"), (12, "mummy", 1, "turned"), (14, "special", 13, "turned"), (14, "lich", 9, "unmoved")])
def test_turning_table(level, kind, die, expected):
    assert adnd2e.turn_undead(level, [kind], rng=_Dice(die, 3, 4))["results"][kind] == expected


def test_turning_reads_one_roll_for_all_and_paladins_wait():
    r = adnd2e.turn_undead(7, ["skeleton", "wight", "spectre"], rng=_Dice(12, 2, 3))     # the PHB's own example
    assert r["results"] == {"skeleton": "destroyed", "wight": "turned", "spectre": "unmoved"} and r["affected"] == 5
    assert adnd2e.turn_undead(3, ["zombie"], True, _Dice(13, 1, 1))["results"]["zombie"] == "turned"
    with pytest.raises(ValueError):
        adnd2e.turn_undead(2, ["zombie"], True)
