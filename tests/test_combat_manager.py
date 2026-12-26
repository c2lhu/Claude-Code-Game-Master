"""Tests for combat-state-persistence: resumable, truthful combat state."""

from lib.combat_manager import CombatManager


def test_start_and_add_enemy(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    c = m.add_combatant("Orc Warrior", hp=22, ac=17, initiative=12)
    assert c["hp_current"] == 22 and c["hp_max"] == 22 and c["ac"] == 17
    assert m.is_active()


def test_hp_survives_a_simulated_resume(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant("Orc Warrior", hp=22, ac=17)
    m.modify_hp("Orc Warrior", -5)
    # New manager instance = fresh load from disk (simulates resume/compaction).
    resumed = CombatManager(dcc_world)
    c = resumed._find(resumed._load(), "Orc Warrior")
    assert c["hp_current"] == 17, "enemy HP must persist across a reload"


def test_hp_clamps_and_marks_dead(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant("Goblin", hp=7, ac=12)
    c = m.modify_hp("Goblin", -100)
    assert c["hp_current"] == 0
    assert "Goblin" in m.end()["defeated"]


def test_conditions_and_turns(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant("A", hp=10, initiative=20)
    m.add_combatant("B", hp=10, initiative=5)
    m.set_condition("A", "add", "prone")
    assert "prone" in m._find(m._load(), "A")["conditions"]
    # A has higher initiative -> first; next-turn moves to B; another wraps to round 2.
    m.next_turn()
    assert m._load()["turn_index"] == 1
    m.next_turn()
    data = m._load()
    assert data["turn_index"] == 0 and data["round"] == 2


def test_end_clears_state(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant("Orc", hp=10)
    m.end()
    assert not CombatManager(dcc_world).is_active()


def test_combat_is_optional(dcc_world):
    # Never starting combat is a valid state (narrated skirmish).
    assert CombatManager(dcc_world).is_active() is False
    assert CombatManager(dcc_world).header() == "(no active combat)"


def test_attack_line_is_shown_on_its_turn_and_in_full_status(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant("Hero", hp=20, initiative=15, side="party")
    for n in (1, 2):
        m.add_combatant(f"Orc {n}", hp=9, initiative=8, stats="falchion +4, 2d4+4")
    assert "falchion" not in m.header()                  # the hero acts now
    assert m.header(full=True).count("falchion") == 1    # same line, said once
    m.next_turn()
    assert m.header().count("falchion") == 1


def test_wrapper_adds_a_group_and_answers_briefly(dcc_world):
    import os, subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    def run(*args):
        r = subprocess.run(["bash", str(root / "tools" / "gm-combat.sh"), *args], capture_output=True,
                           text=True, env={**os.environ, "GM_WORLD_STATE_BASE": str(dcc_world)})
        assert r.returncode == 0, r.stderr
        return r.stdout
    out = run("add-enemy", "Orc", "9", "--ac", "13", "--count", "3", "--stats", "falchion +4")
    assert "Orc 1" in out and "Orc 3" in out and "{" not in out
    run("hp", "Orc 2", "-20")
    assert "Down: Orc 2" in run("end")


def test_turns_skip_the_fallen_and_the_fled(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    for name, init in (("A", 20), ("B", 15), ("C", 10), ("D", 5)):
        m.add_combatant(name, hp=5, initiative=init)
    m.modify_hp("B", -9)
    m.set_condition("C", "add", "escaped")        # the way a GM has been writing it
    m.next_turn()
    assert m._load()["turn_index"] == 3 and m._load()["round"] == 1
    m.leave("A")
    m.next_turn()
    assert m._load()["turn_index"] == 3 and m._load()["round"] == 2
    header = m.header()
    assert "💀 B" in header and "Left: A, C" in header and "> D" in header
    m.leave("D")
    m.next_turn()                                  # nobody left: no endless loop
    assert m.end()["left"] == ["A", "C", "D"]


def test_next_round_and_a_dying_hero_keeps_the_turn(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant("Orc", hp=5, initiative=9)
    m.add_combatant("Hero", hp=5, initiative=3, side="party")
    m.modify_hp("Hero", -5)
    m.next_turn()
    assert m._load()["turn_index"] == 1
    m.modify_hp("Orc", -5)
    data = m.next_round()
    assert data["round"] == 2 and data["turn_index"] == 1


def test_hero_ac_comes_from_the_sheet_with_effects(dcc_world):
    import json
    from pathlib import Path
    p = Path(dcc_world) / "campaigns" / "dungeon-crawler-carl" / "character.json"
    sheet = json.loads(p.read_text())
    sheet.update(ac=21, conditions=["Magic Circle vs Evil (+2 AC, +2 saves, 80 min)", "Charging (-2 AC)"])
    p.write_text(json.dumps(sheet))
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant(sheet["name"], hp=5, ac=10, side="party")
    m.add_combatant("Orc", hp=5, ac=13)
    assert "AC 19 (base 21), 21 vs Evil" in m.header() and "AC 13" in m.header()


def test_effect_numbers():
    from lib.game_core import effect_bonus, live_ac
    assert effect_bonus(["Aid (+1 to attack)", "Bless"], "AC") == {}
    assert effect_bonus(["Resist (+2 to saves)", "Ring (+1 saves)"], "saves") == {"": 3}
    assert live_ac(21, []) == "21" and live_ac(21, ["Shield (+4 AC)"]) == "25 (base 21)"
    assert live_ac(3, ["Prayer vs Evil (+2 AC)"], low_is_good=True) == "3, 1 vs Evil"
