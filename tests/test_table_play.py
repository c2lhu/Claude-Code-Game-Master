"""Lessons of a real evening at the table (AD&D 2e): what the GM had to improvise around."""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from lib.combat_manager import CombatManager
from lib.npc_manager import NPCManager
from lib.player_manager import PlayerManager
from lib.session_manager import SessionManager

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(params=["adnd2e", "dnd35"])
def table(dcc_world, request):
    folder = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    rs = json.loads((folder / "ruleset.json").read_text())
    rs.update(kit=request.param, progression={"model": "xp-levels"})
    rs.pop("lethality", None)
    (folder / "ruleset.json").write_text(json.dumps(rs))
    (folder / "character.json").write_text(json.dumps({
        "name": "Lyra Venn", "class": "Thief 1", "level": 1, "xp": 0, "hp": {"current": 6, "max": 6}, "ac": 4,
        "conditions": [], "equipment": ["13 arrows", "3 arrows +1 (THAC0 15)", "Short bow (1d6)"]}))
    (folder / "npcs.json").write_text(json.dumps({
        "Sir Cedric Ashby": {"is_party_member": True, "goal": "x", "character_sheet": {
            "class": "Paladin 1", "level": 1, "xp": 0, "hp": {"current": 10, "max": 10}, "ac": 4, "conditions": []}},
        "Gremin": {"description": "constable"}}))
    cm = CombatManager(dcc_world)
    cm.start()
    for name in ("Zombie 1", "Zombie 2"):
        cm.add_combatant(name, 8, ac=8)
    for name, hp, most in (("Lyra", 6, None), ("Cedric", 10, None), ("Gremin", 9, 15)):
        cm.add_combatant(name, hp, ac=4, side="party", most=most)
    return request.param, dcc_world, lambda name: json.loads((folder / name).read_text())


def tool(world, script, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / script), *args], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


def test_damage_goes_where_the_hit_points_are(table):
    _, world, read = table
    cm = CombatManager(world)
    assert cm.hurt("Zombie 1", 5) == "Zombie 1: [Bloodied]" and cm.hurt("Zombie 2", 0) == "Zombie 2: [Healthy]"
    assert cm.hurt("Lyra", 2) == "Lyra: 4/6 HP" and read("character.json")["hp"]["current"] == 4
    assert cm.hurt("Cedric", 3) == "Cedric: 7/10 HP"
    assert read("npcs.json")["Sir Cedric Ashby"]["character_sheet"]["hp"]["current"] == 7
    assert cm.hurt("Gremin", 4) == "Gremin: 5/15 HP"
    assert read("character.json")["hp"]["current"] == 4


def test_attacks_pass_on_to_the_next_one_standing(table):
    kit, world, _ = table
    script, bonus = ("gm-adnd2e.sh", ["--thac0", "-80", "--attacks", "3"]) if kit == "adnd2e" else \
        ("gm-d35.sh", ["--bonus", "+90/+90/+90", "--crit", "20/x1"])
    r = tool(world, script, "attack", *bonus, "--vs", "Zombie 1, Zombie 2", "--dmg", "90", "--apply")
    assert r.returncode == 0, r.stderr
    cm = CombatManager(world)
    down = [n for n in ("Zombie 1", "Zombie 2") if cm.standing(n) is None]
    assert len(down) == min(2, r.stdout.count("✓")) and "AC" not in r.stdout
    for name in ("Zombie 1", "Zombie 2"):
        cm.hurt(name, 90)
    r = tool(world, script, "attack", *bonus, "--vs", "Zombie 1, Zombie 2", "--dmg", "1", "--apply")
    assert "already down, no roll" in r.stdout and "🎲" not in r.stdout
    assert tool(world, script, "attack", *bonus, "--vs", "Nobody", "--dmg", "1", "--apply").returncode == 1


def test_the_rolled_order_is_the_order_on_the_screen(table):
    kit, world, _ = table
    if kit != "adnd2e":
        pytest.skip("rolled once a fight in 3.5")
    r = tool(world, "gm-adnd2e.sh", "init", "Lyra:3", "Cedric:5", "Gremin:5")
    rolled = {m[0]: int(m[1]) for m in re.findall(r"\d+\. (\w+): .* = (\d+)", r.stdout)}
    data = CombatManager(world)._load()
    assert {c["name"]: c["initiative"] for c in data["combatants"] if c["name"] in rolled} == rolled
    names = [c["name"] for c in data["combatants"]]
    assert set(names[:3]) == set(rolled) and names[3:] == ["Zombie 1", "Zombie 2"] and data["turn_index"] == 0


def test_a_fight_remembers_allies_without_a_sheet(table):
    _, world, _ = table
    cm = CombatManager(world)
    cm.hurt("Gremin", 4)
    assert cm.end()["allies"] == ["Gremin 5/15"]


def test_effects_in_rounds_count_down_in_both_editions(table):
    _, world, read = table
    PlayerManager(world).modify_condition("Lyra", "add", "Bless (+1 to hit, 2 rounds)")
    cm = CombatManager(world)
    cm.next_round()
    assert read("character.json")["conditions"] == ["Bless (+1 to hit, 1 rounds)"]
    cm.next_round()
    assert read("character.json")["conditions"] == [] and cm.ran_out


def test_a_companion_dies_once_and_can_be_raised(table):
    _, world, read = table
    assert tool(world, "gm-npc.sh", "kill", "Sir Cedric Ashby", "--cause", "a spear").returncode == 0
    npc = read("npcs.json")["Sir Cedric Ashby"]
    assert npc["status"] == "dead" and npc["character_sheet"]["hp"]["current"] == -10
    assert "a spear" in npc["events"][-1]["event"]
    PlayerManager(world).award_party_xp("Lyra Venn", 50)
    assert read("npcs.json")["Sir Cedric Ashby"]["character_sheet"]["xp"] == 0
    cm = CombatManager(world)
    cm.end(); cm.start(); cm.add_combatant("Orc", 5)
    assert "Cedric" not in cm.header()
    nm = NPCManager(world)
    assert nm.revive_npc("Sir Cedric Ashby") and not nm.revive_npc("Sir Cedric Ashby")
    assert "Cedric" in cm.header()


def test_a_wrong_event_is_replaced(table):
    _, world, read = table
    nm = NPCManager(world)
    nm.update_npc("Gremin", "Failed for the fifth time")
    assert nm.fix_event("Gremin", "fifth", "Failed for the fourth time") and not nm.fix_event("Gremin", "sixth", "x")
    assert read("npcs.json")["Gremin"]["events"][-1]["event"] == "Failed for the fourth time"


def test_arrows_are_counted_and_not_confused(table):
    _, world, read = table
    pm = PlayerManager(world)
    r = tool(world, "gm-player.sh", "inventory", "Lyra Venn", "use", "2 arrows")
    assert r.returncode == 0 and "left 11" in r.stdout
    assert not pm.modify_inventory("Lyra Venn", "use", "12 arrows")["success"]
    assert pm.modify_inventory("Lyra Venn", "use", "3 arrows +1")["left"] == 0
    assert read("character.json")["equipment"] == ["11 arrows", "Short bow (1d6)"]
    assert not pm.modify_inventory("Lyra Venn", "remove", "1 arrows")["success"]          # not 'some of 11 arrows'
    assert pm.modify_inventory("Lyra Venn", "remove", "short bow")["success"]


def test_a_place_with_weather_in_its_name_is_the_same_place(table, capsys):
    _, world, read = table
    sm = SessionManager(world)
    sm.move_party("Full Moon Inn")
    sm.move_party("Church")
    count = len(read("locations.json"))
    assert sm.move_party("Full Moon Inn, dusk, in the storm")["current_location"] == "Full Moon Inn"
    assert len(read("locations.json")) == count and "gm-time.sh" in capsys.readouterr().out
    assert sm.move_party("Duncan's room, Full Moon Inn")["current_location"] == "Duncan's room, Full Moon Inn"


# --- from the evenings of a 3.5 campaign --------------------------------------------------------

def test_stoneskin_counts_itself(table):
    kit, world, read = table
    if kit != "dnd35":
        pytest.skip("3.5")
    pm, cm = PlayerManager(world), CombatManager(world)
    pm.modify_condition("Lyra", "add", "Stoneskin (DR 10/adamantine, 15 left)")
    assert cm.reduce_by_effects("Lyra", 12) == (2, "10 absorbed, 5 left")
    assert read("character.json")["conditions"] == ["Stoneskin (DR 10/adamantine, 5 left)"]
    assert cm.reduce_by_effects("Lyra", 12) == (7, "5 absorbed, and Stoneskin is used up")
    assert read("character.json")["conditions"] == [] and cm.reduce_by_effects("Lyra", 12) == (12, "")
    for text in ("Stoneskin (DR 10/adamantine, 80 pts, 80 min)", "Stoneskin (DR 10/adamantine, absorbs up to 80)"):
        pm.modify_condition("Lyra", "add", text)
        assert cm.reduce_by_effects("Lyra", 3) == (0, "3 absorbed, 77 left")
    r = tool(world, "gm-d35.sh", "attack", "--bonus", "+90", "--vs", "Lyra", "--dmg", "11", "--crit", "20/x1", "--apply")
    assert "natural 1" in r.stdout or "10 absorbed" in r.stdout and "5/6 HP" in r.stdout


def test_a_spell_on_several_enemies(table):
    kit, world, _ = table
    if kit != "dnd35":
        pytest.skip("3.5")
    cm = CombatManager(world)
    for name, stats in (("Visage", "F+2 R-90 W+7; SR 90"), ("Imp", "F+2 R-90 W+7; resist fire 5"), ("Salamander", "F+1 R-90 W+1; immune to fire"),
                        ("Ghoul", "F+1 R-90 W+1")):
        cm.add_combatant(name, 40, stats=stats)
    r = tool(world, "gm-d35.sh", "save", "Visage", "Imp", "Salamander", "Ghoul", "--type", "ref", "--dc", "17", "--half", "2d1+18",
             "--cl", "14", "--energy", "fire", "--apply")
    assert r.returncode == 0, r.stderr
    dice, visage, imp, salamander, ghoul = r.stdout.splitlines()
    assert dice.endswith("= 20") and "spell resistance holds" in visage and "90" not in visage
    assert "→ 0 · Salamander: [Healthy]" in salamander
    assert "→ 15" in imp or "→ 5" in imp          # 5 on a natural 20
    assert "→ 20 · Ghoul: [Wounded]" in ghoul or "→ 10" in ghoul


def test_a_natural_1_on_a_check_is_only_a_number(table):
    import random
    from lib import dice
    kit, world, _ = table
    if kit != "dnd35":
        pytest.skip("3.5")
    os.environ["GM_WORLD_STATE_BASE"] = str(world)
    try:
        one = {"natural_1": True, "rolls": [1]}
        assert dice.plain_check("Hide", one) and dice.plain_check("Gather Information", one)
        assert not dice.plain_check("Fort save", one) and not dice.plain_check("", one) and not dice.plain_check("Attack", one)
    finally:
        del os.environ["GM_WORLD_STATE_BASE"]


def test_part_of_a_name_finds_the_npc(table):
    _, world, _ = table
    nm = NPCManager(world)
    nm.create_npc("Constable Nachen Jon", "x", "friendly")
    nm.create_npc("Constable Bree", "x", "friendly")
    assert nm.full_name("Nachen Jon") == "Constable Nachen Jon" and nm.full_name("nachen") == "Constable Nachen Jon"
    assert nm.full_name("Constable") == "Constable" and nm.full_name("Nobody") == "Nobody"
    assert tool(world, "gm-npc.sh", "update", "Nachen Jon", "Heard the truth").returncode == 0
