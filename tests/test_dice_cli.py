"""Tests for the dice.py command line: labelled batches and plain output."""

import subprocess
import sys
from pathlib import Path

DICE = str(Path(__file__).resolve().parent.parent / "lib" / "dice.py")


def _dice(*args):
    return subprocess.run([sys.executable, DICE, *args], capture_output=True, text=True)


def test_single_roll_is_one_plain_line():
    r = _dice("1d1+4")
    assert r.returncode == 0
    assert r.stdout == "🎲 1d1+4: [1] +4 = 5\n"


def test_labelled_batch_keeps_order_and_labels():
    r = _dice("Stealth DC 15: 1d1+7", "3d1", "Guard: DEX save: 2d1kh1")
    assert r.returncode == 0
    lines = r.stdout.splitlines()
    assert lines[0] == "Stealth DC 15: 🎲 1d1+7: [1] +7 = 8"
    assert lines[1] == "🎲 3d1: [1+1+1] = 3"
    assert lines[2].startswith("Guard: DEX save: 🎲 2d1kh1: [1]")


def test_bad_notation_shows_no_partial_results():
    r = _dice("1d20", "oops: banana")
    assert r.returncode == 1
    assert "🎲" not in r.stdout and "Invalid dice notation" in r.stdout


def test_a_natural_20_or_1_is_named_not_judged():
    # whether it is a critical depends on the roll and the edition: the GM decides
    from lib.dice import DiceRoller
    roller = DiceRoller()
    show = lambda **k: roller.format_result({"notation": "1d20+6", "modifier": 6, "type": "standard", **k})
    top, low = show(rolls=[20], total=26, natural_20=True), show(rolls=[1], total=7, natural_1=True)
    assert "NATURAL 20" in top and "NATURAL 1" in low and "CRITICAL" not in top + low


def test_mixed_dice_are_all_rolled():
    r = _dice("Wall: 8d1+4d1", "2d1 + 1d1 + 5", "3d1-1d1", "4d1kh3+2d1")
    assert r.returncode == 0
    assert [int(line.rsplit("= ", 1)[1]) for line in r.stdout.splitlines()] == [12, 8, 2, 5]


def test_nothing_after_the_dice_is_ignored():
    for bad in ("1d8 fire", "1d6+", "2d6+1d", "5", "1d6 1d6", "1d0+1d4"):
        assert _dice(bad).returncode == 1, bad


def test_capital_d_and_absurd_counts():
    assert _dice("2D1+3").stdout.rstrip().endswith("= 5") and _dice("1000000d6").returncode == 1
