"""Spell slots and prepared spells: spent once each, never overspent, back only after a rest."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import d35, spells, srd35
from lib.combat_manager import CombatManager
from lib.player_manager import PlayerManager
from lib.session_manager import SessionManager
from lib.ui_state import hero_state

ROOT = Path(__file__).resolve().parent.parent


def wizard():
    sheet = {"name": "Mira"}
    spells.set_spells(sheet, {"prepared": {"1": "Magic Missile x2, Shield", "3rd": ["Fireball x2", "Haste"]}})
    return sheet


def sorcerer():
    sheet = {"name": "Vex"}
    spells.set_spells(sheet, {"slots": {"0": 6, "1": 1, "2": 2}, "known": {"1": "Magic Missile, Shield", "2": "Web"}})
    return sheet


def test_a_spell_prepared_twice_is_cast_twice_and_no_more():
    s = wizard()
    assert "1/2" in spells.cast(s, "fireball") and "0/2" in spells.cast(s, "Fireball")
    before = json.dumps(s)
    with pytest.raises(ValueError, match="spent"):
        spells.cast(s, "Fireball")
    with pytest.raises(ValueError, match="not prepared"):
        spells.cast(s, "Fly")
    assert json.dumps(s) == before
    assert "[spent: Fireball x2]" in spells.summary(s)
    assert "1/2" in spells.restore(s, "Fireball")
    assert spells.rest(s) and not spells.rest(s) and "Fireball x2" in spells.summary(s)


def test_spontaneous_cure_gives_up_a_prepared_spell():
    s = {}
    spells.set_spells(s, {"prepared": {"3": "Prayer"}})
    assert "in place of Prayer" in spells.cast(s, "Cure Serious Wounds", instead_of="Prayer")
    with pytest.raises(ValueError):
        spells.cast(s, "Cure Serious Wounds", instead_of="Prayer")


def test_domain_spells_answer_to_their_name_but_are_never_given_up():
    s = {}
    spells.set_spells(s, {"prepared": {"1": "Bless, Bless (domain)"}})
    spells.cast(s, "Cure Light Wounds", instead_of="Bless")
    with pytest.raises(ValueError):
        spells.cast(s, "Cure Light Wounds", instead_of="Bless")
    assert "(domain) left: 0/1" in spells.cast(s, "Bless")


def test_slots_run_out_and_a_higher_one_can_serve():
    s = sorcerer()
    spells.cast(s, "Shield")
    with pytest.raises(ValueError, match="no 1st-level slot left; still open: 2nd"):
        spells.cast(s, "Magic Missile")
    assert "2nd slot; left: 1/2" in spells.cast(s, "Magic Missile", level=2)
    with pytest.raises(ValueError, match="too low"):
        spells.cast(s, "Web", level=1)
    with pytest.raises(ValueError, match="not among the spells known"):
        spells.cast(s, "Fireball", level=2)
    assert "1st slot back (1/1)" in spells.restore(s, "Shield")


def test_set_replaces_only_the_levels_it_names():
    s = wizard()
    spells.cast(s, "Haste")
    spells.set_spells(s, {"prepared": {"1": "Shield"}, "slots": {"2": 3}})
    assert spells.summary(s) == "Slots left: 2nd 3/3. Prepared: 1st: Shield; 3rd: Fireball x2 [spent: Haste]"


@pytest.mark.parametrize("bad", [
    [], {}, {"slots": 5}, {"slots": {"12": 1}}, {"slots": {"1": -2}}, {"slots": {"1": {"max": 4, "left": 5}}},
    {"slots": {"1": "4"}}, {"slot": {"1": 4}}, {"prepared": {"1": [""]}}])
def test_bad_spells_are_refused(bad):
    with pytest.raises(ValueError):
        spells.set_spells({}, bad)


# --- a fight does not give spells back ---------------------------------------------

@pytest.fixture
def camp(dcc_world):
    folder = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    rs = json.loads((folder / "ruleset.json").read_text())
    rs.update(kit="dnd35", progression={"model": "xp-levels"})
    rs.pop("lethality", None)
    (folder / "ruleset.json").write_text(json.dumps(rs))
    pc = {**wizard(), "level": 5, "hp": {"current": 18, "max": 18}, "ac": 14, "ac_touch": 13, "ac_flat_footed": 12,
          "saves": {"fort": 1, "ref": 3, "will": 4}, "features": ["Prepared: Fly x2"], "conditions": []}
    (folder / "character.json").write_text(json.dumps(pc))
    (folder / "npcs.json").write_text(json.dumps({"Sir Bram Vane": {"is_party_member": True, "goal": "x", "character_sheet": {
        "class": "Swordsage 5", "level": 5, "hp": {"current": 30, "max": 30}, "ac": 18,
        "features": ["Readied (2): Sudden Leap, Emerald Razor"], "conditions": ["Expended: Sudden Leap"]}}}))
    return dcc_world, lambda name: json.loads((folder / name).read_text())


def _tool(world, script, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / script), *args], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


def test_end_of_fight_recovers_maneuvers_but_not_spells(camp):
    world, read = camp
    pm = PlayerManager(world)
    for _ in range(3):                                     # prepared twice: the third is refused
        pm.modify_condition("Mira", "add", "Expended: Fly")
    assert read("character.json")["conditions"] == ["Expended: Fly"] * 2
    cm = CombatManager(world)
    cm.start()
    cm.add_combatant("Orc", 5)
    assert cm.end()["recovered"] == ["Expended: Sudden Leap"]
    assert read("character.json")["conditions"] == ["Expended: Fly"] * 2


def test_unlisted_expended_belongs_to_whoever_has_only_that_kind():
    assert spells.is_spell({"features": ["Spell slots: 1st 6/6"]}, "Expended: Shocking Grasp")
    assert not spells.is_spell({"class": "Warblade"}, "Expended: Steel Wind")
    both = {"features": ["Readied: Steel Wind", "Prepared: Shield"]}
    assert spells.is_spell(both, "Expended: Shield") and not spells.is_spell(both, "Expended: Steel Wind")


def test_command_line_for_hero_and_companion(camp):
    world, read = camp
    assert "1/2" in _tool(world, "gm-spells.sh", "cast", "Mira", "Fireball").stdout
    assert _tool(world, "gm-spells.sh", "set", "Bram", '{"slots": {"1": 2}}').returncode == 0
    assert _tool(world, "gm-spells.sh", "cast", "Bram", "Shield", "--level", "1").returncode == 0
    r = _tool(world, "gm-spells.sh", "cast", "Mira", "Wish")
    assert r.returncode == 1 and "not prepared" in r.stderr
    assert read("npcs.json")["Sir Bram Vane"]["character_sheet"]["spells"]["slots"]["1"] == {"max": 2, "left": 1}
    context = SessionManager(world).get_full_context()
    assert "Spells: Prepared: 1st: Magic Missile x2, Shield; 3rd: Fireball, Haste [spent: Fireball]" in context
    assert "Spells: Slots left: 1st 1/2" in context
    assert _tool(world, "gm-spells.sh", "rest", "--all").returncode == 0
    assert "spent" not in spells.summary(read("character.json"))
    assert read("npcs.json")["Sir Bram Vane"]["character_sheet"]["conditions"] == []
    assert _tool(world, "gm-spells.sh", "cast", "Nobody", "Wish").returncode == 1


def test_panel_shows_each_copy():
    s = wizard()
    spells.cast(s, "Fireball")
    ready = [r for r in hero_state({**s, "hp": 5})["ready"] if r["name"] == "Fireball"]
    assert [r["spent"] for r in ready] == [False, True]
    old = hero_state({"hp": 5, "features": ["Prepared: Fly x2"], "conditions": ["Expended: Fly"]})
    assert [r["spent"] for r in old["ready"]] == [True, False]


# --- touch attacks and saves keep the enemy's numbers hidden --------------------------

def test_touch_and_flat_footed_ac(camp):
    cm = CombatManager(camp[0])
    cm.start()
    cm.add_combatant("Ogre", 29, ac=16, stats="greatclub +8, 2d8+7; F+6 R+0 W+1; touch 8 flat 16")
    cm.add_combatant("Wisp", 9, ac=20)
    cm.add_combatant("Mira", 18, side="party")
    assert [cm.armor_class("Ogre", *a) for a in ((), (True,), (False, True), (True, True))] == [16, 8, 16, 8]
    with pytest.raises(ValueError, match="gm-combat.sh ac"):
        cm.armor_class("Wisp", touch=True)
    cm.set_ac("Wisp", touch=18)
    assert cm.armor_class("Wisp", touch=True) == 18
    for effect in ("Mage Armor (+4 AC)", "Shield of Faith (+2 AC)", "Haste (+1 AC)"):
        PlayerManager(camp[0]).modify_condition("Mira", "add", effect)
    assert [cm.armor_class("Mira", *a) for a in ((), (True,), (False, True))] == [21, 16, 18]
    assert cm.save_bonus("Ogre", "fort") == (6, True) and cm.save_bonus("Mira", "will") == (4, False)


def test_rays_and_saves_print_no_enemy_number(camp):
    world, _ = camp
    _tool(world, "gm-combat.sh", "add-enemy", "Ogre", "29", "--ac", "37", "--touch", "38", "--stats", "F+76 R+77 W+78")
    r = _tool(world, "gm-d35.sh", "attack", "--bonus", "+4", "--vs", "Ogre", "--touch", "--dmg", "4d6")
    assert r.returncode == 0 and "38" not in r.stdout and "at Ogre" in r.stdout
    r = _tool(world, "gm-d35.sh", "save", "Ogre", "Thug:+2", "--type", "ref", "--dc", "17", "--half", "20")
    ogre, thug = r.stdout.splitlines()
    assert "77" not in ogre and "Ogre: ✓ saves → 10" in ogre or "✗ fails → 20" in ogre
    assert "+2 =" in thug


# --- spells per day ---------------------------------------------------------------------

def test_bonus_slots_match_the_printed_table():
    assert [d35.bonus_slots(n, 4) for n in range(6)] == [0, 1, 1, 1, 1, 0]
    assert [d35.bonus_slots(n, 9) for n in range(1, 10)] == [3, 2, 2, 2, 2, 1, 1, 1, 1]


SRD_CLERIC = "Save Special Spells per Day\n0 1st 2nd 3rd\n4th +3 +4 +1 +4 5 3+1 2+1 —\n5th +3 +4 +1 +4 5 3+1 2+1 1+1"
OTHER = "Level BAB Fort Ref Will Special 1st 2nd 3rd 4th\n4th +4 +1 +1 +4 0 — — —\n20th +20/+15 +6 +6 +12 Aura 3/day 3 3 3"


def test_spells_per_day_from_a_class_table():
    assert d35.spells_per_day(SRD_CLERIC, 5, 16) == {0: (5, 0), 1: (4, 1), 2: (3, 1), 3: (2, 1)}
    assert d35.spells_per_day(SRD_CLERIC, 5, 12) == {0: (5, 0), 1: (4, 1), 2: (2, 1)}   # Wis 13 needed for 3rd
    assert d35.spells_per_day(OTHER, 4, 14) == {1: (1, 0)} and d35.spells_per_day(OTHER, 4, 10) == {}
    with pytest.raises(ValueError, match="damaged"):
        d35.spells_per_day(OTHER, 20, 14)
    with pytest.raises(ValueError, match="no spells-per-day"):
        d35.spells_per_day("Level Special\n1st +1 Bonus feat", 1, 14)


# --- lookup --------------------------------------------------------------------------------

def test_a_spell_beats_a_power_and_a_class_beats_a_feat_of_the_same_name():
    entry = lambda title, page, text: (srd35.key(title), title, srd35.SRD + page, f"<p>{text}</p>" + "<p>filler text</p>" * 9)
    entries = [entry("Insanity", "psionicPowersGtoP.html#insanity", "Level: Psion 7"),
               entry("Insanity", "spellsHtoL.html#insanity", "Level: Sor/Wiz 7"),
               entry("Psionic Fist", "psionicFeats.html", "Benefit: more damage"),
               entry("Psionic Fist", "psionicFist.html", "Hit Die: d6.")]
    assert "spellsHtoL" in srd35.find(entries, "insanity")[0][2]
    assert "psionicFist.html" in srd35.find(entries, "psionic fist")[0][2]


def test_a_class_named_like_a_monster_is_shown_first(monkeypatch, capsys):
    monkeypatch.setattr(srd35, "load", lambda: [])
    monkeypatch.setattr(srd35, "class_page", lambda n: [("url", "Hit die d6")])
    monkeypatch.setattr(srd35, "creature", lambda n: [("url", "Small Magical Beast")])
    monkeypatch.setattr("sys.argv", ["x", "beguiler", "class:beguiler"])
    assert not srd35.main()
    out = capsys.readouterr().out
    assert out.index("the class") < out.index("Magical Beast") and out.count("Magical Beast") == 1
