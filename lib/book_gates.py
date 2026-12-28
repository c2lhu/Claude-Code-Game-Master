#!/usr/bin/env python3
"""
Book gates — what the module itself holds back, kept in front of the GM.

A module says in passing what must not come too soon ("Do not allow the PCs to discover this
passage yet"), often a page away from the scene being played. This finds those sentences by
their wording, keeps the ones the GM picks as line numbers of the book, and shows them in the
scene context until they open. Line numbers and letters, because the player sees the commands.
"""

import bisect
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent))

from entity_manager import EntityManager

GATES_FILE = "book-gates.json"
BOOK_FILES = ("source/current-document.txt", "current-document.txt", "book-text.txt")
PASSAGE_CHARS = 520

_P = r"(?:PCs?|players?|characters|heroes|party|adventurers|cutters|bashers|bloods|group)"
_GATE = [re.compile(x, re.I) for x in (
    rf"\b(?:do|does|should|must) ?n[o'’]t (?:\w+ )?(?:allow|let|permit)\b[^.]{{0,40}}\b{_P}\b",
    rf"\b(?:don.?t|never) (?:allow|let|permit)\b[^.]{{0,40}}\b{_P}\b",
    rf"\b{_P}\b[^.]{{0,50}}\b(?:won.?t|will not|cannot|can.?t|should not|shouldn.?t|must not|aren.?t|are not)\b"
    r"[^.]{0,60}\b(?:until|yet|before|unless)\b",
    r"\b(?:until|before) (?:Part|Chapter|Act|Scene|Section) [IVX1l\d]+",
    r"\b(?:far |much )?too (?:early|soon) (?:in|for|to)\b",
    rf"\bdiscourag\w+\b[^.]{{0,40}}\b{_P}\b",
    rf"\b{_P}\b[^.]{{0,80}}\b(?:too (?:powerful|strong|tough|weak|low)|no match for|outclassed|overmatched)\b",
    rf"\btoo (?:powerful|strong|tough|much) for (?:the |most )?{_P}\b",
    rf"\bIf (?:the )?{_P} (?:insist|skip|bypass|ignore|decide to (?:explore|enter|skip|head|go|attack|leave)|"
    r"(?:try|attempt) to (?:leave|skip|bypass|enter|go))\b",
    rf"\bonly (?:after|once|when|if) (?:all )?(?:of )?(?:the )?{_P}\b",
    rf"\bnot to (?:allow|let|permit)\b[^.]{{0,20}}\b{_P}\b",
    rf"\b{_P} must (?:first|have|find|learn|obtain|recover|possess|discover)\b",
)]
_LEVEL = re.compile(
    r"\b(?:characters?|PCs|adventurers|heroes|party|players)\b[^.]{0,40}\blevels? \d[^.]{0,30}"
    r"|\b(?:characters?|PCs|adventurers|heroes|party)\b[^.]{0,30}\b\d+(?:st|nd|rd|th)\b[^.]{0,20}\blevels?\b"
    r"|\b\d+(?:st|nd|rd|th)[^.]{0,25}\blevel\b[^.]{0,20}(?:characters|party|adventurers|PCs)", re.I)


def parse_lines(text: str) -> Tuple[int, int]:
    """'1874-1882' or '1874' -> (1874, 1882)."""
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-–:,]\s*(\d+))?\s*", str(text))
    if not m:
        raise ValueError(f"'{text}' is not a line range; write it as 1874-1882")
    a, b = int(m[1]), int(m[2] or m[1])
    return min(a, b), max(a, b)


class _Span:
    """Wrapped, hyphenated book lines as running text that still knows its line numbers."""

    def __init__(self, lines: List[str], first: int):
        self.first, self.starts, parts, size = first, [], [], 0
        for raw in lines:
            self.starts.append(size)
            s = raw.strip()
            s = s[:-1] if len(s) > 2 and s.endswith("-") and s[-2].isalpha() else s + " "
            parts.append(s)
            size += len(s)
        self.text = "".join(parts)

    def line(self, pos: int) -> int:
        return bisect.bisect_right(self.starts, pos) - 1 + self.first

    def passage(self, start: int, end: int) -> Tuple[int, int]:
        """The sentence, with the one before it and the two after it."""
        a = self.text.rfind(". ", 0, max(0, start - 1))
        a = self.text.rfind(". ", 0, a) if a > 0 else -1
        a = max(a + 2 if a >= 0 else 0, start - PASSAGE_CHARS // 2)
        b = end
        for _ in range(3):
            nxt = self.text.find(". ", b)
            if nxt < 0:
                b = len(self.text)
                break
            b = nxt + 1
        return a, max(end, min(b, start + PASSAGE_CHARS))


class BookGates(EntityManager):
    def __init__(self, world_state_dir: str = None):
        super().__init__(world_state_dir)
        self._lines: Optional[List[str]] = None

    # ---- storage
    def data(self) -> Dict[str, Any]:
        d = self.json_ops.load_json(GATES_FILE) or {}
        return {"chapter": d.get("chapter") or {}, "held": d.get("held") or {}}

    def _save(self, d: Dict[str, Any]) -> None:
        self.json_ops.save_json(GATES_FILE, d)

    def has_book(self) -> bool:
        return any((self.campaign_dir / f).is_file() for f in BOOK_FILES)

    def book(self) -> List[str]:
        if self._lines is None:
            self._lines = []
            for f in BOOK_FILES:
                path = self.campaign_dir / f
                if path.is_file():
                    self._lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
                    break
        return self._lines

    # ---- reading the book
    def _span(self, lines: Tuple[int, int] = None) -> _Span:
        book = self.book()
        if lines is None:
            ch = self.data()["chapter"].get("lines")
            lines = tuple(ch) if ch else (1, len(book))
        a, b = max(1, lines[0]), min(len(book), lines[1])
        return _Span(book[a - 1:b], a)

    def scan(self, lines: Tuple[int, int] = None, about: str = None) -> List[Dict[str, Any]]:
        """Passages where the book holds something back, in order, overlapping ones as one."""
        span = self._span(lines)
        hits = sorted(span.passage(m.start(), m.end()) for rx in _GATE for m in rx.finditer(span.text))
        merged: List[List[int]] = []
        for a, b in hits:
            if merged and a < merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        out = [{"lines": [span.line(a), span.line(max(a, b - 1))], "text": " ".join(span.text[a:b].split())}
               for a, b in merged]
        if about:
            # every word of the name, so 'Old Cemetery' is not every cemetery in the book
            words = [w for w in re.findall(r"\w{4,}", about.lower()) if w not in ("with", "from", "near", "under")]
            out = [p for p in out if words and all(w in p["text"].lower() for w in words)]
        return out

    def levels(self, lines: Tuple[int, int] = None) -> List[Dict[str, Any]]:
        span = self._span(lines)
        return [{"line": span.line(m.start()), "text": " ".join(m[0].split())}
                for m in _LEVEL.finditer(span.text)]

    def text_of(self, gate: Dict[str, Any]) -> str:
        if gate.get("note"):
            return gate["note"]
        a, b = gate["lines"]
        return " ".join(_Span(self.book()[a - 1:b], a).text.split())

    # ---- what the GM keeps
    def set_chapter(self, lines: Tuple[int, int], levels: Tuple[int, int] = None, total: int = None) -> Dict:
        """The part of the book in play. What the last one still held goes with it."""
        chapter = {"lines": list(lines)}
        if levels:
            chapter["levels"] = list(levels)
        if total:
            chapter["total"] = int(total)
        old = self.data()
        same = old["chapter"].get("lines") == chapter["lines"]
        self._save({"chapter": chapter, "held": old["held"] if same else {}})
        return chapter

    def hold(self, lines: Tuple[int, int] = None, note: str = None) -> str:
        d = self.data()
        if lines:
            if lines[1] > len(self.book()):
                raise ValueError(f"the book has {len(self.book())} lines")
            if lines[1] - lines[0] > 40:
                raise ValueError("hold the few lines that say it (40 at most)")
            for label, g in d["held"].items():
                if g.get("lines") == list(lines):
                    return label
        n = len(d["held"])
        label = chr(65 + n % 26) + (str(n // 26 + 1) if n >= 26 else "")
        d["held"][label] = {"lines": list(lines)} if lines else {"note": note}
        self._save(d)
        return label

    def open(self, label: str) -> None:
        d = self.data()
        key = label.strip().upper()
        if key not in d["held"]:
            raise ValueError(f"nothing is held as '{label}' ({', '.join(d['held']) or 'the list is empty'})")
        d["held"][key]["open"] = True
        self._save(d)

    def held(self) -> Dict[str, Dict[str, Any]]:
        return {k: g for k, g in self.data()["held"].items() if not g.get("open")}

    # ---- the party against the chapter
    def party_levels(self) -> List[int]:
        def level(sheet):
            found = re.findall(r"\d+", str((sheet or {}).get("level", "")))
            return sum(map(int, found)) if found else 0
        hero = self.json_ops.load_json("character.json") or {}
        out = [level(hero)] if hero.get("name") and hero.get("status") != "dead" else []
        for npc in (self.json_ops.load_json("npcs.json") or {}).values():
            if isinstance(npc, dict) and npc.get("is_party_member") and npc.get("status") != "dead":
                out.append(level(npc.get("character_sheet")))
        return [n for n in out if n]

    def strength(self) -> str:
        """One line for the GM: the levels the book expects and the levels at the table."""
        ch, party = self.data()["chapter"], self.party_levels()
        if not (ch.get("levels") or ch.get("total")) or not party:
            return ""
        want = []
        if ch.get("levels"):
            want.append("levels {}-{}".format(*ch["levels"]))
        if ch.get("total"):
            want.append(f"{ch['total']} levels in all")
        line = (f"The book expects {', '.join(want)}; the party is {len(party)} strong, levels "
                f"{', '.join(map(str, party))} ({sum(party)} in all)")
        low = (ch.get("levels") and sum(party) / len(party) < ch["levels"][0]) or \
              (ch.get("total") and sum(party) < ch["total"])
        return line + (". BELOW IT: the chapter's side matters come first, its last act later" if low else "")

    def render(self) -> str:
        """The scene-context block ('' when nothing is kept)."""
        lines = [x for x in [self.strength()] if x]
        for label, gate in self.held().items():
            where = " (lines {}-{})".format(*gate["lines"]) if gate.get("lines") else ""
            lines.append(f"{label}{where}: {self.text_of(gate)}")
        if not lines:
            return ""
        return "\n".join(["--- THE BOOK HOLDS BACK (GM only; the story holds it, never a warning, never a menu "
                          "option; `gm-gates.sh open <letter>` once it is earned) ---"] + lines)

    def on_arrival(self, place: str) -> List[Dict[str, Any]]:
        """Passages of this chapter about a place just entered that the GM has not dealt with."""
        d = self.data()
        if not d["chapter"].get("lines"):
            return []
        known = [g["lines"] for g in d["held"].values() if g.get("lines")]
        return [p for p in self.scan(about=place)
                if not any(a <= p["lines"][1] and p["lines"][0] <= b for a, b in known)][:2]


def _show(passages: List[Dict[str, Any]]) -> None:
    for p in passages:
        print("{}-{}: {}".format(*p["lines"], p["text"]))


def main():
    import argparse
    from cli_output import wants_json, strip_json_flag, emit

    parser = argparse.ArgumentParser(description="What the module itself holds back")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("chapter", help="The part of the book in play")
    p.add_argument("lines")
    p.add_argument("--levels", help="as the book says, e.g. 1-3")
    p.add_argument("--total", type=int, help="levels in all, if the book gives that")
    p = sub.add_parser("scan", help="Find the passages")
    p.add_argument("lines", nargs="?")
    p.add_argument("--about", help="only those that name this place or thing")
    p = sub.add_parser("hold", help="Keep passages in the scene context")
    p.add_argument("lines", nargs="*")
    p.add_argument("--note", help="for a world with no book")
    p = sub.add_parser("open", help="It was earned")
    p.add_argument("labels", nargs="+")
    sub.add_parser("list", help="What is still held")

    json_mode = wants_json()
    args = parser.parse_args(strip_json_flag(sys.argv[1:]))
    gates = BookGates()
    try:
        if args.action in ("chapter", "scan") and not gates.has_book():
            raise ValueError("this campaign has no book text; keep your own with: hold --note \"...\"")
        if args.action == "chapter":
            lines = parse_lines(args.lines)
            gates.set_chapter(lines, parse_lines(args.levels) if args.levels else None, args.total)
            found = gates.scan()
            if json_mode:
                return emit({"chapter": gates.data()["chapter"], "passages": found}, json_mode=True)
            print(f"[SUCCESS] chapter: lines {lines[0]}-{lines[1]}")
            if not args.levels:
                for hit in gates.levels()[:4]:
                    print(f"[LEVELS?] {hit['line']}: {hit['text']}")
            print(gates.strength())
            print(f"{len(found)} passages where the book may hold something back. Keep those that do: "
                  "gm-gates.sh hold 120-125 340-348")
            _show(found)
            if len(found) < 4:
                print("Few passages: here the order of the scenes is the gate. Read the scene list and hold the "
                      "lines that say what starts the last act.")
        elif args.action == "scan":
            found = gates.scan(parse_lines(args.lines) if args.lines else None, args.about)
            if json_mode:
                return emit(found, json_mode=True)
            _show(found)
            print(f"({len(found)} passages)")
        elif args.action == "hold":
            if not args.lines and not args.note:
                raise ValueError("give the line ranges, or --note \"...\"")
            labels = [gates.hold(parse_lines(x)) for x in args.lines]
            if args.note:
                labels.append(gates.hold(note=args.note))
            print(f"[SUCCESS] held: {', '.join(labels)}")
        elif args.action == "open":
            for label in args.labels:
                gates.open(label)
            print(f"[SUCCESS] open: {', '.join(x.upper() for x in args.labels)}")
        else:
            if json_mode:
                return emit(gates.data(), json_mode=True)
            print(gates.render() or "Nothing is held.")
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
