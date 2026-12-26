"""gm-rules lookup, offline: a miniature SRD stands in for the cached one."""

import pytest

from lib import srd35

PAGES = {
    srd35.SRD: '<a href="spellsFtoG.html">s</a><a href="featsAll.html">f</a><a href="epicFeats.html">e</a>',
    srd35.SRD + "spellsFtoG.html": '<h3><a name="fireball">Fireball</a></h3><p>Evocation [Fire]. ' + "Deals 1d6 per level. " * 200 + "</p>"
                                   "<h3>Heal, Mass</h3><p>Conjuration (Healing). As heal, but it affects several creatures at once.</p>",
    srd35.SRD + "featsAll.html": "<h4>POWER ATTACK [GENERAL]</h4><p>Prerequisite: Str 13. Subtract a number from all melee attack rolls.</p>",
    srd35.SRD + "epicFeats.html": "<h4>POWER ATTACK</h4><p>An epic namesake that must never come before the ordinary feat text.</p>",
    srd35.CREATURES + "Mind_Flayer": "Site Search: Mind Flayer (CR 8)<br>Hit Dice: 8d8+8 (44 hp)<br>Source: Monster Manual<br>Home<br>footer",
}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def fetch(url, retries=2):
        if url not in PAGES:
            raise OSError("not in the test SRD")
        return PAGES[url]
    monkeypatch.setattr(srd35, "fetch", fetch)


def run(monkeypatch, capsys, *args):
    monkeypatch.setattr("sys.argv", ["srd35.py", *args])
    return srd35.main(), capsys.readouterr().out


def test_finds_by_name_in_any_word_order_and_shortens(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, "fireball", "mass heal")
    assert code == 0 and "Fireball (SRD 3.5)" in out and "Heal, Mass (SRD 3.5)" in out
    assert "--full for the rest" in out and len(out) < 2600


def test_ordinary_entry_before_epic_namesake(monkeypatch, capsys):
    assert "Prerequisite: Str 13" in run(monkeypatch, capsys, "power attack")[1]


def test_falls_through_to_creature_site_and_marks_it(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, "mind flayer")
    assert code == 0 and "not SRD" in out and "8d8+8" in out and "footer" not in out


def test_not_found_is_an_error_not_a_guess(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, "gribblefrotz")
    assert code == 1 and "[NOT FOUND] gribblefrotz" in out


def test_grep(monkeypatch, capsys):
    code, out = run(monkeypatch, capsys, "--grep", "melee attack rolls")
    assert code == 0 and out.startswith("POWER ATTACK")
