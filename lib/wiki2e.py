#!/usr/bin/env python3
"""
AD&D 2e rules text from a local copy of the 2e wiki.

The index and its reader belong to a separate tool, the `adnd2e_wiki` package
(stdlib only, one sqlite file). This file only borrows it: GM_ADND2E_WIKI in .env
names the folder that holds the package. This side never writes there (the package
itself may build its index on first use).

  "mind flayer" fireball        short entries, several at once
  --full "Death's Door"         whole pages
  --grep "long sword"           lines of rules text and tables that contain it
"""

import argparse
import os
import re
import sys
from pathlib import Path

SHORT = 1800
_CORE = re.compile(r"\((?:PHB|DMG|MM)\)$")
# Subrace, kit and setting pages share names with the thing itself; cards are art.
_CARD = re.compile(r"Card Set\)$")


class NoIndex(Exception):
    pass


def open_wiki():
    """(store module, render function, connection) of the borrowed package."""
    folder = os.environ.get("GM_ADND2E_WIKI", "").strip()
    if not folder:
        raise NoIndex("GM_ADND2E_WIKI is not set in .env (the folder that contains adnd2e_wiki/)")
    root = Path(folder).expanduser()
    if not (root / "adnd2e_wiki" / "store.py").is_file():
        raise NoIndex(f"no adnd2e_wiki package in {root}")
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True    # leave no trace in that folder
    sys.path.insert(0, str(root))
    try:
        from adnd2e_wiki import store
        from adnd2e_wiki.wikitext import render
        return store, render, store.connect()
    except store.MissingDatabase as e:
        raise NoIndex(f"the wiki index is not built yet: {e}")
    finally:
        sys.path.remove(str(root))
        sys.dont_write_bytecode = keep


def _score(store, row, asked) -> int:
    """Core book pages and pages with a stat block first; trading cards and
    'may refer to' pages last."""
    title, source = row["title"], store.source(row)
    if _CARD.search(title):
        return -10
    if re.search(r"\{\{\s*disambiguation", source, re.I):
        return -5
    return (8 if title.lower() == asked.lower() and "(" in asked else 0) + \
           (4 if _CORE.search(title) else 0) + (3 if "{{" in source[:400] else 0)


def find(store, con, name):
    """[(page, section or None)] for a name, best first."""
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
    return sorted((pages[i] for i in order), key=lambda p: -_score(store, p[0], name))


def _grep(store, render, con, wanted):
    """[(page, table header, line)]: rows with a cell of that name, other rows, prose;
    core books first within each."""
    found = []
    for row in store.search(con, f'"{wanted}"', 400):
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
        store, render, con = open_wiki()
    except NoIndex as e:
        print(f"[ERROR] AD&D 2e rules text is not available: {e}", file=sys.stderr)
        return 3

    if a.grep:
        hits = _grep(store, render, con, a.grep)
        for title, header, line in hits[:None if a.full else 8]:
            print(f"{title}: {header + ' ' if header else ''}{line if a.full else line[:300]}")
        if not hits:
            print("[NOT FOUND] nothing in the 2e wiki contains that")
        return 0 if hits else 1

    missing = 0
    for name in a.names:
        found = find(store, con, name)
        if not found:
            missing += 1
            near = store.search(con, name, 6, title_only=True) or store.search(con, name, 6)
            print(f"[NOT FOUND] {name}. Perhaps: {'; '.join(r['title'] for r in near) or 'nothing close'}")
            continue
        page, section = found[0]
        text = render(store.source(page))
        if section:
            text = _section(text, section)
        print(f"=== {page['title']} (AD&D 2e wiki)\n{_shorten(text, a.full)}")
        others = [p["title"] for p, _ in found[1:] if not _CARD.search(p["title"])]
        if others:
            print(f"(also: {'; '.join(others[:6])}{f' +{len(others) - 6}' if len(others) > 6 else ''})")
    return bool(missing)


if __name__ == "__main__":
    sys.exit(main())
