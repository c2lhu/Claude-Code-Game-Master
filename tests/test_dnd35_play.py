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
    ("elf", "+2 Dexterity"), ("monster:elf", "Hit Dice"), ("poison", "Clr 4"), ("rule:poison", "Fortitude save"),
    ("cure light wounds potion", "50 gp"), ("red dragon 5", "Dragon (Fire)"), ("acid arow", "Did you mean, or look up one by one: Acid Arrow"),
    ("+1 stunned longsword", "stunned, longsword"), ("  ", "an empty name")])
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


# --- mistakes a hurried GM makes ------------------------------------------------------------------

def _tool(world, script, *args):
    import os
    import subprocess
    root = Path(__file__).resolve().parent.parent
    return subprocess.run(["bash", str(root / "tools" / script), *args], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


@pytest.fixture
def party(camp):
    nm = NPCManager(camp[0])
    nm.create_npc("Bram Vane", "a guard", "friendly")
    nm.promote_to_party_member("Bram Vane")
    CombatManager(camp[0]).add_combatant("Ogre 1", 29)
    return camp


def test_a_command_for_someone_else_never_touches_the_hero(party):
    world, read = party
    before = read("character.json")
    for args, hint in ((("gm-player.sh", "hp", "Bram Vane", "-7"), "gm-npc.sh"), (("gm-player.sh", "hp", "bram", "-7"), "gm-npc.sh"),
                       (("gm-condition.sh", "add", "Ogre 1", "Prone"), "gm-combat.sh"),
                       (("gm-player.sh", "gold", "Bramm", "+5"), "the hero is Ash")):
        r = _tool(world, *args)
        assert r.returncode == 1 and hint in r.stdout + r.stderr, args
    assert read("character.json") == before
    pm = PlayerManager(world)
    assert [pm.not_the_hero(n) for n in ("Ash", "ash", "Sir Ash", "player", "Ash of the Vale")] == [None] * 5
    assert _tool(world, "gm-player.sh", "inventory", "list").returncode == 0


def test_a_shared_family_name_is_not_enough(party):
    pm = PlayerManager(party[0])
    pm._save_character("x", {**HERO, "name": "Ash Vane"})
    assert "Bram Vane" in pm.not_the_hero("Bram") and pm.not_the_hero("Ash") is None


def test_xp_is_paid_by_the_hero_alone_and_never_a_level(party):
    world, read = party
    pm = PlayerManager(world)
    pm.award_party_xp("Ash", 600)
    companion = read("npcs.json")["Bram Vane"]["character_sheet"]["xp"]
    assert pm.award_party_xp("Ash", -500)["current_xp"] == 10100
    assert read("npcs.json")["Bram Vane"]["character_sheet"]["xp"] == companion
    assert not pm.award_party_xp("Ash", -200)["success"] and read("character.json")["xp"]["current"] == 10100


def test_a_typographic_minus_is_a_minus(party):
    world, read = party
    assert _tool(world, "gm-condition.sh", "add", "Ash", "Charging (\u22122 AC)").returncode == 0
    assert read("character.json")["conditions"] == ["Charging (-2 AC)"]
    assert _tool(world, "gm-player.sh", "hp", "Ash", "\u22123").returncode == 0 and read("character.json")["hp"]["current"] == 30
    _tool(world, "gm-combat.sh", "add-enemy", "Imp", "5", "--stats", "F+1 R\u20132 W+3")
    assert CombatManager(world).save_bonus("Imp", "ref") == (-2, True)
    assert _tool(world, "gm-d35.sh", "attack", "--bonus", "\u22121/\u22126", "--ac", "5", "--dmg", "1d6\u22121").returncode == 0


def test_names_in_any_alphabet(camp):
    from lib.validators import Validators
    good = ("Ίλια", "Μάρκος ο Γκρι", "D'arc", "Orc 2", "Éowyn")
    assert all(Validators.validate_name(n)[0] for n in good)
    assert not any(Validators.validate_name(n)[0] for n in ("", "../x", "a/b", "x;y", "a_b", "'"))
    nm = NPCManager(camp[0])
    assert nm.create_npc("Ίλια", "μάγισσα", "friendly") and nm.promote_to_party_member("Ίλια")
    assert _tool(camp[0], "gm-spells.sh", "set", "Ίλια", "slots.1=3", "known.1=ασπίδα").returncode == 0
    assert "2/3" in _tool(camp[0], "gm-spells.sh", "cast", "ίλια", "Ασπίδα").stdout


def test_improved_evasion_halves_a_failure(camp):
    r = _tool(camp[0], "gm-d35.sh", "save", "Ash:-90", "--dc", "90", "--half", "31", "--improved-evasion")
    assert "→ 15" in r.stdout or "→ 0" in r.stdout          # 0 on a natural 20


# --- lookup: old books and no connection ------------------------------------------------------------

def test_a_35_book_comes_before_a_30_one():
    found = [(f"https://dndtools.net/spells/{b}/x--1/", "") for b in ("savage-species--47", "complete-divine--56", "spell-compendium--86")]
    assert [f[0].split("/")[4] for f in sorted(found, key=srd35._edition_order)] == [
        "spell-compendium--86", "complete-divine--56", "savage-species--47"]


def test_an_unreachable_site_is_not_a_missing_rule(monkeypatch, capsys, tmp_path):
    def down(*a, **k):
        raise OSError("no network")
    monkeypatch.setattr(srd35, "CACHE", tmp_path)
    monkeypatch.setattr(srd35, "UNREACHED", [])
    monkeypatch.setattr(srd35.urllib.request, "urlopen", down)
    monkeypatch.setattr(srd35.time, "sleep", lambda s: None)
    monkeypatch.setattr(srd35, "load", lambda: [])
    monkeypatch.setattr(srd35, "line_entry", lambda *a: [])
    monkeypatch.setattr("sys.argv", ["x", "shadow hound"])
    assert srd35.main()
    out = capsys.readouterr().out
    assert "NOT REACHED" in out and "NOT FOUND" not in out


def test_one_kind_of_bonus_counts_once(camp):
    from lib.game_core import effect_bonus
    effects = ["Shield of Faith (+2 deflection AC)", "Protection from Evil vs Evil (+2 deflection AC, +2 resistance saves)",
               "Mage Armor (+4 armor AC)", "Bracers (+3 armor AC)", "Haste (+1 AC)", "Dodge (+1 dodge AC)", "Bane (-1 deflection AC)"]
    assert effect_bonus(effects, "AC") == {"": 2 + 4 + 1 + 1 - 1} and effect_bonus(effects, "saves") == {"Evil": 2}
    assert effect_bonus(["A (+1 deflection AC)", "B vs Evil (+3 deflection AC)"], "AC") == {"": 1, "Evil": 2}


def test_rounds_per_level_are_not_a_count():
    assert count_down(["Blur (20% miss, 5 rounds/level)"]) == (["Blur (20% miss, 5 rounds/level)"], [])


def test_a_lost_level_can_be_written(camp):
    pm = PlayerManager(camp[0])
    pm.award_xp("Ash", 200)
    assert pm.patch({"level": 4, "xp": 8000, "hp_max": 26})
    r = pm.award_xp("Ash", 100)
    assert (r["new_level"], r["current_xp"], r["next_level_xp"]) == (4, 8100, 10000)


def test_the_tracker_refuses_nonsense_and_a_second_start(party):
    world, _ = party
    assert _tool(world, "gm-combat.sh", "start").returncode == 1
    assert CombatManager(world).is_active()
    for args in (("", "5"), ("Orc", "0"), ("Orc", "5", "--count", "0")):
        assert _tool(world, "gm-combat.sh", "add-enemy", *args).returncode == 1


def test_a_companions_own_xp_levels_them_and_never_costs_a_level(party, capsys):
    world, read = party
    nm = NPCManager(world)
    nm.patch_npc_sheet("Bram Vane", {"class": "Fighter 5", "level": 5, "xp": 14900})
    sheet = lambda: read("npcs.json")["Bram Vane"]["character_sheet"]
    assert nm.update_npc_xp("Bram Vane", 200) and "LEVEL_UP to 6" in capsys.readouterr().out
    assert (sheet()["level"], sheet()["xp"], sheet()["level_up_pending"]) == (6, 15100, True)
    assert nm.update_npc_xp("Bram Vane", -100) and not nm.update_npc_xp("Bram Vane", -1)
    assert sheet()["xp"] == 15000


def test_writing_hit_points_writes_the_state_too(camp):
    pm = PlayerManager(camp[0])
    status = lambda: camp[1]("character.json").get("status")
    pm.modify_hp("Ash", -36)
    pm.patch({"hp": {"current": 12}})
    assert status() == "alive"
    pm.patch({"hp": {"current": -2}})
    assert status() == "dying"
