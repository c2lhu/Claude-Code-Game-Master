# D&D 3.5: creating and levelling a character

`B="bash tools/gm-d35.sh build"` does the class table. Always give classes in the order taken: the first one sets the ×4 skill points and the maximum first Hit Die.

## Create
1. **Concept, race, class.** Ask name and concept, offer three or four fitting pairs. Read the race and class: `gm-rules.sh dwarf fighter`. Core races: human, dwarf, elf, gnome, half-elf, half-orc, halfling.
2. **Abilities.** Elite array 15/14/13/12/10/8, or 4d6 drop lowest six times (`lib/dice.py "4d6kh3" ...`), or the player's own numbers. Apply racial changes after assigning.
3. **Numbers.** `gm-d35.sh build "fighter 1" --abilities str=16,... [--human]` gives base attack, saves, average HP, skill points, rank limit and feat count. Add racial, feat and item bonuses yourself. A class it doesn't know: look it up, then write it as `name:d8:3/4:rw:6 2` (Hit Die, base attack, good saves, skill points; level). If the lookup shows a monster or a power, ask for `"class:<name>"`.
4. **AC.** `gm-d35.sh ac armor=4 dex=2 shield=1` gives normal, touch and flat-footed. Cap Dex by the armour first. Other type names: natural, deflection, dodge, size.
5. **Skills.** Class skills cost 1 point a rank, up to level + 3; others 2 points, up to half that. Write final bonuses.
6. **Feats** at 1st, 3rd, 6th, 9th …, plus class and human bonus feats. Check each prerequisite with `gm-rules.sh`.
7. **Spells:** `gm-d35.sh slots "<class> <level>" --score <casting ability>` gives the number per day (a specialist wizard adds one of each level); never work it out by hand. Save first, then write them with `gm-spells.sh set` (see SKILL.md, Magic). **Maneuvers, stances, feats** go in `features`, on lines that start with `Feats:`, `Readied:` or `Stances:`: the status bar shows them.
8. **Gear, look** (all 11 `visual_appearance` keys), confirm, save.

The sheet is the usual flat one. Put the 3.5 numbers here so every session finds them:

```bash
bash tools/gm-player.sh save-json '{"name":"...","race":"Dwarf","class":"Fighter 1","level":1,
 "stats":{"str":16,"dex":12,"con":16,"int":10,"wis":12,"cha":6},
 "hp":{"current":13,"max":13},"ac":17,"ac_touch":11,"ac_flat_footed":16,
 "saves":{"fort":5,"ref":1,"will":1},"bab":1,"initiative":1,"speed":20,"xp":0,"gold":20,
 "skills":{"climb":1,"intimidate":2},
 "equipment":["Dwarven waraxe (+5, 1d10+3, x3)","Scale mail","Heavy wooden shield"],
 "features":["Feat: Power Attack","Feat: Weapon Focus (dwarven waraxe)","Darkvision 60 ft"],
 "visual_appearance":{...}}'
```

## Convert a sheet from another edition
Keep the person, not the arithmetic: same abilities, level, gear and concept. Rebuild class features, feats and skills from the 3.5 class. Show both versions side by side and let the player decide what stays.

## Level up
1. Ask which class gains the level. Multiclassing outside the race's favoured class can cost XP: mention it only when it applies.
2. Run `build` with the old and the new levels: the difference is what is gained.
3. Hit Die: roll it or take the average, as the player prefers, + Con (at least 1).
4. Skill points, a feat at 3rd/6th/9th/…, +1 to an ability at 4th/8th/12th/16th/20th (raises may change saves, AC, DCs).
5. New class features: `gm-rules.sh --full <class>`. Casters: `gm-d35.sh slots` for the new level, then `gm-spells.sh set` for **every** spell level whose number changed, not only the newest.
6. Write it all in one command: `gm-player.sh sheet '{"class":"Swordsage 5 / Fighter 4","hp_max":47,"initiative":7,"saves":{"will":9},"skills":{"hide":15},"+features":["Feats: ...","Readied (6): ..."]}'`. A feature line replaces the one with the same label. Then narrate.
   The hero's sheet says *level up!* until `hp_max`, `class` or the like is written.
7. **Companions too.** `gm-player.sh xp` raises only their level number and says so. Do steps 2-5 for each (choose for them, in character) and write `gm-npc.sh sheet "<name>" '{...}'` before the scene goes on. The status bar shows *level up!* beside them until you do.
