#!/usr/bin/env python3
"""
AD&D 2e rules text from a local index of the 2e wiki (adnd2e.fandom.com).

The wiki's text is not part of this repo: you download the wiki's own dump and
build the index once.

  gm-rules.sh setup-2e ~/Downloads/adnd2e_pages_current.xml.7z

  "mind flayer" fireball        short entries, several at once
  --full "Death's Door"         whole pages
  --grep "long sword"           lines of rules text and tables that contain it

The index lives in ~/.cache/gm-rules ($GM_RULES_CACHE), or in the file named by
GM_ADND2E_INDEX if you already have one.
"""

import argparse
import os
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from adnd2e_wiki import store
from adnd2e_wiki.wikitext import render

DUMP_PAGE = "https://adnd2e.fandom.com/wiki/Special:Statistics"
SHORT = 1800
_CORE = re.compile(r"\((?:PHB|DMG|MM)\)$")
# Subrace, kit and setting pages share names with the thing itself; cards are art.
_CARD = re.compile(r"Card Set\)$")
# Books a table can leave out (house rule `excluded_sources`), by page title or by the
# `source` lines of an infobox.
_BOOKS = {"Player's Option": re.compile(r"\((?:POCT|POSP|POSM)\)$|Player['’]s Option"),
          "Dragon Magazine": re.compile(r"\(Article(?: Race)?\)$|Dragon (?:Magazine|Annual)", re.I)}
_SOURCE = re.compile(r"^[|\s]*source\d*\s*=\s*(\S.*)$", re.M | re.I)


def _excluded_books():
    from editions import edition
    try:
        from world_kit import WorldKit
        kit = WorldKit()
        rules = kit.house_rules() if kit.kit() == "adnd2e" else None
    except Exception:
        rules = None
    if rules is None:
        rules = edition("adnd2e")["house_rules"]
    return [b for b in rules.get("excluded_sources") or [] if b in _BOOKS]


def _left_out(row, books) -> str:
    """The excluded book this page comes from, or ''. A page with another source stays."""
    if not books:
        return ""
    text = store.source(row)
    cited = _SOURCE.findall(text[:3000])
    for book in books:
        pattern = _BOOKS[book]
        if pattern.search(row["title"]) or (cited and all(pattern.search(c) for c in cited)) \
                or re.search(r"(?:appeared|published) in " + "[^\n]{0,20}(?:" + pattern.pattern + ")", text[:600], re.I):
            return book
    return ""


def index_path() -> Path:
    named = os.environ.get("GM_ADND2E_INDEX", "").strip()
    if named:
        return Path(named).expanduser()
    return Path(os.environ.get("GM_RULES_CACHE") or Path.home() / ".cache/gm-rules") / "adnd2e-wiki.sqlite"


def setup(argv) -> int:
    """Build the index from a dump."""
    if len(argv) != 1 or argv[0].startswith("-"):
        print(f"Usage: gm-rules.sh setup-2e <dump.xml.7z>\n"
              f"Get the dump (\"Current pages\") from {DUMP_PAGE}", file=sys.stderr)
        return 2
    # Wrappers run from the project root: a relative path means the caller's folder first.
    given = Path(argv[0]).expanduser()
    dump = next((p for p in (Path(os.environ.get("CALLER_PWD") or ".") / given, given) if p.is_file()), None)
    if dump is None:
        print(f"[ERROR] no such file: {given}", file=sys.stderr)
        return 1
    target = index_path()
    print(f"Building the 2e index from {dump.name}, about a minute...", flush=True)
    try:
        info = store.build(dump, target)
    except (store.BadDump, ET.ParseError, OSError) as e:
        for leftover in target.parent.glob(f"{target.stem}.{os.getpid()}.tmp*"):
            leftover.unlink()
        print(f"[ERROR] could not read that dump: {e}", file=sys.stderr)
        return 1
    print(f"[SUCCESS] {info['articles']} articles, newest edit {info['newest_edit']}: {target}")
    return 0


def _score(row, asked) -> int:
    """Core book pages and pages with a stat block first; trading cards and
    'may refer to' pages last."""
    title, source = row["title"], store.source(row)
    if _CARD.search(title):
        return -10
    if re.search(r"\{\{\s*disambiguation", source, re.I):
        return -5
    return (8 if title.lower() == asked.lower() and "(" in asked else 0) + \
           (4 if _CORE.search(title) else 0) + (3 if "{{" in source[:400] else 0)


def find(con, name, books=()):
    """[(page, section or None)] for a name, best first; excluded books last."""
    pages, order = {}, []

    def add(rows):
        for row in rows:
            page, section = store.follow(con, row)
            if page is not None and page["id"] not in pages:
                pages[page["id"]] = (page, section)
                order.append(page["id"])

    add(store.find(con, name))
    # "Mind Flayer" redirects to the family page "Illithid"; its stat block is "Illithid (MM)".
    for page, _ in list(pages.values()):
        add(store.find(con, page["title"]))
    return sorted((pages[i] for i in order), key=lambda p: (bool(_left_out(p[0], books)), -_score(p[0], name)))


def _grep(con, wanted, books=()):
    """[(page, table header, line)]: rows with a cell of that name, other rows, prose;
    core books first within each."""
    found = []
    for row in store.search(con, f'"{wanted}"', 400):
        if _left_out(row, books):
            continue
        header, previous = "", ""
        for line in render(store.source(row)).split("\n"):
            line = line.strip()
            is_row = line.startswith("|")
            if is_row and not previous.startswith("|"):
                header = line
            if wanted.lower() in line.lower() and len(line) > len(wanted) + 2:
                core = _CORE.search(row["title"])
                exact = wanted.lower() in [c.strip().lower() for c in line.split("|")]
                rank = 4 if not is_row else (0 if exact else 2) + (0 if core else 1)
                found.append((rank, row["title"], header if is_row and line != header else "", line))
            previous = line
    return [hit[1:] for hit in sorted(found, key=lambda h: h[0])]


def _section(text, name):
    m = re.search(rf"^(#+) {re.escape(name)}\s*$", text, re.M | re.I)
    if not m:
        return text
    end = re.search(rf"^#{{1,{len(m[1])}}} ", text[m.end():], re.M)
    return text[m.start():m.end() + end.start() if end else len(text)]


def _shorten(text, full):
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return text if full or len(text) <= SHORT else text[:SHORT].rsplit(" ", 1)[0] + " … (--full for the rest)"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gm-rules.sh", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--grep", metavar="TEXT")
    a = ap.parse_args(argv)
    if not a.names and not a.grep:
        ap.error("name something, or use --grep")
    try:
        con = store.connect(index_path())
        con.execute("SELECT redirect, body FROM page LIMIT 1").fetchone()
    except store.MissingDatabase as e:
        print(f"[ERROR] no AD&D 2e rules index yet ({e}).\nDownload the wiki dump from {DUMP_PAGE} "
              f"and run: gm-rules.sh setup-2e <dump>", file=sys.stderr)
        return 3
    except sqlite3.Error as e:
        print(f"[ERROR] the 2e index cannot be read ({e}). Rebuild it: gm-rules.sh setup-2e <dump>", file=sys.stderr)
        return 3

    books = _excluded_books()
    if a.grep:
        hits = _grep(con, a.grep, books)
        for title, header, line in hits[:None if a.full else 8]:
            print(f"{title}: {header + ' ' if header else ''}{line if a.full else line[:300]}")
        if not hits:
            print("[NOT FOUND] nothing in the 2e wiki contains that"
                  + (f" outside {' and '.join(books)}" if books else "")
                  + (". --grep takes plain words here, not a pattern" if re.search(r"[\[\]|.*+?(){}\\^$]", a.grep) else ""))
        return 0 if hits else 1

    missing = 0
    for name in a.names:
        found = find(con, name, books)
        if not found and re.search(r"\s*\([^)]*\)$", name):       # "Bless (PHB)": the page has another suffix
            found = find(con, re.sub(r"\s*\([^)]*\)$", "", name), books)
        if not found:
            missing += 1
            near = store.search(con, name, 6, title_only=True) or store.search(con, name, 6)
            print(f"[NOT FOUND] {name}. Perhaps: {'; '.join(r['title'] for r in near) or 'nothing close'}")
            continue
        page, section = found[0]
        text = render(store.source(page))
        if section:
            text = _section(text, section)
        book = _left_out(page, books)
        if book:
            print(f"[NOT USED AT THIS TABLE] {book} is excluded by a house rule:")
        print(f"=== {page['title']} (AD&D 2e wiki)\n{_shorten(text, a.full)}")
        others = [p["title"] for p, _ in found[1:] if not _CARD.search(p["title"]) and not _left_out(p, books)]
        if others:
            print(f"(also: {'; '.join(others[:6])}{f' +{len(others) - 6}' if len(others) > 6 else ''})")
    return bool(missing)


if __name__ == "__main__":
    sys.exit(main())
