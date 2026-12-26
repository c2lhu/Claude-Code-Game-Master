"""Build and read the local SQLite index of the wiki dump."""

from __future__ import annotations

import lzma
import os
import re
import sqlite3
import shutil
import subprocess
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from contextlib import contextmanager
from pathlib import Path

from .wikitext import render

WIKI = "https://adnd2e.fandom.com/wiki/"

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE page(id INTEGER PRIMARY KEY, title TEXT UNIQUE, norm TEXT, base TEXT,
                  redirect TEXT, edited TEXT, body BLOB);
CREATE TABLE category(name TEXT COLLATE NOCASE, page_id INTEGER);
CREATE VIRTUAL TABLE fts USING fts5(title, body, content='', tokenize='porter unicode61');
"""


class MissingDatabase(Exception):
    pass


class BadDump(Exception):
    pass


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.replace("_", " ")).lower()
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’]", "", s)).split())


def base_name(title: str) -> str:
    """'Web (Wizard Spell)' -> 'web'."""
    return norm(re.sub(r"\s*\([^()]*\)\s*$", "", title)) or norm(title)


def url(title: str) -> str:
    return WIKI + urllib.parse.quote(title.replace(" ", "_"), safe="/:(),!*'")


@contextmanager
def _open_dump(path: Path):
    if path.suffix == ".xz":
        with lzma.open(path) as f:
            yield f
        return
    if path.suffix != ".7z":
        with path.open("rb") as f:
            yield f
        return
    # Streams the archive member to a pipe; nothing is extracted to disk.
    for tool, *flags in (("bsdtar", "-xOf"), ("7z", "x", "-so"), ("7zz", "x", "-so"), ("7za", "x", "-so")):
        if shutil.which(tool):
            break
    else:
        raise BadDump("opening a .7z needs bsdtar or 7z: install one (Linux: libarchive-tools or p7zip, "
                      "macOS: brew install sevenzip), or unpack the file and give the .xml")
    proc = subprocess.Popen([tool, *flags, str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        yield proc.stdout
    finally:
        proc.stdout.close()
        code = proc.wait()
    if code:
        raise BadDump(f"{tool} could not read {path}")


def build(dump: Path, db: Path) -> dict[str, str]:
    db.parent.mkdir(parents=True, exist_ok=True)
    tmp = db.with_suffix(f".{os.getpid()}.tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    articles = redirects = 0
    newest = ""
    with _open_dump(dump) as f:
        for _, el in ET.iterparse(f):
            if not el.tag.endswith("}page"):
                continue
            q = el.tag[:-4]
            if el.findtext(q + "ns") == "0":
                title = el.findtext(q + "title")
                rev = el.find(q + "revision")
                src = rev.findtext(q + "text") or ""
                edited = rev.findtext(q + "timestamp") or ""
                newest = max(newest, edited)
                redirect = None
                if el.find(q + "redirect") is not None:
                    redirects += 1
                    # The text keeps the #section, which the redirect tag drops.
                    m = re.search(r"\[\[\s*:?([^\]|]+)", src)
                    redirect = m[1] if m else el.find(q + "redirect").get("title")
                    redirect = urllib.parse.unquote(redirect).strip()
                else:
                    articles += 1
                pid = con.execute(
                    "INSERT INTO page(title,norm,base,redirect,edited,body) VALUES(?,?,?,?,?,?)",
                    (title, norm(title), base_name(title), redirect, edited[:10],
                     zlib.compress(src.encode(), 9)),
                ).lastrowid
                # Redirects are searchable by title: "Gray Ooze" lives in "Ooze/Slime/Jelly II".
                con.execute("INSERT INTO fts(rowid,title,body) VALUES(?,?,?)",
                            (pid, title, "" if redirect else render(src)))
                if redirect is None:
                    cats = {c.strip().replace("_", " ")
                            for c in re.findall(r"\[\[\s*Category\s*:([^\]|]+)", src, re.I)}
                    con.executemany("INSERT INTO category VALUES(?,?)", [(c, pid) for c in cats])
            el.clear()
    info = {"dump": dump.name, "newest_edit": newest[:10],
            "articles": str(articles), "redirects": str(redirects)}
    if not articles:
        con.close()
        tmp.unlink()
        raise BadDump(f"no wiki articles in {dump}")
    con.executemany("INSERT INTO meta VALUES(?,?)", info.items())
    con.executescript(
        "CREATE INDEX page_norm ON page(norm); CREATE INDEX page_base ON page(base);"
        "CREATE INDEX category_name ON category(name);"
        "INSERT INTO fts(fts) VALUES('optimize');")
    con.commit()
    con.execute("VACUUM")
    con.close()
    tmp.replace(db)
    return info


def connect(db: Path) -> sqlite3.Connection:
    if not db.is_file():
        raise MissingDatabase(str(db))
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def source(row: sqlite3.Row) -> str:
    return zlib.decompress(row["body"]).decode()


def by_title(con: sqlite3.Connection, title: str) -> sqlite3.Row | None:
    t = " ".join(title.replace("_", " ").split())
    if not t:
        return None
    return con.execute("SELECT * FROM page WHERE title=?", (t[0].upper() + t[1:],)).fetchone()


def follow(con: sqlite3.Connection, row: sqlite3.Row) -> tuple[sqlite3.Row | None, str | None]:
    """Resolve redirects. Returns (page, section named by the redirect)."""
    section = None
    for _ in range(5):
        if row is None or row["redirect"] is None:
            return row, section
        target, _, sec = row["redirect"].partition("#")
        section = sec.replace("_", " ").strip() or None
        row = by_title(con, target)
    return None, section


def find(con: sqlite3.Connection, name: str) -> list[sqlite3.Row]:
    """Pages matching a name, best first: exact title, normalized title, then 'Name (Anything)'."""
    rows = [r for r in [by_title(con, name)] if r]
    rows += con.execute("SELECT * FROM page WHERE norm=? ORDER BY redirect IS NOT NULL, title",
                        (norm(name),)).fetchall()
    rows += con.execute("SELECT * FROM page WHERE base=? ORDER BY redirect IS NOT NULL, title",
                        (norm(name),)).fetchall()
    return list({r["id"]: r for r in rows}.values())


def search(con: sqlite3.Connection, query: str, limit: int, category: str | None = None,
           title_only: bool = False) -> list[sqlite3.Row]:
    words = re.findall(r'"[^"]+"|[^\s"]+', query)
    terms = ['"' + w.strip('"').replace('"', "") + '"' for w in words if re.search(r"\w", w)]
    if not terms:
        return []
    sql = ("SELECT page.* FROM fts JOIN page ON page.id=fts.rowid WHERE fts MATCH ? {} "
           # bm25 is negative, best first: favour the core books, push down trading cards.
           "ORDER BY bm25(fts, 6.0, 1.0) * CASE WHEN page.title LIKE '%(PHB)' OR page.title LIKE '%(DMG)' "
           "OR page.title LIKE '%(MM)' THEN 1.6 WHEN page.title LIKE '%Card Set)' THEN 0.5 ELSE 1 END LIMIT ?")
    where, args = "", []
    if category:
        where = "AND page.id IN (SELECT page_id FROM category WHERE name=?)"
        args = [category]
    for joiner in (" AND ", " OR "):
        match = joiner.join(terms)
        if title_only:
            match = f"title : ({match})"
        hits: dict[int, sqlite3.Row] = {}
        for r in con.execute(sql.format(where), (match, *args, limit * 4)):
            page, _ = follow(con, r)
            if page is not None:
                hits.setdefault(page["id"], page)
        if hits:
            return list(hits.values())[:limit]
    return []
