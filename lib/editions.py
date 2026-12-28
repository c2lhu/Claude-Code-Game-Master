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
        "sheet_fields": ["bab", "ac_touch", "ac_flat_footed", "initiative", "speed", "caster_level"],
        # Effects that end with the fight: maneuvers come back (spells don't: spells.is_spell),
        # a charge's AC penalty goes.
        "ends_with_fight": [r"^expended:", r"^charging\b"],
        # 'Haste (+1 AC, 5 rounds)' loses a round when its bearer's turn begins.
        "count_rounds": True,
        "dying_note": "dying: roll 1d100 unless tended; 10 or less and they are stable, otherwise -1 HP",
        # More XP than that at once is lost: one level, one short of the next (PHB ch. 3).
        "one_level_per_award": True,
        "saves": ["fort", "ref", "will"],
        # Spectacle XP per hero level: one of four sharing an easy (CR two below), an even
        # and a hard (CR two above) encounter. progression.spectacle.tiers overrides it.
        "spectacle_xp_per_level": {"minor": 37.5, "major": 75, "legendary": 150},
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
        "count_rounds": True,         # 'Bless (+1 to hit, 6 rounds)' counts itself down
        "pp_in_gp": 5,                # ten in the later editions
        "treasure_types": True,       # adnd2e_treasure: what monsters carry, by letter
        # The table's standing rules, printed in the KIT block of every campaign. A campaign
        # changes one by setting the same key in its ruleset.json (false = by the book).
        "house_rules": {
            "excluded_sources": ["Player's Option", "Dragon Magazine"],   # wiki2e leaves these out
            "hp_reroll_percent": 30,                                      # adnd2e.roll_hp
            "spectacle_xp": False,
            "massive_damage": "50+ from a single attack: System Shock roll (Constitution) or die, "
                              "in place of the save vs death",
            "initiative": "one roll per combatant, weapon speed always counts",
            "multiple_attacks": "all of a creature's attacks come together, on its own initiative",
            "called_shots": "declared before initiative: +1 initiative, -4 to hit (head, stun points -8); "
                            "25% of full HP in one blow numbs the part, 50% makes it useless for the fight; "
                            "realistic: a hit can also maim or kill outright, judged by the situation",
            "combat_maneuvers": "Complete Fighter's Handbook, open to everyone, each costs one attack",
            "optional_rules": "all of skill gm-adnd2e, table-rules.md: read it with the skill",
            "casting": "strict: declared before initiative, voice and both hands free, standing still, "
                       "target in sight, no Dexterity bonus to AC; hit or failed save before it goes off = spell lost",
            "learning_spells": "none come with a level: a wizard finds each one and rolls Chance to Learn",
            "material_components": "assumed at hand; only costly or rare ones are tracked and paid for",
            "magic_items": "low magic: never for sale, no buyers; found, earned or taken",
            "race_level_limits": "DMG table 7 + table 8 bonus for a high prime requisite; "
                                 "beyond that, double XP per level",
            "xp_awards": "at every 8-hour rest, for real threats overcome since the last one: the XP the module "
                         "prints, in full and never trimmed for pace (what it leaves out: DMG Tables 31 and 32); "
                         "only where no module sets the amounts, a level takes 3 to 6 sessions",
            "xp_shares": "each fight is divided by everyone who fought in it: when townspeople or other allies "
                         "fight too, the party's share is smaller",
            "xp_level_cap": "none: heroes keep all the XP and rise as many levels as it gives",
            "xp_individual": "class awards by DMG Table 34, for significant use only; companions earn them too; "
                             "+10% for high prime requisites",
            "xp_ideas_and_role_play": "DMG Table 33, rarely and at its low end: at most one role-play award per hero "
                                      "per session, given at its end",
            "monster_treasure": "what the module prints; where it gives stats and says nothing of what they carry, or of "
                                "their lair, that part is rolled by the creature's treasure type (DMG Table 84)",
            "elves_rest": "by reverie: 4 hours count as a full night, and they are awake for the rest of it",
            "check_rolls": "shown briefly; how the target number came about only when the player asks",
            "encumbrance": "gear by common sense; the weight of coins only in extreme amounts",
            "distance_and_movement": "loose: near, far, a round away; no counting of feet; day marches and chases by table-rules.md",
            "weapon_type_vs_armor": "not used",
        },
        "sheet_fields": ["thac0", "str_percent", "classes", "attacks_per_round", "movement",
                         "weapon_proficiencies", "nonweapon_proficiencies", "thief_skills"],
    },
}


def edition(kit: str) -> Dict[str, Any]:
    """The edition preset for a kit identity, or {} for a bespoke world."""
    return EDITIONS.get(kit, {})
