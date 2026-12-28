#!/usr/bin/env python3
"""
Spell slots and prepared spells: what is left today, for the hero and the companions.

Kept on the sheet as `spells`:
  {"slots":    {"1": {"max": 7, "left": 5}},                        sorcerer, bard, duskblade
   "known":    {"1": ["Magic Missile"]},                            what those slots can cast
   "prepared": {"3": [{"name": "Fireball", "max": 2, "left": 1}]}}  wizard, cleric, druid

  gm-spells.sh set   "Vex"  '{"slots": {"0": 6, "1": 7}, "known": {"1": "magic missile, shield"}}'
  gm-spells.sh set   "Mira" '{"prepared": {"1": "magic missile x2, shield", "3": "fireball x2"}}'
  gm-spells.sh cast  "Mira" "Fireball"
  gm-spells.sh cast  "Vex"  "Magic Missile" [--level 2]       a higher slot (metamagic)
  gm-spells.sh cast  "Bram" "Cure Serious Wounds" --instead-of "Prayer"   spontaneous cure
  gm-spells.sh restore "Mira" "Fireball"                      cast by mistake, pearl of power
  gm-spells.sh set   "Bram" prepared.2="bull's strength, web" uses."turn undead"=3 charges."wand of web"=37/50
  gm-spells.sh use   "Bram" "turn undead"  [--times 5]        daily uses, power points, charges
  gm-spells.sh rest  --all        (or names)                  everything back
  gm-spells.sh show  ["Mira"]

Someone with two casting classes writes the class: {"cleric 1": "bless", "wizard 1": "shield"}.

`set` replaces only the levels it names, and what it writes is ready to use. `cast`
refuses (exit 1, nothing written) when there is nothing left to cast it with.
"""

import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent))

_EXPENDED = re.compile(r"^\s*expended:\s*", re.I)
_TIMES = re.compile(r"^(.*?)\s*[x×](\d+)$", re.I)


# ------------------------------------------------------------------ reading a sheet

def _split(text: str) -> List[str]:
    return [p.strip() for p in re.split(r",\s*(?![^()]*\))", str(text)) if p.strip()]


def _counted(item: Any) -> Tuple[str, int]:
    """'magic missile x2' -> ('magic missile', 2)."""
    m = _TIMES.match(str(item).strip())
    return (m.group(1).strip(), int(m.group(2))) if m else (str(item).strip(), 1)


def _level(key: Any) -> str:
    """'3', '3rd', or 'Cleric 3' for someone with two casting classes."""
    m = re.match(r"\s*(?:([a-z][a-z' -]*?)\s+)?(\d)(?:st|nd|rd|th)?\s*$", str(key), re.I)
    if not m:
        raise ValueError(f"spell level {key!r}: write 0 to 9, or 'cleric 3'")
    return f"{m.group(1).lower()} {m.group(2)}" if m.group(1) else m.group(2)


def _fits(key: str, wanted: Optional[str]) -> bool:
    """Is this the level asked for? A bare '3' is any class's 3rd."""
    return wanted in (None, key) or (wanted.isdigit() and key[-1] == wanted)


def _same(a: str, b: str) -> bool:
    plain = lambda s: " ".join(str(s).replace("\u2019", "'").lower().split())
    return plain(a) == plain(b)


def _amount(value: Any) -> Dict[str, int]:
    most, left = (value.get("max"), value.get("left", value.get("max"))) if isinstance(value, dict) else (value, value)
    if any(isinstance(n, bool) or not isinstance(n, int) for n in (most, left)) or not 0 <= left <= most:
        raise ValueError(f"slots {value!r}: write how many a day, 5, or {{\"max\": 5, \"left\": 3}}")
    return {"max": most, "left": left}


def _prepared(value: Any) -> List[Dict[str, Any]]:
    """'fireball x2, haste', a list of those, or the stored form."""
    out: Dict[str, Dict[str, Any]] = {}
    for item in _split(value) if isinstance(value, str) else value:
        if isinstance(item, dict):
            name, n = str(item.get("name") or "").strip(), _amount({k: item[k] for k in ("max", "left") if k in item})
        else:
            name, count = _counted(item)
            n = _amount(count)
        if not name:
            raise ValueError("a prepared spell has no name")
        entry = out.setdefault(name.lower(), {"name": name, "max": 0, "left": 0})
        entry["max"] += n["max"]
        entry["left"] += n["left"]
    return list(out.values())


def normalize(spells: Any) -> Dict[str, Dict[str, Any]]:
    """The stored form of anything `set` accepts. Raises ValueError on the rest."""
    if not isinstance(spells, dict):
        raise ValueError("give an object with slots, known or prepared")
    unknown = set(spells) - {"slots", "known", "prepared", "uses", "charges"}
    if unknown:
        raise ValueError(f"not part of spells: {', '.join(sorted(unknown))} (slots, known, prepared, uses, charges)")
    read = {"slots": _amount, "prepared": _prepared,
            "known": lambda v: _split(v) if isinstance(v, str) else [str(x) for x in v]}
    out: Dict[str, Dict[str, Any]] = {}
    for part, levels in spells.items():
        if not isinstance(levels, dict):
            raise ValueError(f"{part}: write it by spell level, {{\"1\": ...}}")
        if part in ("uses", "charges"):
            out[part] = {str(k).strip(): _amount(v) for k, v in levels.items() if str(k).strip()}
            continue
        out[part] = {lvl: read[part](v) for lvl, v in sorted((_level(k), v) for k, v in levels.items())}
    return out


def of(sheet: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """A sheet's spells for reading; {} when it has none or they are unreadable."""
    try:
        return normalize(sheet.get("spells")) if sheet.get("spells") else {}
    except (ValueError, TypeError, AttributeError):
        return {}


def ordinal(level: str) -> str:
    if " " in level:
        return f"{level[:-2]} {ordinal(level[-1])}"
    return {"0": "0", "1": "1st", "2": "2nd", "3": "3rd"}.get(level, f"{level}th")


def summary(sheet: Dict[str, Any]) -> str:
    """'Slots: 1st 5/7. Ready: 3rd: Fireball x1 [spent: Haste]. Known: ...', or ''."""
    spells, out = of(sheet), []
    if spells.get("slots"):
        out.append("Slots left: " + ", ".join(f"{ordinal(k)} {v['left']}/{v['max']}" for k, v in spells["slots"].items()))
    if spells.get("prepared"):
        levels = []
        for lvl, entries in spells["prepared"].items():
            ready = [e["name"] + (f" x{e['left']}" if e["left"] > 1 else "") for e in entries if e["left"]]
            spent = [e["name"] + (f" x{n}" if n > 1 else "") for e in entries if (n := e["max"] - e["left"])]
            levels.append(f"{ordinal(lvl)}: {', '.join(ready) or 'none'}" + (f" [spent: {', '.join(spent)}]" if spent else ""))
        out.append("Prepared: " + "; ".join(levels))
    if spells.get("known"):
        out.append("Known: " + "; ".join(f"{ordinal(k)}: {', '.join(v)}" for k, v in spells["known"].items()))
    for part, title in (("uses", "Daily"), ("charges", "Charges")):
        if spells.get(part):
            out.append(f"{title}: " + ", ".join(f"{k} {v['left']}/{v['max']}" for k, v in spells[part].items()))
    return ". ".join(out)


# ------------------------------------------------------------------ "Expended: X" conditions

def expended(conditions: List[Any]) -> Counter:
    """How many times each thing is marked 'Expended: X', by lowercase name."""
    return Counter(_EXPENDED.sub("", str(c)).strip().lower() for c in conditions or [] if _EXPENDED.match(str(c)))


def _listed(sheet: Dict[str, Any], labels: str) -> Counter:
    """Names on 'Label (n): A, B x2' feature lines, with how many of each."""
    out: Counter = Counter()
    for line in sheet.get("features") or []:
        m = re.match(rf"\s*(?:{labels})\b[^:]*:\s*(.+)", str(line), re.I)
        for item in _split(m.group(1)) if m else []:
            name, n = _counted(item)
            out[name.lower()] += n
    return out


def may_expend(sheet: Dict[str, Any], condition: str) -> bool:
    """Is one more 'Expended: X' meaningful: something prepared twice can be spent twice."""
    if not _EXPENDED.match(condition):
        return False
    name = _EXPENDED.sub("", condition).strip().lower()
    return expended(sheet.get("conditions") or [])[name] < _listed(sheet, "readied|prepared|memorized")[name]


def is_spell(sheet: Dict[str, Any], condition: str) -> bool:
    """Is this 'Expended: X' a spell, which only a rest gives back, or a maneuver?"""
    if not _EXPENDED.match(str(condition)):
        return False
    name = _EXPENDED.sub("", str(condition)).strip().lower()
    maneuvers = _listed(sheet, "readied")
    if name in maneuvers:
        return False
    spells = of(sheet)
    names = set(_listed(sheet, "prepared|memorized"))
    names |= {e["name"].lower() for entries in spells.get("prepared", {}).values() for e in entries}
    names |= {n.lower() for level in spells.get("known", {}).values() for n in level}
    caster = spells or any(re.match(r"\s*(prepared|memorized|spell)", str(f), re.I) for f in sheet.get("features") or [])
    return name in names or bool(caster and not maneuvers)


# ------------------------------------------------------------------ changing a sheet

def written(args: List[str]) -> Any:
    """What `set` was given: one JSON object, or prepared.2="bull's strength, web" slots.1=4,
    which survives an apostrophe in the shell."""
    import json
    if len(args) == 1 and args[0].lstrip()[:1] in ("{", "["):
        return json.loads(args[0])
    out: Dict[str, Dict[str, Any]] = {}
    for arg in args:
        m = re.match(r"\s*(\w+)\.([^=]+)=(.*)$", arg, re.S)
        if not m:
            raise ValueError(f"cannot read {arg!r}; write prepared.2=\"web, bull's strength\" or slots.1=4 or a JSON object")
        value: Any = m.group(3).strip()
        if m.group(1) in ("slots", "uses", "charges"):
            n = re.fullmatch(r"(?:(\d+)/)?(\d+)", value)
            if not n:
                raise ValueError(f"{arg!r}: write 4, or 3/4 for three left of four")
            value = {"max": int(n.group(2)), "left": int(n.group(1) or n.group(2))}
        out.setdefault(m.group(1), {})[m.group(2).strip()] = value
    return out


def set_spells(sheet: Dict[str, Any], change: Any) -> None:
    change = normalize(change)
    if not change:
        raise ValueError("nothing to set")
    now = of(sheet)
    for part, levels in change.items():
        if part in ("uses", "charges"):         # the same thing in other letters is the same thing
            levels = {next((k for k in now.get(part, {}) if _same(k, name)), name): v for name, v in levels.items()}
        merged = {**now.get(part, {}), **levels}
        now[part] = {k: v for k, v in sorted(merged.items()) if v and v != {"max": 0, "left": 0}}
    sheet["spells"] = {k: v for k, v in now.items() if v}


def _entries(spells, name: str, level: Optional[str]):
    """Prepared spells of that name; one marked '(domain)' answers to the bare name too, last."""
    here = [(lvl, e) for lvl, entries in spells.get("prepared", {}).items() for e in entries if _fits(lvl, level)]
    return ([x for x in here if _same(x[1]["name"], name)]
            + [x for x in here if _same(x[1]["name"], f"{name} (domain)")])


def _known_at(spells, name: str) -> Optional[str]:
    return next((lvl for lvl, names in spells.get("known", {}).items() if any(_same(name, n) for n in names)), None)


def cast(sheet: Dict[str, Any], name: str, level: Any = None, instead_of: Optional[str] = None) -> str:
    """Spend what casting this takes. Returns one line of what is left; raises
    ValueError, leaving the sheet alone, when it cannot be cast."""
    spells, at = of(sheet), None if level is None else _level(level)
    if not spells:
        raise ValueError("no spells on this sheet yet: gm-spells.sh set")
    spend = instead_of or name
    found = _entries(spells, spend, at)
    if instead_of:                  # a domain spell cannot be given up for a cure
        found = [x for x in found if not x[1]["name"].lower().endswith("(domain)")]
    ready = next((x for x in found if x[1]["left"]), None)
    if ready:
        lvl, entry = ready
        entry["left"] -= 1
        text = f"{name} cast" + (f" in place of {entry['name']}" if instead_of else "") + \
               f" ({ordinal(lvl)}); {entry['name']} left: {entry['left']}/{entry['max']}"
    elif instead_of:
        raise ValueError(f"{instead_of} is not prepared, or is already spent")
    else:
        slots, known = spells.get("slots", {}), spells.get("known", {})
        own = _known_at(spells, name)
        if found and not slots:
            raise ValueError(f"every {found[0][1]['name']} prepared today is spent")
        if not slots:
            raise ValueError(f"{name} is not prepared. {summary(sheet)}")
        if own is None and (at is None or known):
            raise ValueError(f"{name} is not among the spells known" if known else f"say which slot: --level N for {name}")
        mine = [k for k in slots if own is None or k[:-1] == own[:-1]]      # slots of the class that knows it
        lvl = next((k for k in mine if _fits(k, at or own)), at or own)
        if own is not None and lvl[-1] < own[-1]:
            raise ValueError(f"{name} is a {ordinal(own)}-level spell; a {ordinal(lvl)} slot is too low")
        if not slots.get(lvl, {}).get("left"):
            higher = [ordinal(k) for k in mine if k[-1] > lvl[-1] and slots[k]["left"]]
            raise ValueError(f"no {ordinal(lvl)}-level slot left" + (f"; still open: {', '.join(higher)} (--level)" if higher else ""))
        slots[lvl]["left"] -= 1
        text = f"{name} cast with a {ordinal(lvl)} slot; left: {slots[lvl]['left']}/{slots[lvl]['max']}"
    sheet["spells"] = spells
    return text


def use(sheet: Dict[str, Any], name: str, times: int = 1) -> str:
    """Spend a daily use (turn undead, rage, power points) or an item's charge."""
    spells = of(sheet)
    if times < 1:
        raise ValueError("--times is 1 or more")
    for part in ("uses", "charges"):
        for key, n in spells.get(part, {}).items():
            if _same(key, name):
                if n["left"] < times:
                    raise ValueError(f"{key}: only {n['left']} left of {n['max']}")
                n["left"] -= times
                sheet["spells"] = spells
                return f"{key}: {n['left']}/{n['max']} left" + (" today" if part == "uses" else "")
    listed = [*spells.get("uses", {}), *spells.get("charges", {})]
    raise ValueError(f"{name} is not counted here ({', '.join(listed) or 'nothing is'}); "
                     f"gm-spells.sh set \"<who>\" uses.\"{name}\"=3")


def restore(sheet: Dict[str, Any], name: str, level: Any = None) -> str:
    """One use back: a mistake, or a pearl of power."""
    spells, at = of(sheet), None if level is None else _level(level)
    for lvl, entry in _entries(spells, name, at):
        if entry["left"] < entry["max"]:
            entry["left"] += 1
            sheet["spells"] = spells
            return f"{entry['name']} is ready again ({entry['left']}/{entry['max']})"
    own, slots = _known_at(spells, name), spells.get("slots", {})
    if at or own:
        own = next((k for k in slots if _fits(k, at or own) and (own is None or k[:-1] == own[:-1])), None)
    slot = slots.get(own or "")
    if slot and slot["left"] < slot["max"]:
        slot["left"] += 1
        sheet["spells"] = spells
        return f"{ordinal(own)} slot back ({slot['left']}/{slot['max']})"
    for part in ("uses", "charges"):
        for key, n in spells.get(part, {}).items():
            if _same(key, name) and n["left"] < n["max"]:
                n["left"] += 1
                sheet["spells"] = spells
                return f"{key}: {n['left']}/{n['max']}"
    raise ValueError(f"nothing spent to give back for {name}")


def rest(sheet: Dict[str, Any]) -> bool:
    """A night's rest or the hour of prayer: every slot, spell and maneuver is back."""
    before = (sheet.get("spells"), list(sheet.get("conditions") or []))
    spells = of(sheet)
    for slot in spells.get("slots", {}).values():
        slot["left"] = slot["max"]
    for n in spells.get("uses", {}).values():           # charges don't come back
        n["left"] = n["max"]
    for entries in spells.get("prepared", {}).values():
        for e in entries:
            e["left"] = e["max"]
    if spells:
        sheet["spells"] = spells
    if before[1]:
        sheet["conditions"] = [c for c in before[1] if not _EXPENDED.match(str(c))]
    return before != (sheet.get("spells"), list(sheet.get("conditions") or []))


# ------------------------------------------------------------------ command line

def main() -> int:
    import argparse
    from character_schema import first_name
    from cli_output import emit, emit_error, strip_json_flag, wants_json
    from game_core import hp_state
    from npc_manager import NPCManager
    from player_manager import PlayerManager

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("set"); p.add_argument("who"); p.add_argument("what", nargs="+")
    p = sub.add_parser("use"); p.add_argument("who"); p.add_argument("what"); p.add_argument("--times", type=int, default=1)
    for verb in ("cast", "restore"):
        p = sub.add_parser(verb); p.add_argument("who"); p.add_argument("spell")
        p.add_argument("--level", help="slot level, when it is not the spell's own")
    sub.choices["cast"].add_argument("--instead-of", help="the prepared spell given up (spontaneous cure)")
    p = sub.add_parser("rest"); p.add_argument("who", nargs="*"); p.add_argument("--all", action="store_true")
    p = sub.add_parser("show"); p.add_argument("who", nargs="*")
    json_mode = wants_json()
    args = parser.parse_args(strip_json_flag(sys.argv[1:]))

    players, companions = PlayerManager(), NPCManager()
    hero, npcs = players._load_character(), companions.json_ops.load_json("npcs.json") or {}
    sheets = {hero["name"]: hero} if hero else {}
    sheets.update({n: d.setdefault("character_sheet", {}) for n, d in npcs.items()
                   if isinstance(d, dict) and d.get("is_party_member") and d.get("status") != "dead"})

    def find(who: str) -> str:
        exact = [n for n in sheets if n.lower() == who.strip().lower()]
        near = exact or [n for n in sheets if first_name(n) == first_name(who)]
        if len(near) != 1:
            raise ValueError(f"no single {who!r} in the party: {', '.join(sheets) or 'nobody'}")
        return near[0]

    try:
        every = args.action == "show" and not args.who or getattr(args, "all", False)
        given = args.who if isinstance(args.who, list) else [args.who]
        names = list(sheets) if every else [find(w) for w in given]
        if not names:
            raise ValueError("say who, or --all")
        out: Dict[str, str] = {}
        for name in names:
            sheet = sheets[name]
            if args.action == "set":
                set_spells(sheet, written(args.what))
                out[name] = summary(sheet)
            elif args.action == "use":
                out[name] = use(sheet, args.what, args.times)
            elif args.action == "cast":
                hp = sheet.get("hp")
                hp = hp.get("current") if isinstance(hp, dict) else hp
                state = hp_state(hp, players.world_kit().lethality()) if isinstance(hp, int) else "ok"
                if state in ("dying", "dead") or sheet.get("status") == "dead":
                    raise ValueError(f"{name} is {'dead' if 'dead' in (state, sheet.get('status')) else 'unconscious'} and cannot cast")
                out[name] = cast(sheet, args.spell, args.level, args.instead_of)
            elif args.action == "restore":
                out[name] = restore(sheet, args.spell, args.level)
            elif args.action == "rest":
                out[name] = "rested; " + (summary(sheet) or "no spells tracked") if rest(sheet) else "nothing was spent"
                still = [str(c) for c in sheet.get("conditions") or []]
                if still:
                    out[name] += f"\n  still on the sheet, remove what has run out: {'; '.join(still)}"
            else:
                out[name] = summary(sheet) or "no spells tracked"
        if args.action != "show":
            saved = True
            if hero and hero["name"] in names:
                saved = players._save_character(hero["name"], hero)
            if any(n in npcs for n in names):
                saved = companions.json_ops.save_json("npcs.json", npcs) and saved
            if not saved:
                raise ValueError("could not save")
    except ValueError as e:         # a JSONDecodeError too
        return emit_error(str(e), json_mode=json_mode)
    emit(out, json_mode=True) if json_mode else print("\n".join(f"{n}: {t}" for n, t in out.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
