---
slug: dnd35-caster-support
title: D&D 3.5 casters, what is left after the 2026-12-28 fixes
category: enhancement
kind: afk
priority: p2
lane: agent
blockedBy: []
claimedBy:
resolution:
---

# D&D 3.5: casters, what is left

A test pass on 2026-12-28 found six bugs and no slot tracking. Those are fixed: `gm-spells.sh`,
`gm-d35.sh slots`, `--touch` / `--flat` / `save --type`, `class:<name>` lookups, mixed dice, and
starting XP. Tests: `tests/test_spells.py`. Still open:

1. SKILL.md says nothing on arcane spell failure, turning undead, metamagic (a full-round action for
   sorcerers and bards), counterspelling or invocations.
2. Not found by name in `gm-rules.sh`: turn undead (only "turn or rebuke undead" works), arcane spell
   failure, sneak attack, evasion, wild shape, bardic music, familiar, animal companion, smite evil;
   warlock invocations, binder vestiges, marshal auras (those are inside the class page). `rage`
   returns the spell.
3. A hero's level-up leaves class, HP and spells as they were with no pending mark; companions get one.
4. `gm-d35.sh slots` refuses rows the source prints incompletely: archivist, duskblade 20.
5. `build` past level 20 uses non-epic progression.
6. `save-json` still drops fields it does not know (a flat `spell_slots`, `conditions`) without a word.

## Acceptance

- Items 1-3: the rule or entry is found, and a level-up of the hero is marked until it is written.
