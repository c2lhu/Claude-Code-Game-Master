#!/usr/bin/env python3
"""
AD&D 2e treasure types: what a monster carries and what its lair holds (DMG Tables 84-88).

Every Monstrous Manual entry has a TREASURE line: "L (C,O,Q×10,S)" is L on each orc and the
rest in the lair. Types A to I are lair hoards wherever they are written. The letters come from
the module's own block (--type) or from the 2e index by the creature's name.
"""

import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent))

COLUMNS = ("cp", "sp", "gp", "pp", "gems", "art", "magic")
_K = 1000
# type: (low, high, percent) for each column, or None; magic is (what, percent)
TYPES: Dict[str, Tuple] = {
    "A": ((1*_K, 3*_K, 25), (200, 2*_K, 30), (1*_K, 6*_K, 40), (300, 1800, 35), (10, 40, 60), (2, 12, 50), ("any 3", 30)),
    "B": ((1*_K, 6*_K, 50), (1*_K, 3*_K, 25), (200, 2*_K, 25), (100, 1*_K, 25), (1, 8, 30), (1, 4, 20), ("arms 1", 10)),
    "C": ((1*_K, 10*_K, 20), (1*_K, 6*_K, 30), None, (100, 600, 10), (1, 6, 25), (1, 3, 20), ("any 2", 10)),
    "D": ((1*_K, 6*_K, 10), (1*_K, 10*_K, 15), (1*_K, 3*_K, 50), (100, 600, 15), (1, 10, 30), (1, 6, 25),
          ("any 2, potion 1", 15)),
    "E": ((1*_K, 6*_K, 5), (1*_K, 10*_K, 25), (1*_K, 4*_K, 25), (300, 1800, 25), (1, 12, 15), (1, 6, 10),
          ("any 3, scroll 1", 25)),
    "F": (None, (3*_K, 18*_K, 10), (1*_K, 6*_K, 40), (1*_K, 4*_K, 15), (2, 20, 20), (1, 8, 10), ("no weapon 5", 30)),
    "G": (None, None, (2*_K, 20*_K, 50), (1*_K, 10*_K, 50), (3, 18, 30), (1, 6, 25), ("any 5", 35)),
    "H": ((3*_K, 18*_K, 25), (2*_K, 20*_K, 40), (2*_K, 20*_K, 55), (1*_K, 8*_K, 40), (3, 30, 50), (2, 20, 50), ("any 6", 15)),
    "I": (None, None, None, (100, 600, 30), (2, 12, 55), (2, 8, 50), ("any 1", 15)),
    "J": ((3, 24, 100),) + (None,) * 6,
    "K": (None, (3, 18, 100)) + (None,) * 5,
    "L": (None,) * 3 + ((2, 12, 100),) + (None,) * 3,
    "M": (None,) * 2 + ((2, 8, 100),) + (None,) * 4,
    "N": (None,) * 3 + ((1, 6, 100),) + (None,) * 3,
    "O": ((10, 40, 100), (10, 30, 100)) + (None,) * 5,
    "P": (None, (10, 60, 100), None, (1, 20, 100)) + (None,) * 3,
    "Q": (None,) * 4 + ((1, 4, 100),) + (None,) * 2,
    "R": (None, None, (2, 20, 100), (10, 60, 100), (2, 8, 100), (1, 3, 100), None),
    "S": (None,) * 6 + (("potion 1-8", 100),),
    "T": (None,) * 6 + (("scroll 1-4", 100),),
    "U": (None,) * 4 + ((2, 16, 90), (1, 6, 80), ("any 1", 70)),
    "V": (None,) * 6 + (("any 2", 100),),
    "W": (None, None, (5, 30, 100), (1, 8, 100), (2, 16, 60), (1, 8, 50), ("any 2", 60)),
    "X": (None,) * 6 + (("potion 2", 100),),
    "Y": (None, None, (200, 1200, 100)) + (None,) * 4,
    "Z": ((100, 300, 100), (100, 400, 100), (100, 600, 100), (100, 400, 100), (1, 6, 55), (2, 12, 50), ("any 3", 50)),
}
LAIR_ONLY = set("ABCDEFGHI")
POCKET = set("JKLMNOPQ")            # what each one has on them; the rest is one find for the group

_GEMS = ((25, 10), (50, 50), (70, 100), (90, 500), (99, 1000), (100, 5000))                     # Table 85
_GEM_STEPS = (.1, .5, 1, 5, 10, 50, 100, 500, 1000, 5000, 10000, 20000, 40000, 80000, 100000)   # Table 86
_ART = ((10, 10, 100), (25, 30, 180), (40, 100, 600), (50, 100, 1000), (60, 200, 1200), (70, 300, 1800), (80, 400, 2400),
        (85, 500, 3000), (90, 1000, 4000), (95, 1000, 6000), (99, 2000, 8000), (100, 2000, 12000))    # Table 87
_MAGIC = ((20, "potion"), (35, "scroll"), (40, "ring"), (41, "rod"), (42, "staff"), (45, "wand"), (46, "book"),
          (48, "jewelry"), (50, "cloak or robe"), (52, "boots or gloves"), (53, "girdle or helm"), (55, "bag or bottle"),
          (56, "dust or stone"), (57, "household item"), (58, "musical instrument"), (60, "weird stuff"),
          (75, "armor"), (100, "weapon"))                                                       # Table 88
_LISTS = {"potion": "List of Potions (DMG)", "ring": "List of Rings (DMG)", "rod": "List of Rods (DMG)",
          "staff": "List of Staves (DMG)", "wand": "List of Wands (DMG)",
          "book": "List of Magical Items: Books, Librams, Manuals, Tomes (DMG)",
          "jewelry": "List of Magical Items: Jewels, Jewelry, Phylacteries (DMG)",
          "cloak or robe": "List of Magical Items: Cloaks and Robes (DMG)",
          "boots or gloves": "List of Magical Items: Boots, Bracers, Gloves (DMG)",
          "girdle or helm": "List of Magical Items: Girdles, Hats, Helms (DMG)",
          "bag or bottle": "List of Magical Items: Bags, Bottles, Pouches, Containers (DMG)",
          "dust or stone": "List of Magical Items: Candles, Dusts, Ointments, Incense, and Stones (DMG)",
          "household item": "List of Magical Items: Household Items and Tools (DMG)",
          "musical instrument": "List of Magical Items: Musical Instruments (DMG)",
          "weird stuff": "List of Magical Items: The Weird Stuff (DMG)"}
_ARMOR = ((1, "banded mail"), (2, "brigandine"), (5, "chain mail"), (6, "field plate"), (7, "full plate"), (8, "leather armor"),
          (12, "plate mail"), (13, "ring mail"), (14, "scale mail"), (17, "shield"), (18, "splint mail"),
          (19, "studded leather"), (20, "special armor (Table 107)"))                           # Table 105
_WEAPON_A = ((1, "4d6 arrows"), (2, "3d6 arrows"), (3, "2d6 arrows"), (5, "axe"), (6, "battle axe"), (7, "2d10 bolts"),
             (8, "2d6 bolts"), (9, "3d4 sling bullets"), (12, "dagger"), (13, "3d4 darts"), (14, "flail"), (15, "1d2 javelins"),
             (16, "knife"), (17, "lance"), (19, "mace"), (20, "special weapon (Table 110)"))    # Table 108
_WEAPON_B = ((1, "military pick"), (2, "morning star"), (3, "pole arm"), (5, "scimitar"), (8, "spear"), (17, "sword"),
             (18, "trident"), (19, "warhammer"), (20, "special weapon (Table 110)"))
_PLUS = {"sword": ((2, -1), (10, 1), (14, 2), (17, 3), (19, 4), (20, 5)),                       # Tables 109, 106
         "weapon": ((2, -1), (14, 1), (19, 2), (20, 3)), "armor": ((2, -1), (10, 1), (14, 2), (17, 3), (19, 4), (20, 5))}


def _on(table, roll):
    return next(row[1] if len(row) == 2 else row[1:] for row in table if roll <= row[0])


def amount(low: int, high: int, rng: Any = random) -> int:
    """'200-2,000' is 2d10 x 100: the dice the book's ranges are made of."""
    unit = 1
    while low % (unit * 10) == 0 and high % (unit * 10) == 0:
        unit *= 10
    dice, sides = low // unit, high // low
    if high % low:
        return rng.randint(low // unit, high // unit) * unit
    return sum(rng.randint(1, sides) for _ in range(dice)) * unit


# ---------------------------------------------------------------- reading "L (C,O,Q×10,S)"

_CODE = re.compile(r"(?<![A-Za-z])([A-Z])(?:\s*-\s*([A-Z]))?(?![a-wyzA-Z])\s*(?:\(?\s*[x×]\s*(\d+|½|¼|1/2|1/4)\s*\)?)?")
_LAIR_WORDS = r"lair|clan|family|tribe|community|communal|group|hoard|in lair"


def parse(text: str) -> Dict[str, Any]:
    """{'each': [(letter, times)], 'lair': [...], 'note': what the letters don't say}."""
    text = re.sub(r"\{\{frac\|1\|2\}\}", "½", str(text or "")).replace("{{br}}", ";")
    out: Dict[str, Any] = {"each": [], "lair": [], "note": ""}
    if re.fullmatch(r"\s*(nil|none|0|-|—)?\s*\.?\s*", text, re.I):
        return out
    if "%" in text:                     # 'Incidental (10% chance each of J, K, M)': its own odds, not the table's
        return {**out, "note": text.strip()}
    # 'Individual: M; Lair: B' and 'Q; D in lair' say which is which in words
    chunks: List[Tuple[str, str]] = []
    depth_free = re.sub(r"\(\s*([x×]\s*[\d½¼/]+)\s*\)", r" \1", text)          # 'Q (×5)' is a multiplier
    for part in re.split(r";", depth_free):
        where = "lair" if re.search(rf"\b(?:{_LAIR_WORDS})\b", part, re.I) else "each"
        if re.search(r"\blair\b", part, re.I) and re.search(r"\bindividual", part, re.I):   # 'C (Lair), M (Individual)'
            for letter, word in re.findall(r"([A-Z](?:\s*,\s*[A-Z])*)\s*\((lair|individual)[^)]*\)", part, re.I):
                chunks.append(("lair" if word.lower() == "lair" else "each", letter))
            continue
        for inside in re.findall(r"\(([^()]*(?:\([^()]*\)[^()]*)*)\)", part):
            chunks.append(("lair", inside))
        chunks.append((where, re.sub(r"\([^()]*(?:\([^()]*\)[^()]*)*\)", " ", part)))
    # "D,Q×5,S (L,M)" is the other way round: a hoard first, and what each one carries in brackets
    if ";" not in depth_free and not re.search(rf"\b(?:{_LAIR_WORDS})\b", text, re.I) and chunks:
        hoard = lambda chunk: any(m[1] in LAIR_ONLY for m in _CODE.finditer(chunk))
        if hoard(chunks[-1][1]):
            chunks = [("lair" if hoard(c) else "each", c) for _, c in chunks[:-1]] + [("lair", chunks[-1][1])]
    left = []
    for where, chunk in chunks:
        words = re.sub(rf"\b(?:individuals?|per|and|or|in|each|magic(?:al)? (?:items )?only|{_LAIR_WORDS})\b", " ", chunk, flags=re.I)
        for m in _CODE.finditer(words):
            first, last = m[1], m[2] or m[1]
            times = {"½": .5, "1/2": .5, "¼": .25, "1/4": .25}.get(m[3] or "", None)
            times = times if times is not None else int(m[3]) if m[3] else 1
            for letter in (chr(c) for c in range(ord(first), ord(last) + 1)):
                out["lair" if letter in LAIR_ONLY else where].append((letter, times))
        rest = re.sub(r"[\s,.:;×%\d½¼()/-]+", " ", _CODE.sub(" ", words)).strip()
        if len(rest) > 2 and rest.lower() not in ("nil", "none"):
            left.append(rest)
    if left or re.search(r"\bonly\b", text, re.I):
        out["note"] = text.strip()
    return out


# ---------------------------------------------------------------- rolling

def gem(rng: Any = random) -> float:
    value = _on(_GEMS, rng.randint(1, 100))
    if rng.randint(1, 10) > 1:
        return value
    change = rng.randint(1, 6)
    if change in (1, 6):
        at, step = _GEM_STEPS.index(value), 1 if change == 1 else -1
        places = 1
        while rng.randint(1, 6) == change:
            places += 1
        if step < 0:
            places = min(places, 5)
        return _GEM_STEPS[max(0, min(len(_GEM_STEPS) - 1, at + step * places))]
    return {2: value * 2, 3: value * (1 + rng.randint(1, 6) / 10), 4: value * (1 - rng.randint(1, 4) / 10), 5: value / 2}[change]


def art(rng: Any = random) -> int:
    return amount(*_on(_ART, rng.randint(1, 100)), rng)


def _dice_in(text: str, rng: Any) -> str:
    return re.sub(r"^(\d+)d(\d+)", lambda m: str(sum(rng.randint(1, int(m[2])) for _ in range(int(m[1])))), text)


def _from_list(kind: str, rng: Any) -> str:
    """One of the DMG's items of that kind, from the index; '' without one."""
    try:
        from adnd2e_wiki import store
        from wiki2e import index_path
        if not index_path().is_file():
            return ""
        row = store.by_title(store.connect(index_path()), _LISTS[kind])
        names = re.findall(r"(?m)^\*+\s*\[\[[^\]|]*\|?([^\]]*)\]\]", store.source(row)) if row is not None else []
        return rng.choice([n for n in names if n.strip()]).strip() if names else ""
    except Exception:
        return ""


def magic(what: str = "any", rng: Any = random) -> str:
    if what == "arms":
        kind = rng.choice(("armor", "weapon"))
    elif what in ("potion", "scroll"):
        kind = what
    else:
        kind = _on(_MAGIC, rng.randint(1, 100))
        while what == "no weapon" and kind == "weapon":
            kind = _on(_MAGIC, rng.randint(1, 100))
    if kind in ("armor", "weapon"):
        thing = _on(_ARMOR, rng.randint(1, 20)) if kind == "armor" else \
            _dice_in(_on(_WEAPON_A if rng.randint(1, 6) <= 2 else _WEAPON_B, rng.randint(1, 20)), rng)
        if "special" in thing:
            return thing
        plus = _on(_PLUS["armor" if kind == "armor" else "sword" if thing in ("sword", "scimitar") else "weapon"], rng.randint(1, 20))
        return f"{thing} {plus:+d}" + (" (cursed)" if plus < 0 else "")
    if kind == "scroll":
        return "scroll (choose: spells, protection, map or curse; \"Scrolls (DMG)\")"
    return _from_list(kind, rng) or f"{kind} (choose from the DMG)"


def roll_type(letter: str, times: float = 1, rng: Any = random) -> Dict[str, Any]:
    """One roll of a treasure type: coins, gem and art values, magic items."""
    haul: Dict[str, Any] = {"coins": {}, "gems": [], "art": [], "magic": []}
    for column, cell in zip(COLUMNS, TYPES[letter]):
        if not cell or rng.randint(1, 100) > cell[-1]:
            continue
        if column == "magic":
            for part in cell[0].split(", "):
                what, n = part.rsplit(" ", 1)
                n = amount(*map(int, n.split("-")), rng) if "-" in n else int(n)
                haul["magic"] += [magic(what, rng) for _ in range(max(1, round(n * times)))]
            continue
        n = round(amount(cell[0], cell[1], rng) * times)
        if column == "gems":
            haul["gems"] += [gem(rng) for _ in range(n)]
        elif column == "art":
            haul["art"] += [art(rng) for _ in range(n)]
        elif n:
            coin = rng.choice(("pp", "ep")) if column == "pp" else column      # 'platinum or electrum: DM's choice'
            haul["coins"][coin] = haul["coins"].get(coin, 0) + n
    return haul


def _add(into: Dict[str, Any], haul: Dict[str, Any]) -> None:
    for coin, n in haul["coins"].items():
        into["coins"][coin] = into["coins"].get(coin, 0) + n
    for key in ("gems", "art", "magic"):
        into[key] += haul[key]


def usual_number(text: str) -> float:
    """The middle of 'No. Appearing' ('30-300 (3d10×10)' -> 165); 0 when it gives none."""
    m = re.search(r"(\d[\d,]*)\s*(?:-|–|to)\s*(\d[\d,]*)", str(text or ""))
    if m:
        return (int(m[1].replace(",", "")) + int(m[2].replace(",", ""))) / 2
    m = re.match(r"\s*(\d+)\b(?!\s*d)", str(text or ""))
    return float(m[1]) if m else 0


def treasure(kind: str, count: int = 1, lair: bool = False, bodies: bool = True, appearing: str = "",
             rng: Any = random) -> Dict[str, Any]:
    """What `count` of them carry and, with `lair`, what the lair holds.

    Coins and loose gems (J to Q) are on each of them; the other small types are one find for
    the group. A lair of fewer than the usual number holds less (MM: adjust downward).
    """
    types = parse(kind)
    empty = lambda: {"coins": {}, "gems": [], "art": [], "magic": []}
    out: Dict[str, Any] = {"types": types, "carried": empty(), "lair": empty(), "part": 1.0}
    if bodies:
        for letter, times in types["each"]:
            for _ in range(count if letter in POCKET else 1):
                _add(out["carried"], roll_type(letter, times, rng))
    if lair:
        usual = usual_number(appearing)
        out["part"] = part = min(1.0, count / usual) if usual else 1.0
        for letter, times in types["lair"]:
            _add(out["lair"], roll_type(letter, times, rng))
        if part < 1:
            found = out["lair"]
            found["coins"] = {c: round(n * part) for c, n in found["coins"].items() if round(n * part)}
            for key in ("gems", "art", "magic"):
                found[key] = [x for x in found[key] if rng.random() < part]
    return out


# ---------------------------------------------------------------- the creature's own line

def _table_rows(table: str) -> List[List[str]]:
    """A wiki table's rows of cells, written on one line ('| a || b') or one below the other."""
    clean = lambda c: re.sub(r"\s+", " ", re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]|'{2,}|<[^>]*>", r"\1", c).replace("{{br}}", " ")).strip()
    return [[clean(c) for c in re.split(r"\n\s*[|!]|\|\||!!", "\n" + row.strip())[1:]] for row in re.split(r"\n\|-[^\n]*", table)]


def _from_wikitables(source: str, title: str) -> List[Dict[str, str]]:
    """Family pages keep their kinds in a table: a row of names, 'Treasure:', 'No. Appearing:'."""
    found = []
    for table in re.findall(r"\{\|[^\n]*(\n.*?)\n\|\}", source, re.S):
        names, treasures, appearing = [], [], []
        for cells in _table_rows(table):
            head = cells[0].lower().rstrip(": ") if cells else ""
            if head == "treasure":
                treasures = cells[1:]
            elif re.fullmatch(r"(no\.?|number) appearing", head):
                appearing = cells[1:]
            elif not names and not head and len(cells) > 1:
                names = cells[1:]
        for i, value in enumerate(treasures):
            kind = names[i] if i < len(names) else ""
            found.append({"name": f"{title}, {kind}" if kind else title, "kind": kind, "treasure": value, "page": title,
                          "appearing": appearing[i] if i < len(appearing) else ""})
    return [r for r in found if r["treasure"]]


def _entries(page: Any, store: Any) -> List[Dict[str, str]]:
    """Every kind on a creature's page with its TREASURE line."""
    source, title = store.source(page), page["title"]
    numbers = sorted(set(re.findall(r"\|\s*treasure(\d*)\s*=", source, re.I)), key=lambda n: int(n or 0))
    if not numbers:
        return _from_wikitables(source, re.sub(r"\s*\((?:MM|Creature)\)$", "", title))
    field = lambda key, n: next(iter(re.findall(
        rf"\|\s*{key}{n}\s*=[ \t]*(.*?)\s*(?=\n\s*\||\|\s*\w+\s*=|\n|\}}\}}\s*$|$)", source, re.I)), "")
    rows = [{"name": field("name", n) or title, "kind": field("name", n), "page": title, "appearing": field("numberappearing", n),
             "treasure": field("treasure", n).replace("[[", "").replace("]]", "")} for n in numbers]
    return [r for r in rows if r["treasure"]] or rows


def look_up(name: str) -> List[Dict[str, str]]:
    """The kinds of a creature with their TREASURE and NO. APPEARING, the Monstrous Manual's page first."""
    from adnd2e_wiki import store
    from wiki2e import _excluded_books, _left_out, find, index_path
    if not index_path().is_file():
        raise ValueError("there is no 2e index here (gm-rules.sh setup-2e): give the letters with --type")
    con, books = store.connect(index_path()), _excluded_books()
    def manual(page):                   # 0 the Monstrous Manual's, 1 a page that names no source, 2 another book's
        named = re.search(r"\|\s*source\d*\s*=([^\n]*)", store.source(page), re.I)
        return 1 if not named else 0 if "Monstrous Manual" in named[1] else 2
    for page, _ in sorted(find(con, name, books), key=lambda f: (bool(_left_out(f[0], books)), manual(f[0]))):
        rows = _entries(page, store)
        if rows:
            return rows
    # 'Bandit' and 'Ju-ju zombie' are kinds on a family's page: look for one with that name
    asked = _words(name)
    for page in sorted(store.search(con, " ".join(f'"{w}"' for w in asked), 200), key=lambda p: (not p["title"].endswith("(MM)"), manual(p))):
        if _left_out(page, books) or "Card Set" in page["title"]:
            continue
        rows = _entries(page, store)
        if any(asked <= _words(r["name"] + " " + r["kind"]) for r in rows):
            return rows
    return []


def _words(text: str) -> set:
    """'Giant Rats' and 'Rat, Giant' are the same two words."""
    return {w if w.endswith("ss") else re.sub(r"s$", "", w) for w in re.findall(r"[a-z0-9'-]+", str(text).lower())}


def pick(name: str) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    rows = look_up(name)
    if not rows:
        raise ValueError(f"no monster entry with a treasure line for '{name}': try its book name, or --type \"M (D)\"")
    asked = _words(name)
    score = lambda r: (asked == _words(r["name"]), asked == _words(r["kind"]), asked <= _words(r["name"] + " " + r["kind"]),
                       len(asked & _words(r["kind"])))
    return max(rows, key=score), rows          # the first of equals: the common kind


# ---------------------------------------------------------------- printing

def _grouped(values: List[float]) -> List[Tuple[float, int]]:
    seen: Dict[float, int] = {}
    for v in values:
        v = int(v) if v == int(v) else round(v, 1)
        seen[v] = seen.get(v, 0) + 1
    return sorted(seen.items(), reverse=True)


def describe(haul: Dict[str, Any]) -> List[str]:
    rows = []
    if haul["coins"]:
        rows.append("coins: " + ", ".join(f"{haul['coins'][c]} {c}" for c in ("pp", "gp", "ep", "sp", "cp") if haul["coins"].get(c)))
    for key, word in (("gems", "gem"), ("art", "object of art")):
        if haul[key]:
            rows.append(f"{word}s: " + ", ".join(f"{n} x {v} gp" if n > 1 else f"{v} gp" for v, n in _grouped(haul[key])))
    if haul["magic"]:
        rows.append(f"magic, {len(haul['magic'])} (GM ONLY until identified): " + "; ".join(haul["magic"]))
    return rows or ["nothing"]


def command(args: Any) -> Tuple[Dict[str, Any], List[str]]:
    """The `treasure` action of gm-adnd2e.sh."""
    count, kind, appearing, lines = max(1, args.count), args.type, args.appearing or "", []
    who = args.name or "They"
    if kind is None:
        if not args.name:
            raise ValueError("name the creature, or give the module's letters with --type")
        row, rows = pick(args.name)
        kind, appearing, who = row["treasure"], appearing or row["appearing"], row["name"]
        others = [f"{r['name']}: {r['treasure']}" for r in rows if r is not row]
        lines.append(f"{row['page']}: treasure {kind or 'not given'}; usually {appearing or '?'} together"
                     + (f". Also on the page: {'; '.join(others[:6])}" if others else ""))
    out = treasure(kind, count, args.lair, not args.lair_only, appearing)
    types = out["types"]
    if not args.lair_only:
        lines.append(f"ON THE BODIES of {count} ({who}): " + ("; ".join(describe(out["carried"])) if types["each"] else "nothing by the book"))
    if args.lair:
        less = f", {round(out['part'] * 100)}% of a full lair's" if out["part"] < 1 else ""
        lines.append(f"IN THE LAIR{less}: " + ("; ".join(describe(out["lair"])) if types["lair"] else "nothing by the book"))
    elif types["lair"]:
        lines.append("They have a lair with more (roll it with --lair when the party searches it)")
    if types["note"]:
        lines.append(f"The book adds words of its own, \"{types['note']}\": read the entry and rule on it")
    return out, lines
