"""The graphical panel shows the player's side only, stays local, and survives odd files."""

import http.client
import json
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from ui_server import make_server, snapshot
from ui_state import build_state

HERO = {"name": "Mira", "race": "Elf", "class": "Fighter 4", "level": 4, "ac": 21, "gold": 5,
        "hp": {"current": 30, "max": 43}, "xp": {"current": 100, "next_level": 300},
        "conditions": ["Bless (+1 attack, 5 min)"]}
SECRET = "the innkeeper is the killer"


def _world(tmp_path, sheet=HERO, **files):
    camp = tmp_path / "campaigns" / "c"
    camp.mkdir(parents=True)
    (tmp_path / "active-campaign.txt").write_text("c")
    files = {"campaign-overview": {"campaign_name": "C", "player_position": {"current_location": "The Inn"}},
             "character": sheet, **files}
    for name, data in files.items():
        (camp / f"{name}.json").write_text(data if isinstance(data, str) else json.dumps(data))
    return str(tmp_path)


FIGHT = {"active": True, "round": 2, "turn_index": 0, "combatants": [
    {"name": "Orc", "hp_current": 7, "hp_max": 777, "ac": 13, "initiative": 9, "conditions": [], "stats": "axe +4"}]}


def test_the_hero_and_the_place(tmp_path):
    s = build_state(_world(tmp_path))
    assert s["location"] == "The Inn" and s["hero"]["name"] == "Mira"
    assert s["hero"]["hp"] == {"now": 30, "max": 43}
    assert s["hero"]["effects"] == [{"name": "Bless", "detail": "+1 attack, 5 min"}]


def test_no_gm_secret_and_no_enemy_numbers(tmp_path):
    hidden = {"x": [{"text": SECRET, "description": SECRET}]}
    world = _world(tmp_path, facts=hidden, plots=hidden, clocks=hidden, consequences=hidden,
                   npcs={"Bram": {"description": SECRET, "inner": {"secret": SECRET}, "events": [SECRET]}},
                   combat_state=FIGHT)
    s = build_state(world)
    text = json.dumps(s)
    assert SECRET not in text and "Bram" not in text
    orc = s["fight"]["order"][0]
    assert orc["name"] == "Orc" and orc["look"] == "critical"
    assert "777" not in text and "axe" not in text


@pytest.mark.parametrize("sheet", [
    {"name": "Mira"},
    {"name": "Mira", "hp": 12, "xp": 28000, "gold": None, "conditions": None, "features": None},
])
def test_a_bare_sheet_still_draws(tmp_path, sheet):
    assert build_state(_world(tmp_path, sheet))["hero"]["name"] == "Mira"


def test_nothing_active_and_a_broken_file(tmp_path):
    assert snapshot(str(tmp_path / "none")) == {"empty": True}
    assert snapshot(_world(tmp_path, '{"name": "Mi'))["hero"] is None


@pytest.fixture
def served(tmp_path):
    server = make_server(0, _world(tmp_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address, tmp_path / "campaigns" / "c" / "character.json"
    server.shutdown()
    server.server_close()


def _get(address, path, host="localhost", method="GET"):
    c = http.client.HTTPConnection(*address, timeout=5)
    c.request(method, path, headers={"Host": host})
    return c.getresponse()


def test_only_this_computer_and_only_reading(served):
    address, _ = served
    assert address[0] == "127.0.0.1"
    page = _get(address, "/?lang=el")
    assert page.status == 200 and b"<title>" in page.read()
    assert json.loads(_get(address, "/state").read())["hero"]["name"] == "Mira"
    assert _get(address, "/state", host="evil.example").status == 403
    assert _get(address, "/../.env").status == 404
    assert _get(address, "/state", method="POST").status == 501


def test_a_change_reaches_the_open_page(served):
    address, sheet = served
    stream = _get(address, "/events")

    def event():
        while True:
            line = stream.readline()
            if line.startswith(b"data: "):
                return json.loads(line[6:])

    assert event()["hero"]["hp"]["now"] == 30
    sheet.write_text(json.dumps({**HERO, "hp": {"current": 7, "max": 43}}))
    assert event()["hero"]["hp"]["now"] == 7
    sheet.write_text('{"name": "Mi')                       # caught half-written
    sheet.write_text(json.dumps({**HERO, "hp": {"current": 5, "max": 43}}))
    seen = event()
    while "hero" not in seen or seen["hero"] is None or seen["hero"]["hp"]["now"] != 5:
        seen = event()
