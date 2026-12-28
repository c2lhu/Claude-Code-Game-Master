"""Level-ups are written in one command; fights end cleanly; heroes' HP stay on the sheet."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.character_schema import patch_sheet
from lib.combat_manager import CombatManager
from lib.player_manager import PlayerManager

ROOT = Path(__file__).resolve().parent.parent


def test_patch_merges_and_replaces_labelled_features():
    sheet = {"hp": {"current": 30, "max": 43}, "saves": {"fort": 6, "ref": 11}, "level_up_pending": True,
             "features": ["Feats: Dodge", "Readied (5): A, B", "Darkvision"]}
    changed = patch_sheet(sheet, {"hp_max": 47, "saves": {"ref": 12}, "bab": 8,
                                  "+features": ["Readied (6): A, B, C", "Skill tricks: X", "Darkvision"]})
    assert sheet["hp"] == {"current": 34, "max": 47} and sheet["saves"] == {"fort": 6, "ref": 12}
    assert sheet["features"] == ["Feats: Dodge", "Readied (6): A, B, C", "Darkvision", "Skill tricks: X"]
    assert sheet["bab"] == 8 and "level_up_pending" not in sheet and "hp_max" not in sheet
    assert changed == ["hp_max", "saves", "bab", "features"]


@pytest.mark.parametrize("bad", [{}, [], {"name": "X"}, {"hp_max": 0}, {"hp_max": "47"}])
def test_bad_patches_are_refused(bad):
    with pytest.raises(ValueError):
        patch_sheet({"hp": {"current": 1, "max": 1}}, bad)


@pytest.fixture
def camp(dcc_world):
    folder = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    def write(name, change):
        p = folder / name
        data = json.loads(p.read_text())
        data = change(data) or data
        p.write_text(json.dumps(data))
    write("ruleset.json", lambda r: r.update(kit="dnd35", progression={"model": "xp-levels"}))
    write("character.json", lambda c: c.update(name="Mira Vane", level=8, xp=35900, ac=21, hp={"current": 40, "max": 43},
          conditions=["Expended: Sudden Leap", "Charging (-2 AC)", "Stance: Island of Blades"]))
    write("npcs.json", lambda n: {"Bram": {"is_party_member": True, "character_sheet": {
          "level": 8, "class": "Cleric", "xp": 35900, "hp": {"current": 50, "max": 55}, "ac": 21,
          "conditions": ["Expended: Mountain Hammer"]}}})
    dcc_world_read = lambda name: json.loads((folder / name).read_text())
    return dcc_world, dcc_world_read


def _tool(world, script, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / script), *args], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


def test_companion_level_up_stays_pending_until_written(camp, capsys):
    world, read = camp
    PlayerManager(world).award_party_xp("Mira Vane", 200)
    assert "LEVEL UP NOT WRITTEN YET: Bram (Cleric, level 9)" in capsys.readouterr().out
    PlayerManager(world).award_party_xp("Mira Vane", 10)
    assert "NOT WRITTEN YET: Bram" in capsys.readouterr().out          # it keeps asking
    r = _tool(world, "gm-npc.sh", "sheet", "Bram", '{"hp_max": 62, "+features": ["Feats: Extend Spell"]}')
    assert r.returncode == 0, r.stdout + r.stderr
    sheet = read("npcs.json")["Bram"]["character_sheet"]
    assert sheet["hp"] == {"current": 57, "max": 62} and sheet["features"] == ["Feats: Extend Spell"]
    capsys.readouterr()
    PlayerManager(world).award_party_xp("Mira Vane", 10)
    assert "NOT WRITTEN YET: Bram" not in capsys.readouterr().out
    assert _tool(world, "gm-npc.sh", "sheet", "Bram", "{broken").returncode == 1
    assert _tool(world, "gm-player.sh", "sheet", '{"hp_max": 47}').returncode == 0
    assert read("character.json")["hp"] == {"current": 44, "max": 47}


def test_the_end_of_a_35_fight_recovers_maneuvers(camp):
    world, read = camp
    m = CombatManager(world)
    m.start()
    m.add_combatant("Orc", 5)
    assert sorted(m.end()["recovered"]) == ["Charging (-2 AC)", "Expended: Mountain Hammer", "Expended: Sudden Leap"]
    assert read("character.json")["conditions"] == ["Stance: Island of Blades"]
    assert read("npcs.json")["Bram"]["character_sheet"]["conditions"] == []


def test_other_kits_keep_their_conditions(dcc_world):
    m = CombatManager(dcc_world)
    m.start()
    m.add_combatant("Orc", 5)
    assert m.end()["recovered"] == []


def test_tracker_reads_heroes_hp_from_the_sheet_and_refuses_to_change_it(camp):
    world, _ = camp
    m = CombatManager(world)
    m.start()
    m.add_combatant("Mira", 43, side="party", initiative=20)        # first name is enough
    m.add_combatant("Orc", 9, initiative=5)
    PlayerManager(world).modify_hp("Mira Vane", -7)
    assert "Mira: 33/43 HP" in m.header()
    r = _tool(world, "gm-combat.sh", "hp", "Mira", "-7")
    assert r.returncode == 1 and "gm-player.sh hp" in r.stderr
    assert _tool(world, "gm-combat.sh", "hp", "Orc", "-2").returncode == 0


def test_straight_to_a_turn(camp):
    m = CombatManager(camp[0])
    m.start()
    for name, init in (("A", 20), ("B", 10), ("C", 5)):
        m.add_combatant(name, 5, initiative=init)
    assert (m.turn_of("c")["turn_index"], m._load()["round"]) == (2, 1)
    assert (m.turn_of("A")["turn_index"], m._load()["round"]) == (0, 2)
    assert (m.turn_of("A")["turn_index"], m._load()["round"]) == (0, 3)
    assert m.turn_of("nobody") is None


def test_minus_takes_lines_out_and_says_when_it_cannot():
    sheet = {"features": ["Lay on hands 2 HP/day", "Immune to disease"], "-features": ["left by an old version"]}
    changed = patch_sheet(sheet, {"-features": ["Lay on hands 2 HP/day"], "+features": ["Lay on hands 4 HP/day"]})
    assert sheet == {"features": ["Immune to disease", "Lay on hands 4 HP/day"]}
    assert changed == ["features"]
    with pytest.raises(ValueError, match="not in features: Flies"):
        patch_sheet(sheet, {"-features": "Flies"})


def test_plus_and_minus_work_on_any_list_and_only_on_lists():
    sheet = {"equipment": ["Rope"], "ac": 4}
    patch_sheet(sheet, {"+equipment": ["Lamp: lit", "Lamp: spare"], "-equipment": "Rope"})
    assert sheet["equipment"] == ["Lamp: lit", "Lamp: spare"]
    with pytest.raises(ValueError, match="not a list"):
        patch_sheet(sheet, {"+ac": 1})
    assert sheet == {"equipment": ["Lamp: lit", "Lamp: spare"], "ac": 4}
