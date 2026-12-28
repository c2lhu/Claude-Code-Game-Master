"""D&D 3.5 at the table: whose turn it is, what runs out, who can be healed, what a sheet lacks."""

import json
from pathlib import Path

import pytest

from lib import d35, srd35
from lib.character_schema import patch_sheet
from lib.combat_manager import CombatManager
from lib.game_core import absorb_temp_hp, count_down
from lib.npc_manager import NPCManager
from lib.player_manager import PlayerManager
from lib.session_manager import SessionManager

HERO = {"name": "Ash", "class": "Druid 5", "level": 5, "xp": 10000, "hp": {"current": 33, "max": 33}, "ac": 15,
        "ac_touch": 12, "ac_flat_footed": 13, "bab": 3, "saves": {"fort": 5, "ref": 3, "will": 7},
        "stats": {"str": 10, "dex": 14, "con": 14, "int": 10, "wis": 16, "cha": 8}, "skills": {"spot": 9},
        "spells": {"slots": {"1": {"max": 4, "left": 4}}}, "conditions": []}


@pytest.fixture
def camp(dcc_world):
    folder = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    rs = json.loads((folder / "ruleset.json").read_text())
    rs.update(kit="dnd35", progression={"model": "xp-levels"})
    rs.pop("lethality", None)
    (folder / "ruleset.json").write_text(json.dumps(rs))
    (folder / "character.json").write_text(json.dumps(HERO))
    (folder / "npcs.json").write_text("{}")
    return dcc_world, lambda name: json.loads((folder / name).read_text())


def acting(cm):
    data = cm._load()
    return data["combatants"][data["turn_index"]]["name"], data["round"]


@pytest.fixture
def fight(camp):
    cm = CombatManager(camp[0])
    cm.start()
    for name, init, side in (("Orc", 5, "enemy"), ("Ash", 20, "party"), ("Bat", 12, "enemy")):
        cm.add_combatant(name, 9, initiative=init, side=side)
    return cm


def test_reinforcements_do_not_take_the_turn(fight):
    fight.next_turn()
    fight.add_combatant("Ogre", 9, initiative=25)
    assert acting(fight) == ("Bat", 1)
    fight.next_turn(); fight.next_turn()
    assert acting(fight) == ("Ogre", 2)


def test_delaying_passes_the_turn_on(fight):
    fight.set_initiative({"Ash": 8})
    assert acting(fight) == ("Bat", 1)                    # it was Ash's turn
    fight.next_turn()
    assert acting(fight) == ("Ash", 1)
    fight.set_initiative({"Bat": 1})                       # someone else: the turn stays
    assert acting(fight) == ("Ash", 1)


def test_rounds_are_counted_on_the_bearers_turn(fight, camp):
    PlayerManager(camp[0]).modify_condition("Ash", "add", "Haste (+1 AC, 2 rounds)")
    fight.set_condition("Bat", "add", "Stunned (1 round)")
    fight.next_turn()
    assert fight.ran_out == ["Bat: Stunned (1 round)"]
    assert camp[1]("character.json")["conditions"] == ["Haste (+1 AC, 2 rounds)"]
    fight.next_turn(); fight.next_turn()
    assert camp[1]("character.json")["conditions"] == ["Haste (+1 AC, 1 rounds)"]
    fight.turn_of("Ash")                                   # straight round the table
    assert acting(fight) == ("Ash", 3) and camp[1]("character.json")["conditions"] == []


def test_next_round_from_anywhere(fight):
    for _ in range(2):
        fight.next_round()
    assert acting(fight) == ("Ash", 3)
    fight.next_turn()
    fight.next_round()
    assert acting(fight) == ("Ash", 4)


def test_only_effects_in_rounds_count_down():
    assert count_down(["Shield (+4 AC, 5 min)", "Fear (1d4 rounds)", "Slow (3 rounds)"]) == (
        ["Shield (+4 AC, 5 min)", "Fear (1d4 rounds)", "Slow (2 rounds)"], [])


def test_the_dying_are_reminded_of_their_roll(fight, camp):
    pm = PlayerManager(camp[0])
    pm.modify_hp("Ash", -36)
    assert "1d100" in fight.header()
    pm.modify_condition("Ash", "add", "Stable")
    assert "1d100" not in fight.header()


def test_temporary_hit_points_go_first(camp):
    assert absorb_temp_hp(["Aid (+1 attack, +5 temp HP)", "False Life (+9 temporary hit points)"], 7) == (
        ["Aid (+1 attack, +0 temp HP)", "False Life (+7 temporary hit points)"], 0)
    pm = PlayerManager(camp[0])
    pm.modify_condition("Ash", "add", "False Life (+9 temp HP)")
    assert pm.modify_hp("Ash", -12)["current_hp"] == 30
    assert camp[1]("character.json")["conditions"] == ["False Life (+0 temp HP)"]


def test_nobody_is_healed_back_from_minus_ten(camp, capsys):
    pm = PlayerManager(camp[0])
    pm.modify_hp("Ash", -99)
    assert not pm.modify_hp("Ash", 5)["success"] and camp[1]("character.json")["hp"]["current"] == -10
    nm = NPCManager(camp[0])
    nm.create_npc("Bram", "a guard", "friendly")
    nm.promote_to_party_member("Bram")
    assert nm.get_party_members()["Bram"]["character_sheet"]["saves"] == {"fort": 0, "ref": 0, "will": 0}
    nm.update_npc_hp("Bram", -50)
    assert not nm.update_npc_hp("Bram", 8)
    capsys.readouterr()
    pm.patch({"hp": {"current": 5}})
    pm.award_party_xp("Ash", 100)
    assert "Bram" not in capsys.readouterr().out           # the dead earn nothing


def test_one_award_brings_one_level(camp, capsys):
    r = PlayerManager(camp[0]).award_xp("Ash", 50000)
    assert (r["new_level"], r["current_xp"]) == (6, 20999)
    assert "One level at a time" in capsys.readouterr().out


def test_silver_and_copper(camp):
    pm = PlayerManager(camp[0])
    pm.modify_gold("Ash", 10)
    assert pm.modify_gold("Ash", -0.05)["current_gold"] == 9.95
    assert pm.modify_gold("Ash", 0.05)["current_gold"] == 10


def test_a_patch_cannot_break_the_sheet():
    sheet = json.loads(json.dumps(HERO))
    for bad in ({"stats": "x"}, {"ac": "plate"}, {"saves": 5}):
        with pytest.raises(ValueError):
            patch_sheet(sheet, bad)
    patch_sheet(sheet, {"hp": {"current": 99}})
    assert sheet["hp"] == {"current": 33, "max": 33}
    six = {"saves": {k: 0 for k in ("str", "dex", "con", "int", "wis", "cha")}}
    patch_sheet(six, {"saves": {"fort": 0, "will": 4}})
    assert six["saves"] == {"fort": 0, "will": 4}


def test_unfinished_sheets_are_named(camp):
    assert d35.sheet_gaps(HERO) == [] and "UNFINISHED" not in SessionManager(camp[0]).get_full_context()
    assert d35.sheet_gaps({"name": "Kira"}) == ["class"]
    assert d35.sheet_gaps({"class": "Commoner"}) == []
    gaps = d35.sheet_gaps({"class": "Fighter 2 / Wizard 1", "stats": {a: 10 for a in HERO["stats"]}})
    assert gaps == ["ability scores (all still 10)", "saves (fort, ref, will)", "base attack (bab)",
                    "touch and flat-footed AC", "skills", "spells (gm-spells.sh set)"]
    no_spells = {k: v for k, v in HERO.items() if k != "spells"}
    assert d35.sheet_gaps({**no_spells, "class": "Paladin 3"}) == [] != d35.sheet_gaps({**no_spells, "class": "Paladin 4"})


# --- lookup ---------------------------------------------------------------------------------

PAGES = {"weapons": "<p>Longsword 15 gp 1d6 1d8 19–20/x2 — 4 lb. Slashing</p><p>Crossbow, heavy 50 gp 1d8</p>",
         "abilitiesAndConditions": "<p>Stunned : drops everything held</p>",
         "magicItemsPRR": "<p>Protection : a deflection bonus</p>"}


@pytest.fixture
def srd(monkeypatch):
    monkeypatch.setattr(srd35, "fetch", lambda url, retries=2: PAGES.get(url.split("/")[-1][:-5], ""))
    entry = lambda title, page, text: (srd35.key(title), title, srd35.SRD + page, f"<p>{title}</p><p>{text}</p>" + "<p>more</p>" * 20)
    monkeypatch.setattr(srd35, "load", lambda: [
        entry("Acid Arrow", "spellsAtoB.html", "Level : Sor/Wiz 2"), entry("Cure Light Wounds", "spellsC.html", "Level : Clr 1"),
        entry("ELF", "monstersEtoF.html", "Hit Dice: 1d8"), entry("ELVES", "races.html", "+2 Dexterity"),
        entry("Poison", "spellsPtoR.html", "Level : Clr 4"), entry("POISON", "abilitiesAndConditions.html", "Fortitude save"),
        entry("RED DRAGON", "monstersDrtoDw.html", "Dragon (Fire)")])

    def ask(name, monkeypatch=monkeypatch):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        monkeypatch.setattr("sys.argv", ["x", name])
        with redirect_stdout(out):
            srd35.main()
        return out.getvalue()
    return ask


@pytest.mark.parametrize("name,found", [
    ("longsword", "19–20/x2"), ("heavy crossbow", "50 gp"), ("stunned", "drops everything"),
    ("ring of protection", "deflection"), ("Melf's Acid Arrow", "Sor/Wiz 2"),
    ("wand of cure light wounds", "750 gp x spell level"), ("adult red dragon", "Dragon (Fire)"),
    ("elf", "+2 Dexterity"), ("monster:elf", "Hit Dice"), ("poison", "Clr 4"), ("rule:poison", "Fortitude save")])
def test_things_without_a_heading_are_found(srd, name, found):
    assert found in srd(name)


# --- the same effect twice --------------------------------------------------------------------

def test_an_effect_does_not_stack_with_itself_and_is_removed_by_name(fight, camp):
    pm = PlayerManager(camp[0])
    pm.modify_condition("Ash", "add", "Haste (+1 AC, 2 rounds)")
    pm.modify_condition("Ash", "add", "Haste (+1 AC, 7 rounds)")
    assert camp[1]("character.json")["conditions"] == ["Haste (+1 AC, 7 rounds)"]
    assert pm.modify_condition("Ash", "remove", "haste")["conditions"] == []
    fight.set_condition("Bat", "add", "Slow (3 rounds)")
    fight.set_condition("Bat", "add", "slow (5 rounds)")
    assert fight.set_condition("Bat", "remove", "SLOW")["conditions"] == []
    with pytest.raises(ValueError):
        fight.set_condition("Bat", "remove", "slow")
    nm = NPCManager(camp[0])
    nm.create_npc("Bram", "a guard", "friendly")
    nm.promote_to_party_member("Bram")
    for text in ("Bless (2 rounds)", "Bless (9 rounds)"):
        nm.update_npc_condition("Bram", "add", text)
    conditions = lambda: nm.get_party_members()["Bram"]["character_sheet"]["conditions"]
    assert conditions() == ["Bless (9 rounds)"]
    nm.update_npc_condition("Bram", "remove", "bless")
    assert conditions() == []


@pytest.mark.parametrize("bad", ["0/x2", "1-20", "22", "x0"])
def test_impossible_criticals_are_refused(bad):
    with pytest.raises(ValueError):
        d35.parse_crit(bad)


@pytest.mark.parametrize("tier,cr", [("minor", 9), ("major", 11), ("legendary", 13)])
def test_spectacle_is_worth_a_share_of_an_encounter(camp, tier, cr):
    pm = PlayerManager(camp[0])
    pm.patch({"level": 11, "xp": 55000})
    assert abs(pm.award_spectacle("Ash", tier)["xp_gained"] - d35.xp_award(11, cr) / 4) <= 0.5
