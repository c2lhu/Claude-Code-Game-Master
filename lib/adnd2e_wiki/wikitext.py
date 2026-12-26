"""Render MediaWiki wikitext as plain, readable text (infoboxes, tables, links)."""

from __future__ import annotations

import html
import re

_INNER_TEMPLATE = re.compile(r"\{\{((?:(?!\{\{|\}\}).)*)\}\}", re.S)
_INNER_TABLE = re.compile(r"^[ \t:]*\{\|((?:(?!^[ \t:]*\{\|).)*?)^[ \t]*\|\}", re.S | re.M)
_SPAN = re.compile(r"\b(row|col)span\s*=\s*[\"']?\s*(\d+)", re.I)
_DROP_PREFIXES = ("navbox", "sidebar", "cite card", "ad&d 2e 1992 trading cards", "col-", "clear")
# Stand-ins for characters that would otherwise be parsed as markup.
_BR, _PIPE, _TOKEN = "\x01", "\x02", "\x03"


def _split_params(body: str) -> list[str]:
    """Split a template body on pipes that are not inside [[links]]."""
    return re.split(r"\|(?![^\[\]]*\]\])", body)


def _one_line(s: str) -> str:
    s = re.sub(r"\s*(?:\n|" + _BR + r")\s*", " / ", s.strip(" \t\n" + _BR))
    return re.sub(r"(?: / ){2,}", " / ", s)


def _template(m: re.Match[str]) -> str:
    parts = _split_params(m.group(1))
    name = parts[0].strip().replace("_", " ")
    low = name.lower()
    args = [p.strip() for p in parts[1:]]
    if low == "br":
        return _BR
    if low == "!":
        return _PIPE
    if low == "frac":
        if len(args) == 1:
            return f"1/{args[0]}"
        if len(args) == 2:
            return f"{args[0]}/{args[1]}"
        return f"{args[0]} {args[1]}/{args[2]}" if args else ""
    if low == "disambiguation":
        return "(Disambiguation page: several articles share this name.)\n"
    if low.startswith(_DROP_PREFIXES) or not args:
        return ""
    if low in ("for", "see also", "main"):
        return f"({name}: {', '.join(a for a in args if a)})\n"
    if low == "quote":
        return "\n" + "\n— ".join(a for a in args if a) + "\n"
    named = [a.split("=", 1) for a in args if re.match(r"^[\w .&'-]+=", a)]
    if not named:
        return " ".join(args)
    rows = [f"{{{name}}}"]
    for a in args:
        k, sep, v = a.partition("=")
        if not (sep and re.match(r"^[\w .&'-]+$", k)):
            k, v = "", a
        k, v = k.strip(), _one_line(v)
        if v and k.lower() not in ("image", "caption", "image size", "imagewidth"):
            rows.append(f"  {k}: {v}" if k else f"  {v}")
    return "\n" + "\n".join(rows) + "\n"


def _cell(raw: str) -> tuple[str, int, int]:
    """Return (text, rowspan, colspan), dropping an `attrs |` prefix."""
    row = col = 1
    m = re.match(r"^([^|\[\]]*)\|(?!\|)", raw)
    if m and ("=" in m.group(1) or not m.group(1).strip()):
        for kind, n in _SPAN.findall(m.group(1)):
            if kind.lower() == "row":
                row = max(1, min(int(n), 200))
            else:
                col = max(1, min(int(n), 60))
        raw = raw[m.end():]
    return re.sub(r"^\*+\s*", "", _one_line(raw)), row, col


def _html_tables(t: str) -> str:
    """Turn stray HTML table tags (some pages mix them in) into wiki table markup."""
    t = re.sub(r"<table\b[^>]*>", "\n{|\n", t, flags=re.I)
    t = re.sub(r"</table\s*>", "\n|}\n", t, flags=re.I)
    t = re.sub(r"</?tr\b[^>]*>", "\n|-\n", t, flags=re.I)
    t = re.sub(r"<(t[hd])\b([^>]*)>",
               lambda m: ("\n!" if m[1].lower() == "th" else "\n|") + (f"{m[2]}|" if m[2].strip() else ""),
               t, flags=re.I)
    return re.sub(r"</t[hd]\s*>", "", t, flags=re.I)


def _table(body: str) -> str:
    caption, rows, cur = "", [], []
    in_cell = in_caption = False
    heads = 0  # header cells in the current row, while it holds nothing else
    for line in body.split("\n")[1:]:  # the first line holds table attributes
        s = line.strip()
        if s.startswith("|+"):
            caption = _cell(s[2:])[0]
            in_cell, in_caption = False, True
        elif s.startswith("|-"):
            rows.append(cur)
            cur, in_cell, in_caption, heads = [], False, False, 0
        elif s[:1] in ("|", "!"):
            new = re.split(r"\|\||!!" if s[0] == "!" else r"\|\|", s[1:])
            if s[0] == "!" and heads == len(cur):
                heads += len(new)
            elif s[0] == "|" and heads == len(cur) >= 2 and not any(rows):
                # First row is all headings and data follows: the page forgot its "|-".
                rows.append(cur)
                cur = []
            cur.extend(new)
            in_cell, in_caption = True, False
        elif in_cell:
            cur[-1] += "\n" + line
        elif in_caption and s:
            caption += " " + s
    rows.append(cur)

    # Expand spans so that every value stays under its own column heading.
    out, carry = [], {}
    for row in rows:
        if not row:
            continue
        cells = [_cell(c) for c in row]
        line, i, col = [], 0, 0
        while i < len(cells) or any(c >= col for c in carry):
            if col in carry:
                text, left = carry.pop(col)
                if left > 1:
                    carry[col] = (text, left - 1)
                    # Re-reading this column in the same row is prevented by col += 1.
                line.append(text)
                col += 1
                continue
            if i >= len(cells):
                line.append("")
                col += 1
                continue
            text, rs, cs = cells[i]
            i += 1
            for _ in range(cs):
                line.append(text)
                if rs > 1:
                    carry[col] = (text, rs - 1)
                col += 1
        if any(line):
            out.append("| " + " | ".join(line) + " |")
    head = f"[Table] {caption}".rstrip()
    return "\n" + "\n".join([head, *out]) + "\n"


def _link(m: re.Match[str]) -> str:
    target, _, label = m.group(1).partition("|")
    if re.match(r"^\s*(file|image|category)\s*:", target, re.I):
        return ""
    return (label or target).strip().lstrip(":")


def render(src: str) -> str:
    t = re.sub(r"<!--.*?-->", "", src, flags=re.S)
    t = re.sub(r"__[A-Z]+__", "", t)
    t = re.sub(r"<br\s*/?\s*>", _BR, t, flags=re.I)
    t = re.sub(r"<(gallery|imagemap)\b.*?</\1>", "", t, flags=re.S | re.I)
    t = re.sub(r"<ref\b[^>/]*/>", "", t, flags=re.I)
    t = re.sub(r"<ref\b[^>]*>(.*?)</ref>", r" [note: \1]", t, flags=re.S | re.I)
    # Files can hold links in their captions, so remove them before templates.
    t = re.sub(r"\[\[(?:File|Image):(?:[^\[\]]|\[\[[^\[\]]*\]\])*\]\]", "", t, flags=re.I)
    for _ in range(12):
        t, n = _INNER_TEMPLATE.subn(_template, t)
        if not n:
            break
    # Inside table cells a link's pipe must not look like a cell boundary.
    t = re.sub(r"\[\[([^\[\]]*)\]\]", _link, t)

    t = _html_tables(t)
    tables: list[str] = []

    def stash(m: re.Match[str]) -> str:
        tables.append(_table(m.group(1)))
        return f"{_TOKEN}{len(tables) - 1}{_TOKEN}"

    for _ in range(8):
        t, n = _INNER_TABLE.subn(stash, t)
        if not n:
            break
    token = re.compile(f"{_TOKEN}(\\d+){_TOKEN}")
    while token.search(t):
        t = token.sub(lambda m: tables[int(m.group(1))], t)

    t = re.sub(r"\[(?:https?:)?//\S+\s+([^\]]+)\]", r"\1", t)
    t = re.sub(r"'{2,5}", "", t)
    t = re.sub(r"</?[a-zA-Z][^<>]*>", "", t)
    t = html.unescape(t).replace("\xa0", " ").replace(_PIPE, "|").replace(_BR, "\n")
    t = re.sub(r"^(=+)\s*(.*?)\s*=+\s*$", lambda m: "#" * len(m[1]) + " " + m[2], t, flags=re.M)
    t = re.sub(r"[ \t]+$", "", t, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def sections(text: str) -> list[tuple[int, str, int, int]]:
    """Return (level, heading, start, end); a section includes its subsections."""
    heads = [(len(m[1]), m[2], m.start()) for m in re.finditer(r"^(#+) (.+)$", text, re.M)]
    out = []
    for i, (lv, name, start) in enumerate(heads):
        end = next((s for l, _, s in heads[i + 1:] if l <= lv), len(text))
        out.append((lv, name, start, end))
    return out
