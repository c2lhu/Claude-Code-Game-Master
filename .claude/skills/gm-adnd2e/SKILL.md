---
name: gm-adnd2e
description: AD&D 2nd Edition rules for play — THAC0 and descending AC, five saving throws, low-first initiative with weapon speed and casting time, roll-under checks, magic resistance, morale, death at 0 or Death's Door, XP. Load once when the scene-context KIT block says `adnd2e`, before the first roll; it replaces gm-combat, gm-spellcasting, gm-conditions and the DC ladder in gm-skills. For creating or levelling a character read characters.md next to it.
---

# AD&D 2nd Edition

**Only for kit `adnd2e`** (see the scene-context KIT block). There are no DCs, ability modifiers of the (score − 10) / 2 kind, advantage, attacks of opportunity, feats or short rests. `house rule:` lines in the KIT block beat everything here and in the books: read them before the first roll.

**Read `table-rules.md` next to this file now, together with it.** It holds the modifiers and optional rules this table plays with: rounds, initiative, surprise, cover, range, maneuvers, called shots, brawling, illusions, scrolls, reactions, travel.

**Low is good** for AC, THAC0, saving throw numbers, initiative and check rolls. High is good for the attack roll and the save roll.

## Two tools: never do this from memory
- **Rules text:** `bash tools/gm-rules.sh "mind flayer" "hold person"` takes several names at once; `--full` for a whole page, `--grep "long sword"` for table rows. A creature or spell needs one lookup, before its first use. Page names carry the book: (PHB), (DMG), (MM) are core; other suffixes are settings, optional books or trading cards, so say so if you use them. Books this table excludes are left out or marked `NOT USED AT THIS TABLE`: never rule from those. NOT FOUND means you rule on it openly.
- **Dice and arithmetic:** `bash tools/gm-adnd2e.sh`
  - `attack --thac0 15 --vs "Gnoll 1" --dmg 1d8+3 [--hit 2] [--attacks 2] [--mult 3]`: `--vs` takes the AC from the tracked fight and keeps it off the player's screen (`--ac 3` only outside one). THAC0 already includes Strength, magic and skill; `--hit` is this situation; `--mult` is a backstab. **Add `--apply`**: it writes the damage where it belongs (tracker, or a hero's or companion's sheet), says how the target looks now, and skips whoever is already down; `--vs "Zombie 2, Zombie 3"` means the first still standing. No shell functions around it.
  - `save "Thora:fighter 10 +3" "Troll:hd 6+6" "Slime:hd 4 mindless" --vs spell --half 28` (or `--negates 28`)
  - `check "Strength:16" "Swimming:14-2"` · `pct "Magic resistance:90" "Hide in shadows:35"`
  - `brawl` · `called` · `into-melee` · `reaction` · `scroll`: see `table-rules.md`
  - `init "Thora:5" "Trolls:6"` · `monster 8+4` when a creature lists no THAC0

**The book in play comes first.** An AD&D module prints its own stat blocks: use them as printed (`gm-search.sh --rag-only`), and go to `gm-rules.sh` only for what they leave out.

## Rolls
- **Attack:** 1d20 + situation ≥ THAC0 − AC hits. Natural 20 hits, natural 1 misses. No critical damage unless a house rule says so (`natural_20`).
- **Save:** 1d20 + bonuses ≥ the number. Five kinds, most specific first: paralyzation/poison/death, rod/staff/wand, petrification/polymorph, breath, spell. A wand of polymorph is a save vs wand.
- **Ability or proficiency check:** 1d20 ≤ score + modifier. Easy +2 or more, hard −2 to −6. Thief skills and magic resistance: 1d100 ≤ the percentage.
- Many things need no roll at all in this edition: ask what the character does, and let a good description succeed. When you do roll, decide first what failure costs (gm-skills' craft advice applies; its numbers don't), and ignore the "nat 20 / nat 1" rule of CLAUDE.md for checks, where a 1 is the best roll.

## When a fight starts (once)
In one Bash call: each enemy's numbers from the module's own block (or `gm-rules.sh`), then the tracker, heroes included: `gm-combat.sh add-enemy "Gnoll" 16 --ac 5 --count 3 --stats "THAC0 17, weapon +1 and bite 1d6, morale 11; saves as fighter 4"`, `gm-combat.sh add-enemy "<hero>" 30 --ac 2 --side party`. Then use what the tracker prints and don't look the numbers up again. Every attack goes through `gm-adnd2e.sh attack`, never `dice.py`. A hero's hit points are kept on the sheet, not in the tracker. Write an effect's numbers into its text and the app applies them: `gm-condition.sh add "<hero>" "Protection from Evil vs Evil (+2 AC, +2 saves)"`; a plus is always better protection, though AC goes down. An effect in rounds counts itself down at each `next-round`: `"Bless (+1 to hit, 6 rounds)"`. An ally without a sheet comes in as `add-enemy "Gremin" 9 --max 15 --side party`, and `end` prints the hit points to carry on with. A companion who dies: `gm-npc.sh kill "<name>" --cause "..."` (`revive` if they are raised). `leave` for those who flee, `turn "<hero>"` to go straight to the hero, `next-round` when everyone acted.

## A round (one minute; a turn is ten rounds)
1. **Declare** first, both sides: spells above all, and **every companion by name** (see Companions in CLAUDE.md). Decide the monsters' actions before the player speaks.
2. **Initiative**, new every round: 1d10 + modifier, **lowest acts first**, ties at the same time. Weapon speed (− its magic bonus), casting time, size, item and situation: the list is in `table-rules.md`.
   `init` also puts the order into the tracked fight, and so on the player's screen; whoever you leave out goes last. From the first round on, every round.
3. **Act** in that order. A creature makes all its attacks of the round together. "3/2" is one attack, then two.
4. **A caster who is hit, or fails a save, before the spell goes off loses it.** This is what initiative is for: play it.

**Easily forgotten:** shooting at someone a friend is fighting goes through `into-melee` first · a paladin's aura: evil creatures within 10 ft are at −1 to hit · what the priests still have memorized, before a fight you can see coming.

**Surprise:** 1d10 each side, 1–3 is surprised and loses a round.
Attack modifiers, cover, range, charging and leaving a fight: `table-rules.md`. From behind, shield and Dexterity don't count either; the sleeping or held can be slain outright out of battle.
**Backstab:** from behind, unnoticed, +4 to hit; dice ×2 at levels 1–4, ×3 to 8, ×4 to 12, ×5 after. First attack only, on something humanoid.

## Morale: monsters want to live
Roll 2d10 against the creature's morale (`dice.py "Morale 11: 2d10"`): higher fails, and they fall back, flee or surrender. Check when a quarter are down, when half are, when the leader falls, or when magic they can't match appears. This ends most fights sooner than hit points do.

## Harm
Persist with `gm-player.sh hp`, `gm-npc.sh hp`, `gm-combat.sh hp`.
- **Enemies die at 0.** (Allies added to a tracked fight: `--side party`.)
- **Heroes: Death's Door** (DMG option, this kit's default). At 0 unconscious; then −1 a round until someone spends a round binding the wounds; **dead at −10**. A cure spell brings them to 1 HP and no more; they are helpless until a full day's rest, their memorized spells gone. *Heal* restores them fully, except the spells.
- `"lethality": "gritty"` in ruleset.json is the strict book: dead at 0.
- 50+ damage from one attack: System Shock or die: `pct "System Shock:<the % that build prints for the Constitution>"`; a monster without Constitution saves vs death.
- Poison often kills outright on a failed save; level drain is permanent. **The story shows both** before they can land: a black swollen wound, a young man with an old man's hands.
- Rest heals 1 HP a day (3 with full bed rest). Healing magic is precious.
- Raising the dead needs a resurrection survival roll and costs a point of Constitution. Elves can't be raised, only resurrected.

## Magic
- Casters memorize each spell separately; every one cast is gone until rest and study (10 minutes per spell level). Persist every slot spent.
- Casting needs a free voice and both hands, no movement, and gives up the Dexterity bonus to AC. No attack roll and no caster-set DC: the target rolls its own save.
- **Magic resistance** comes first: `pct`; success and the spell does nothing to that creature. Then the save.
- Spells are dangerous to their users: *fireball* fills its volume, *lightning bolt* rebounds, *haste* ages. Read the entry.
- **Turn undead:** `turn --level 1 zombie ghoul` (`--paladin` from 3rd level) reads the table for you; never judge the number yourself. A priest's action for the round, one try per encounter, 2d6 creatures, not spoiled by a hit. Undead in sight and a priest on their feet: it is the first thing they think of.

## What they carry
Every monster has a treasure type, and the party finds it by searching. Two parts, each on its own: what is **on them**, and what is in their **lair**.
1. **The module comes first.** What it prints on the bodies or in the room is what there is, and "Treasure Nil" is nothing.
2. **Where it gives stats and is silent on a part, roll that part:** `gm-adnd2e.sh treasure "Orc" --count 5`, with `--lair` where they live. The letters come from the book by the creature's name; if the module prints them, `--type "M (D)"`. Table 84's percentages, gems and art with their values, and magic items are all in it, and a few creatures in a lair have less than a full tribe.
3. **When:** as the party searches, not before, and only what they search. The exception is an intelligent enemy whose type gives magic items (S to X, Z): roll it before the fight, because they use them.
4. What one creature could not carry (thousands of coins, a multiplied hoard) lies where it lives, even if the book writes it as its own.
5. A magic item that would spoil the adventure or the world: choose another, as the DMG says. It stays unidentified until someone identifies it, and the line marked GM ONLY is not for the reply.
6. Write it at once: coins with `gm-player.sh gold`, gems and art with `gm-player.sh treasure`. The player decides who gets what.

## Experience
**The module sets the amounts.** What it prints for its monsters, deeds and ending is awarded in full, whatever level that brings and however fast: they got through it, so they earned it. Never trim it for pace. A guess the module makes at its total ("will garner 1,000 to 3,000 XP") is no ceiling on what its monsters are worth. A monster without a printed value: DMG Tables 31 and 32.

**The default, only for what you make up yourself** (your own encounters and side stories, role-play and story awards, a world with no module): a level takes about 3 to 6 sessions, so a sixth to a third of a level per session (200 to 400 XP for a 1st-level thief). The commands print what share of a level a personal award is.

At an 8-hour rest, for what happened since the last one:
1. **Monsters.** Listed XP of each enemy overcome (killed, routed, surrendered, outwitted), added up and **divided by everyone who fought in that fight**: `gm-player.sh xp "<hero>" +<share>`, once for all. Alone, that is the party. When others fight beside them, the party's share is smaller: a named ally takes one share like a hero, a crowd takes the part of the fight it carried (half of it, a third); animals take none. **Work it out when the fight ends**, fight by fight, and write the number down (`gm-note.sh "xp_owed" "alley: 5 x 975 / 5 = 975 each"`), so nothing is forgotten or counted twice at the rest. Only a real threat that was faced: nothing for the harmless or for what was avoided unmet.
2. **Class awards, by the book (DMG Table 34), in full.** Warrior 10 × level per Hit Die beaten (shared by those who fought it); wizard 50 per spell level; priest 100 per granted power, 100 per spell level cast for the faith; **rogue 200 per successful special ability**, 2 per gp won; bard also 5 per Hit Die beaten. The book's own condition is **significant use**: an obvious reason and real danger. A guarded lock counts; climbing every wall, or picking the same lock twice, does not. `gm-player.sh xp "<hero>" +<n> --solo`, `gm-npc.sh xp` for a companion.
3. **Role-play and clever ideas (DMG Table 33): now and then,** for what really stands out or turns a situation. No fixed number, your judgement. Small talk, eating, joking or an ordinary order in a fight is just playing, and earns nothing.
4. **Story award** when an adventure or a major goal is finished, to the party: the module's own, if it names one. Otherwise the book's guide is a tenth of a level and no more than its monsters gave; go past it when the deed deserves it.

Never `gm-player.sh award` (spectacle XP) in this edition. +10% for prime requisites of 16 or more. In the reply one short line: the total and its source.
A multi-class character's award is split evenly between the classes by the command itself: give it the whole amount. **No cap on levels per award:** they keep all of it and rise as many levels as it gives, each one written on the sheet with its own Hit Die. On LEVEL_UP read `characters.md`. A milestone campaign (KIT block) gives levels at story beats instead.

*Example:* six heroes beat three giant frogs (175 each): 525 / 6 = 87 each. The mage's *sleep* decided it: +50. A shouted "everyone to the center!" earns nothing.
