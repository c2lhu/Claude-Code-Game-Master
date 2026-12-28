---
type: Module
title: The player character sheet
description: Why the sheet has two shapes, which one is canonical, and how XP, death, and the spectacle award are persisted.
sources:
  - { resource: /lib/character_schema.py }
  - { resource: /lib/player_manager.py }
  - { resource: /features/character-creation/save_character.py }
generated: { by: cursor-grok-4.6, at: 2026-08-14T19:39:48Z }
---

# The player character sheet

## Flat is canonical; open is a legacy input

Two shapes exist, and only one is written: **flat** (`name`, `hp`, `stats`, `level`,
`gold` as top-level keys) is what the entire runtime reads — `player_manager`, the session
brief, `gm-campaign.sh list`, and the jq statusline. The **open** shape
(`identity`/`vitals`/`attributes`/…) is accepted on read and converted.

`to_flat` and `to_open_schema` are lossless inverses. That matters for kit-agnosticism: a
kit vital the schema has never heard of (`water`, `heat`, `corruption`) survives a
round-trip because unrecognized keys are swept into `details` on the way out and lifted
back to the top level on the way in. `stats` is an open dict, so "flat" does not mean
"D&D's six abilities" despite the legacy field names.

**Migration happens on first read.** `_normalize_loaded` (`lib/player_manager.py`)
converts an open-schema file and **writes it back immediately**. So loading a legacy
character mutates it on disk as a side effect — expected, but surprising the first time a
read-only operation dirties the campaign.

## Kit vitals are tracked, not just carried

Surviving the round-trip is the floor, not the ceiling. Any vital the active kit declares
in `ruleset.json` → `stat_schema.vitals` is readable and writable through
`modify_vital` (`lib/player_manager.py`) and `gm-player.sh vital <vital> <±N|set N>` — the
argument is the vital's name, not a character's, unlike every sibling verb — and appears in
`show` output. The declaration is the authority: a vital the kit never declared is refused
rather than silently created, so a typo does not quietly grow a new track. That
declaration is read by *asking the `WorldKit`*, not by reaching into `ruleset.json` here —
one fallback, so a campaign whose kit declares no vitals at all (no ruleset, no
`stat_schema`, or an empty list) inherits `['hp']` and can still take damage instead of
having every vital refused.

Two shapes are honored because sheets use both — a `{current, max}` dict clamps to its max
and stays a dict, a plain number stays a plain number. `hp` is declared like any other
vital but keeps its dedicated path: a `vital hp` call delegates to `modify_hp`, so the
dying gate described under [death](#death-is-a-state-not-a-deletion) still fires. That
delegated result is re-keyed to `vital`/`previous`/`current`/`max` (keeping `modify_hp`'s
own keys) so one verb never returns two response shapes.

`save_character.py` is kit-aware at the same boundary. It takes the kit's own stat key
`attributes` (`stats` remains a legacy alias) and derives HP from the class hit die + CON
and writes a 5e `saves` block **only** when the active kit is `dnd5e`. An authored HP is
preserved verbatim in **every** kit, `dnd5e` included — authoring beats deriving, so a
rolled or hand-tuned sheet is never silently recomputed.

The landmine is the *unauthored* path on a non-dnd5e kit: the code cannot guess that
world's HP curve, so it persists 10/10. That used to be silent — a Conan death-replacement
could save as an unplayable 10/10 with no signal. The fallback is still 10/10 (refusing
would strand the save), but the return payload now carries a `warnings` list naming it.
Author the vital; do not rely on the default. `race`/`class` are required only for
`dnd5e`, matching `schemas.validate_character` (only `name` and `level` are universal).
Declared kit vitals supplied at creation are carried onto the sheet. See
[the schema reference](../schema-reference.md) for where the declaration lives.

## One validator: `schemas.validate_character`

Shape-agnostic (normalizes via `to_flat`), kit-aware: given a `WorldKit`, stats outside
the kit's declared `stat_schema.attributes` are reported. Only `name` and `level` are
required — `race`/`class` are 5e-flavored and legitimately absent on a nameless traveler
or a non-D&D character. Two caveats: an empty declared stat schema disables the kit check
(which is what the auto-drafted ruleset ships with), and the open-vs-flat trap that once
produced a duplicate validator still exists at the builder boundary — see
[the shape trap](../gotchas/identity-onboarding-schema-drift.md).

## XP delegates to the kit, then falls back

In a D&D edition kit `gm-player.sh xp` is an award to the **party**: `award_party_xp` gives
every living companion the same share and levels each on their own table (`--solo` skips
that). Companions usually join with a level and no XP, so their first award starts them at
the least their level needs, or beside the hero at the same level. Bespoke kits award the
hero alone.

Code can raise a companion's level number but not choose their hit points, feats or spells,
so the sheet is marked `level_up_pending`: every later award and the status bar repeat it
until `gm-npc.sh sheet "<name>" '<json>'` writes the rest (`gm-player.sh sheet` for the hero).

`_xp_thresholds` asks the kit's built `progression` object — not `ruleset.json` — and uses
its thresholds **only when the model is `xp-levels` (or its `level` alias) and thresholds
are present**. Anything else — milestone kits, resource-axis kits, an `xp-levels` kit that
forgot its table — silently uses `DEFAULT_XP_THRESHOLDS`. So a milestone world still
accrues levels if something calls `award_xp`. Going through the kit is what keeps every
ruleset shorthand it accepts (a bare `"progression": "milestone"`, the `level` alias) from
raising here.

That table also sets the ceiling: `_max_level` is its length, so `MAX` and
`ready_to_level` come from the kit. A world declaring eleven thresholds tops out at level
12; 20 is only where the *default* table ends, not a rule of the engine.

**Reads never write.** `_xp_view` returns `{current, next_level}` off the sheet — honoring
both the legacy plain-integer XP and the canonical object — and creates nothing. A
milestone or resource-axis sheet that has never tracked XP therefore does not sprout an
`xp` object from a status check, a spectacle beat, or an HP change. `award_xp` is the only
thing that writes the object, because that call is an explicit grant.

`award_xp` prints the literal token `LEVEL_UP` on a level gain, and `get_xp_status` prints
`READY_TO_LEVEL_UP`. Those strings are the interface: the GM watches for them to trigger
the level-up ceremony. Changing their wording breaks the routing described in
[lean core and skill routing](../conventions/lean-core-and-skill-routing.md).

## AD&D 2e: no spectacle XP, and personal awards show their weight

The preset's house rule `spectacle_xp: false` refuses `award`. `xp --solo` and `gm-npc.sh xp`
print what share of a level the award is; nothing is capped, since DMG Table 34 awards can be large.

## Spectacle awards route back through `award_xp`

In 3.5 the amount is one share of an encounter of the hero's level (`spectacle_xp_per_level` in
`lib/editions.py`), not a part of the gap to the next level.

`award_spectacle` computes amounts via `game_core.spectacle_award`, then — for XP-based
kits — applies them **through `award_xp`** rather than writing XP directly, specifically
so `LEVEL_UP` detection still fires. A spectacle beat can therefore level the character,
which is the point: non-kill achievements advance the same axis kills do. See
[game core and World Kit](game-core-and-world-kit.md).

## Death is a state, not a deletion

`kill_character` sets `status: 'dead'`, HP to 0, and stamps `died_at` + cause. The sheet
stays. `become(npc_name)` then copies a party member's sheet into `character.json` and
archives the fallen PC to `fallen/<name>-<id>.json`, clearing `died_at` and the dead status
on the new sheet. Nothing is destroyed, which is what lets the world keep referencing,
mourning, and avenging the dead hero.

`modify_hp` refuses outright once `status == 'dead'` (`lib/player_manager.py`) — a
corpse neither takes damage nor heals; the call returns `success: False` and the sheet is
untouched. `kill_character` writes HP itself and never routes through `modify_hp`, so the
guard cannot block a death. Below that gate, `modify_hp` still runs the *dying* gate: 0 HP
sets `status: 'dying'`, healing off 0 sets it back to `alive`. Under a `negative-hp` kit
(D&D 3.5) HP runs to −10 instead: 0 is `disabled`, below it `dying`; AD&D 2e is `dying` from 0 on.

The guard is sticky on purpose, so there is a door beside it: `revive(name, hp, reason)`
is the only thing that clears a `dead` status. It restores HP (the given value, else 1,
clamped to 1..max, so a revive never lands anyone alive at 0), drops `died_at` and `cause`,
and records `revived_at` + `revived_reason` where the death's cause was — so a resurrection,
a healer's miracle, or a death the fiction walks back is a persisted event rather than a
hand-edited file. The two stamp pairs are mutually exclusive and the last event wins:
`kill_character` clears `revived_at`/`revived_reason` exactly as `revive` clears
`died_at`/`cause`. After a revive, `modify_hp` works again and a second death lands
normally.

Two refusals guard it, both explicit rather than silent. Reviving a character who is not
dead returns `error: 'character is not dead'` and touches nothing, so a misfired revive can
never top a living PC up. And **only the sitting PC can be revived**: in single-character
mode `_load_character` ignores the name it is given and returns `character.json`, so a
name that doesn't match the loaded sheet is refused by name rather than quietly reviving
whoever currently holds the file. A hero already archived to `fallen/` is therefore out of
reach of this verb — bringing them back means `become()` or a fresh sheet.

## The hero's commands check the name

`gm-player.sh` and `gm-condition.sh` work on `character.json` whatever name they get, so `not_the_hero` refuses
a name that is a companion's, a combatant's or nobody's. XP paid (a negative `xp`) is the hero's alone in 3.5.

## Spells left today

`spells` on the flat sheet (hero or companion) holds `slots`, `known` and `prepared` by spell level, `uses` a day and item `charges` by name, each
with `max` and `left`. `lib/spells.py` is its only writer: `cast` refuses instead of going below zero, and
only `rest` refills. The scene context, the status bar and the panel read it. In a kit with one XP table,
a hero saved above level 1 starts with at least that level's XP, and a level gained leaves
`level_up_pending` on the hero too, until `gm-player.sh sheet` writes hit points, class, attack or saves.
Someone with two casting classes has levels named `cleric 1` and `wizard 1`.

## Related

- [Onboarding and death hand-off](../flows/onboarding-and-death.md) — the flows that call these
- [NPC model](npc-model.md) — party members carry a parallel `character_sheet`
