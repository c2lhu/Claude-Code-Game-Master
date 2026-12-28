"""What a module holds back is found by its wording, kept by line number and shown to the GM."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from book_gates import BookGates, parse_lines  # noqa: E402

BOOK = """The Drowned Mill
An adventure for four to six characters of 2nd to 4th level.
The miller greets everyone. He sells flour.
The Sealed Weir. Reeds hide an iron door. The
ferryman discourages the PCs from going near the Sealed Weir.
If the PCs follow the grey dogs, the trail ends at the ford. Do not al-
low the PCs to discover the door yet. The dogs howl.
At noon the bell rings. Bread is served.
If the PCs insist, the ferryman rows them over. He waits an hour.
The Weaver's House. Looms stand in rows. The cloth is blue.
===== Second Part =====
The PCs won't meet the abbot until Chapter IX. He is away."""


@pytest.fixture
def world(tmp_path, monkeypatch):
    camp = tmp_path / "campaigns" / "mill"
    (camp / "source").mkdir(parents=True)
    (camp / "source" / "current-document.txt").write_text(BOOK, encoding="utf-8")
    (camp / "campaign-overview.json").write_text(json.dumps({"campaign_name": "mill"}))
    (camp / "ruleset.json").write_text(json.dumps({"kit": "adnd2e"}))
    (camp / "character.json").write_text(json.dumps({"name": "Ada", "level": 1, "class": "Thief"}))
    (camp / "npcs.json").write_text(json.dumps({
        "Bo": {"is_party_member": True, "character_sheet": {"level": "2/1"}},
        "Cy": {"is_party_member": True, "status": "dead", "character_sheet": {"level": 9}},
        "Miller": {"description": "sells flour"}}))
    (tmp_path / "active-campaign.txt").write_text("mill")
    monkeypatch.setenv("GM_WORLD_STATE_BASE", str(tmp_path))
    return tmp_path


def run(world, tool, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / tool), *args], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


def test_scan_finds_gates_across_wrapped_lines(world):
    found = BookGates(str(world)).scan((1, 10))
    text = " ".join(p["text"] for p in found)
    assert "Do not allow the PCs to discover the door yet" in text
    assert "If the PCs insist" in text and "discourages" in text
    assert "Looms" not in text and "abbot" not in text
    assert all(1 <= p["lines"][0] <= p["lines"][1] <= 10 for p in found)


@pytest.mark.parametrize("line", [
    "Use this scene only after the PCs have gotten the silver key.",
    "The DM is encouraged not to let the players know that.",
    "The PCs won\u2019t enter this area until Part III begins.",
    "It is far too early in the tale to reveal the killer.",
    "The dragon is too powerful for the party.",
])
def test_wordings_seen_in_real_modules(world, line):
    (world / "campaigns" / "mill" / "source" / "current-document.txt").write_text(line, encoding="utf-8")
    assert BookGates(str(world)).scan()


def test_scan_about_needs_every_word_of_the_name(world):
    g = BookGates(str(world))
    assert g.scan(about="Sealed Weir")
    assert not g.scan(about="Sealed Tower")


def test_held_text_is_the_books_own_until_opened(world):
    g = BookGates(str(world))
    g.set_chapter((1, 10), (2, 4))
    assert g.hold((6, 7)) == "A" and g.hold((6, 7)) == "A"
    assert g.hold(note="The abbot lies") == "B"
    assert "Do not allow the PCs to discover the door yet" in g.render()
    g.open("a")
    assert "discover the door" not in g.render() and "The abbot lies" in g.render()
    # letters are never used twice
    assert g.hold((9, 9)) == "C"


def test_strength_counts_the_living_party(world):
    g = BookGates(str(world))
    g.set_chapter((1, 10), (2, 4))
    assert "levels 1, 3 (4 in all)" in g.strength() and "BELOW" not in g.strength()
    g.set_chapter((1, 10), (3, 5))
    assert "BELOW IT" in g.strength()
    g.set_chapter((1, 10), None, 9)
    assert "BELOW IT" in g.strength()


def test_new_chapter_drops_the_old_gates(world):
    g = BookGates(str(world))
    g.set_chapter((1, 10), (2, 4))
    g.hold((6, 7))
    g.set_chapter((1, 10), (2, 5))
    assert g.held()
    g.set_chapter((11, 12))
    assert not g.held()


@pytest.mark.parametrize("bad", ["x", "3-", "", "A"])
def test_bad_ranges_are_refused(bad):
    with pytest.raises(ValueError):
        parse_lines(bad)


def test_context_asks_for_a_chapter_then_shows_the_gates(world):
    assert "no chapter is set" in run(world, "gm-session.sh", "context").stdout
    out = run(world, "gm-gates.sh", "chapter", "1-10")
    assert out.returncode == 0 and "[LEVELS?] 2:" in out.stdout and "discover the door yet" in out.stdout
    assert run(world, "gm-gates.sh", "hold", "6-7").returncode == 0
    ctx = run(world, "gm-session.sh", "context").stdout
    assert "THE BOOK HOLDS BACK" in ctx and "discover the door yet" in ctx
    assert "no chapter is set" not in ctx


def test_arriving_shows_what_the_book_says_of_the_place(world):
    assert "ON THIS PLACE" not in run(world, "gm-session.sh", "move", "Sealed Weir").stdout
    run(world, "gm-gates.sh", "chapter", "1-10")
    assert "ON THIS PLACE" in run(world, "gm-session.sh", "move", "Sealed Weir").stdout
    run(world, "gm-gates.sh", "hold", "4-5")
    assert "ON THIS PLACE" not in run(world, "gm-session.sh", "move", "Sealed Weir").stdout


def test_errors_say_what_is_wrong(world):
    assert "nothing is held as 'Q'" in run(world, "gm-gates.sh", "open", "Q").stderr
    assert "the book has 12 lines" in run(world, "gm-gates.sh", "hold", "90-95").stderr
    (world / "campaigns" / "mill" / "source" / "current-document.txt").unlink()
    assert "no book text" in run(world, "gm-gates.sh", "chapter", "1-10").stderr
    assert "no chapter is set" not in run(world, "gm-session.sh", "context").stdout


def test_the_rules_agree_that_danger_is_told_in_the_story():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Telegraph lethality" not in text and "never in the GM's voice" in text
    assert "Nobody in the world speaks of the game" in text
    assert "gm-gates.sh chapter" in text
