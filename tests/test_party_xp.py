"""XP is shared by the party; wrong notes are replaced, not contradicted."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.note_manager import NoteManager
from lib.player_manager import PlayerManager

ROOT = Path(__file__).resolve().parent.parent


def _camp(world):
    return Path(world) / "campaigns" / (Path(world) / "active-campaign.txt").read_text().strip()


@pytest.fixture
def party(dcc_world):
    """A 3.5 party: hero level 8 with 28,000 XP and companions with none written down."""
    camp = _camp(dcc_world)
    def setup(kit="dnd35", hero=None, **companions):
        rs = json.loads((camp / "ruleset.json").read_text())
        rs.update(kit=kit, progression={"model": "xp-levels"})
        (camp / "ruleset.json").write_text(json.dumps(rs))
        pc = json.loads((camp / "character.json").read_text())
        pc.update({"name": "Hero", "level": 8, "class": "Fighter", "xp": 28000, **(hero or {})})
        (camp / "character.json").write_text(json.dumps(pc))
        (camp / "npcs.json").write_text(json.dumps(
            {n: {"is_party_member": True, "character_sheet": s} for n, s in companions.items()}
            | {"Innkeeper": {"character_sheet": {"level": 1, "xp": 0}}}))
        return PlayerManager(dcc_world)
    setup.sheets = lambda: {n: v["character_sheet"] for n, v in json.loads((camp / "npcs.json").read_text()).items()}
    return setup


def test_companions_get_the_same_share_from_a_sensible_start(party, capsys):
    pm = party(Same={"level": 8, "xp": 0}, Lower={"level": 5, "xp": 0}, Ahead={"level": 8, "xp": 30000})
    r = pm.award_party_xp("Hero", 1000)
    s = party.sheets()
    assert r["current_xp"] == 29000
    assert (s["Same"]["xp"], s["Lower"]["xp"], s["Ahead"]["xp"]) == (29000, 11000, 31000)
    assert s["Innkeeper"]["xp"] == 0
    assert "Same: 29000" in capsys.readouterr().out


def test_companions_level_up_and_the_dead_do_not(party, capsys):
    pm = party(Same={"level": 8, "xp": 35500}, Gone={"level": 8, "xp": 35500, "status": "dead"})
    pm.award_party_xp("Hero", 600)
    s = party.sheets()
    assert (s["Same"]["level"], s["Same"]["xp"]) == (9, 36100)
    assert s["Gone"]["xp"] == 35500
    assert "Same: 36100 — LEVEL_UP to 9!" in capsys.readouterr().out


def test_adnd_companions_use_their_own_class_table(party):
    pm = party(kit="adnd2e", hero={"level": 1, "xp": 0}, Pip={"class": "Thief", "level": 1, "xp": 0},
               Mel={"class": "Fighter/Mage", "level": 1, "xp": 0})
    pm.award_party_xp("Hero", 1300)
    s = party.sheets()
    assert s["Pip"]["level"] == 2 and s["Mel"]["level"] == 1
    assert s["Mel"]["classes"]["mage"]["xp"] == 650


def test_bespoke_worlds_award_the_hero_alone(party):
    pm = party(kit="custom", Same={"level": 8, "xp": 0})
    pm.award_party_xp("Hero", 1000)
    assert party.sheets()["Same"]["xp"] == 0


def _tool(world, script, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / script), *args], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


def test_solo_flag_reaches_the_manager(party, dcc_world):
    party(Same={"level": 8, "xp": 0})
    r = _tool(dcc_world, "gm-player.sh", "xp", "Hero", "+100", "--solo")
    assert r.returncode == 0 and party.sheets()["Same"]["xp"] == 0, r.stdout + r.stderr
    assert _tool(dcc_world, "gm-player.sh", "xp", "Hero", "+100").returncode == 0
    assert party.sheets()["Same"]["xp"] == 28200


def test_a_wrong_note_is_replaced_in_place(dcc_world):
    m = NoteManager(dcc_world)
    m.add_fact("plot", "The guard was bribed.")
    m.add_fact("combat", "All eight bandits were tied up.")
    assert m.fix_fact("eight BANDITS", "Seven bandits were tied up; one fights on.")
    assert m.get_facts("combat")["combat"][-1]["fact"].startswith("Seven")
    assert m.fix_fact("was bribed", "")
    assert not any("bribed" in f["fact"] for f in m.get_facts("plot")["plot"])
    assert not m.fix_fact("never written", "x") and not m.fix_fact("  ", "x")


def test_note_wrapper_fix(dcc_world):
    assert _tool(dcc_world, "gm-note.sh", "plot", "The bridge is out.").returncode == 0
    r = _tool(dcc_world, "gm-note.sh", "fix", "bridge is", "The bridge stands.")
    assert r.returncode == 0 and "Replaced in plot" in r.stdout
    assert _tool(dcc_world, "gm-note.sh", "fix", "only two").returncode != 0


def test_adnd_personal_awards_show_their_share_of_a_level(party, dcc_world, capsys):
    pm = party(kit="adnd2e", hero={"class": "Thief", "level": 1, "xp": 0}, Pip={"class": "Fighter", "level": 1, "xp": 0})
    assert pm.award_individual_xp("Hero", 200)["current_xp"] == 200     # the book's thief award, in full
    assert "16% of a level" in capsys.readouterr().out
    assert pm.award_individual_xp("Hero", -40)["current_xp"] == 160
    assert "of a level" not in capsys.readouterr().out
    assert not pm.award_spectacle("Hero", "minor", "a flourish")["success"]
    r = _tool(dcc_world, "gm-npc.sh", "xp", "Pip", "+200")
    assert r.returncode == 0 and "0 → 200 (10% of a level)" in r.stdout


def test_other_editions_keep_spectacle_and_say_nothing(party, capsys):
    pm = party(Same={"level": 8, "xp": 0})
    assert pm.award_individual_xp("Hero", 5000)["success"]
    assert "of a level" not in capsys.readouterr().out
    assert pm.award_spectacle("Hero", "minor", "a flourish")["success"]


def test_a_modules_xp_is_never_trimmed_for_pace():
    from pathlib import Path
    from lib.editions import edition
    rule = edition("adnd2e")["house_rules"]["xp_awards"]
    assert "never trimmed for pace" in rule and "only where no module" in rule
    assert "everyone who fought" in edition("adnd2e")["house_rules"]["xp_shares"]
    assert "one_level_per_award" not in edition("adnd2e")
    root = Path(__file__).parent.parent
    for name in ("CLAUDE.md", ".claude/skills/gm-adnd2e/SKILL.md", ".claude/skills/gm-dnd35/SKILL.md"):
        text = (root / name).read_text(encoding="utf-8").lower()
        assert "module" in text and ("never trim" in text or "in full" in text), name


def test_adnd_has_no_cap_on_levels_per_award(party, dcc_world):
    pm = party(kit="adnd2e", hero={"class": "Thief", "level": 1, "xp": 0}, Pip={"class": "Fighter", "level": 1, "xp": 0},
               Mix={"class": "Fighter/Mage", "level": 1,
                    "classes": {"fighter": {"level": 1, "xp": 0}, "mage": {"level": 1, "xp": 0}}})
    r = pm.award_individual_xp("Hero", 6000)
    assert (r["new_level"], r["current_xp"]) == (4, 6000)
    assert _tool(dcc_world, "gm-npc.sh", "xp", "Pip", "+9000").returncode == 0
    assert _tool(dcc_world, "gm-npc.sh", "xp", "Mix", "+12000").returncode == 0
    npcs = json.loads((_camp(dcc_world) / "npcs.json").read_text())
    pip, mix = (npcs[n]["character_sheet"] for n in ("Pip", "Mix"))
    assert (pip["level"], pip["xp"]) == (4, 9000)
    assert (mix["classes"]["fighter"]["level"], mix["classes"]["mage"]["level"]) == (3, 3)


def test_the_tables_rulings_are_every_adnd_campaigns_default(party, dcc_world):
    party(kit="adnd2e", hero={"class": "Thief", "level": 1, "xp": 0})
    ctx = _tool(dcc_world, "gm-session.sh", "context").stdout
    for words in ("xp shares = each fight is divided by everyone who fought", "xp level cap = none",
                  "elves rest = by reverie", "check rolls = shown briefly"):
        assert words in ctx, words
