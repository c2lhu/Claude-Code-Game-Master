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
