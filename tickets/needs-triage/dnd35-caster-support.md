---
slug: dnd35-caster-support
title: D&D 3.5 casters, what is left after the 2026-12-28 fixes
category: enhancement
kind: afk
priority: p3
lane: agent
blockedBy: []
claimedBy:
resolution:
---

# D&D 3.5: casters, what is left

1. `gm-rules.sh` has no entry of their own for warlock invocations, binder vestiges, marshal auras and
   the like. Auras are inside `gm-rules.sh --full marshal`; the single invocations are not on the
   source site.
2. `gm-d35.sh slots` refuses duskblade 20: the source prints that row without its last cell.
3. Effects in minutes and hours have no clock (rounds do). `gm-spells.sh rest` lists what is still on the sheet; the GM removes it.
4. Specialist wizards: the extra spell of each level is added by hand.

## Acceptance

- An invocation is found by name, or the lookup says where to read it.
