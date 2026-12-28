#!/usr/bin/env python3
"""
What the graphical panel may show: the player's side of the screen.

Read-only. Built from the campaign's JSON on every change. Notes, clocks, plots and
consequences stay out because they hold the GM's secrets, and enemies are described by
how hurt they look, never by hit points.
"""

import re
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).parent))

from combat_manager import CombatManager
from game_core import effect_bonus, live_ac
from purse import label, total as wealth, valuables
from spells import _counted, expended, of as spells_of, ordinal

# Files whose change means the panel must be redrawn.
WATCHED = ("character.json", "npcs.json", "combat_state.json", "campaign-overview.json", "ruleset.json")


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _texts(value: Any) -> List[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _split(text: str) -> List[str]:
    """Split on commas that are not inside parentheses."""
    return [p.strip() for p in re.split(r",\s*(?![^()]*\))", text) if p.strip()]


def _labelled(features: List[str], label: str) -> List[str]:
    """'Readied (5): A, B' -> ['A', 'B'] for the first line with that label."""
    for line in features:
        m = re.match(rf"(?:{label})[^:]*:\s*(.+)", line, re.I)
        if m:
            return _split(m.group(1))
    return []


def _ready(sheet: Dict[str, Any], features: List[str], conditions: List[str]) -> List[Dict[str, Any]]:
    """Maneuvers and spells, one entry each; of two alike, one can be spent."""
    spent, out = expended(conditions), []
    for item in _labelled(features, "readied|prepared|memorized"):
        name, n = _counted(item)
        for _ in range(n):
            gone = spent[name.lower()] > 0
            spent[name.lower()] -= gone
            out.append({"name": name, "spent": gone})
    for entries in spells_of(sheet).get("prepared", {}).values():
        out += [{"name": e["name"], "spent": i >= e["left"]} for e in entries for i in range(e["max"])]
    return out


def _slots(sheet: Dict[str, Any], features: List[str]) -> List[str]:
    spells = spells_of(sheet)
    kept = spells.get("slots")
    uses = [f"{k} {v['left']}/{v['max']}" for part in ("uses", "charges") for k, v in spells.get(part, {}).items()]
    return uses + ([f"{ordinal(k)} {v['left']}/{v['max']}" for k, v in kept.items()] if kept
            else _labelled(features, "spell slots|slots"))


def _hp(sheet: Dict[str, Any]) -> Dict[str, int]:
    hp = sheet.get("hp")
    if isinstance(hp, dict):
        return {"now": int(hp.get("current") or 0), "max": int(hp.get("max") or 0)}
    return {"now": int(hp or 0), "max": int(hp or 0)} if isinstance(hp, (int, float)) else {"now": 0, "max": 0}


def _effects(conditions: List[str]) -> List[Dict[str, str]]:
    out = []
    for text in conditions:
        if re.match(r"expended:", text, re.I):
            continue
        name, _, detail = text.partition("(")
        out.append({"name": name.strip(), "detail": detail.rstrip(") ").strip()})
    return out


def hero_state(sheet: Dict[str, Any], low_ac: bool = False, pp_in_gp: float = 10) -> Dict[str, Any]:
    features, conditions = _texts(sheet.get("features")), _texts(sheet.get("conditions"))
    active = " | ".join(c.lower() for c in conditions if re.match(r"stance:", c, re.I))
    xp = sheet.get("xp")
    xp = {"now": int(xp.get("current") or 0), "next": int(xp.get("next_level") or 0)} if isinstance(xp, dict) \
        else {"now": int(xp or 0), "next": 0}
    skills = sorted(((k, v) for k, v in _dict(sheet.get("skills")).items() if isinstance(v, int)),
                    key=lambda kv: -kv[1])
    equipment = _texts(sheet.get("equipment"))
    ac = sheet.get("ac")
    feats: List[str] = []
    for line in features:
        m = re.match(r"feats?[^:]*:\s*(.+)", line, re.I)
        if m:
            feats += [re.sub(r"\s*\([^)]{25,}\)|:.*$", "", f) for f in _split(m.group(1))]
    return {
        "name": sheet.get("name") or "?", "race": sheet.get("race") or "", "class": sheet.get("class") or "",
        "level": sheet.get("level") or 1, "hp": _hp(sheet), "status": sheet.get("status") or "alive",
        "ac": live_ac(ac, conditions, low_ac) if isinstance(ac, int) else str(ac or "?"),
        "touch": sheet.get("ac_touch"), "flat": sheet.get("ac_flat_footed"), "thac0": sheet.get("thac0"),
        "saves": [[k, v] for k, v in _dict(sheet.get("saves")).items() if isinstance(v, int)],
        "save_bonus": [[k, v] for k, v in effect_bonus(conditions, "saves").items()],
        "initiative": sheet.get("initiative"), "move": sheet.get("speed") or sheet.get("movement"),
        "skills": [[k, v] for k, v in skills[:8]],
        "weapon": next((e for e in equipment if re.search(r"\d*d\d", e)), ""),
        "ready": _ready(sheet, features, conditions),
        "stances": [{"name": n, "active": n.lower() in active} for n in _labelled(features, "stances?")],
        "slots": _slots(sheet, features), "feats": feats,
        "effects": _effects(conditions), "equipment": equipment, "gold": sheet.get("gold") or 0, "xp": xp,
        "coins": [[c, n] for c, n in _dict(sheet.get("coins")).items() if n],
        "worth": int(wealth(sheet, pp_in_gp)) if valuables(sheet) else None, "valuables": [label(v) for v in valuables(sheet)],
    }


def _look(now: int, most: int) -> str:
    share = now / max(1, most)
    return ("down" if now <= 0 else "critical" if share < .25 else "bloodied" if share < .5
            else "wounded" if share <= .75 else "healthy")


def build_state(world_state_dir: str = None) -> Dict[str, Any]:
    cm = CombatManager(world_state_dir)
    load = lambda name: _dict(cm.json_ops.load_json(name))
    overview, pc, fight = load("campaign-overview.json"), load("character.json"), load("combat_state.json")
    party = [(name, _dict(npc.get("character_sheet"))) for name, npc in load("npcs.json").items()
             if isinstance(npc, dict) and npc.get("is_party_member")]
    low = cm._low_first()
    order = []
    for i, c in enumerate(fight.get("combatants") or []):
        if cm._left(c):
            continue
        ally = c.get("side") == "party"
        order.append({
            "name": c["name"], "ally": ally, "active": i == fight.get("turn_index", 0),
            "look": "" if ally else _look(c.get("hp_current", 1), c.get("hp_max", 1)),
            "conditions": [re.sub(r"\s*\(.*$", "", str(x)) for x in c.get("conditions") or []],
        })
    return {
        "campaign": overview.get("campaign_name") or overview.get("name") or "",
        "edition": cm.kit.edition().get("label", ""),
        "location": _dict(overview.get("player_position")).get("current_location") or "",
        "date": overview.get("current_date") or "", "time": overview.get("time_of_day") or "",
        "hero": hero_state(pc, low, cm.kit.edition().get("pp_in_gp", 10)) if pc else None,
        "party": [{"name": name, "class": s.get("class") or "", "level": s.get("level") or 1, "hp": _hp(s),
                   "ac": live_ac(s["ac"], _texts(s.get("conditions")), low) if isinstance(s.get("ac"), int) else "?",
                   "effects": _effects(_texts(s.get("conditions"))), "level_up": bool(s.get("level_up_pending"))}
                  for name, s in party],
        "fight": {"round": fight.get("round", 1), "order": order} if order else None,
    }
