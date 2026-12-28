---
name: gm-dnd35
description: D&D 3.5 rules for play — attack routines, saves, skill checks, magic, conditions, negative HP and dying, XP by CR. Load once when the scene-context KIT block says `dnd35`, before the first roll; it replaces gm-combat, gm-spellcasting, gm-conditions and the DC ladder in gm-skills. For creating or levelling a character read characters.md next to it.
---

# D&D 3.5

**Only for kit `dnd35`** (see the scene-context KIT block). This edition has no advantage, proficiency bonus, death saves, short rests or concentration slots. `house rule:` lines in the KIT block beat everything here.

## Two tools: never do this from memory
- **Rules text:** `bash tools/gm-rules.sh "mind flayer" fireball "improved trip"` takes several names at once; `--full` for a whole entry, `--grep "..."` to search. A creature or spell needs one lookup, before its first use. "Not SRD" results may be 3.0: say so if it matters. NOT FOUND means you rule on it openly, not that you invent a rule.
- **Dice and arithmetic:** `bash tools/gm-d35.sh`
  - `attack --bonus +9/+4 --vs "Gnoll 1" --dmg 1d10+9 --crit 18-20/x2 [--extra 2d6] [--pa 3 --hands 2] [--times 2] [--dr 5] [--miss 20]` (`--vs` takes the AC from the tracked fight and keeps it off the player's screen; add `--touch` for rays and touch spells, `--flat` against someone caught flat-footed; `--ac 17` only without a tracked fight) rolls the whole routine with threats and confirmations and adds everything up. **Add `--apply`** to write the damage at once (tracker, or a hero's or companion's sheet), see how the target looks and skip whoever is down; `--vs "Orc 2, Orc 3"` means the first still standing. **Every attack goes through it, the hero's and the enemies'; never `dice.py` for a hit or for damage.** `--times 2` is a valorous or lance charge (with a critical it makes ×3 by itself); `--pa-factor 3` is Leap Attack and the like. `--extra` is what a critical does not multiply (flaming, a channeled spell); **sneak attack goes in `--sneak 3d6`**, which drops out against concealment and creatures without vital spots. `--bonus` is before Power Attack.
  - `save "Guard 1" "Guard 2" --type ref --dc 16 --half 28 [--evasion | --improved-evasion]` reads the bonus from the tracked fight and prints only whether an enemy saved. Outside a fight: `save "Guard:+3" --dc 16`.
  - `turn --level 5 --cha 2` (turn or rebuke undead), `sr --cl 9 --vs "Drow"` (needs `SR 18` in its `--stats`)
  - `slots "sorcerer 6" --score 18`: spells per day with the bonus ones, for any class that has a table
  - **A spell on several enemies, in one command:** `save "Visage A" "Visage B" --type ref --dc 17 --half 10d6 --cl 14 --energy fire --apply` rolls the damage once, checks each one's `SR 17`, saves, resistance and immunity from its `--stats`, and writes the damage.
  - `check "Hide:+12" --dc 20` or `--vs "Guard Spot:+3"`
  - `xp --level 4 --cr 3 --count 2 --party 3`

The book in play outranks the SRD for its own creatures and items. If that book is from another edition, use the 3.5 version of the creature, and keep the book's names, numbers present and tactics.

## Rolls
- Attack: natural 20 hits and threatens, natural 1 misses. Saves: natural 20 succeeds, natural 1 fails. **Skill and ability checks have no automatic success or failure**: a 20 or 1 is just that number, whatever the general dice rule in CLAUDE.md says. Never show it as something special.
- DC: very easy 0, easy 5, average 10, tough 15, challenging 20, formidable 25, heroic 30, nearly impossible 40. Take 10 when not threatened or distracted; take 20 when there is time and failure costs nothing.
- There is no passive perception and no Perception, Athletics or Persuasion skill: Spot, Listen, Search and Sense Motive are rolled (hidden, when the player shouldn't know), or taken as 10 + bonus for someone merely walking by. NPC attitudes change by Diplomacy: hostile to unfriendly 20, unfriendly to indifferent 15, indifferent to friendly 15, friendly to helpful 20.
- Typical −2/+2 for circumstances. Same-named bonuses don't stack (the best counts); dodge, circumstance and untyped ones do.
- Decide what failure costs before rolling, as gm-skills says. That craft advice still applies; its numbers don't.

## When a fight starts (once)
Do this in one Bash call, then never look a number up again in that fight. **A creature from another edition is converted in full before its first fight**: every line of its stat block, magic resistance as SR, "+1 or better to hit" as DR/magic, immunities, special attacks with their DCs, then the CR from the result, all of it in `--stats`.
1. Get each enemy's stats: `gm-rules.sh "<creature>"`. If the book has a named leader from another edition, take the 3.5 creature and raise HD, attack and saves to fit; don't dig through the book for exact figures.
2. Roll everyone's initiative with one `dice.py`.
3. Open the tracker, heroes included, and write the enemies' attack line into it:
   `gm-combat.sh add-enemy "Gnoll" 19 --ac 16 --init 9 --count 3 --touch 11 --flat 15 --stats "greatclub +5, 1d10+3; F+3 R+4 W+3"` (keep the saves in exactly that form). Add `--kind undead` (or construct, ooze, plant, elemental): undead and constructs are destroyed at 0 HP, and none of the five takes critical or sneak damage and `gm-combat.sh add-enemy "<hero>" 43 --ac 21 --init 18 --side party`.

Each round: attack, `gm-combat.sh hp`, `gm-combat.sh next-turn` in one call (it prints whose turn it is with their attack line, and every AC **as it is now**: attack that number). When the others acted in the same reply, go straight to the hero: `gm-combat.sh turn "<hero>"` (never repeat `next-turn`). Someone who flees or gives up: `gm-combat.sh leave "<name>"`; the fallen are skipped by themselves. `gm-combat.sh end` when it is over: it brings the maneuvers back and ends *charging* by itself, so end every fight before the next begins. A hero's hit points are kept on the sheet with `gm-player.sh hp` / `gm-npc.sh hp`, not in the tracker. The player sees the order and how hurt each enemy looks in the status bar.

**Effects carry their numbers.** Write what an effect changes into its text, and the app adds it to AC and saves by itself: `gm-condition.sh add "<hero>" "Magic Circle vs Evil (+2 AC, +2 saves, 80 min)"`, `"Charging (-2 AC)"`, `"Shield (+4 AC)"`. "vs Evil" in the name makes it count only there. **Durations in rounds count themselves:** `"Haste (+1 AC, 7 rounds)"` loses one as its bearer's turn begins and leaves with a "Ran out" line. **Temporary hit points** take damage first: `"False Life (+9 temp HP, 9 h)"`. Name the kind of a bonus (`+2 deflection AC`, `+4 armor AC`): of two effects of one kind only the better counts. Against what the sheet's own AC already holds nobody checks: leave out a bonus that doesn't stack with it, and remove the effect when it ends (*charging* at the hero's next turn).

**Easily forgotten:** a caster next to an enemy casts defensively (Concentration DC 15 + spell level), takes a 5-ft step first, or suffers the attack; companions too · −4 for a ray or arrow at someone a friend is fighting · the stance on the sheet is the one whose benefits count, and changing it is a swift action · Stoneskin and the like count themselves with `--apply` when written `"Stoneskin (DR 10/adamantine, 80 left)"` · the price of a failed check is set before the roll.

## A round
Initiative 1d20 + Dex, high to low. Everyone is flat-footed until they first act. Surprise round: one standard or move action.
On a turn: standard + move, or two moves, or one full-round action; plus one swift action (an *immediate* one, usable off-turn, spends the next turn's swift), free actions, and a 5-ft step if there is no other movement. **More than one attack needs a full attack** (full-round).
Delaying: `gm-combat.sh initiative "<hero>=8"` moves them down and passes the turn on. Reinforcements: `add-enemy` with their own `--init`. An ally without a sheet who is already hurt: `add-enemy "<name>" 9 --max 15 --side party`. A companion who dies: `gm-npc.sh kill`.
**Attacks of opportunity** (one a round without Combat Reflexes): leaving a threatened square (not by 5-ft step or withdraw), casting, shooting, standing up, drinking a potion, or trying to disarm, grapple, trip, sunder or bull rush without the feat. Tumble DC 15 avoids the movement one.

| Situation | Effect |
|---|---|
| Flanking | +2 melee, enables sneak attack |
| Charge | +2 attack, −2 AC, straight line of 10 ft or more, one attack |
| Higher ground / invisible attacker | +1 melee / +2, target loses Dex |
| Shooting into melee | −4 without Precise Shot |
| Range | −2 per increment past the first |
| Cover | +4 AC, +2 Reflex |
| Concealment / total | 20% / 50% miss (`--miss`) |
| Fighting defensively / total defense | −4 attack, +2 AC / +4 AC, no attack |
| Two weapons | −6 main, −10 off; light off-hand −4/−8; with the feat −4/−4, light −2/−2 |
| Prone | −4 melee attack; AC −4 against melee, +4 against ranged |

Trip, grapple, disarm, bull rush, sunder: `gm-rules.sh` the manoeuvre before resolving it.

## Harm
Persist with `gm-player.sh hp`, `gm-npc.sh hp`, `gm-combat.sh hp`: they count below zero.
- **0 HP: disabled.** One move or standard action; a strenuous one costs 1 HP.
- **−1 to −9: dying.** Unconscious. Each round 10% to stabilise (`1d100`, 1–10), otherwise −1 HP. Heal DC 15 or any magical healing stops it.
- **−10: dead.** Run `gm-player.sh kill` and the Death Protocol.
- 50+ damage from one attack: Fort DC 15 or die.
- Coup de grace on a helpless target: full-round, automatic critical, then Fort DC 10 + damage or die.
- **Nonlethal damage** is counted apart, never taken off hit points: `gm-condition.sh add "<hero>" "Nonlethal 7"`. Equal to current HP: staggered (one action). Above it: unconscious. Heals 1 an hour per level, and magical healing removes as much of it as it heals.
- **Ability damage:** write the new score and note the old one (`"Str damage 4 (was 16)"`), and change attack, saves and AC with it. 1 point a day comes back; drain doesn't. Con loss lowers HP by 1 per level per point of modifier.
- **HP that come and go with Constitution** (rage, *bear's endurance*, Con damage): raise with `sheet '{"hp_max": N}'`; when it ends, lower `hp_max` **and** take the same amount with `hp -N`.
- **Back from death:** `gm-player.sh kill`, then `revive`. *Raise dead* and *resurrection* cost a level (*true resurrection* doesn't): write the lower level and XP halfway through it with `sheet`. XP paid for spells and items: `gm-player.sh xp "<hero>" -500`, the hero's alone.
- Natural healing: 1 HP per level for a night's rest. No short rests.

## Magic
- Save DC 10 + spell level + casting ability modifier (monster abilities 10 + half HD + ability modifier). Spell resistance: 1d20 + caster level against SR.
- Casting provokes. **Defensively:** Concentration DC 15 + spell level. **Hit while casting:** DC 10 + damage + spell level. **Grappled:** DC 20 + spell level, no somatic components, components in hand.
- Prepared casters prepare each slot; sorcerers and bards spend slots freely. Slots return after 8 hours of rest (arcane) or at the set hour of prayer (divine).
- Bonus slots of a spell level the caster can cast: `(modifier − spell level) div 4 + 1`, if the modifier is at least the spell level.
- **Arcane spell failure:** an arcane spell with a somatic component, cast in armour, fails on `1d100` at or under the armour's chance, and is spent: padded 5%, leather 10, studded leather 15, chain shirt 20, hide 20, scale mail 25, breastplate 25, chainmail 30, banded 35, full plate 35, splint 40, half-plate 40; buckler and light shield 5, heavy shield 15, tower shield 50; add them up. None for a bard, duskblade, warmage, beguiler, hexblade or warlock in light armour (check the class for more). Divine casters never.
- **Metamagic:** a prepared caster prepares it in the higher slot as its own entry (`empowered fireball` under 5). A sorcerer or bard decides when casting: `--level` for the higher slot, and a standard-action spell becomes a full-round action. The save DC stays that of the original level, except Heighten Spell.
- **Counterspell:** ready an action, Spellcraft DC 15 + spell level to identify the spell, then cast the same one (or *dispel magic*, with a dispel check). Dispel check: 1d20 + caster level (at most +10) against 11 + the other's caster level.
- **Turn undead:** standard action, 3 + Cha modifier times a day, `gm-d35.sh turn`. Turned undead flee 10 rounds.
- **Invocations (warlock, dragonfire adept):** at will, no slots; eldritch blast is a ranged touch attack (`--touch`) at range 60 ft, SR applies.
- Clerics swap a prepared spell for *cure* (good) or *inflict* (evil) of the same level.
- **Every spell cast goes through `gm-spells.sh`**, the companions' too: `cast "<who>" "Fireball"` spends it and refuses when nothing is left; the spell is then not cast. `--level 4` uses a higher slot (metamagic), `--instead-of "Prayer"` is a cleric's spontaneous cure. Scrolls and wands spend no slot. After a full rest: `rest --all`, then `set` if someone prepares differently (levels `cleric 1` and `wizard 1` for someone with two casting classes). `set "<who>" '{"slots": {"1": 7}, "known": {"1": "shield, grease"}}'` for sorcerers, bards and duskblades, `'{"prepared": {"1": "shield x2", "3": "fireball x2"}}'` for prepared casters (mark a cleric's domain spell `bless (domain)`); the scene context lists what is left.
- **Uses per day and charges** are counted there too: `set "<who>" uses."turn undead"=3 uses.rage=1 charges."wand of web"=37/50`, then `use "<who>" "turn undead"` (`--times 5` for power points or lay on hands). A rest brings back uses, not charges. A name with an apostrophe goes in the same form: `prepared.2="bull's strength, web"`.
- Martial adepts (Tome of Battle): maneuvers are readied and expended; recovery differs by class, so look the class up. A spent one is `gm-condition.sh add "<hero>" "Expended: Sudden Leap"`, removed when it is recovered during the fight: the status bar takes it off the ready list. The end of the fight recovers all of them. Never write a spell that way.

## Conditions
| | |
|---|---|
| Shaken / sickened | −2 attacks, saves, checks (sickened also −2 damage) |
| Frightened / panicked | shaken, and flees / also drops what it holds |
| Fatigued / exhausted | −2 Str and Dex, no run or charge / −6 and half speed |
| Entangled | −2 attack, −4 Dex, half speed; Concentration DC 15 + level to cast |
| Dazed / stunned | no actions / also drops held things, −2 AC, loses Dex to AC |
| Nauseated | one move action only |
| Blinded | loses Dex to AC, −2 AC, half speed, 50% miss |
| Paralyzed, asleep, bound (helpless) | Dex 0 (−5), attackers +4 melee, coup de grace |
| Grappling | no Dex to AC against others, threatens nothing |
| Negative level | −1 attacks, saves, checks, −5 HP, one highest spell lost |

## Experience
**The module sets the pace.** Every encounter of a module counts in full at its CR (a converted one at the converted CR), and so do the story and ad hoc awards it prints. Never trim them because the heroes level fast. Allies who fought beside them count in `--party`, so the share gets smaller. A pace of your own only for what you make up.
Milestone campaigns: the GM grants levels at story beats, no XP arithmetic. Otherwise, after the fight: `gm-d35.sh xp` for each CR, add them up, then `gm-player.sh xp "<hero>" +<share>` once: it gives every party member the same share and levels them too. Award clever non-kill wins as if the enemy was beaten. A stunt worth its own prize: `gm-player.sh award --tier minor|major|legendary` gives the hero one share of an easy, even or hard encounter of their level. On LEVEL_UP read `characters.md`.
