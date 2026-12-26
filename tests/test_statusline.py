"""The HUD must show the hero whatever shape the sheet has."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="the status line needs jq")


def _hud(tmp_path, sheet, overview=None):
    camp = tmp_path / "world-state" / "campaigns" / "c"
    camp.mkdir(parents=True)
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "gm-statusline.sh", tmp_path / "tools")
    (tmp_path / "world-state" / "active-campaign.txt").write_text("c")
    (camp / "character.json").write_text(json.dumps(sheet))
    (camp / "campaign-overview.json").write_text(json.dumps(
        overview or {"time_of_day": "Night", "player_position": {"current_location": "The Inn"}}))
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
