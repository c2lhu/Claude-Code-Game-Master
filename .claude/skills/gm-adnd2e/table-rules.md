# AD&D 2e: optional rules in play at every table

All of these are on by default. A `house rule:` line in the KIT block that says otherwise wins. Commands are `bash tools/gm-adnd2e.sh ...`; attack modifiers go into `attack --hit`.

## What fits in a round
**One of:** all your attacks · one spell (casting time a round or less) · drink a potion · use a magic item · light a torch · move your full rate · try a stuck or secret door · bind wounds · search a body · hammer in a spike · recover a dropped weapon.
**Free besides:** a shout, a brief order or a demand to surrender (no conversation) · drop one weapon and draw another · drop a pack, lantern or torch.
**Half move** and a melee attack, or missiles at half the rate of fire. **Full move:** no attack.
**Charge:** move +50% and attack at +2. Until the next round no Dexterity bonus to AC and AC 1 worse; the other side gets −2 initiative. A lance doubles its rolled damage; a spear or polearm set against the charge does double damage.
**Withdraw:** back off up to 1/3 move, no free attack; the enemy may follow unless a companion blocks. **Flee:** full move, and every enemy in contact at once makes all its attacks at your back (+2), outside initiative and beyond its attacks for the round.

## Initiative (1d10, low first)
Weapon speed or casting time · natural weapons: tiny 0, S and M +3, L +6, H +9, G +12 (a creature with a weapon uses its speed) · breath +1 · innate spell ability +3 · misc. magic, ring, wand +3 · potion +4 · rod +1 · staff +2 · scroll: the spell's casting time.
Hasted −2 · slowed +2 · higher ground −1 · set for a charge −2 · waiting +1 · slippery or wading +2 · hindered (tangled, climbing) +3 · deep water +4 · foreign environment (underwater) +6 · called shot +1.

## Surprise (1d10 a side, 1–3 surprised; the modifier goes on the roll)
The others are: silenced −2, invisible −2, camouflaged −1 to −3, strong smell +2, every 10 of them +1. The party is: fleeing −2, panicked −2, in poor light −1, in darkness −4, expecting an attack or suspicious +2. Rain −1, heavy fog −2, dead still +2.
One roll for the party, and each hero adds their own Dexterity Reaction Adjustment to it (16 +1, 17 and 18 +2, 19 +3): the quick one may act while the rest stand surprised.

## Attack roll
| Situation | Mod | Situation | Mod |
|---|---|---|---|
| Higher ground | +1 | Medium range | −2 |
| Rear | +2 | Long range (arquebus: both doubled) | −5 |
| Defender off balance | +2 | Mount under 1/2 speed | −1 |
| Defender surprised | +1 | Mount 1/2 to 3/4 speed | −3 |
| Defender stunned or prone | +4 | Mount over 3/4 speed | −5 |
| Defender asleep or held | automatic | Flying mount or device: as mounted; hovering | 0 |
| Defender invisible | −4 | Levitating, each round of fire (a round's rest clears it) | −1, to −5 |

| Target hidden | 25% | 50% | 75% | 90% |
|---|---|---|---|---|
| Cover | −2 | −4 | −7 | −10 |
| Concealment | −1 | −2 | −3 | −4 |

No medium or heavy crossbow can be cocked while levitating.
**Firing into a melee:** the shot may go at anyone in it. `into-melee "Garrick:M" "Ghoul 1:M" "Ogre:L"` picks who (S ½, M 1, L 2, H 4, G 6); then roll the attack against that one. Warn the player before the shot.
**Burning oil:** thrown lit, to 30 ft: 2d6 the first round and 1d6 the next to whoever it hits, 1–3 to those within 3 ft, friends too. Holy water: 2–7 to undead, splash 2. A miss lands nearby.
**Related weapon:** half the untrained penalty, rounded up (warrior −1, priest and rogue −2, wizard −3). Families: hand axe, battle axe · short, long, composite bow · crossbows · dagger, knife · glaive, halberd, bardiche, voulge, guisarme and their mixes · harpoon, spear, trident, javelin · maces, morning star, flail, hammer, club · military fork, ranseur, spetum, partisan · scimitar, bastard, long, broad sword · sling, staff sling.
**Monsters against weapon immunity:** 4+1 HD hits as +1, 6+2 as +2, 8+3 as +3, 10+4 as +4. Never characters or NPCs.

## Called shots and maneuvers (Complete Fighter's Handbook)
Each costs one attack. * = called shot: declared before initiative, +1 initiative.

| Maneuver | To hit | Result |
|---|---|---|
| Called shot* | −4 | an object, a weak spot, a body part (below) |
| Disarm* | −4 | one-handed weapon flies 2d6 ft; two-handed one: loses next initiative (two disarms in a round free it); shield: no AC until next round |
| Grab* | −4 | then both roll under Strength, the better margin holds the thing |
| Hold attack | 0 | act later in the round, or lose it |
| Parry | 0 | declared before initiative: a hit on the attacker's AC stops his attack (shield +2; not arrows or bolts) |
| Pin | −4 | his weapon is trapped; he gets one Strength contest to free it |
| Pull/trip | 0 | he checks Dexterity or falls: +6 standing still, −3 unaware |
| Sap* | −8 | S and M only; KO chance 5% per point of damage, at most 40%; no magic bonus |
| Shield-punch | 0 | 1d3 + Strength; no shield AC until your next attack |
| Shield-rush | 0 | from 10 ft, as shield-punch, and he checks Dexterity or falls (+3 coming at you, +3 still, −3 from behind, −3 unaware); you check yours too, at −6 if you missed |

**Body parts:** head −8*, stun points −8*, arm or leg −4*. The damage comes off hit points as usual. One blow of 25% of full HP numbs the part until next round; 50% makes it useless for the fight. `called --max-hp 12 --dmg 4 --at arm` says which. It works on heroes too: enemies with brains use it.
**Maiming and instant death (house rule, beyond the book):** those thresholds are the least a hit does. A called shot can also blind, cripple, sever or kill outright, whatever the hit points left. No fixed number: judge each one by the situation, and decide what a hit will do **before** the roll:
- *For it:* the target is unaware, held, pinned or helpless; the spot is bare; the weapon can do it (an arrow in the eye, a blade across the throat); the anatomy is known; the damage roll is high.
- *Against it:* an alert fighter on guard, a helmet or gorget, a blunt or tiny weapon, a glancing damage roll, great size, no vital organs (undead, oozes, constructs).
- Example: a dagger at the throat of an unaware sentry kills; the same stab at an armored knight in mid-fight is damage and perhaps a numbed part.
- Tell the player the stake first ("this can kill him", "you'd need him off guard"). Against a hero it must be readable in advance: a drawn bow at the throat, an enemy known for it, and a chance to act. Lasting injuries go on the sheet.
More detail: `gm-rules.sh --full "Melee Maneuvers (CFH)"`.

## Bare hands
`brawl punch --thac0 20 --vs "Thug" [--hit 1] [--dmg 1]` or `brawl wrestle`: class THAC0, with Strength in `--hit` and `--dmg`. Only 25% of punching damage is real, the rest passes; 0 HP by fists is unconscious. A KO stuns for 1d10 rounds. Wrestling does 1 + Strength damage if wanted, and a kept hold 1 more each round (1, 2, 3...). **An armed defender strikes first, whatever the initiative, at +4 to hit and damage.** A hold lasts until a throw, a gouge, help, or a weapon hit breaks it. Wrestling in armor: studded −1, chain, ring, scale −2, banded, splint, plate −5, field plate −8, full plate −10.

## Dying
Death's Door as in SKILL.md: 0 is unconscious, −1 a round, dead at −10. Binding takes a round and stops the loss, no more. The first cure gives 1 HP, and further cures do nothing until a day's rest; until then no fighting, no spells, barely walking.
**50 or more from a single attack** (not a round's total): **System Shock** roll or die at once, hit points to 0 (a house rule in place of the save vs death). Raising works as usual.

## Magic
- **No wizard spells in armor**, for a bard as for a mage (bracers, rings and cloaks are not armor). A bard in leather takes it off first or sings.
- Before a potion or item is handed over, read who can use it (heroism: warriors only).
- The caster must **see** the target or point. No casting on a galloping horse or a storm-tossed deck.
- **Scroll above your level:** `scroll --level 1 --needs 18` (the level at which that spell could be cast): 5% a level to fail, then Table 112 says fizzle or backfire.
- **Illusions:** no save unless someone disbelieves, and the player must say so **and give a reason from what the character senses**; parroting a friend's discovery needs an Intelligence check. Disbelieving something real forfeits the save. So plant clues, always. NPCs: a save, an Intelligence check, or your ruling. An "instant death" illusion does no more than force a System Shock roll. A faked spell is bound by the caster's level; a faked special attack must have been suffered by the caster; monsters up to the caster's level in Hit Dice, attacking with the caster's THAC0. What appears from nowhere is not believed. Undead are immune, except to quasi-real effects.

## The bard's music (PHB)
A bard's best weapon is time before the fight. Think of him whenever the party waits, plans, barricades, or walks into a room of strangers; have him offer it.
- **Inspire:** the threat is known and he sings or recites **three full rounds before the fight**: allies within 10 ft per level who go into melee get **+1 to hit, or +1 to saves, or +2 morale** (choose one), for one round per level. Not renewed during the same fight, but again for those who have pulled back out of it. Write it as a condition with its numbers.
- **Influence reactions:** performing for a group that is not fighting nor about to. Listeners save vs paralyzation, −1 per three bard levels: **failed, their reaction moves one step** the way he wants, **made, one step the other way**. So it is a gamble, and he knows it. Fits a hostile taproom, a mob, guards, a suspicious village.
- **Counter song:** against magic worked through song, poetry, commands or suggestion. His save vs spell protects everyone within 30 ft while he keeps singing; once per encounter, no other action but a slow walk, spoiled if he is hit or fails a save. Not against ordinary spellcasting.
- **Lore:** knows local history without a roll; 5% per level to know what a magic item is for, after a close look. No spells until 2nd level.
- Singing in the thick of a fight costs nothing and gives no bonus: let him do it for the color, with a sword in his hand.

## Meeting creatures
When you don't already know how they react: `reaction indifferent --charisma 3`, by how the party behaves (friendly, indifferent, threatening, hostile); the number is the speaker's Reaction Adjustment. Never use a result you can't justify.

## Exploring and travel
- **Hear noise:** `pct "Listening:20"`: dwarf, half-elf, human 15, elf, halfling 20, gnome 25; a thief or bard uses the skill. One still round without a helmet; after a failure nothing more until conditions change.
- **Tracking** (Wisdom; −6 for non-rangers): soft or muddy +4, brush or reeds +3, dust or scattered signs +2, normal 0, rock or shallow water −10, every two creatures +1, every 12 hours −1, every hour of rain or snow −5, moon or starlight −6, hidden trail −5.
- **Chase:** jog ×2 for as many rounds as Constitution, then a Constitution check each round, and on a failure rest as long as you jogged. Run: Strength check for ×3, at −4 for ×4, at −8 for ×5, one try at each; then every round a Constitution check at a growing −1, −2 or −3 per round at that speed. Failed: a turn's rest.
- **A day's march:** movement rate × 2 miles, at the pace of the **slowest** (12 → 24, 9 → 18, 6 → 12). Road or clear: full; hills, light forest, rough 2/3; dense forest, mountains, swamp, desert 1/2; jungle, steep mountains 1/3. Load, weather, hunger and thirst slow it further.
- **Forced march:** movement rate × 2½ miles (12 → 30, 6 → 15), before terrain. At the end of each such day a Constitution check, −1 for each day in a row; whoever fails can't force march again until rested, but goes on at the normal pace. Pass or fail, each day costs −1 to all attack rolls, cumulative; half a day's rest clears one day's worth.
