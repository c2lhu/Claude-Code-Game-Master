"""AD&D 2e treasure types: read as the books write them, rolled as DMG Table 84 says."""

import json
import os
import random
import subprocess
from pathlib import Path

import pytest

from lib import adnd2e_treasure as T

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("text,each,lair", [
    ("L (C,O,Q×10,S)", "L", "C O Qx10 S"), ("B,T", "", "B T"), ("D,Q×5,S (L,M)", "L M", "D Qx5 S"), ("C (K)", "K", "C"), ("E (individuals J,K,M,Q)", "J K M Q", "E"),
    ("A (Z)", "Z", "A"), ("Z (A)", "Z", "A"), ("P (D)", "P", "D"), ("Nil", "", ""), ("None", "", ""),
    ("Nil (D)", "", "D"), ("Q; D in lair", "Q", "D"), ("Individual: L,M; Family: Q×5,F", "L M", "Qx5 F"),
    ("C (Lair), M (Individual)", "M", "C"), ("J-N×10,Q×5,X", "Jx10 Kx10 Lx10 Mx10 Nx10 Qx5 X", ""),
    ("Q (×4); C in lair", "Qx4", "C"), ("M (x 100), Q (x 10)", "Mx100 Qx10", ""), ("M (×5); (G,Q (×20),R)", "Mx5", "G Qx20 R"),
    ("J (×¼); (J,K)", "Jx0.25", "J K"), ("Individual: L, M;{{br}}Lair: B", "L M", "B"), ("Special", "", ""),
    ("Incidental (10% chance each of J,K,M)", "", "")])
def test_reading_the_books_letters(text, each, lair):
    show = lambda codes: " ".join(f"{c}x{n}" if n != 1 else c for c, n in codes)
    got = T.parse(text)
    assert (show(got["each"]), show(got["lair"])) == (each, lair)
    assert bool(got["note"]) is (text.startswith(("Special", "Incidental")))


def test_the_table():
    assert sorted(T.TYPES) == [chr(c) for c in range(65, 91)]
    for letter, row in T.TYPES.items():
        assert len(row) == len(T.COLUMNS) and any(row), letter
        for cell in row[:-1]:
            assert cell is None or (0 < cell[0] < cell[1] and 0 < cell[2] <= 100), letter
            if letter in T.POCKET:
                assert cell is None or cell[2] == 100
    for table in (T._GEMS, T._ART, T._MAGIC):
        assert table[-1][0] == 100 and [r[0] for r in table] == sorted({r[0] for r in table})


@pytest.mark.parametrize("low,high", [(200, 2000), (1000, 3000), (300, 1800), (10, 40), (3, 24), (5, 30), (2000, 12000), (1, 20)])
def test_amounts_stay_in_their_range_and_reach_its_ends(low, high):
    rng = random.Random(4)
    rolls = [T.amount(low, high, rng) for _ in range(4000)]
    assert low <= min(rolls) and max(rolls) <= high
    assert min(rolls) <= low + (high - low) * .15 and max(rolls) >= high - (high - low) * .15


def test_each_body_has_its_own_coins_and_a_group_one_other_find():
    rng = random.Random(1)
    out = T.treasure("M,V", 10, rng=rng)
    assert 20 <= out["carried"]["coins"]["gp"] <= 80
    assert len(out["carried"]["magic"]) == 2
    assert T.treasure("M (D)", 3, bodies=False, rng=rng)["carried"]["coins"] == {}


def test_the_lair_is_rolled_only_when_asked_and_shrinks_with_its_owners():
    rng = random.Random(2)
    assert T.treasure("M (Y)", 5, rng=rng)["lair"]["coins"] == {}
    full = [T.treasure("M (Y)", 60, lair=True, appearing="30-90 (3d30)", rng=rng)["lair"]["coins"]["gp"] for _ in range(300)]
    few = [T.treasure("M (Y)", 6, lair=True, appearing="30-90 (3d30)", rng=rng) for _ in range(300)]
    assert 200 <= min(full) and max(full) <= 1200
    assert few[0]["part"] == .1 and max(f["lair"]["coins"]["gp"] for f in few) <= 120
    assert T.usual_number("30-300 (3d10×10)") == 165 and T.usual_number("1") == 1 and T.usual_number("Varies") == 0


def test_percentages_are_rolled():
    rng = random.Random(3)
    hits = sum("gp" in T.roll_type("D", 1, rng)["coins"] for _ in range(2000))
    assert 900 < hits < 1100


def test_gems_art_and_magic():
    rng = random.Random(5)
    gems = [T.gem(rng) for _ in range(5000)]
    assert .1 <= min(gems) and max(gems) <= 100000 and {10, 50, 100, 500, 1000, 5000} <= set(gems)
    assert all(10 <= T.art(rng) <= 12000 for _ in range(500))
    things = [T.magic("no weapon", rng) for _ in range(300)] + [T.magic("arms", rng) for _ in range(300)]
    assert all(things) and any(t.startswith("sword +") for t in things[300:])
    assert not any(t.startswith(("sword", "dagger", "mace")) for t in things[:300])


def _tool(world, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / args[0]), *args[1:]], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


def test_commands_and_the_reminder_after_a_fight(dcc_world):
    camp = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    rules = json.loads((camp / "ruleset.json").read_text())
    (camp / "ruleset.json").write_text(json.dumps({**rules, "kit": "adnd2e"}))
    r = _tool(dcc_world, "gm-adnd2e.sh", "treasure", "--type", "M (Y)", "--count", "2", "--lair")
    assert r.returncode == 0 and "ON THE BODIES of 2" in r.stdout and "IN THE LAIR" in r.stdout and " gp" in r.stdout
    r = _tool(dcc_world, "gm-adnd2e.sh", "treasure", "--type", "Nil")
    assert "nothing by the book" in r.stdout
    assert _tool(dcc_world, "gm-adnd2e.sh", "treasure").returncode
    _tool(dcc_world, "gm-combat.sh", "add-enemy", "Gnoll", "5", "--ac", "5", "--count", "3")
    _tool(dcc_world, "gm-combat.sh", "add-enemy", "Doll", "5", "--ac", "5", "--stats", "THAC0 19; Treasure Nil")
    for name in ("Gnoll 1", "Gnoll 3", "Doll"):
        _tool(dcc_world, "gm-combat.sh", "hp", name, "-9")
    out = _tool(dcc_world, "gm-combat.sh", "end").stdout
    assert "IF SEARCHED: Gnoll x2." in out


def test_family_tables_in_both_layouts():
    across = """{| class="t"
! || Common || Lord
|-
| Treasure: || Nil || A
|-
| No. Appearing: || 3-24 || 1
|}"""
    down = """{| class="t"
!
! Red
! [[Death Thing|Death]]
|-
! Treasure:
| K,Q
| Z
|-
! No. Appearing:
| 3-18
| 1-2
|}"""
    show = lambda rows: [(r["name"], r["treasure"], r["appearing"]) for r in rows]
    assert show(T._from_wikitables(across, "Husk")) == [("Husk, Common", "Nil", "3-24"), ("Husk, Lord", "A", "1")]
    assert show(T._from_wikitables("x\n" + down, "Toad")) == [("Toad, Red", "K,Q", "3-18"), ("Toad, Death", "Z", "1-2")]
    assert T._words("Giant Rats") == T._words("Rat, Giant")
