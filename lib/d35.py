#!/usr/bin/env python3
"""
D&D 3.5 calculator: attack routines, saves, checks, XP by CR, class math, AC.

Pure arithmetic and dice: reads the kit's house rules, writes nothing. The caller
persists the outcome (gm-combat.sh, gm-player.sh). Rolling a whole routine in one
command keeps iterative attacks, threats and confirmations out of the GM's head.

  attack --bonus +9/+4 --ac 17 --dmg 1d10+9 --crit 18-20/x2 [--extra 2d6]
         [--pa 3 --hands 2 [--pa-factor 3]] [--times 2] [--dr 5] [--miss 20]
  save   "Guard 1:+3" "Guard 2:+3" --dc 16 [--half 28] [--evasion]
  check  "Hide:+12" --dc 20      |  check "Hide:+12" --vs "Guard Spot:+3"
  turn   --level 5 --cha 2 [--bonus 2]     turn or rebuke undead
  sr     --cl 9 --vs "Drow"                caster level against spell resistance
  slots  "sorcerer 6" --score 18      spells per day with the bonus ones (Cha/Int/Wis score)
  xp     --level 4 --cr 3 [--count 2] [--party 3]
  build  "swordsage 3, fighter 1" --abilities str=16,dex=20,con=10,int=12,wis=14,cha=8
  ac     armor=4 dex=5 wis=2
"""

import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent))

_TERM = re.compile(r"([+-]?)(?:(\d*)d(\d+)|(\d+))")


def roll(expr: str, rng: Any = random) -> int:
    """Total of 'NdM' and flat terms: '2d6+1d8+5'. Raises on anything else."""
    text = re.sub(r"\s+", "", str(expr)).lower()
    total, pos = 0, 0
    while pos < len(text):
        m = _TERM.match(text, pos)
        if not m or (pos and not m.group(1)):
            raise ValueError(f"bad dice expression: {expr!r}")
        if m.group(3):
            if int(m.group(3)) < 1:
                raise ValueError(f"bad dice expression: {expr!r}")
            value = sum(rng.randint(1, int(m.group(3))) for _ in range(int(m.group(2) or 1)))
        else:
            value = int(m.group(4))
        total += -value if m.group(1) == "-" else value
        pos = m.end()
    if not text:
        raise ValueError("empty dice expression")
    return total


def parse_crit(text: str) -> Tuple[int, int]:
    """'18-20/x2', '19-20', 'x3' -> (lowest threatening die, multiplier)."""
    m = re.fullmatch(r"(?:(\d+)(?:-20)?)?/?(?:x(\d+))?", text.strip().lower().replace("×", "x"))
    if not m or not text.strip():
        raise ValueError(f"bad critical {text!r}; write it like 19-20/x2")
    low, mult = int(m.group(1) or 20), int(m.group(2) or 2)
    if not 2 <= low <= 21 or mult < 1:
        raise ValueError(f"bad critical {text!r}; write it like 19-20/x2")
    return low, mult


def parse_bonuses(text: str) -> List[int]:
    parts = text.replace(" ", "").split("/")
    if not all(re.fullmatch(r"[+-]?\d+", b) for b in parts):
        raise ValueError(f"bad attack bonus {text!r}; write it like +9/+4")
    return [int(b) for b in parts]


def parse_named(text: str) -> Tuple[str, int]:
    """'Guard Spot:+3' -> ('Guard Spot', 3); a bare '+3' has no name."""
    name, sep, bonus = text.rpartition(":")
    if not re.fullmatch(r"\s*[+-]?\d+\s*", bonus):
        raise ValueError(f"no bonus in {text!r}; write it like \"Hide:+12\"")
    return (name.strip() if sep else "Roll"), int(bonus)


# ---------------------------------------------------------------- combat

def attack_routine(bonuses: List[int], ac: int, damage: str, threat: int = 20, mult: int = 2,
                   extra: Optional[str] = None, dr: int = 0, miss: int = 0, times: int = 1,
                   rng: Any = random) -> Dict[str, Any]:
    """Roll every attack of a routine against one target.

    `damage` is multiplied on a critical by rolling it `mult` times; `extra` (sneak
    attack, flaming, ...) is rolled once whatever happens. `times` is any other
    multiplier (valorous or lance charge); two multipliers add up the 3.5 way, so
    x2 and x2 make x3. Natural 20 always hits,
    natural 1 always misses, and a threat only counts if the attack hits.
    """
    attacks = []
    for bonus in bonuses:
        die = rng.randint(1, 20)
        a = {"bonus": bonus, "die": die, "total": die + bonus, "threat": False,
             "critical": False, "confirm": None, "concealed": False, "damage": 0}
        a["hit"] = die == 20 or (die != 1 and a["total"] >= ac)
        if a["hit"] and miss and rng.randint(1, 100) <= miss:
            a["hit"], a["concealed"] = False, True
        if a["hit"]:
            if die >= threat:
                a["threat"] = True
                c = rng.randint(1, 20)
                a["confirm"] = c + bonus
                a["critical"] = c == 20 or (c != 1 and c + bonus >= ac)
            dealt = sum(roll(damage, rng) for _ in range(times + (mult - 1 if a["critical"] else 0)))
            if extra:
                dealt += roll(extra, rng)
            a["damage"] = max(0, max(1, dealt) - dr)
            a["absorbed"] = max(1, dealt) - a["damage"]
        attacks.append(a)
    return {"ac": ac, "attacks": attacks, "hits": sum(a["hit"] for a in attacks),
            "damage": sum(a["damage"] for a in attacks),
            "massive": any(a["damage"] >= 50 for a in attacks)}


def turning(level: int, cha: int, bonus: int = 0, rng: Any = random) -> Dict[str, Any]:
    """Turn or rebuke undead: the strongest that can be affected and how many Hit Dice
    in all. `level` is the turning level (a paladin's is 3 lower)."""
    die = rng.randint(1, 20)
    check = die + cha + bonus
    most = level + max(-4, min(4, math.ceil(check / 3) - 4))
    pool = roll("2d6", rng) + level + cha
    return {"die": die, "check": check, "max_hd": most, "total_hd": max(0, pool), "destroys_hd": level // 2}


def power_attack_bonus(points: int, hands: int, two_handed_factor: float = 2) -> int:
    """Damage bought with `points` of attack penalty (light weapons get none)."""
    return math.floor(points * two_handed_factor) if hands == 2 else points


def saving_throw(bonus: int, dc: int, rng: Any = random) -> Dict[str, Any]:
    die = rng.randint(1, 20)
    return {"die": die, "total": die + bonus,
            "success": die == 20 or (die != 1 and die + bonus >= dc)}


# ---------------------------------------------------------------- experience

def xp_award(level: int, cr: float) -> int:
    """XP for ONE creature before dividing by party size (DMG Table 2-6).

    0 when the CR is 8+ below the level; 8+ above has no standard award, and the
    formula simply continues (the GM decides).
    """
    if cr <= 0:
        return 0
    if cr < 1:
        return math.floor(xp_award(level, 1) * cr + 0.5)
    cr, level = int(cr), max(3, level)   # levels 1-3 share one row
    diff = cr - level
    if diff <= -8:
        return 0
    base = 300 * level
    if diff % 2 == 0:
        xp = base * 2 ** (diff / 2)
    elif diff > 0:
        # The printed level-4 row uses 4/3 here where every other row uses 3/2.
        xp = base * (4 / 3 if level == 4 else 3 / 2) * 2 ** ((diff - 1) / 2)
    else:
        xp = base * 2 / 3 * 2 ** ((diff + 1) / 2)
    return math.floor((min(xp, 300) if cr == 1 else xp) + 0.5)


# ---------------------------------------------------------------- characters

# hit die, base attack (1 / 0.75 / 0.5), good saves, skill points per level
CLASSES: Dict[str, Tuple[int, float, str, int]] = {
    "barbarian": (12, 1, "f", 4), "bard": (6, .75, "rw", 6), "cleric": (8, .75, "fw", 2),
    "druid": (8, .75, "fw", 4), "fighter": (10, 1, "f", 2), "monk": (8, .75, "frw", 4),
    "paladin": (10, 1, "f", 2), "ranger": (8, 1, "fr", 6), "rogue": (6, .75, "r", 8),
    "sorcerer": (4, .5, "w", 2), "wizard": (4, .5, "w", 2),
    # NPC classes
    "adept": (6, .5, "w", 2), "aristocrat": (8, .75, "w", 4), "commoner": (4, .5, "", 2),
    "expert": (6, .75, "w", 6), "warrior": (8, 1, "f", 2),
    # Psionics (SRD)
    "psion": (4, .5, "w", 2), "psychic warrior": (8, .75, "f", 2),
    "soulknife": (10, .75, "rw", 4), "wilder": (6, .5, "w", 4),
    # Tome of Battle
    "crusader": (10, 1, "f", 4), "swordsage": (8, .75, "rw", 6), "warblade": (12, 1, "f", 4),
}
_BAB_WORDS = {"full": 1, "1": 1, "3/4": .75, "1/2": .5}


def ability_mod(score: int) -> int:
    return (int(score) - 10) // 2


def parse_levels(text: str) -> List[Tuple[str, int, Tuple[int, float, str, int]]]:
    """'swordsage 3, fighter 1' in the order taken. Any other class spells itself
    out: 'scout:d8:3/4:r:8 2' (hit die, base attack, good saves, skill points)."""
    out = []
    for part in filter(None, (p.strip() for p in text.split(","))):
        m = re.fullmatch(r"(.+?)\s+(\d+)", part)
        if not m or int(m.group(2)) < 1:
            raise ValueError(f"bad class levels {part!r}; write 'fighter 4'")
        name, count = m.group(1).strip().lower(), int(m.group(2))
        if name in CLASSES:
            spec = CLASSES[name]
        else:
            bits = name.split(":")
            if len(bits) != 5 or bits[2] not in _BAB_WORDS or not re.fullmatch("[frw]*", bits[3]):
                raise ValueError(
                    f"unknown class {name!r}; look it up with gm-rules.sh, then write "
                    f"'name:d8:3/4:rw:6 {count}' (hit die, base attack, good saves, skill points)")
            name = bits[0]
            spec = (int(bits[1].lstrip("d")), _BAB_WORDS[bits[2]], bits[3], int(bits[4]))
        out.append((name, count, spec))
    if not out:
        raise ValueError("no class levels given")
    return out


def iteratives(bab: int) -> List[int]:
    """+11 -> [11, 6, 1]: an extra attack at each further +6, at most four."""
    return [bab - 5 * i for i in range(max(1, min(4, (bab + 4) // 5)))]


def build(levels: str, abilities: Dict[str, int], human: bool = False) -> Dict[str, Any]:
    """Everything the class table and ability scores decide. Magic, feats and size
    are not in it: the caller adds them."""
    parsed = parse_levels(levels)
    if set(abilities) - {"str", "dex", "con", "int", "wis", "cha"}:
        raise ValueError(f"abilities are str, dex, con, int, wis, cha, not {', '.join(abilities)}")
    mods = {k: ability_mod(v) for k, v in abilities.items()}
    con, intel = mods.get("con", 0), mods.get("int", 0)
    total = sum(n for _, n, _ in parsed)
    # Levels of one class count together even when taken apart (fighter 1, rogue 1, fighter 1).
    # Class tables count for the first 20 character levels; after that everyone gains alike.
    by_class: Dict[str, Tuple[int, Tuple[int, float, str, int]]] = {}
    room = 20
    for name, n, spec in parsed:
        if room:
            by_class[name] = (by_class.get(name, (0, spec))[0] + min(n, room), spec)
        room -= min(n, room)
    epic = max(0, total - 20)
    bab = sum(int(n * spec[1]) for n, spec in by_class.values())

    def save(letter: str, ability: str) -> int:
        return mods.get(ability, 0) + epic // 2 + sum(
            2 + n // 2 if letter in spec[2] else n // 3 for n, spec in by_class.values())

    hp, skill_points, first = 0, 0, True
    for _, n, (die, _, _, points) in parsed:
        for _ in range(n):
            # Maximum at first level, the average roll after that.
            hp += max(1, die + con) if first else max(1, die / 2 + 0.5 + con)
            gained = max(1, points + intel) + (1 if human else 0)
            skill_points += gained * 4 if first else gained
            first = False
    return {
        "level": total, "bab": bab + (epic + 1) // 2,
        "attacks": [b + (epic + 1) // 2 for b in iteratives(bab)],      # epic levels bring no extra attacks
        "saves": {"fort": save("f", "con"), "ref": save("r", "dex"), "will": save("w", "wis")},
        "hp_average": math.floor(hp), "skill_points": skill_points,
        "max_ranks": total + 3, "feats": 1 + total // 3 + (1 if human else 0),
        "ability_increases": total // 4,
        "xp_for_level": total * (total - 1) // 2 * 1000,
        "xp_for_next": total * (total + 1) // 2 * 1000,
    }


def bonus_slots(spell_level: int, modifier: int) -> int:
    """Bonus spells a day for a high ability (PHB Table 1-1)."""
    return (modifier - spell_level) // 4 + 1 if 1 <= spell_level <= modifier else 0


def slots_from_table(text: str, level: int) -> Dict[int, Tuple[int, int]]:
    """{spell level: (base, domain)} from a class page's printed table. A 0 stays: the
    class gets its bonus spells there. Raises when the row cannot be read with certainty."""
    head = re.search(r"(?:^|\s)((?:0(?:th)?\s+)?1st\s+2nd(?:\s+\d(?:rd|th))*)\s*$", text, re.M)
    row = head and re.search(rf"^{level}(?:st|nd|rd|th)?\s+\+\d.*$", text[head.end():], re.M)
    if not row:
        raise ValueError("no spells-per-day table on that page")
    columns = [int(re.match(r"\d", c).group(0)) for c in head.group(1).split()]
    def tail(line: str) -> List[str]:
        """The spell cells at the end of a row; some pages leave the empty ones out."""
        cells: List[str] = []
        for word in reversed(re.sub(r"\s*Class skills\s*$", "", line).split()):
            if len(cells) == len(columns) or not re.fullmatch(r"\d+(\+1)?|[—–?-]", word):
                break
            cells.insert(0, word)
        while len(cells) > 1 and not cells[0][0].isdigit() and any(c[0].isdigit() for c in cells):
            cells.pop(0)            # the dash of an empty "Special" column
        return cells

    cells = tail(row.group(0))
    before = re.search(rf"^{level - 1}(?:st|nd|rd|th)?\s+\+\d.*$", text[head.end():], re.M)
    short = len(cells) < len(columns) and any(not c[0].isdigit() for c in cells)
    unsure = len(cells) < len(columns) and level > 1 and not before
    if not cells or short or unsure or (before and len(cells) < len(tail(before.group(0)))):
        raise ValueError(f"the table's row for level {level} is damaged ({row.group(0)}); look it up elsewhere")
    out = {}
    for spell_level, cell in zip(columns, cells):
        if cell[0].isdigit():
            base, _, domain = cell.partition("+")
            out[spell_level] = (int(base), int(domain or 0))
    return out


def spells_per_day(text: str, level: int, score: int) -> Dict[int, Tuple[int, int]]:
    """The table's row plus bonus spells; levels the score is too low for are left out."""
    mod = ability_mod(score)
    return {lvl: (base + bonus_slots(lvl, mod), domain)
            for lvl, (base, domain) in slots_from_table(text, level).items()
            if score >= 10 + lvl and base + bonus_slots(lvl, mod) + domain > 0}


def class_text(name: str) -> str:
    """The page of a class, from the SRD or the other books."""
    import srd35
    for _, _, _, page in srd35.find(srd35.load(), name):
        if re.search(r"Hit Die\s*:\s*d\d", srd35.plain(page)[:600]):
            return srd35.plain(page)
    found = srd35.class_page(name)
    if not found:
        raise ValueError(f"no class page for {name!r}")
    return found[0][1]


# Casting classes and the class level that brings the first spells.
_CASTERS = {"bard": 1, "cleric": 1, "druid": 1, "sorcerer": 1, "wizard": 1, "paladin": 4, "ranger": 4,
            "duskblade": 1, "beguiler": 1, "warmage": 1, "dread necromancer": 1, "hexblade": 4, "favored soul": 1,
            "spirit shaman": 1, "shugenja": 1, "wu jen": 1, "archivist": 1, "healer": 1, "adept": 1, "assassin": 1}


def sheet_gaps(sheet: Dict[str, Any]) -> List[str]:
    """What a finished 3.5 sheet still lacks, so that nobody makes the number up in play."""
    if not str(sheet.get("class") or "").strip():
        return ["class"]
    if str(sheet["class"]).strip().lower() == "commoner":       # a guide or a rescued prisoner
        return []
    gaps, stats = [], sheet.get("stats") or {}
    scores = [stats.get(a) for a in ("str", "dex", "con", "int", "wis", "cha")]
    if None in scores:
        gaps.append("ability scores")
    elif set(scores) == {10}:
        gaps.append("ability scores (all still 10)")
    saves = sheet.get("saves")
    if not isinstance(saves, dict) or not {"fort", "ref", "will"} <= set(saves):
        gaps.append("saves (fort, ref, will)")
    if sheet.get("bab") is None and sheet.get("attack_bonus") is None:
        gaps.append("base attack (bab)")
    if sheet.get("ac_touch") is None or sheet.get("ac_flat_footed") is None:
        gaps.append("touch and flat-footed AC")
    if not sheet.get("skills"):
        gaps.append("skills")
    named = str(sheet["class"]).lower()
    for caster, first in _CASTERS.items():
        m = re.search(rf"\b{caster}\b\s*(\d*)", named)
        if m and int(m.group(1) or sheet.get("level") or 1) >= first and not {"slots", "known", "prepared"} & set(sheet.get("spells") or {}):
            gaps.append("spells (gm-spells.sh set)")
            break
    return gaps


# Bonuses that stop working against a touch attack / when flat-footed.
_NOT_TOUCH = {"armor", "shield", "natural"}
_NOT_FLAT = {"dex", "dodge"}
_STACKS = {"dodge", "size", "other", "circumstance"}
_AC_TYPES = _NOT_TOUCH | _NOT_FLAT | _STACKS | {
    "deflection", "insight", "luck", "sacred", "profane", "morale", "competence", "racial", "monk",
    "str", "con", "int", "wis", "cha"}


def armor_class(parts: List[Tuple[str, int]]) -> Dict[str, int]:
    """AC from typed bonuses. Two of the same type don't stack (the better counts),
    except dodge and untyped ones; penalties always apply."""
    kept: Dict[str, int] = {}
    cap = min((v for k, v in parts if k == "maxdex"), default=None)
    parts = [(k, min(v, cap) if k == "dex" and cap is not None else v) for k, v in parts if k != "maxdex"]
    unknown = {k for k, _ in parts} - _AC_TYPES
    if unknown:
        raise ValueError(f"unknown AC bonus {', '.join(sorted(unknown))}; use {', '.join(sorted(_AC_TYPES))} or maxdex")
    for kind, value in parts:
        if kind in kept and kind not in _STACKS and value >= 0 and kept[kind] >= 0:
            kept[kind] = max(kept[kind], value)
        else:
            kept[kind] = kept.get(kind, 0) + value
    return {
        "ac": 10 + sum(kept.values()),
        "touch": 10 + sum(v for k, v in kept.items() if k not in _NOT_TOUCH),
        # A Dex penalty still applies while flat-footed.
        "flat_footed": 10 + sum(v for k, v in kept.items() if k not in _NOT_FLAT or v < 0),
    }


# ---------------------------------------------------------------- command line

def _house_rules() -> Dict[str, Any]:
    try:
        from world_kit import WorldKit
        return WorldKit().house_rules()
    except Exception:
        return {}


def _show_attack(r: Dict[str, Any], hidden: str = "") -> str:
    lines = []
    for a in r["attacks"]:
        line = f"🎲 {a['die']}{a['bonus']:+d} = {a['total']} " + (f"at {hidden}: " if hidden else f"vs AC {r['ac']}: ")
        if a["concealed"]:
            line += "✗ lost to concealment"
        elif not a["hit"]:
            line += "✗ natural 1" if a["die"] == 1 else "✗ miss"
        else:
            line += "✓"
            if a["threat"]:
                line += f" threat, confirm {a['confirm']} " + ("⚔ CRITICAL" if a["critical"] else "no")
            line += f" → {a['damage']}" + (f" ({a['absorbed']} absorbed)" if a.get("absorbed") else "")
        lines.append(line)
    lines.append(f"Total: {r['hits']} hit(s), {r['damage']} damage")
    if r["massive"]:
        lines.append("Massive damage (50+ from one attack): Fort DC 15 or die")
    return "\n".join(lines)


def _attack_and_apply(names: str, bonuses: List[int], damage: str, args: Any, low: int, mult: int) -> Tuple[Dict[str, Any], str]:
    """Each attack at the first of `names` still standing, its damage written as it lands."""
    from combat_manager import CombatManager
    cm = CombatManager()
    total, lines = {"attacks": [], "hits": 0, "damage": 0, "massive": False}, []
    for bonus in bonuses:
        target = cm.standing(names)
        if target is None:
            lines.append(f"{names}: already down, no roll")
            break
        vital = not cm.no_vitals(target)
        crit = (low, mult) if vital else (21, 1)
        extra = "+".join(filter(None, (args.flat_extra, args.sneak if vital and not args.miss else None))) or None
        one = attack_routine([bonus], cm.armor_class(target, args.touch, args.flat), damage, *crit, extra,
                             args.dr, args.miss, args.times)
        line = _show_attack(one, target).split("\n")[0]
        if one["hits"]:
            left, absorbed = (one["damage"], "") if args.dr else cm.reduce_by_effects(target, one["damage"])
            one["damage"] = one["attacks"][0]["damage"] = left
            line += (f" ({absorbed})" if absorbed else "") + f" · {cm.hurt(target, left)}"
        lines.append(line)
        if one["massive"]:
            lines.append(f"Massive damage (50+ from one attack): {target} makes a Fort save DC 15 or dies")
        total["attacks"].append({**one["attacks"][0], "target": target})
        total["hits"] += one["hits"]
        total["damage"] += one["damage"]
        total["massive"] = total["massive"] or one["massive"]
    return total, "\n".join(lines)


def main():
    import argparse
    from cli_output import wants_json, strip_json_flag, emit, emit_error

    parser = argparse.ArgumentParser(description="D&D 3.5 calculator")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("attack")
    p.add_argument("--bonus", required=True, help="+9 or +9/+4")
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--vs", metavar="NAME", help="target in the tracked fight; its AC is used and never printed")
    target.add_argument("--ac", type=int, help="only outside a tracked fight")
    p.add_argument("--touch", action="store_true", help="with --vs: touch AC (rays, touch spells)")
    p.add_argument("--flat", action="store_true", help="with --vs: flat-footed AC")
    p.add_argument("--dmg", required=True)
    p.add_argument("--crit", default="20/x2")
    p.add_argument("--extra", help="dice not multiplied on a critical (sneak attack, flaming)")
    p.add_argument("--sneak", help="sneak attack dice: like --extra, but lost to concealment and on creatures without vitals")
    p.add_argument("--pa", type=int, default=0, help="Power Attack points")
    p.add_argument("--hands", type=int, choices=[1, 2], default=1)
    p.add_argument("--pa-factor", type=float, help="damage per Power Attack point, when a feat changes it (Leap Attack)")
    p.add_argument("--apply", action="store_true", help="with --vs: write the damage at once; several names "
                   "(\"Orc 2, Orc 3\") mean the first who still stands, attack by attack")
    p.add_argument("--times", type=int, default=1, help="damage multiplier besides the critical (valorous charge: 2)")
    p.add_argument("--dr", type=int, default=0)
    p.add_argument("--miss", type=int, default=0, help="concealment miss chance in percent")
    p = sub.add_parser("save")
    p.add_argument("who", nargs="+", help='"Name:+3", or with --type a name from the tracked fight')
    p.add_argument("--type", choices=["fort", "ref", "will"], help="take the bonus from the fight; an enemy's stays hidden")
    p.add_argument("--dc", type=int, required=True)
    p.add_argument("--half", help="damage, or its dice (10d6, rolled once for all); a success takes half")
    p.add_argument("--cl", type=int, help="caster level + Spell Penetration: checked against each 'SR 17' in the fight first")
    p.add_argument("--energy", help="fire, cold, ...: resistance and immunity in the stats count")
    p.add_argument("--apply", action="store_true", help="write the damage at once and skip whoever is down (names from the fight)")
    p.add_argument("--evasion", action="store_true", help="a success takes none")
    p.add_argument("--improved-evasion", action="store_true", help="a success takes none, a failure half")
    p = sub.add_parser("check")
    p.add_argument("who", nargs="+", help='"Skill:+7"')
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--dc", type=int)
    g.add_argument("--vs", help='opposed: "Guard Spot:+3"')
    p = sub.add_parser("turn", help="turn or rebuke undead")
    p.add_argument("--level", type=int, required=True, help="cleric level; paladin level - 3")
    p.add_argument("--cha", type=int, required=True, help="Charisma modifier")
    p.add_argument("--bonus", type=int, default=0, help="+2 with 5 ranks of Knowledge (religion)")
    p = sub.add_parser("sr", help="caster level check against spell resistance")
    p.add_argument("--cl", type=int, required=True, help="caster level + Spell Penetration")
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--vs", metavar="NAME", help="takes 'SR 18' from the tracked fight and never prints it")
    target.add_argument("--sr", type=int)
    p = sub.add_parser("slots")
    p.add_argument("levels", help='one class: "wizard 11"')
    p.add_argument("--score", type=int, required=True, help="the class's casting ability, items included")
    p = sub.add_parser("xp")
    p.add_argument("--level", type=int, required=True)
    p.add_argument("--cr", required=True, help="3 or 1/2")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--party", type=int, default=1, help="how many share it")
    p = sub.add_parser("build")
    p.add_argument("levels")
    p.add_argument("--abilities", default="", help="str=16,dex=20,...; without it every modifier is 0")
    p.add_argument("--human", action="store_true")
    p = sub.add_parser("ac")
    p.add_argument("parts", nargs="+", help="armor=4 dex=5 natural=2 ...")

    json_mode = wants_json()
    argv = strip_json_flag(sys.argv[1:])
    if "--bonus" in argv[:-1]:      # argparse would read the value "-1/-6" as an option
        i = argv.index("--bonus")
        argv[i:i + 2] = [f"--bonus={argv[i + 1]}"]
    args = parser.parse_args(argv)
    try:
        if args.action == "attack":
            if args.dr < 0 or not 0 <= args.miss <= 100 or args.times < 1:
                raise ValueError("--dr is 0 or more, --miss 0 to 100, --times 1 or more")
            for dice in filter(None, (args.dmg, args.extra, args.sneak)):
                roll(dice)              # a typo is an error on a miss too
            if args.apply and not args.vs:
                raise ValueError("--apply goes with --vs")
            if args.vs:
                from combat_manager import CombatManager
                everyone, target = args.vs, args.vs
                if args.apply:
                    target = CombatManager().standing(everyone)
                    if target is None:
                        out, text = {"attacks": [], "hits": 0, "damage": 0}, f"{everyone}: already down, no roll"
                        emit(out, json_mode=True) if json_mode else print(text)
                        return
                args.vs = target
                args.ac = CombatManager().armor_class(args.vs, args.touch, args.flat)
            elif args.touch or args.flat:
                raise ValueError("--touch and --flat go with --vs; --ac is the AC to beat as it is")
            low, mult = parse_crit(args.crit)
            lost = ""
            if args.vs and CombatManager().no_vitals(args.vs):
                low, mult, lost = 21, 1, "no vital spots: critical hits and sneak attacks do nothing extra"
            elif args.sneak and args.miss:
                lost = "no sneak attack against concealment"
            args.flat_extra = args.extra
            if args.sneak and not lost:
                args.extra = f"{args.extra}+{args.sneak}" if args.extra else args.sneak
            bonuses, damage = parse_bonuses(args.bonus), args.dmg
            if args.pa:
                factor = float(_house_rules().get("power_attack_two_handed", 2))
                bonuses = [b - args.pa for b in bonuses]
                gained = (math.floor(args.pa * args.pa_factor) if args.pa_factor
                          else power_attack_bonus(args.pa, args.hands, factor))
                damage += f"+{gained}"
            if args.apply:
                out, text = _attack_and_apply(everyone, bonuses, damage, args, low, mult)
                text += f"\n({lost})" if lost else ""
                emit(out, json_mode=True) if json_mode else print(text)
                return
            out = attack_routine(bonuses, args.ac, damage, low, mult, args.extra, args.dr, args.miss, args.times)
            text = _show_attack(out, args.vs or "") + (f"\n({lost})" if lost else "")
        elif args.action == "save":
            out, lines = [], []
            if args.half is not None:
                dice, args.half = args.half, roll(args.half)
                if args.half < 0:
                    raise ValueError("--half is the damage, 0 or more")
                if "d" in dice.lower():
                    lines.append(f"🎲 {dice} = {args.half}")
            from combat_manager import CombatManager
            cm = CombatManager() if args.apply or args.cl is not None or args.energy else None
            for who in args.who:
                if args.type and not re.search(r":\s*[+-]?\d+$", who):
                    name, (bonus, hidden) = who, CombatManager().save_bonus(who, args.type)
                else:
                    (name, bonus), hidden = parse_named(who), False
                if args.apply and cm.standing(name) is None:
                    lines.append(f"{name}: already down")
                    continue
                if args.cl is not None and (wall := cm.spell_resistance(name)):
                    die = random.randint(1, 20)
                    if die + args.cl < wall:
                        out.append({"name": name, "resisted": True, "damage": 0})
                        lines.append(f"🎲 {name}: spell resistance holds ({die}{args.cl:+d} = {die + args.cl}) ✗")
                        continue
                r = {"name": name, **saving_throw(bonus, args.dc)}
                mark = "✓" if r["success"] else "✗"
                line = (f"🎲 {name}: {mark} {'saves' if r['success'] else 'fails'}" if hidden
                        else f"🎲 {name}: {r['die']}{bonus:+d} = {r['total']} vs DC {args.dc} {mark}")
                if args.half is not None:
                    r["damage"] = ((0 if args.evasion or args.improved_evasion else max(min(1, args.half), args.half // 2))
                                   if r["success"] else args.half // 2 if args.improved_evasion else args.half)
                    if args.energy:
                        resist = cm.energy(name, args.energy)
                        r["damage"] = 0 if resist is None else max(0, r["damage"] - resist)
                    line += f" → {r['damage']}"
                    if args.apply:
                        line += f" · {cm.hurt(name, r['damage'])}"
                out.append(r); lines.append(line)
            text = "\n".join(lines)
        elif args.action == "check":
            # No automatic success or failure on skill checks in 3.5.
            target, versus = args.dc, None
            if args.vs:
                vs_name, vs_bonus = parse_named(args.vs)
                die = random.randint(1, 20)
                target, versus = die + vs_bonus, f"{vs_name}: {die}{vs_bonus:+d} = {die + vs_bonus}"
            out, lines = [], [f"🎲 {versus}"] if versus else []
            for name, bonus in map(parse_named, args.who):
                die = random.randint(1, 20)
                r = {"name": name, "die": die, "total": die + bonus, "target": target,
                     "margin": die + bonus - target}
                if versus and r["margin"] == 0:
                    mark = "tie: higher bonus wins"
                else:
                    mark = "✓" if r["margin"] >= 0 else "✗"
                out.append(r)
                lines.append(f"🎲 {name}: {die}{bonus:+d} = {r['total']} vs {target} {mark}")
            text = "\n".join(lines)
        elif args.action == "xp":
            if not re.fullmatch(r"\d+(/[1-9]\d*)?", args.cr):
                raise ValueError(f"bad CR {args.cr!r}; write 3 or 1/2")
            num, _, den = args.cr.partition("/")
            one = xp_award(args.level, int(num) / int(den or 1))
            each = one * args.count // max(1, args.party)
            out = {"per_creature": one, "each": each}
            text = f"{one} XP per creature × {args.count} ÷ {max(1, args.party)} = {each} XP each"
            if den == "" and int(num) - args.level >= 8:
                text += "\n(CR 8 or more above the level: the book sets no award, this only continues its table)"
        elif args.action == "turn":
            out = turning(args.level, args.cha, args.bonus)
            text = (f"🎲 Turning: {out['die']}{args.cha + args.bonus:+d} = {out['check']} → undead of up to {out['max_hd']} HD, "
                    f"{out['total_hd']} HD in all, closest first, within 60 ft"
                    f"\nDestroys (evil: commands) those of {out['destroys_hd']} HD or less" if out["max_hd"] > 0 else
                    f"🎲 Turning: {out['die']}{args.cha + args.bonus:+d} = {out['check']} → affects nothing")
        elif args.action == "sr":
            from combat_manager import CombatManager
            wall = args.sr if args.vs is None else CombatManager().spell_resistance(args.vs)
            die = random.randint(1, 20)
            out = {"die": die, "total": die + args.cl, "through": die + args.cl >= wall}
            text = (f"🎲 Caster level: {die}{args.cl:+d} = {die + args.cl} " + ("" if args.vs else f"vs SR {wall} ")
                    + ("✓ the spell gets through" if out["through"] else "✗ resisted"))
        elif args.action == "slots":
            m = re.fullmatch(r"\s*(.+?)\s+(\d+)\s*", args.levels)
            if not m:
                raise ValueError("write one class and its level: 'wizard 11'")
            found = spells_per_day(class_text(m.group(1)), int(m.group(2)), args.score)
            if not found:
                raise ValueError(f"no spells yet at that level with a score of {args.score}")
            out = {str(k): {"slots": n, "domain": d} for k, (n, d) in found.items()}
            low = ""
            if int(m.group(2)) > 1:
                try:
                    before = spells_per_day(class_text(m.group(1)), int(m.group(2)) - 1, args.score)
                    low = "".join(f"\nThe source prints fewer level {k} spells here than one level earlier: check the book"
                                  for k, (n, _) in before.items() if found.get(k, (0, 0))[0] < n)
                except ValueError:
                    pass
            text = (f"{args.levels}, score {args.score}: " + ", ".join(
                        f"level {k}: {n}" + (f"+{d} domain" if d else "") for k, (n, d) in found.items())
                    + low + "\nNot included: specialist wizard (+1 of each level), feats, items")
        elif args.action == "build":
            scores = {k.strip().lower(): int(v) for k, _, v in
                      (part.partition("=") for part in args.abilities.split(",") if part.strip())}
            out = build(args.levels, scores, args.human)
            s = out["saves"]
            text = (f"Level {out['level']} | attack {'/'.join(f'{b:+d}' for b in out['attacks'])} | "
                    f"Fort {s['fort']:+d} Ref {s['ref']:+d} Will {s['will']:+d} | HP {out['hp_average']} (average)\n"
                    f"Skill points {out['skill_points']}, max ranks {out['max_ranks']} (cross-class half) | "
                    f"feats {out['feats']} + class bonus feats | ability increases {out['ability_increases']}\n"
                    f"XP {out['xp_for_level']:,}, next level at {out['xp_for_next']:,}\n"
                    f"Not included: race, size, feats, magic items")
        else:
            out = armor_class([(k.strip().lower(), int(v)) for k, _, v in
                               (part.partition("=") for part in args.parts)])
            text = f"AC {out['ac']}, touch {out['touch']}, flat-footed {out['flat_footed']}"
    except (ValueError, ZeroDivisionError) as e:
        if "invalid literal for int()" in str(e):
            e = "a number is missing: write name=value pairs, as in str=16,dex=14 or armor=4 dex=2"
        sys.exit(emit_error(str(e), json_mode=json_mode))
    emit(out, json_mode=True) if json_mode else print(text)


if __name__ == "__main__":
    main()
