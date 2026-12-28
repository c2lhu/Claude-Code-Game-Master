"""D&D 3.5 edition: calculator, negative HP, kit wiring. 5e and custom kits unchanged."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import d35
from lib.combat_manager import CombatManager
from lib.game_core import classify_harm, hp_state
from lib.npc_manager import NPCManager
from lib.player_manager import PlayerManager
from lib.session_manager import SessionManager
from lib.world_kit import WorldKit

ROOT = Path(__file__).resolve().parent.parent


class Dice:
    """rng.randint that returns the given faces in order."""

    def __init__(self, *faces):
        self.faces = list(faces)

    def randint(self, a, b):
        face = self.faces.pop(0)
        assert a <= face <= b
        return face


# --- calculator ---------------------------------------------------------------

def test_critical_multiplies_weapon_damage_but_not_extra_dice():
    # 19 threatens, 12+9 confirms: 1d10+9 rolled twice, sneak attack once
    r = d35.attack_routine([9], 17, "1d10+9", 18, 2, extra="1d6", rng=Dice(19, 12, 4, 7, 5))
    assert r["attacks"][0]["critical"] and r["damage"] == (4 + 9) + (7 + 9) + 5


def test_threat_that_misses_is_only_a_miss_and_natural_20_always_hits():
    assert d35.attack_routine([0], 30, "1d6", 18, rng=Dice(19))["hits"] == 0
    r = d35.attack_routine([0], 30, "1d6", rng=Dice(20, 5, 3))
    assert r["hits"] == 1 and not r["attacks"][0]["critical"] and r["damage"] == 3


def test_natural_1_misses_and_iteratives_use_their_own_bonus():
    r = d35.attack_routine([20, 5], 15, "1d4", rng=Dice(1, 10, 2))
    assert [a["hit"] for a in r["attacks"]] == [False, True]


def test_damage_reduction_concealment_and_massive_damage():
    assert d35.attack_routine([9], 10, "1d4", dr=5, rng=Dice(10, 4))["damage"] == 0
    r = d35.attack_routine([9], 10, "1d4", miss=20, rng=Dice(10, 20))
    assert r["hits"] == 0 and r["attacks"][0]["concealed"]
    assert d35.attack_routine([9], 10, "50", rng=Dice(10))["massive"]


def test_power_attack_two_handed_factor_is_a_house_rule():
    assert d35.power_attack_bonus(5, 2) == 10
    assert d35.power_attack_bonus(5, 2, 1.5) == 7
    assert d35.power_attack_bonus(5, 1, 1.5) == 5


def test_charge_multiplier_adds_to_the_critical_the_35_way():
    # valorous charge: weapon damage twice, sneak attack once
    assert d35.attack_routine([9], 10, "1d10+25", times=2, extra="1d6", rng=Dice(10, 4, 6, 3))["damage"] == 29 + 31 + 3
    # with a x2 critical: three times, not four
    r = d35.attack_routine([9], 10, "10", 18, 2, times=2, rng=Dice(19, 15))
    assert r["attacks"][0]["critical"] and r["damage"] == 30


def test_saves_have_automatic_results():
    assert d35.saving_throw(-20, 15, Dice(20))["success"]
    assert not d35.saving_throw(40, 15, Dice(1))["success"]


@pytest.mark.parametrize("level,row", [
    # CR 1..10 as printed in DMG Table 2-6
    (1, [300, 600, 900, 1350, 1800, 2700, 3600, 5400, 7200, 10800]),
    (4, [300, 600, 800, 1200, 1600, 2400, 3200, 4800, 6400, 9600]),
    (5, [300, 500, 750, 1000, 1500, 2250, 3000, 4500, 6000, 9000]),
    (7, [263, 350, 525, 700, 1050, 1400, 2100, 3150, 4200, 6300]),
    (10, [0, 0, 250, 375, 500, 750, 1000, 1500, 2000, 3000]),
    (11, [0, 0, 0, 275, 413, 550, 825, 1100, 1650, 2200]),
])
def test_xp_matches_the_printed_table(level, row):
    assert [d35.xp_award(level, cr) for cr in range(1, 11)] == row


def test_build_multiclass_character():
    b = d35.build("swordsage 3, fighter 1",
                  dict(str=16, dex=20, con=10, int=12, wis=14, cha=8))
    assert b["bab"] == 3 and b["skill_points"] == 45 and b["max_ranks"] == 7
    assert b["saves"] == {"fort": 3, "ref": 8, "will": 5}
    assert (b["xp_for_level"], b["xp_for_next"]) == (6000, 10000)


def test_build_iteratives_custom_class_and_unknown_class():
    assert d35.build("fighter 11", {})["attacks"] == [11, 6, 1]
    assert d35.build("fighter 20", {})["attacks"] == [20, 15, 10, 5]
    assert d35.build("scout:d8:3/4:r:8 4", {})["saves"] == {"fort": 1, "ref": 4, "will": 1}
    # split levels of one class are one class
    assert d35.build("fighter 1, rogue 1, fighter 1", {})["saves"]["fort"] == 3
    with pytest.raises(ValueError):
        d35.build("scout 4", {})


def test_armor_class_touch_flat_footed_and_stacking():
    assert d35.armor_class([("armor", 4), ("dex", 5), ("wis", 2)]) == {
        "ac": 21, "touch": 17, "flat_footed": 16}
    assert d35.armor_class([("deflection", 1), ("deflection", 2), ("dodge", 1), ("dodge", 1)])["ac"] == 14
    assert d35.armor_class([("dex", -1)])["flat_footed"] == 9


@pytest.mark.parametrize("bad", ["", "banana", "1d", "2d6+", "1d0", "3 4d6x"])
def test_bad_dice_are_refused(bad):
    with pytest.raises(ValueError):
        d35.roll(bad)


# --- negative HP ----------------------------------------------------------------

def test_hp_states():
    neg = {"model": "negative-hp", "dead_at": -10}
    assert [hp_state(h, neg) for h in (1, 0, -1, -9, -10)] == ["ok", "disabled", "dying", "dying", "dead"]
    assert [hp_state(h) for h in (1, 0)] == ["ok", "dying"]
    assert classify_harm(5, 30, 8, neg) == {"new_hp": -3, "outcome": "dying"}
    assert classify_harm(5, 30, 99, neg) == {"new_hp": -10, "outcome": "dead"}


@pytest.fixture
def world35(dcc_world):
    active = (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    p = Path(dcc_world) / "campaigns" / active / "ruleset.json"
    rs = json.loads(p.read_text())
    rs.update(kit="dnd35", progression={"model": "xp-levels"},
              house_rules={"notes": ["Celerity is banned"], "power_attack_two_handed": 1.5})
    rs.pop("lethality", None)
    p.write_text(json.dumps(rs))
    return dcc_world


def test_player_goes_below_zero_and_heals_back(world35):
    pm = PlayerManager(world35)
    name = pm._load_character()["name"]
    hp = pm._load_character()["hp"]["current"]
    assert pm.modify_hp(name, -hp)["status"] == "disabled"
    r = pm.modify_hp(name, -4)
    assert (r["current_hp"], r["status"], r["unconscious"]) == (-4, "dying", True)
    assert pm.modify_hp(name, 5)["status"] == "alive"
    r = pm.modify_hp(name, -500)
    assert r["current_hp"] == -10 and r["status"] == "dying"   # `kill` records the death


def test_enemy_and_party_member_go_below_zero(world35, capsys):
    cm = CombatManager(world35)
    cm.start()
    cm.add_combatant("Orc", 5)
    assert cm.modify_hp("Orc", -8)["hp_current"] == -3
    assert "💀 Orc [dying, -3]" in cm.header()
    cm.modify_hp("Orc", -50)
    assert cm.header().endswith("💀 Orc")

    nm = NPCManager(world35)
    nm.create_npc("Test Ally", "a test ally", "friendly")
    nm.promote_to_party_member("Test Ally")
    assert nm.update_npc_hp("Test Ally", -13)
    assert nm.get_party_members()["Test Ally"]["character_sheet"]["hp"]["current"] == -3
    assert "(dying)" in capsys.readouterr().out


def test_other_kits_still_stop_at_zero(dcc_world):
    pm = PlayerManager(dcc_world)
    r = pm.modify_hp(pm._load_character()["name"], -999)
    assert (r["current_hp"], r["status"], r["unconscious"]) == (0, "dying", True)
    cm = CombatManager(dcc_world)
    cm.start()
    cm.add_combatant("Orc", 5)
    assert cm.modify_hp("Orc", -8)["hp_current"] == 0 and "💀" in cm.header()


# --- kit wiring -----------------------------------------------------------------

def test_kit_supplies_xp_table_and_ruleset_wins(world35):
    assert PlayerManager(world35)._xp_thresholds()[:5] == [0, 1000, 3000, 6000, 10000]
    kit = WorldKit(world35)
    kit.ruleset["lethality"] = {"model": "gritty"}
    assert kit.lethality() == {"model": "gritty"} and kit.hp_floor() == 0


def test_context_routes_to_the_skill_and_prints_house_rules(world35, dcc_world):
    ctx = SessionManager(world35).get_full_context()
    assert "gm-dnd35" in ctx
    assert "house rule: Celerity is banned" in ctx
    assert "house rule: power attack two handed = 1.5" in ctx


def test_custom_kit_context_has_no_edition_line(dcc_world):
    assert "gm-dnd35" not in SessionManager(dcc_world).get_full_context()


def test_draft_ruleset_brings_the_six_abilities():
    from lib.book_bible import draft_ruleset_from_bible
    rs = draft_ruleset_from_bible({"name": "X"}, kit="dnd35")
    assert rs["stat_schema"]["attributes"] == ["str", "dex", "con", "int", "wis", "cha"]
    assert "spell-caster" in rs["active_agents"]
    assert draft_ruleset_from_bible({"name": "X"})["stat_schema"]["attributes"] == []


def test_every_edition_rules_skill_exists():
    from lib.editions import EDITIONS
    for preset in EDITIONS.values():
        if "rules_skill" in preset:
            assert (ROOT / ".claude" / "skills" / preset["rules_skill"] / "SKILL.md").exists()


SHEET = {"name": "Hero", "level": 4, "class": "Swordsage 3 / Fighter 1", "stats": {"str": 16},
         "hp": 26, "ac": 21, "ac_touch": 17, "ac_flat_footed": 16, "bab": 3, "initiative": 6,
         "saves": {"fort": 4, "ref": 9, "will": 6}}


def _save_json(world, sheet):
    r = subprocess.run(["bash", str(ROOT / "tools" / "gm-player.sh"), "save-json", json.dumps(sheet)],
                       capture_output=True, text=True,
                       env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})
    assert r.returncode == 0, r.stdout + r.stderr
    active = (Path(world) / "active-campaign.txt").read_text().strip()
    return json.loads((Path(world) / "campaigns" / active / "character.json").read_text())


def test_new_sheet_keeps_the_35_numbers(world35):
    saved = _save_json(world35, SHEET)
    for field in ("ac_touch", "ac_flat_footed", "bab", "initiative", "saves"):
        assert saved[field] == SHEET[field]
    # a level-4 hero has at least 6,000 XP
    assert saved["xp"] == {"current": 6000, "next_level": 10000}
    # and they survive an ordinary load + save
    PlayerManager(world35).modify_hp("Hero", -1)
    again = PlayerManager(world35)._load_character()
    assert (again["ac_touch"], again["bab"]) == (17, 3)


def test_new_sheet_keeps_authored_xp_and_spells(world35):
    saved = _save_json(world35, {**SHEET, "xp": 7500, "caster_level": 4, "spells": {"slots": {"1": 4}}})
    assert saved["xp"] == {"current": 7500, "next_level": 10000} and saved["caster_level"] == 4
    assert saved["spells"] == {"slots": {"1": {"max": 4, "left": 4}}}
    assert _save_json(world35, {**SHEET, "level": 1})["xp"] == {"current": 0, "next_level": 1000}


def test_other_kits_save_the_same_sheet_as_before(dcc_world):
    saved = _save_json(dcc_world, SHEET)
    assert "ac_touch" not in saved and saved["xp"]["next_level"] == 300
