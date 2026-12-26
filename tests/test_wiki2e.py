"""gm-rules for AD&D 2e: a tiny stand-in for the external adnd2e_wiki package."""

import sys

import pytest

from lib import rules_text, wiki2e

STORE = '''
import re, zlib
class MissingDatabase(Exception): pass
PAGES = {
 "Mind Flayer": ("#", "Illithid"),
 "Illithid": ("", "Types: [[Illithid (MM)]]"),
 "Illithid (MM)": ("", "{{Creature|thac0=11}} It eats brains. " + "Long text. " * 300),
 "Illithid (1991 Card Set)": ("", "{{Card}} a card"),
 "Hold Person": ("", "{{Disambiguation}} may refer to"),
 "Hold Person (Wizard Spell)": ("", "{{Infobox Spells|level=3}} holds"),
 "Weapon List (PHB)": ("", "| Item | Speed |\\n| Long sword | 5 |\\n\\nA long sword is a fine thing to own."),
}
def _row(t):
    redirect, body = PAGES[t]
    return {"id": list(PAGES).index(t), "title": t, "redirect": body if redirect else None,
            "body": zlib.compress(body.encode())}
def connect(): return None
def source(row): return zlib.decompress(row["body"]).decode()
def follow(con, row): return (_row(row["redirect"]), None) if row["redirect"] else (row, None)
def find(con, name):
    base = lambda t: re.sub(r" \\(.*", "", t).lower()
    return [_row(t) for t in PAGES if t.lower() == name.lower() or base(t) == name.lower()]
def search(con, q, limit, category=None, title_only=False):
    return [_row(t) for t in PAGES if q.strip('"').lower() in (t + PAGES[t][1]).lower() and not PAGES[t][0]][:limit]
'''


@pytest.fixture
def wiki(tmp_path, monkeypatch):
    pkg = tmp_path / "tools here" / "adnd2e_wiki"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "store.py").write_text(STORE)
    (pkg / "wikitext.py").write_text("def render(s): return s\n")
    monkeypatch.setenv("GM_ADND2E_WIKI", str(pkg.parent))
    for name in [m for m in sys.modules if m.startswith("adnd2e_wiki")]:
        del sys.modules[name]
    yield pkg
    for name in [m for m in sys.modules if m.startswith("adnd2e_wiki")]:
        del sys.modules[name]


def test_redirect_to_a_family_page_still_finds_the_stat_block(wiki, capsys):
    assert wiki2e.main(["mind flayer"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("=== Illithid (MM)") and "thac0=11" in out
    assert "--full for the rest" in out and "Card Set" not in out


def test_several_names_and_a_clear_miss(wiki, capsys):
    assert wiki2e.main(["hold person", "gribblefrotz"]) == 1
    out = capsys.readouterr().out
    assert "=== Hold Person (Wizard Spell)" in out and "[NOT FOUND] gribblefrotz" in out


def test_grep_puts_the_table_row_first_with_its_header(wiki, capsys):
    assert wiki2e.main(["--grep", "long sword"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == \
        "Weapon List (PHB): | Item | Speed | | Long sword | 5 |"


def test_leaves_no_bytecode_in_the_borrowed_folder(wiki, capsys):
    wiki2e.main(["hold person"])
    assert not (wiki / "__pycache__").exists()


def test_missing_index_says_what_to_set(monkeypatch, capsys):
    monkeypatch.delenv("GM_ADND2E_WIKI", raising=False)
    assert wiki2e.main(["thief"]) == 3
    assert "GM_ADND2E_WIKI" in capsys.readouterr().err


def test_edition_comes_from_the_kit_or_the_flag(wiki, monkeypatch, capsys):
    monkeypatch.setattr(rules_text, "active_kit", lambda: "dnd5e")
    monkeypatch.setattr(sys, "argv", ["x", "hold person"])
    assert rules_text.main() == 2 and "--edition" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["x", "--edition", "adnd2e", "hold person"])
    assert rules_text.main() == 0
    monkeypatch.setattr(rules_text, "active_kit", lambda: "adnd2e")
    monkeypatch.setattr(sys, "argv", ["x", "hold person"])
    assert rules_text.main() == 0
