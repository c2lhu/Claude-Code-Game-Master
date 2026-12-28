"""Companions stay in sight: what they can do, what they want, and who is missing from a fight."""

import json
from pathlib import Path

import pytest

from lib.character_schema import can_do, first_name
from lib.combat_manager import CombatManager
from lib.session_manager import SessionManager

CLERIC = {"class": "Cleric", "level": 1, "hp": {"current": 5, "max": 8}, "ac": 4,
          "features": ["Alignment CG", "Infravision 60 ft", "Turn undead", "Memorized: cure light wounds x2"],
          "equipment": ["Warhammer (1d4+1)", "Chain mail"], "nonweapon_proficiencies": {"Healing": 14}}


@pytest.fixture
def party(dcc_world):
    camp = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    (camp / "npcs.json").write_text(json.dumps({
        "Sir Cedric Ashby": {"is_party_member": True, "goal": "Protect the village", "character_sheet": CLERIC},
        "Brunna Stonevein": {"is_party_member": True, "character_sheet": CLERIC},
        "Old Tom": {"is_party_member": True, "status": "dead", "goal": "x", "character_sheet": CLERIC},
        "Innkeeper": {"character_sheet": CLERIC}}))
    return dcc_world


def test_can_do_keeps_choices_and_drops_the_rest():
    assert can_do(CLERIC) == "Turn undead; Memorized: cure light wounds x2; Warhammer (1d4+1); Healing 14"
    assert can_do({}) == "" and can_do(CLERIC, 20).endswith("…")
    assert first_name("Sir Cedric Ashby") == "cedric" and first_name("Lady") == "lady"


def test_context_shows_abilities_and_who_has_no_goal(party):
    ctx = SessionManager(party).get_full_context()
    assert "Can: Turn undead; Memorized" in ctx
    block = ctx.split("COMPANIONS WITH NO GOAL")[1].split("\n")[1]
    assert block == "Brunna Stonevein"


def test_tracker_names_the_missing_and_finds_a_titled_hero(party):
    cm = CombatManager(party)
    cm.start()
    cm.add_combatant("Zombie", 9)
    cm.add_combatant("Cedric", 99, side="party")
    first, *rest = cm.header(full=True).split("\n")
    assert "NOT IN THIS FIGHT" in first and "Brunna Stonevein" in first
    assert "Cedric" not in first and "Old Tom" not in first and "Innkeeper" not in first
    assert any("Cedric: 5/8 HP" in line for line in rest)          # hit points from his sheet
    assert any("can: Turn undead" in line for line in rest)
    assert "can:" not in cm.header()
