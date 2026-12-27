"""gm-rules for AD&D 2e: the real reader over a tiny invented dump."""

import sys

import pytest

from lib import rules_text, wiki2e

PAGES = {
    "Mind Flayer": "#REDIRECT [[Illithid]]",
    "Illithid": "Types: [[Illithid (MM)]]",
    "Illithid (MM)": "{{Creature|name=Illithid|thac0=11}}\nIt eats brains. " + "Long text. " * 300,
    "Illithid (1991 Card Set)": "{{Creature|name=Card}}\na card",
    "Hold Person": "{{Disambiguation}}\nHold Person may refer to several spells",
    "Hold Person (Wizard Spell)": "{{Infobox Spells|level=3|class=Wizard}}\nholds people still",
    "Weapon List (PHB)": "{|\n! Item !! Speed\n|-\n| Long sword || 5\n|}\n\nA long sword is a fine thing to own.",
}


def _dump(folder, pages=PAGES):
    ns = "http://www.mediawiki.org/xml/export-0.11/"
    body = "".join(
        f"<page><title>{t}</title><ns>0</ns><id>{i}</id>"
        + (f'<redirect title="{text[12:-2]}" />' if text.startswith("#REDIRECT") else "")
        + f"<revision><timestamp>2026-01-0{i + 1}T00:00:00Z</timestamp><text>{text}</text></revision></page>"
        for i, (t, text) in enumerate(pages.items()))
    path = folder / "dump.xml"
    path.write_text(f'<mediawiki xmlns="{ns}">{body}</mediawiki>', encoding="utf-8")
    return path


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.delenv("GM_ADND2E_INDEX", raising=False)
    monkeypatch.setenv("GM_RULES_CACHE", str(tmp_path / "cache"))
    return tmp_path / "cache"


@pytest.fixture
def wiki(cache, tmp_path, capsys):
    assert wiki2e.setup([str(_dump(tmp_path))]) == 0
    assert "6 articles" in capsys.readouterr().out
    return cache


def test_redirect_to_a_family_page_still_finds_the_stat_block(wiki, capsys):
    assert wiki2e.main(["mind flayer"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("=== Illithid (MM)") and "thac0: 11" in out
    assert "--full for the rest" in out and "Card Set" not in out


def test_several_names_and_a_clear_miss(wiki, capsys):
    assert wiki2e.main(["hold person", "gribblefrotz"]) == 1
    out = capsys.readouterr().out
    assert "=== Hold Person (Wizard Spell)" in out and "[NOT FOUND] gribblefrotz" in out


def test_grep_puts_the_table_row_first_with_its_header(wiki, capsys):
    assert wiki2e.main(["--grep", "long sword"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == \
        "Weapon List (PHB): | Item | Speed | | Long sword | 5 |"


def test_missing_index_says_how_to_make_one(cache, capsys):
    assert wiki2e.main(["thief"]) == 3
    err = capsys.readouterr().err
    assert "setup-2e" in err and "Special:Statistics" in err


def test_an_index_elsewhere_can_be_named(wiki, tmp_path, monkeypatch, capsys):
    moved = tmp_path / "my index.sqlite"
    (wiki / "adnd2e-wiki.sqlite").rename(moved)
    monkeypatch.setenv("GM_ADND2E_INDEX", str(moved))
    assert wiki2e.main(["hold person"]) == 0


def test_a_bad_dump_never_replaces_a_good_index(wiki, tmp_path, capsys):
    junk = tmp_path / "junk.xml"
    junk.write_text("this is not a dump")
    empty = tmp_path / "e"
    empty.mkdir()
    for bad in (junk, _dump(empty, {}), tmp_path / "absent.xml"):
        assert wiki2e.setup([str(bad)]) == 1
    assert wiki2e.setup([]) == 2
    assert [p.name for p in wiki.iterdir()] == ["adnd2e-wiki.sqlite"]
    assert wiki2e.main(["hold person"]) == 0


def test_edition_comes_from_the_kit_or_the_flag(wiki, monkeypatch, capsys):
    monkeypatch.setattr(rules_text, "active_kit", lambda: "dnd5e")
    monkeypatch.setattr(sys, "argv", ["x", "hold person"])
    assert rules_text.main() == 2 and "--edition" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["x", "--edition", "adnd2e", "hold person"])
    assert rules_text.main() == 0
    monkeypatch.setattr(rules_text, "active_kit", lambda: "adnd2e")
    monkeypatch.setattr(sys, "argv", ["x", "hold person"])
    assert rules_text.main() == 0


def test_excluded_books_are_left_out(cache, tmp_path, monkeypatch, capsys):
    wiki2e.setup([str(_dump(tmp_path, {
        "Parry (POCT)": "parry the option way", "Parry (CFH)": "parry the fighter way",
        "Zap (Wizard Spell)": "{{Infobox Spells\n| source = Dragon Magazine 200\n}}\nzap them",
        "Zip (Wizard Spell)": "{{Infobox Spells\n| source = Dragon Magazine 9\n| source2 = Tome of Magic\n}}\nzip"}))])
    monkeypatch.setattr(wiki2e, "_excluded_books", lambda: ["Player's Option", "Dragon Magazine"])
    capsys.readouterr()
    assert wiki2e.main(["--grep", "parry the"]) == 0
    out = capsys.readouterr().out
    assert "fighter way" in out and "option way" not in out
    wiki2e.main(["Zap (Wizard Spell)", "Zip (Wizard Spell)"])
    out = capsys.readouterr().out
    assert out.count("NOT USED AT THIS TABLE") == 1 and out.index("NOT USED") < out.index("Zap") < out.index("Zip")
    assert wiki2e.main(["--grep", "[Pp]arry"]) == 1
    assert "not a pattern" in capsys.readouterr().out
