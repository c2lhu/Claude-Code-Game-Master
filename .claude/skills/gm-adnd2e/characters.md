# AD&D 2e: creating and levelling a character

`bash tools/gm-adnd2e.sh build "fighter 1" --abilities str=17,dex=12,con=16,int=10 [--specialist]` gives proficiency slots, THAC0, the five saves, average HP, attacks a round, Strength and Dexterity adjustments and the XP for the next level.

## Create
1. **Concept, then abilities.** 3d6 in order is the book; 4d6 drop lowest, arranged to taste, is the usual kindness (`lib/dice.py "4d6kh3" ...` six times), or the player's own numbers. A warrior with Strength 18 rolls 1d100 for exceptional Strength (18/76).
2. **Race.** Human, dwarf, elf, gnome, half-elf, halfling. Read it with `gm-rules.sh`: ability adjustments, allowed classes, level limits, infravision, special saves (dwarves and halflings +1 per 3½ points of Constitution against magic and poison).
3. **Class.** Warrior: fighter, paladin, ranger. Wizard: mage or a specialist. Priest: cleric, druid, or a specialty priest of the god. Rogue: thief, bard. Check the ability minimums ("Warrior Tables (PHB)", Table 13). Demihumans may multi-class; humans may dual-class.
4. **Numbers.** Run `build`. Fold Strength, magic and specialization into a THAC0 for **each weapon** and write it with the weapon.
5. **HP:** `gm-adnd2e.sh hp fighter --con 16` rolls the Hit Die with the table's reroll rule (maximum at first level is a common kindness: ask). **AC:** 10 minus armour, shield, Dexterity and magic; lower is better.
6. **Proficiencies.** Weapon slots: warrior 4, priest and rogue 2, wizard 1. Single-class fighters may specialize (one extra slot: +1 hit, +2 damage, more attacks). `build` prints how many slots there are. **The player chooses the nonweapon ones: offer a few that fit the concept, before saving.** Slots, ability and modifier of each: `gm-rules.sh --full "Nonweapon Proficiencies Tables (PHB)"`; what one does: `gm-rules.sh "Tumbling (Proficiency)"`. A table that plays without them sets the house rule `"proficiencies": false`. Untrained weapon: −2 warrior, −3 priest and rogue, −5 wizard.
7. **Thief skills**, for a thief **and a bard**: `gm-adnd2e.sh thief --dex 17 --race elf --armor none [--class bard]`, then the player's points (thief 60; bard 20, and only four skills). Save them as `"thief_skills":{"climb walls":60,...}`.
8. **Spells:** a wizard's book (at first level *read magic*, *detect magic* and a few more) with today's memorized ones marked; a priest's spheres, and `Turn undead` as a line in features. Start those lines with `Memorized:` or `Spell slots:` and keep them current: the status bar shows them.
   **Class powers:** open the class page (`gm-rules.sh --full "Bard (PHB)"`) and write each power that can be *used* as its own line in `features`, with its numbers and limits ("Lay on hands 2 HP, once a day"). What is not on the sheet never gets played.
9. **Alignment, gear, look** (all 11 `visual_appearance` keys), confirm, save.
10. **Companions are characters too:** steps 4 to 8 for each, with you choosing. After saving, `gm-session.sh context` must show no `UNFINISHED SHEETS`.

```bash
bash tools/gm-player.sh save-json '{"name":"...","race":"Dwarf","class":"Fighter","level":1,
 "stats":{"str":18,"dex":12,"con":16,"int":10,"wis":11,"cha":9},"str_percent":76,
 "hp":{"current":12,"max":12},"ac":4,"thac0":20,"attacks_per_round":"3/2","movement":6,
 "saves":{"death":14,"wand":16,"petrification":15,"breath":17,"spell":17},"xp":0,"gold":20,
 "weapon_proficiencies":["battle axe (specialized)","hammer","crossbow"],
 "nonweapon_proficiencies":{"mining":8,"endurance":16},
 "equipment":["Battle axe (THAC0 17, 1d8+6, speed 7)","Chain mail","Shield"],
 "features":["Infravision 60 ft","+4 save vs magic and poison (Con 16)"],
 "visual_appearance":{...}}'
```

`class` is the class name alone ("Fighter"): the XP table is found by it. For a **multi-class** hero write `"class":"Fighter/Mage"`, `level` as the highest, and `"classes":{"fighter":{"level":5,"xp":16000},"mage":{"level":4,"xp":16000}}`; `xp` is the sum. Every award is then divided evenly and each class rises on its own table. When one class rises, roll its Hit Die and add the result divided by the number of classes.
For a **dual-class** human nothing is divided: write only the class being advanced now, and keep the old class and its level in `features`.

## Convert a sheet from another edition
Keep the person, not the arithmetic: abilities, race, concept and gear. Feats and class features become class, kit, proficiencies or gear. Show both side by side and let the player decide.

## Level up
1. Run `build` for the new level: THAC0, saves, attacks, next XP.
2. `gm-adnd2e.sh hp <class> --con <score>` up to 9th level (10th for wizards and rogues); after that a fixed +3 warrior, +2 priest and rogue, +1 wizard, with no Constitution bonus.
3. New slots: weapon every 3 levels (warrior), 4 (priest, rogue), 6 (wizard); nonweapon every 3 levels (rogue every 4).
4. Thieves add 30 points, 15 at most in one skill; bards 15 points. Bracers, rings and cloaks count as no armor, which is worth +5 pick pockets, +10 move silently, +5 hide, +10 climb: when what they wear changes, so do the skills (`thief --armor none`). Casters: "Wizard Tables (PHB)" or "Priest Tables (PHB)" for spells per day; a wizard must find new spells and roll to learn them.
5. Check the race's level limit: `gm-rules.sh --full "Racial Level Restrictions (DMG)"`, tables 7 and 8, and the house rule for going past it. At 9th (10th for a thief) followers and a stronghold come within reach: offer the story, not just the number.
6. Write it all in one command, with the new THAC0 of each weapon: `gm-player.sh sheet '{"hp_max":31,"thac0":16,"saves":{...},"+features":["Memorized: ..."]}'`. Then narrate.
7. **Companions too:** the XP command raises only their level number. Do the same for each, step 3 included (a priest and a warrior have a new proficiency at 3rd level), and rewrite the powers that grow with level (Inspire, Lay on hands, Turn undead), and write `gm-npc.sh sheet "<name>" '{...}'`. The status bar shows *level up!* until you do.
