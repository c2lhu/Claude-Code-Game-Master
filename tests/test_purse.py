"""Money is in one place, in its own coins, and can't be spent twice."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import purse

ROOT = Path(__file__).resolve().parent.parent


def test_amounts():
    assert purse.parse_amount("+50") == (50, "gp") and purse.parse_amount("-0.05") == (-0.05, "gp")
    assert purse.parse_amount("+100pp") == (100, "pp") and purse.parse_amount("-3 silver") == (-3, "sp")
    for bad in ("", "gold", "5 apples", "nan", "inf", "1e5", "--3"):
        with pytest.raises(ValueError):
            purse.parse_amount(bad)


def test_coins_are_kept_apart_and_never_go_below_zero():
    sheet = {"gold": 34}
    purse.change(sheet, 100, "pp")
    purse.change(sheet, 21, "sp")
    assert purse.line(sheet) == "34 gp, 100 pp, 21 sp"
    with pytest.raises(ValueError, match="34 gp, 100 pp, 21 sp, not 92 gp: nothing was spent"):
        purse.change(sheet, -92)
    purse.change(sheet, -21, "sp")
    assert sheet == {"gold": 34, "coins": {"pp": 100}}
    assert purse.line({}) == "0 gp" and purse.line({"gold": None, "coins": "x"}) == "0 gp"


@pytest.mark.parametrize("item,money", [
    ("Pouch of 100 platinum pieces (500 gp)", True), ("18 silver (from a stranger)", True),
    ("3 silver and 17 copper", True), ("40 gp", True), ("Pledge bowl with 100 gp", True),
    ("Pledge bowl with 100 gp held for the town", False),
    ("10 silver needles", False), ("2 silver-headed arrows", False), ("Small golden amulet", False),
    ("24 arrows", False)])
def test_money_among_the_items_is_noticed(item, money):
    assert bool(purse.item_note(item)) is money


def _tool(world, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / args[0]), *args[1:]], capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world)})


def test_commands(dcc_world):
    camp = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    pc = json.loads((camp / "character.json").read_text())
    pc.update(name="Hero", gold=34)
    (camp / "character.json").write_text(json.dumps(pc))
    (camp / "npcs.json").write_text(json.dumps({"Pip": {"is_party_member": True, "character_sheet": {"gold": 5}}}))
    assert "Purse: 34 gp, 100 pp" in _tool(dcc_world, "gm-player.sh", "gold", "Hero", "+100pp").stdout
    assert "Purse: 34 gp, 98 pp" in _tool(dcc_world, "gm-player.sh", "gold", "Hero", "-2", "pp").stdout
    r = _tool(dcc_world, "gm-player.sh", "gold", "Hero", "-92")
    assert r.returncode and "nothing was spent" in r.stdout
    assert "Hero: 34 gp, 98 pp" in _tool(dcc_world, "gm-player.sh", "gold", "Hero").stdout
    assert "Pip: 3 gp" in _tool(dcc_world, "gm-npc.sh", "gold", "Pip", "-2").stdout
    assert _tool(dcc_world, "gm-npc.sh", "gold", "Pip", "-9").returncode
    assert "this is money" in _tool(dcc_world, "gm-player.sh", "inventory", "Hero", "add", "18 silver").stdout
    assert "Gold: 34 gp, 98 pp" in _tool(dcc_world, "gm-session.sh", "context").stdout


def test_total_wealth_counts_everything():
    sheet = {"gold": 524, "coins": {"pp": 100, "sp": 21, "cp": 17}}
    purse.add_valuable(sheet, "gems", 200, 15)
    purse.add_valuable(sheet, "golden ankh")
    assert purse.total(sheet, 5) == 4026.27 and purse.total(sheet) == 4526.27
    text = purse.listing(sheet, 5)
    assert "15 gems: 3000 gp (200 each)" in text and "golden ankh: not appraised" in text and "TOTAL: 4026 gp" in text
    purse.add_valuable(sheet, "Golden ankh", 700)                   # appraised, still one
    purse.add_valuable(sheet, "gems", 200, 5)
    assert [purse.label(v) for v in purse.valuables(sheet)] == ["20 gems", "golden ankh"]
    assert purse.total(sheet, 5) == 5726.27


def test_taking_valuables():
    sheet = {"valuables": [{"name": "gems", "count": 15, "each": 200}]}
    assert purse.take_valuable(sheet, "gem", 5)[1] == 5 and sheet["valuables"][0]["count"] == 10
    for name, n in (("gems", 11), ("gems", 0), ("pearl", None), ("", None)):
        with pytest.raises(ValueError):
            purse.take_valuable(sheet, name, n)
    purse.take_valuable(sheet, "gems")
    assert sheet["valuables"] == []
    assert purse.valuables({"valuables": "x"}) == [] and purse.total({"valuables": [3, {}]}) == 0


def test_a_price_among_the_items_is_noticed():
    assert "treasure" in purse.item_note("15 gems (about 200 gp each)")
    assert "treasure" in purse.item_note("Old cup worth 40 gp")
    assert purse.item_note("Pouch of 5 gems held for the town") is None
    assert purse.item_note("Gemcutter's tools") is None


def test_treasure_commands(dcc_world):
    camp = Path(dcc_world) / "campaigns" / (Path(dcc_world) / "active-campaign.txt").read_text().strip()
    rules = json.loads((camp / "ruleset.json").read_text())
    (camp / "ruleset.json").write_text(json.dumps({**rules, "kit": "adnd2e"}))
    pc = json.loads((camp / "character.json").read_text())
    pc.update(name="Hero", gold=24, coins={"pp": 2})
    (camp / "character.json").write_text(json.dumps(pc))
    (camp / "npcs.json").write_text(json.dumps({"Pip": {"is_party_member": True, "character_sheet": {"gold": 5}}}))
    hero = lambda *a: _tool(dcc_world, "gm-player.sh", "treasure", "Hero", *a)
    assert "TOTAL: 3034 gp" in hero("add", "gems", "200", "--count", "15").stdout
    assert "15 gems (TOTAL 3034 gp)" in _tool(dcc_world, "gm-session.sh", "context").stdout
    assert "sold 5 gems for 900 gp" in hero("sell", "gems", "--count", "5", "--for", "900").stdout
    assert "Coins: 924 gp, 2 pp" in hero().stdout
    assert hero("sell", "gems", "--count", "50").returncode
    hero("add", "old idol")
    r = hero("sell", "old idol")
    assert r.returncode and "nobody has said" in r.stdout and "old idol: not appraised" in hero().stdout
    assert "TOTAL: 605 gp" in _tool(dcc_world, "gm-npc.sh", "treasure", "Pip", "add", "gems", "200", "--count", "3").stdout
