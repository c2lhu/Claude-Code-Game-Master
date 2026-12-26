#!/usr/bin/env python3
"""
AD&D 2nd Edition calculator: THAC0 attacks, five saves, roll-under checks,
percentile rolls, initiative (LOW goes first), class math, thief skills.

Pure arithmetic and dice: reads the kit's house rules, writes nothing. Tables are
the PHB/DMG ones (THAC0 38-39, saves 60, abilities 1-3, experience 14/20/23/25,
thief skills 26-29).

  attack --thac0 15 --ac 3 --dmg 1d8+3 [--hit 2] [--attacks 2] [--mult 3]
  save   "Thora:fighter 10 +3" "Troll:hd 6+6" "Slime:hd 4 mindless" --vs spell [--half 28]
  check  "Strength:16" "Swimming:14-2"          roll 1d20, equal or under succeeds
  pct    "Magic resistance:90" "Hide in shadows:35"
  init   "Thora:5" "Trolls:6"                   1d10 + modifier each, lowest first
         "Party/Thora:5" "Party/Mage:3" "Foes/Trolls:6"   one die per side
  build  "fighter 5/mage 5" --abilities str=18/76,dex=16,con=15 [--specialist]
  thief  --dex 17 --race elf --armor none
"""

import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent))

from d35 import _TERM, roll

# ---------------------------------------------------------------- tables

# THAC0 = 20 - points * ((level - 1) // levels)
_THAC0_RATE = {"warrior": (1, 1), "priest": (2, 3), "rogue": (1, 2), "wizard": (1, 3)}

SAVE_KINDS = ["death", "wand", "petrification", "breath", "spell"]
_SAVE_ALIASES = {
    "death": "death", "poison": "death", "paralyzation": "death", "paralysis": "death", "ppd": "death",
    "wand": "wand", "rod": "wand", "staff": "wand", "rsw": "wand",
    "petrification": "petrification", "polymorph": "petrification", "pp": "petrification",
    "breath": "breath", "bw": "breath", "spell": "spell", "spells": "spell", "sp": "spell",
}
# (highest level of the row, the five numbers in SAVE_KINDS order)
_SAVES = {
    "priest": [(3, (10, 14, 13, 16, 15)), (6, (9, 13, 12, 15, 14)), (9, (7, 11, 10, 13, 12)),
               (12, (6, 10, 9, 12, 11)), (15, (5, 9, 8, 11, 10)), (18, (4, 8, 7, 10, 9)),
               (None, (2, 6, 5, 8, 7))],
    "rogue": [(4, (13, 14, 12, 16, 15)), (8, (12, 12, 11, 15, 13)), (12, (11, 10, 10, 14, 11)),
              (16, (10, 8, 9, 13, 9)), (20, (9, 6, 8, 12, 7)), (None, (8, 4, 7, 11, 5))],
    "warrior": [(0, (16, 18, 17, 20, 19)), (2, (14, 16, 15, 17, 17)), (4, (13, 15, 14, 16, 16)),
                (6, (11, 13, 12, 13, 14)), (8, (10, 12, 11, 12, 13)), (10, (8, 10, 9, 9, 11)),
                (12, (7, 9, 8, 8, 10)), (14, (5, 7, 6, 5, 8)), (16, (4, 6, 5, 4, 7)),
                (None, (3, 5, 4, 4, 6))],
    "wizard": [(5, (14, 11, 13, 15, 12)), (10, (13, 9, 11, 13, 10)), (15, (11, 7, 9, 11, 8)),
               (20, (10, 5, 7, 9, 6)), (None, (8, 3, 5, 7, 4))],
}

_FIGHTER_XP = [2000, 4000, 8000, 16000, 32000, 64000, 125000] + [250000 * i for i in range(1, 13)]
_KNIGHT_XP = [2250, 4500, 9000, 18000, 36000, 75000, 150000] + [300000 * i for i in range(1, 13)]
_WIZARD_XP = [2500, 5000, 10000, 20000, 40000, 60000, 90000, 135000, 250000] + \
             [375000 * i for i in range(1, 11)]
_CLERIC_XP = [1500, 3000, 6000, 13000, 27500, 55000, 110000] + [225000 * i for i in range(1, 13)]
_DRUID_XP = [2000, 4000, 7500, 12500, 20000, 35000, 60000, 90000, 125000, 200000, 300000,
             750000, 1500000, 3000000, 3500000]   # past 16th a hierophant counts anew
_ROGUE_XP = [1250, 2500, 5000, 10000, 20000, 40000, 70000, 110000, 160000] + \
            [220000 * i for i in range(1, 11)]

# group, hit die, levels that roll a die, hp per level after that, XP for levels 2, 3, ...
_WARRIOR, _PRIEST, _WIZARD, _ROGUE = (("warrior", 10, 9, 3), ("priest", 8, 9, 2),
                                      ("wizard", 4, 10, 1), ("rogue", 6, 10, 2))
CLASSES: Dict[str, Tuple] = {
    "fighter": _WARRIOR + (_FIGHTER_XP,), "paladin": _WARRIOR + (_KNIGHT_XP,),
    "ranger": _WARRIOR + (_KNIGHT_XP,),
    "cleric": _PRIEST + (_CLERIC_XP,), "priest": _PRIEST + (_CLERIC_XP,), "druid": _PRIEST + (_DRUID_XP,),
    "thief": _ROGUE + (_ROGUE_XP,), "bard": _ROGUE + (_ROGUE_XP,),
    **{name: _WIZARD + (_WIZARD_XP,) for name in (
        "mage", "wizard", "abjurer", "conjurer", "diviner", "enchanter", "illusionist",
        "invoker", "necromancer", "transmuter")},
}

# score -> (to hit, damage); exceptional strength by the top of its percentile band
_STR = {1: (-5, -4), 2: (-3, -2), 3: (-3, -1), 4: (-2, -1), 5: (-2, -1), 6: (-1, 0), 7: (-1, 0),
        16: (0, 1), 17: (1, 1), 18: (1, 2), 19: (3, 7), 20: (3, 8), 21: (4, 9), 22: (4, 10),
        23: (5, 11), 24: (6, 12), 25: (7, 14)}
_STR_18 = [(50, (1, 3)), (75, (2, 3)), (90, (2, 4)), (99, (2, 5)), (100, (3, 6))]
# score -> (reaction and missile attack, AC); lower AC is better
_DEX = {1: (-6, 5), 2: (-4, 5), 3: (-3, 4), 4: (-2, 3), 5: (-1, 2), 6: (0, 1), 15: (0, -1),
        16: (1, -2), 17: (2, -3), 18: (2, -4), 19: (3, -4), 20: (3, -4), 21: (4, -5), 22: (4, -5),
        23: (4, -5), 24: (5, -6), 25: (5, -6)}
# score -> (hp per die, hp per die for warriors)
_CON = {1: (-3, -3), 2: (-2, -2), 3: (-2, -2), 4: (-1, -1), 5: (-1, -1), 6: (-1, -1), 15: (1, 1),
        16: (2, 2), 17: (2, 3), 18: (2, 4), 19: (2, 5), 20: (2, 5), 21: (2, 6), 22: (2, 6),
        23: (2, 6), 24: (2, 7), 25: (2, 7)}

THIEF_SKILLS = ["pick pockets", "open locks", "find/remove traps", "move silently",
                "hide in shadows", "detect noise", "climb walls", "read languages"]
_THIEF_BASE = (15, 10, 5, 10, 5, 15, 60, 0)
_THIEF_RACE = {"human": (0,) * 8, "dwarf": (0, 10, 15, 0, 0, 0, -10, -5),
               "elf": (5, -5, 0, 5, 10, 5, 0, 0), "gnome": (0, 5, 10, 5, 5, 10, -15, 0),
               "half-elf": (10, 0, 0, 0, 5, 0, 0, 0), "halfling": (5, 5, 5, 10, 15, 5, -15, -5)}
_THIEF_DEX = {9: (-15, -10, -10, -20, -10), 10: (-10, -5, -10, -15, -5), 11: (-5, 0, -5, -10, 0),
              12: (0, 0, 0, -5, 0), 16: (0, 5, 0, 0, 0), 17: (5, 10, 0, 5, 5),
              18: (10, 15, 5, 10, 10), 19: (15, 20, 10, 15, 15)}
_THIEF_ARMOR = {"none": (5, 0, 0, 10, 5, 0, 10, 0), "leather": (0,) * 8,
                "elven chain": (-20, -5, -5, -10, -10, -5, -20, 0),
                "studded": (-30, -10, -10, -20, -20, -10, -30, 0),
                "chain": (-25, -10, -10, -15, -15, -5, -25, 0)}


def xp_thresholds(class_name: str) -> Optional[List[int]]:
    """XP for levels 2, 3, ... of a single class; None for a multi-class or unknown one."""
    name = re.sub(r"\s*\d+$", "", str(class_name or "").strip().lower())
    return list(CLASSES[name][4]) if name in CLASSES else None


def multiclass(char: Dict[str, Any]) -> Optional[Dict[str, Dict[str, int]]]:
    """{'fighter': {'level': 5, 'xp': 16000}, ...} for a multi-class sheet, else None.

    Read from the sheet's `classes`; the first time, from its class text ('Fighter
    5/Mage 4', or 'Fighter/Mage' at the sheet's level) with its XP split evenly.
    """
    names = [p.strip().lower() for p in str(char.get("class") or "").split("/")]
    bare = [re.sub(r"\s*\d+$", "", n) for n in names]
    if len(names) < 2 or len(set(bare)) < len(bare) or any(b not in CLASSES for b in bare):
        return None
    stored = char.get("classes") if isinstance(char.get("classes"), dict) else {}
    stored = {str(k).lower(): v for k, v in stored.items() if isinstance(v, dict)}
    xp = char.get("xp", 0)
    total = int((xp.get("current") if isinstance(xp, dict) else xp) or 0)
    out = {}
    for name, cls in zip(names, bare):
        written = re.search(r"\d+$", name)
        known = stored.get(cls, {})
        out[cls] = {"level": int(known.get("level") or (written[0] if written else char.get("level", 1))),
                    "xp": int(known.get("xp", total // len(bare)))}
    return out


def award_multiclass(classes: Dict[str, Dict[str, int]], amount: int) -> Dict[str, Any]:
    """Divide an award evenly and level each class on its own table. A class that
    can rise no further still takes its share, as the PHB says."""
    share, gained, waits = amount // len(classes), [], []
    after = {}
    for name, c in classes.items():
        table, level, xp = xp_thresholds(name), c["level"], c["xp"] + share
        while level <= len(table) and xp >= table[level - 1]:
            level += 1
        if level > c["level"]:
            gained.append(name)
        if level <= len(table):
            waits.append(table[level - 1] - xp)
        after[name] = {"level": level, "xp": xp}
    total = sum(c["xp"] for c in after.values())
    return {"classes": after, "share": share, "gained": gained, "total": total,
            # total XP at which the nearest class rises, every award being split
            "next_total": total + min(waits) * len(after) if waits else total}


# ---------------------------------------------------------------- lookups

def _group(name: str) -> str:
    name = name.strip().lower()
    if name in _SAVES:
        return name
    if name in CLASSES:
        return CLASSES[name][0]
    raise ValueError(f"unknown class {name!r}: use warrior, priest, rogue, wizard or a PHB class")


def thac0(group: str, level: int) -> int:
    if level < 1:
        return 20
    points, per = _THAC0_RATE[_group(group)]
    return 20 - points * ((level - 1) // per)


def saves(group: str, level: int) -> Dict[str, int]:
    for top, row in _SAVES[_group(group)]:
        if top is None or level <= top:
            return dict(zip(SAVE_KINDS, row))
    raise AssertionError("save table has an open last row")


def _hit_dice(text: str) -> Tuple[int, int]:
    """'5+6' -> (5, 6); '1-1' and '1/2' are below one die."""
    m = re.fullmatch(r"(\d+)(?:([+-])(\d+)|/(\d+))?", text)
    if not m:
        raise ValueError(f"bad hit dice {text!r}; write 5, 5+6 or 1-1")
    if m.group(4):
        return 0, 0
    plus = int(m.group(3) or 0) * (-1 if m.group(2) == "-" else 1)
    return int(m.group(1)), plus


def monster_thac0(hit_dice: str) -> int:
    """DMG Table 39. The creature's own entry wins when it lists a THAC0."""
    dice, plus = _hit_dice(hit_dice)
    if dice == 0 or plus < 0:
        return 20 if dice <= 1 else monster_thac0(str(dice))
    if plus >= 3:
        dice += 1
    if dice == 1:
        return 19
    return max(5, 21 - 2 * ((dice + 1) // 2)) if dice > 2 else 19


def monster_save_level(hit_dice: str, kind: str, mindless: bool = False) -> int:
    """Hit Dice as a warrior level: +1 per four points added (or part). Creatures
    with no intelligence halve it, rounding up, except against poison and death."""
    dice, plus = _hit_dice(hit_dice)
    if dice == 0 or (dice == 1 and plus < 0):
        return 0
    level = dice + (-(-plus // 4) if plus > 0 else 0)
    return level if kind == "death" or not mindless else (level + 1) // 2


def save_target(spec: str, kind: str) -> Tuple[int, int]:
    """'fighter 10 +3' | 'hd 5+6 mindless' | '14' -> (number needed, roll modifier)."""
    tokens = spec.lower().split()
    mod = int(tokens.pop()) if len(tokens) > 1 and re.fullmatch(r"[+-]\d+", tokens[-1]) else 0
    if len(tokens) == 1 and tokens[0].isdigit():
        return int(tokens[0]), mod
    if len(tokens) >= 2 and tokens[0] == "hd":
        mindless = tokens[2:] == ["mindless"]
        if tokens[2:] and not mindless:
            raise ValueError(f"bad save {spec!r}")
        return saves("warrior", monster_save_level(tokens[1], kind, mindless))[kind], mod
    if len(tokens) >= 2 and tokens[-1].isdigit():
        return saves(" ".join(tokens[:-1]), int(tokens[-1]))[kind], mod
    raise ValueError(f"bad save {spec!r}; write 'fighter 10', 'hd 5+6' or the number itself")


# ---------------------------------------------------------------- rolls

def _damage(expr: str, times: int, rng: Any) -> int:
    """Dice rolled `times` times, bonuses added once; never below 1."""
    text = re.sub(r"\s+", "", expr).lower()
    roll(text, random.Random(0))                      # refuse a bad expression before using it
    dice = "".join((m.group(1) or "+") + m.group(0).lstrip("+-") for m in _TERM.finditer(text) if m.group(3))
    flat = sum(int((m.group(1) or "") + m.group(4)) for m in _TERM.finditer(text) if m.group(4))
    return max(1, (sum(roll(dice, rng) for _ in range(times)) if dice else 0) + flat)


def attack(thac0_value: int, ac: int, damage: str, hit: int = 0, attacks: int = 1, mult: int = 1,
           natural_20: str = "none", rng: Any = random) -> Dict[str, Any]:
    """Attacks against one target. Needs THAC0 - AC or more; 20 always hits, 1 misses.

    `mult` is a backstab multiplier: it multiplies the dice, not the bonuses.
    `natural_20` is the table's critical rule: 'none' (the book), 'double' (dice
    twice) or 'extra' (another attack for each natural 20).
    """
    need, out, left = thac0_value - ac, [], attacks
    while left > 0:
        left -= 1
        die = rng.randint(1, 20)
        landed = die == 20 or (die != 1 and die + hit >= need)
        dealt = 0
        if landed:
            dealt = _damage(damage, mult + (1 if die == 20 and natural_20 == "double" else 0), rng)
            if die == 20 and natural_20 == "extra":
                left += 1
        out.append({"die": die, "total": die + hit, "hit": landed, "damage": dealt})
    return {"need": need, "attacks": out, "hits": sum(a["hit"] for a in out),
            "damage": sum(a["damage"] for a in out)}


def initiative(entries: List[Tuple[str, int]], rng: Any = random) -> List[Dict[str, Any]]:
    """1d10 + modifier, lowest first; equal totals act at the same time. 'Side/Name'
    entries share one die per side."""
    dice: Dict[str, int] = {}
    out = []
    for name, mod in entries:
        side, sep, who = name.partition("/")
        if sep:
            die = dice.setdefault(side.strip().lower(), 0) or rng.randint(1, 10)
            dice[side.strip().lower()] = die
        else:
            die, who = rng.randint(1, 10), name
        out.append({"name": who.strip(), "die": die, "modifier": mod, "initiative": die + mod})
    return sorted(out, key=lambda e: e["initiative"])


# ---------------------------------------------------------------- characters

def parse_strength(text: str) -> Tuple[int, int]:
    """'18/76' -> (18, 76); '18/00' is 100."""
    score, sep, pct = str(text).partition("/")
    if not sep:
        return int(score), 0
    if int(score) != 18:
        raise ValueError("only Strength 18 has a percentage")
    return 18, int(pct) or 100


def build(levels: str, abilities: Dict[str, str], specialist: bool = False) -> Dict[str, Any]:
    """Class and ability numbers. A multi-class character uses its best THAC0 and
    saves, and averages hit points over its classes."""
    parsed = []
    for part in re.split(r"[/,]", levels):
        m = re.fullmatch(r"\s*(.+?)\s+(\d+)\s*", part)
        if not m or m.group(1).lower() not in CLASSES or int(m.group(2)) < 1:
            raise ValueError(f"bad class {part.strip()!r}; write 'fighter 5' or 'fighter 5/mage 4' "
                             f"with PHB classes: {', '.join(CLASSES)}")
        parsed.append((m.group(1).lower(), int(m.group(2))))
    strength, percent = parse_strength(abilities.get("str", "10"))
    dex, con = int(abilities.get("dex", 10)), int(abilities.get("con", 10))
    hit, damage = next(v for top, v in _STR_18 if percent <= top) if percent else _STR.get(strength, (0, 0))
    missile, ac = _DEX.get(dex, (0, 0))
    warrior = max([lvl for name, lvl in parsed if CLASSES[name][0] == "warrior"], default=0)

    hp, xp = 0.0, {}
    for name, level in parsed:
        group, die, dice_levels, after, table = CLASSES[name]
        dice = min(level, dice_levels)
        bonus = _CON.get(con, (0, 0))[1 if warrior else 0]
        hp += max(dice, dice * ((die + 1) / 2 + bonus)) + max(0, level - dice_levels) * after
        xp[name] = {"at": table[level - 2] if 1 < level <= len(table) + 1 else 0 if level == 1 else None,
                    "next": table[level - 1] if level <= len(table) else None}
    rows = [saves(name, level) for name, level in parsed]
    # Table 15, or Table 35 for a specialist's melee weapon.
    rate = 0 if not warrior else 1 + (warrior >= 7) + (warrior >= 13)
    attacks = ["1", "1", "3/2", "2", "5/2"][min(rate + (1 if specialist and warrior else 0), 4)]
    return {
        "classes": parsed, "thac0": min(thac0(name, level) for name, level in parsed),
        "saves": {k: min(r[k] for r in rows) for k in SAVE_KINDS},
        "hp_average": int(hp / len(parsed)), "attacks_per_round": attacks,
        "strength": {"hit": hit, "damage": damage}, "dexterity": {"missile": missile, "ac": ac}, "xp": xp,
    }


def thief_skills(dex: int, race: str = "human", armor: str = "leather") -> Dict[str, int]:
    """Starting percentages before the player's own points (60 at 1st level, 30 a
    level after; 95 is the ceiling)."""
    race, armor = race.lower(), armor.lower()
    if race not in _THIEF_RACE or armor not in _THIEF_ARMOR:
        raise ValueError(f"race: {', '.join(_THIEF_RACE)}; armor: {', '.join(_THIEF_ARMOR)}")
    by_dex = _THIEF_DEX.get(max(9, min(19, dex)), (0,) * 5) + (0,) * 3
    return {skill: base + r + d + a for skill, base, r, d, a in
            zip(THIEF_SKILLS, _THIEF_BASE, _THIEF_RACE[race], by_dex, _THIEF_ARMOR[armor])}


# ---------------------------------------------------------------- command line

def _house_rules() -> Dict[str, Any]:
    try:
        from world_kit import WorldKit
        return WorldKit().house_rules()
    except Exception:
        return {}


def _named(text: str) -> Tuple[str, str]:
    name, sep, spec = text.rpartition(":")
    return (name.strip() if sep else "Roll"), spec.strip()


def _sum(text: str) -> int:
    """'14-2' -> 12."""
    if not re.fullmatch(r"[+-]?\d+([+-]\d+)*", text.replace(" ", "")):
        raise ValueError(f"bad number {text!r}")
    return sum(int(n) for n in re.findall(r"[+-]?\d+", text.replace(" ", "")))


def main():
    import argparse
    from cli_output import wants_json, strip_json_flag, emit, emit_error

    parser = argparse.ArgumentParser(description="AD&D 2e calculator")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("attack")
    p.add_argument("--thac0", type=int, required=True, help="with Strength, magic and skill already in it")
    p.add_argument("--ac", type=int, required=True)
    p.add_argument("--dmg", required=True)
    p.add_argument("--hit", type=int, default=0, help="situational bonus to the roll")
    p.add_argument("--attacks", type=int, default=1, help="this round (3/2 = 1, then 2)")
    p.add_argument("--mult", type=int, default=1, help="backstab multiplier")
    p.add_argument("--natural-20", choices=["none", "double", "extra"], help="default: the kit's house rule")
    p = sub.add_parser("save")
    p.add_argument("who", nargs="+", help='"Name:fighter 10 +3", "Name:hd 5+6", "Name:14"')
    p.add_argument("--vs", required=True, help="death/poison, wand, petrification, breath, spell")
    p.add_argument("--half", type=int, help="damage; a success takes half")
    p.add_argument("--negates", type=int, metavar="DAMAGE", help="damage; a success takes none")
    p = sub.add_parser("check"); p.add_argument("who", nargs="+", help='"Dexterity:16-2"')
    p = sub.add_parser("pct"); p.add_argument("who", nargs="+", help='"Magic resistance:90"')
    p = sub.add_parser("init"); p.add_argument("who", nargs="+", help='"Name:5" or "Side/Name:5"')
    p = sub.add_parser("build")
    p.add_argument("levels"); p.add_argument("--abilities", default="", help="str=18/76,dex=16,con=15")
    p.add_argument("--specialist", action="store_true", help="specialized in the melee weapon")
    p = sub.add_parser("thief")
    p.add_argument("--dex", type=int, required=True)
    p.add_argument("--race", default="human"); p.add_argument("--armor", default="leather")
    p = sub.add_parser("monster"); p.add_argument("hd", help="hit dice, for a creature with no THAC0 given")

    json_mode = wants_json()
    args = parser.parse_args(strip_json_flag(sys.argv[1:]))
    try:
        lines = []
        if args.action == "attack":
            rule = args.natural_20 or str(_house_rules().get("natural_20", "none"))
            out = attack(args.thac0, args.ac, args.dmg, args.hit, args.attacks, args.mult, rule)
            for a in out["attacks"]:
                roll_text = f"{a['die']}{args.hit:+d} = {a['total']}" if args.hit else f"{a['die']}"
                result = f"✓ → {a['damage']}" if a["hit"] else "✗"
                natural = " (natural 20)" if a["die"] == 20 else " (natural 1)" if a["die"] == 1 else ""
                lines.append(f"🎲 {roll_text}{natural}, needs {out['need']} (THAC0 {args.thac0}, AC {args.ac}): {result}")
            lines.append(f"Total: {out['hits']} hit(s), {out['damage']} damage")
        elif args.action == "save":
            kind = _SAVE_ALIASES.get(args.vs.lower())
            if not kind:
                raise ValueError(f"unknown save {args.vs!r}: {', '.join(sorted(_SAVE_ALIASES))}")
            harm = args.half if args.half is not None else args.negates
            targets = [(name, *save_target(spec, kind)) for name, spec in map(_named, args.who)]
            out = []
            for name, need, mod in targets:
                die = random.randint(1, 20)
                r = {"name": name, "die": die, "total": die + mod, "need": need, "success": die + mod >= need}
                line = f"🎲 {name}: {die}{f'{mod:+d} = {die + mod}' if mod else ''} vs {kind} {need} {'✓' if r['success'] else '✗'}"
                if harm is not None:
                    r["damage"] = harm if not r["success"] else harm // 2 if args.half is not None else 0
                    line += f" → {r['damage']}"
                out.append(r); lines.append(line)
        elif args.action in ("check", "pct"):
            sides = 20 if args.action == "check" else 100
            targets = [(name, _sum(spec)) for name, spec in map(_named, args.who)]
            out = []
            for name, target in targets:
                die = random.randint(1, sides)
                ok = die <= target
                out.append({"name": name, "die": die, "target": target, "success": ok})
                lines.append(f"🎲 {name}: {die}{'%' if sides == 100 else ''}, needs {target} or less {'✓' if ok else '✗'}")
        elif args.action == "init":
            out = initiative([(name, _sum(spec)) for name, spec in map(_named, args.who)])
            for i, e in enumerate(out):
                tied = any(o is not e and o["initiative"] == e["initiative"] for o in out)
                lines.append(f"{i + 1}. {e['name']}: {e['die']}{e['modifier']:+d} = {e['initiative']}"
                             + (" (same time)" if tied else ""))
        elif args.action == "build":
            scores = {k.strip().lower(): v.strip() for k, _, v in
                      (part.partition("=") for part in args.abilities.split(",") if part)}
            out = build(args.levels, scores, args.specialist)
            s, st, dx = out["saves"], out["strength"], out["dexterity"]
            xp = "; ".join(f"{n} next level at " + (f"{v['next']:,}" if v["next"] else "(past the table)")
                           for n, v in out["xp"].items())
            lines = [f"THAC0 {out['thac0']} | attacks/round {out['attacks_per_round']} | HP {out['hp_average']} (average)",
                     f"Saves: death {s['death']}, wand {s['wand']}, petrification {s['petrification']}, "
                     f"breath {s['breath']}, spell {s['spell']}",
                     f"Strength {st['hit']:+d} hit {st['damage']:+d} damage | Dexterity {dx['missile']:+d} missile, "
                     f"{dx['ac']:+d} AC | XP: {xp}",
                     "Not included: race, magic, specialization bonus (+1 hit, +2 damage)"]
        elif args.action == "thief":
            out = thief_skills(args.dex, args.race, args.armor)
            lines = [", ".join(f"{k} {v}%" for k, v in out.items()),
                     "Then the player adds 60 points (30 at most in one skill), 30 more each level (15 at most)."]
        else:
            out = {"thac0": monster_thac0(args.hd),
                   "saves": {k: saves("warrior", monster_save_level(args.hd, k))[k] for k in SAVE_KINDS}}
            lines = [f"THAC0 {out['thac0']} | saves " + ", ".join(f"{k} {v}" for k, v in out["saves"].items())]
    except ValueError as e:
        sys.exit(emit_error(str(e), json_mode=json_mode))
    emit(out, json_mode=True) if json_mode else print("\n".join(lines))


if __name__ == "__main__":
    main()
