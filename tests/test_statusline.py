"""The HUD must show the hero whatever shape the sheet has."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="the status line needs jq")


def _hud(tmp_path, sheet, overview=None, **files):
    camp = tmp_path / "world-state" / "campaigns" / "c"
    camp.mkdir(parents=True, exist_ok=True)
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "gm-statusline.sh", tmp_path / "tools")
    (tmp_path / "world-state" / "active-campaign.txt").write_text("c")
    (camp / "character.json").write_text(json.dumps(sheet))
    (camp / "campaign-overview.json").write_text(json.dumps(
        overview or {"time_of_day": "Night", "player_position": {"current_location": "The Inn"}}))
    for name, data in files.items():
        (camp / f"{name}.json").write_text(json.dumps(data))
    r = subprocess.run(["bash", str(tmp_path / "tools" / "gm-statusline.sh")],
                       input="{}", capture_output=True, text=True)
    assert r.returncode == 0 and not r.stderr, r.stderr
    return re.sub(r"\x1b\[[0-9;]*m", "", r.stdout)


HERO = {"name": "Mira", "race": "Elf", "class": "Fighter 4", "level": 4, "ac": 21, "gold": 5}


def test_plain_number_xp_does_not_blank_the_bar(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": {"current": 43, "max": 43}, "xp": 28000})
    assert "Mira  Lv4 Elf Fighter 4" in out and "43/43" in out and "Normal" in out
    assert "XP 28000 " in out and "The Inn" in out and "Night" in out


def test_xp_object_and_missing_race(tmp_path):
    sheet = {**HERO, "hp": 12, "xp": {"current": 100, "next_level": 300}}
    del sheet["race"]
    out = _hud(tmp_path, sheet)
    assert "Fighter 4" in out and "12/12" in out and "XP 100/300" in out and "AC 21 " in out


def test_edition_numbers_and_negative_hp(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": {"current": -4, "max": 30}, "status": "dying",
                          "ac_touch": 17, "ac_flat_footed": 16, "thac0": 15})
    assert "-4/30" in out and "DYING" in out
    assert "AC 21 (touch 17, flat 16)" in out and "THAC0 15" in out


def test_open_shape_sheet(tmp_path):
    out = _hud(tmp_path, {"identity": {"name": "Mira", "race": "Elf", "class": "Scout"},
                          "vitals": {"hp": {"current": 3, "max": 20}, "ac": 14},
                          "progression": {"level": 2, "xp": 50}, "inventory": {"gold": 9}})
    assert "Mira  Lv2 Elf Scout" in out and "3/20" in out and "AC 14" in out and "Critical" in out


FULL = {**HERO, "hp": {"current": 43, "max": 43}, "xp": 0, "initiative": 6, "speed": 50,
        "saves": {"fort": 6, "ref": 11, "will": -1},
        "skills": {"hide": 14, "jump": 29, "spot": 3, "listen": 2, "tumble": 18, "swim": -2, "note": "x"},
        "equipment": ["Rope", "Courtblade (+14/+9, 1d10+10, 18-20/x2)", "Dagger (1d4)"],
        "features": ["Feats: Dodge, Weapon Focus (courtblade)", "Readied (2): Emerald Razor, Sudden Leap", "Stances: Island of Blades",
                     "Spell slots: 1st 3/4"]}


def test_working_numbers(tmp_path):
    out = _hud(tmp_path, FULL)
    assert "Saves Fort +6  Ref +11  Will -1  │  Initiative +6  │  Move 50 ft" in out
    assert "Skills Jump +29, Tumble +18, Hide +14, Spot +3, Listen +2\n" in out
    assert "Weapon Courtblade (+14/+9, 1d10+10, 18-20/x2)" in out
    assert "Ready Emerald Razor, Sudden Leap" in out and "Stances Island of Blades" in out
    assert "Slots 1st 3/4" in out and "Feats Dodge, Weapon Focus (courtblade)" in out


def test_feats_listed_one_per_line_lose_their_rules_text(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "features": [
        "Feat: Power Attack", "Sneak Attack 1d6",
        "Feat: Great Weapon Master (table ruling: the courtblade counts as heavy): -5 to hit, +10 damage"]})
    assert "Feats Power Attack, Great Weapon Master\n" in out


def test_adnd_saves_are_target_numbers(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "thac0": 15, "movement": 12, "saves": {"death": 11, "spell": 14}})
    assert "Saves Death 11  Spell 14  │  Move 12\n" in out


def test_a_bare_sheet_adds_no_empty_lines(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9})
    for label in ("Effects", "Saves", "Skills", "Weapon", "Ready", "Slots", "Stances", "Feats", "Party", "⚔ Fight"):
        assert f"  {label} " not in out


def test_long_lists_are_cut_to_the_width(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "features": ["Prepared: " + ", ".join(f"Magic Missile {n}" for n in range(40))]})
    lines = out.splitlines()
    i = next(i for i, l in enumerate(lines) if "Ready" in l)
    assert lines[i].endswith(",") and lines[i + 1].startswith("        Magic Missile")
    assert lines[i + 1].endswith("…") and max(map(len, lines[i:i + 2])) <= 120


def test_conditions_are_short_and_keep_their_case(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "conditions": ["Aid (+5 max HP, 8 hours)", "Prone"]})
    assert "  Effects Aid, Prone\n" in out and "Normal\n" in out


def test_party_shows_hp_and_enemies_only_their_state(tmp_path):
    out = _hud(tmp_path, FULL, npcs={
        "Bram Kettle": {"is_party_member": True, "character_sheet": {
            "hp": {"current": 10, "max": 55}, "conditions": ["Aid (+5 max HP, 8 hours)"]}},
        "Innkeeper": {"is_party_member": False}, "Sketch": {"is_party_member": True}},
        combat_state={"round": 2, "turn_index": 1, "combatants": [
            {"name": "Mira", "side": "party", "hp_current": 43, "hp_max": 43, "conditions": []},
            {"name": "Orc", "side": "enemy", "hp_current": 7, "hp_max": 16, "conditions": ["prone"]},
            {"name": "Goblin", "hp_current": 0, "hp_max": 5}]})
    assert "Party Bram 10/55 (Aid)  Sketch ?/?" in out and "Innkeeper" not in out
    assert "Round 2: Mira  ▶ Orc [Bloodied, prone]  💀 1" in out
    assert "7/16" not in out


def test_ac_and_saves_include_active_effects(tmp_path):
    out = _hud(tmp_path, {**FULL, "ac_touch": 17, "conditions": [
        "Magic Circle vs Evil (+2 AC, +2 saves, 10 ft, 80 min)", "Charging (-2 AC)", "Stoneskin (DR 10)"]})
    assert "AC 21 → 19, 21 vs Evil (touch 17" in out
    assert "Will -1  (+2 vs Evil)" in out and "Effects Magic Circle vs Evil, Charging, Stoneskin" in out


def test_adnd_bonus_lowers_ac(tmp_path):
    assert "AC 3 → 1 " in _hud(tmp_path, {**HERO, "hp": 9, "ac": 3, "thac0": 15, "conditions": ["Ward (+2 AC)"]})


def test_fight_hides_the_fled_and_counts_the_fallen(tmp_path):
    foe = lambda n, hp, **k: {"name": n, "side": "enemy", "hp_current": hp, "hp_max": 9, **k}
    out = _hud(tmp_path, FULL, combat_state={"round": 3, "turn_index": 1, "combatants": [
        foe("Orc 1", 0), foe("Orc 2", 9), foe("Orc 3", 9, conditions=["escaped"]), foe("Orc 4", 9, left=True)]})
    assert "Round 3: ▶ Orc 2 [Healthy]  💀 1" in out and "Orc 1" not in out and "Orc 3" not in out


def test_spent_maneuvers_leave_the_ready_list(tmp_path):
    out = _hud(tmp_path, {**FULL, "conditions": ["Expended: Sudden Leap", "Prone"]})
    assert "Ready Emerald Razor  (1 spent)\n" in out and "Effects Prone\n" in out
    assert "Ready none  (2 spent)" in _hud(tmp_path / "b", {**FULL, "conditions": [
        "Expended: Sudden Leap", "Expended: Emerald Razor"]})


def test_companion_waiting_for_a_level_up_is_marked(tmp_path):
    out = _hud(tmp_path, FULL, npcs={"Bram": {"is_party_member": True, "character_sheet": {
        "hp": {"current": 55, "max": 55}, "level_up_pending": True}}})
    assert "Party Bram 55/55 (level up!)" in out


def test_party_names_skip_the_title(tmp_path):
    member = {"is_party_member": True, "character_sheet": {"hp": {"current": 10, "max": 10}}}
    out = _hud(tmp_path, FULL, npcs={"Sir Cedric Ashby": member, "Lady": member})
    assert "Cedric 10/10" in out and "Sir" not in out and "Lady 10/10" in out


def test_two_of_the_same_spell_are_counted(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "features": ["Prepared: Fireball x2, Haste, Fly, Fly"],
                          "conditions": ["Expended: Fireball", "Expended: Fly"]})
    assert "Ready Fireball, Haste, Fly  (2 spent)" in out


def test_tracked_spells_and_readied_maneuvers(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "features": ["Readied (1): Sudden Leap", "Spell slots: 1st 9/9"], "spells": {
        "slots": {"1": {"max": 5, "left": 3}},
        "prepared": {"2": [{"name": "Web", "max": 2, "left": 2}], "3": [{"name": "Fly", "max": 1, "left": 0}]}}})
    assert "Ready Sudden Leap; 2nd: Web x2; 3rd: none" in out and "Slots 1st 3/5\n" in out


def test_effects_and_level_up_of_the_hero(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "level_up_pending": True, "saves": {"fort": 1}, "conditions": [
        "Shield of Faith (+2 deflection to AC)", "Haste (+1 Reflex saves)", "Remove Fear (+4 on saves vs fear)"],
        "spells": {"slots": {"cleric 2": {"max": 3, "left": 1}}, "uses": {"turn undead": {"max": 3, "left": 2}}}})
    assert "Uses turn undead 2/3" in out
    assert "AC 21 → 23" in out and "(+4 vs fear)" in out and "level up!" in out and "Slots cleric 2nd 1/3" in out


def test_a_battered_party_fits_the_screen(tmp_path):
    who = lambda hp, *c: {"is_party_member": True, "character_sheet": {"hp": {"current": hp, "max": 10}, "conditions": list(c)}}
    down = "Unconscious at Death's Door (bound, stable; a cure brings 1 HP)"
    out = _hud(tmp_path, FULL, npcs={"Brunna": who(4), "Garrick": who(9), "Aldous": who(1, "Helpless until a full day's rest (awake)"),
                                     "Ilarion": who(0, down), "Sir Cedric": who(-2, "Dying at Death's Door (loses 1 HP a round)"),
                                     "Wilhelmina": who(8, "Blessed by the goddess of the harvest moon")})
    lines = out.split("\n")
    at = next(i for i, line in enumerate(lines) if "Party" in line)
    assert "Aldous 1/10 (helpless)  Ilarion 0/10 (down)" in lines[at]
    assert "Cedric -2/10 (dying)" in lines[at + 1] and "Blessed by the goddess …)" in lines[at + 1]
    assert all(len(line) <= 80 for line in lines[at:at + 2])


def test_one_kind_of_bonus_counts_once_in_the_bar(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 9, "conditions": ["Shield of Faith (+2 deflection AC)", "Ward (+3 deflection AC)",
                          "Circle vs Evil (+4 deflection AC)", "Haste (+1 AC)"]})
    assert "AC 21 → 25, 26 vs Evil" in out


def test_every_coin_is_on_the_bar(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 5, "xp": 0, "gold": 424, "coins": {"cp": 17, "pp": 100, "sp": 21}})
    assert "424gp 100pp 21sp 17cp" in out


def test_odd_coins_do_not_blank_the_bar(tmp_path):
    assert " 5gp " in _hud(tmp_path, {**HERO, "hp": 5, "xp": 0, "coins": "odd"})


def test_gems_and_the_total_are_on_the_bar(tmp_path):
    out = _hud(tmp_path, {**HERO, "hp": 5, "xp": 0, "gold": 524, "coins": {"sp": 21, "cp": 17},
                          "valuables": [{"name": "gems", "count": 15, "each": 200}, {"name": "old idol"}, "odd"]})
    assert "3526gp (524gp 21sp 17cp + 15 gems, old idol)" in out
