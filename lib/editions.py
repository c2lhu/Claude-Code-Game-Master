#!/usr/bin/env python3
"""
What each supported D&D edition changes in the generic engine.

A campaign picks one with `"kit"` in ruleset.json. Only facts the engine itself
needs live here (HP floor, XP table, which rules skill to load); how to run a
fight in that edition lives in its skill, and its arithmetic in its calculator.
A value set in ruleset.json always wins over the edition's.

Kits not listed here ('custom', bespoke worlds) get no edition at all.
"""

from typing import Any, Dict

SIX_ABILITIES = ["str", "dex", "con", "int", "wis", "cha"]

EDITIONS: Dict[str, Dict[str, Any]] = {
    # 5e runs on the engine's defaults, so there is nothing to override.
    "dnd5e": {"label": "D&D 5e", "attributes": SIX_ABILITIES, "sheet_fields": ["speed"]},
    "dnd35": {
        "label": "D&D 3.5",
        "attributes": SIX_ABILITIES,
        "rules_skill": "gm-dnd35",
        "rules_source": "srd35",
        "lethality": {"model": "negative-hp", "dead_at": -10},
        # Numbers this edition's sheet has beyond the shared ones; save-json keeps them.
        "sheet_fields": ["bab", "ac_touch", "ac_flat_footed", "initiative", "speed"],
        # Effects that end with the fight: maneuvers come back, a charge's AC penalty goes.
        "ends_with_fight": [r"^expended:", r"^charging\b"],
        # XP to reach level L+1 is L*(L+1)/2 * 1000 (1,000 / 3,000 / 6,000 / 10,000 ...).
        "xp_thresholds": [lvl * (lvl + 1) // 2 * 1000 for lvl in range(1, 20)],
    },
    "adnd2e": {
        "label": "AD&D 2nd Edition",
        "attributes": SIX_ABILITIES,
        "rules_skill": "gm-adnd2e",
        "rules_source": "wiki2e",
        "resolution": "THAC0 against AC, five saves, roll-under checks",
        # "Hovering on Death's Door" (DMG): unconscious from 0, dead at -10. By the
        # strict book 0 is death: set "lethality": "gritty". Enemies die at 0 either way.
        "lethality": {"model": "negative-hp", "dead_at": -10, "at_zero": "dying",
                      "enemies_die_at_zero": True},
        "initiative": "low",          # lowest acts first, rolled again every round
        "xp_by_class": True,          # adnd2e.xp_thresholds
        "sheet_fields": ["thac0", "str_percent", "classes", "attacks_per_round", "movement",
                         "weapon_proficiencies", "nonweapon_proficiencies", "thief_skills"],
    },
}


def edition(kit: str) -> Dict[str, Any]:
    """The edition preset for a kit identity, or {} for a bespoke world."""
    return EDITIONS.get(kit, {})
