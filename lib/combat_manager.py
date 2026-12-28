#!/usr/bin/env python3
"""
Persisted combat state.

Combat is the one subsystem that used to persist NOTHING — initiative, enemy HP,
conditions, and the round lived only in the model's working memory and drifted
across turns/compaction/resume. This manager keeps it in `combat_state.json` so
combat is resumable and truthful. Combat is OPTIONAL: a narrated skirmish that
never calls `start` still works; this is for fights worth tracking.

Harm/conditions go through the generic game_core (no 5e assumptions).
"""

import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent))

from character_schema import can_do, first_name
from entity_manager import EntityManager
from game_core import apply_harm, count_down, effect_bonus, find_condition, heal, hp_state, live_ac, add_condition, remove_condition
from spells import is_spell
from world_kit import WorldKit


class CombatManager(EntityManager):
    def __init__(self, world_state_dir: str = None):
        super().__init__(world_state_dir)
        self.combat_file = "combat_state.json"
        self.kit = WorldKit(world_state_dir)
        self._base = world_state_dir
        self.ran_out: List[str] = []        # effects that ended with the last command

    def _load(self) -> Dict[str, Any]:
        return self.json_ops.load_json(self.combat_file) or {}

    def _save(self, data: Dict[str, Any]) -> bool:
        return self.json_ops.save_json(self.combat_file, data)

    def is_active(self) -> bool:
        return bool(self._load().get('combatants'))

    def start(self) -> Dict[str, Any]:
        data = {'active': True, 'round': 1, 'turn_index': 0, 'combatants': []}
        self._save(data)
        return data

    def add_combatant(self, name: str, hp: int, ac: int = 10,
                      initiative: int = 0, side: str = 'enemy',
                      stats: str = None, touch: int = None, flat: int = None,
                      kind: str = None, most: int = None) -> Dict[str, Any]:
        data = self._load()
        if not data.get('active'):
            data = self.start()
        name = self._free_name(data, name, side)
        combatant = {
            'name': name, 'hp_current': int(hp), 'hp_max': max(int(hp), int(most or 0)),
            'ac': int(ac), 'conditions': [], 'initiative': int(initiative), 'side': side,
        }
        if stats:
            combatant['stats'] = stats
        combatant.update({k: v for k, v in (('touch', touch), ('flat', flat), ('kind', kind)) if v is not None})
        order = data.setdefault('combatants', [])
        at = data.get('turn_index', 0)
        # Reinforcements don't take the turn away from whoever has it.
        acting = order[at] if at < len(order) and (at or data.get('round', 1) > 1) else None
        order.append(combatant)
        self._sort(data)
        if acting:
            data['turn_index'] = order.index(acting)
        self._save(data)
        return combatant

    # What 3.5 says of a creature's type: gone at 0 HP, or with no vital spot to hit.
    DESTROYED_AT_ZERO = {'undead', 'construct'}
    NO_VITALS = {'undead', 'construct', 'plant', 'ooze', 'elemental'}
    KINDS = sorted(NO_VITALS)

    def _free_name(self, data, name: str, side: str) -> str:
        """Two of one name could not be told apart: a second 'Orc' becomes 'Orc 2'."""
        taken = {c['name'].lower() for c in data.get('combatants', [])}
        if name.lower() not in taken:
            return name
        if side == 'party':
            raise ValueError(f"{name} is already in this fight")
        stem, n = re.sub(r"\s+\d+$", "", name), 2
        while f"{stem} {n}".lower() in taken:
            n += 1
        return f"{stem} {n}"

    def no_vitals(self, name: str) -> bool:
        """Immune to critical hits and sneak attacks?"""
        c = self._find(self._load(), name) or {}
        return c.get('kind') in self.NO_VITALS

    def spell_resistance(self, name: str) -> int:
        """The 'SR 18' in someone's stats; 0 when there is none."""
        c = self._find(self._load(), name)
        if c is None:
            raise ValueError(f"no {name!r} in the tracked fight")
        m = re.search(r"\bSR\s*:?\s*(\d+)", str(c.get('stats') or ''))
        return int(m.group(1)) if m else 0

    def _fate(self, c) -> tuple:
        """(lethality, lowest tracked HP) for one combatant. Some editions let the
        heroes linger below 0 while their enemies simply die."""
        lethality = self.kit.lethality()
        if c.get('kind') in self.DESTROYED_AT_ZERO:
            return {'model': 'gritty'}, 0
        if c.get('side', 'enemy') == 'enemy' and lethality.get('enemies_die_at_zero'):
            return {'model': 'gritty'}, 0
        return lethality, self.kit.hp_floor()

    def _low_first(self) -> bool:
        return self.kit.edition().get('initiative') == 'low'

    def _sort(self, data):
        data['combatants'].sort(key=lambda c: c.get('initiative', 0), reverse=not self._low_first())

    def set_initiative(self, values: Dict[str, int]) -> Optional[Dict[str, Any]]:
        """New initiative numbers. Low-first editions re-roll each round, so the first in
        order acts next; elsewhere it is a delay, and the turn stays where it was, or
        passes to the next in line when the one who delays had it."""
        data = self._load()
        found = {name: self._find(data, name) for name in values}
        if not values or None in found.values():
            return None
        order, at, acting = data['combatants'], data.get('turn_index', 0), None
        if not self._low_first() and (at or data.get('round', 1) > 1 or len(values) < len(order)):
            moving, sheets = [id(c) for c in found.values()], self._sheets()
            line = order[at:] + order[:at]
            acting = next((c for c in line if id(c) not in moving and self._acts(self._with_sheet_hp(c, sheets))), None)
        for name, c in found.items():
            c['initiative'] = int(values[name])
        self._sort(data)
        data['turn_index'] = data['combatants'].index(acting) if acting else 0
        self._save(data)
        return data

    def _find(self, data, name):
        for c in data.get('combatants', []):
            if c['name'].lower() == name.lower():
                return c
        return None

    def modify_hp(self, name: str, delta: int) -> Optional[Dict[str, Any]]:
        data = self._load()
        c = self._find(data, name)
        if c is None:
            return None
        if delta < 0:
            c['hp_current'] = apply_harm(c['hp_current'], -delta, self._fate(c)[1])
        else:
            c['hp_current'] = heal(c['hp_current'], c['hp_max'], delta)
        self._save(data)
        return c

    def standing(self, names: str) -> Optional[str]:
        """The first of 'Zombie 2, Zombie 3' that can still be hit; None when all are down."""
        data, sheets = self._load(), self._sheets()
        for name in (n.strip() for n in names.split(',')):
            c = self._find(data, name)
            if c is None:
                raise ValueError(f"no {name!r} in the tracked fight; add them, or give --ac")
            if not self._left(c) and hp_state(self._with_sheet_hp(c, sheets)['hp_current'], self._fate(c)[0]) != 'dead':
                return c['name']
        return None

    # 'Stoneskin (DR 10/adamantine, 72 left)', also '80 pts' or 'absorbs up to 100'
    _DR = re.compile(r"\bDR (\d+)\s*/\s*(\w+)", re.I)
    _POOL = re.compile(r"(\d+)(?=\s*(?:pts|points|left|of \d+ left)\b)|(?<=up to )(\d+)", re.I)

    def reduce_by_effects(self, name: str, damage: int) -> tuple:
        """(damage left, what to say) after a hero's own damage reduction, whose remaining
        points are written back; the effect goes when they are used up."""
        c = self._find(self._load(), name)
        sheet = self._sheet(c, self._sheets())
        effects = list(sheet.get('conditions') or [])
        at = next((i for i, x in enumerate(effects) if self._DR.search(str(x))), None)
        if at is None or damage <= 0:
            return damage, ""
        text = str(effects[at])
        most, pool = int(self._DR.search(text).group(1)), self._POOL.search(text)
        left = int(pool.group(0)) if pool else None
        taken = min(damage, most, left if left is not None else most)
        note = f"{taken} absorbed"
        if left is not None:
            note += f", {left - taken} left" if left > taken else f", and {text.split('(')[0].strip()} is used up"
            if left > taken:
                effects[at] = text[:pool.start()] + str(left - taken) + text[pool.end():]
            else:
                del effects[at]
            self._write_effects(name, effects)
        return damage - taken, note

    def _write_effects(self, name: str, effects: List[str]) -> None:
        pc = self.json_ops.load_json("character.json") or {}
        if pc.get('name') and first_name(pc['name']) == first_name(name):
            pc['conditions'] = effects
            self.json_ops.save_json("character.json", pc)
            return
        npcs = self.json_ops.load_json("npcs.json") or {}
        for who, npc in npcs.items():
            if isinstance(npc, dict) and npc.get('is_party_member') and first_name(who) == first_name(name):
                npc.setdefault('character_sheet', {})['conditions'] = effects
                self.json_ops.save_json("npcs.json", npcs)
                return

    def energy(self, name: str, kind: str) -> Optional[int]:
        """Resistance to an energy in someone's stats or effects ('resist fire 10'); None
        when immune."""
        c = self._find(self._load(), name)
        text = "; ".join([str(c.get('stats') or '')] + [str(x) for x in (c.get('conditions') or [])
                         + list(self._sheet(c, self._sheets()).get('conditions') or [])])
        if re.search(rf"\bimmun\w*[^;]*\b{kind}\b", text, re.I):
            return None
        m = re.search(rf"\bresist\w*[^;]*?\b{kind}\b\D{{0,4}}(\d+)", text, re.I)
        return int(m.group(1)) if m else 0

    def hurt(self, name: str, damage: int) -> str:
        """Damage written where that one's hit points are kept: the hero's sheet, a
        companion's, or the tracker. Returns how they are now: heroes in numbers, enemies
        only by how they look."""
        import contextlib
        import io
        c = self._find(self._load(), name)
        sheet = self._sheet(c, self._sheets())
        if damage > 0 and sheet:
            pc = self.json_ops.load_json("character.json") or {}
            with contextlib.redirect_stdout(io.StringIO()):
                if pc.get('name') and first_name(pc['name']) == first_name(name):
                    from player_manager import PlayerManager
                    PlayerManager(self._base).modify_hp(pc['name'], -damage)
                else:
                    from npc_manager import NPCManager
                    npcs = self.json_ops.load_json("npcs.json") or {}
                    who = next(n for n, d in npcs.items() if isinstance(d, dict) and d.get('is_party_member')
                               and d.get('status') != 'dead' and first_name(n) == first_name(name))
                    NPCManager(self._base).update_npc_hp(who, -damage)
        elif damage > 0:
            self.modify_hp(name, -damage)
        c = self._with_sheet_hp(self._find(self._load(), name), self._sheets())
        now, most, state = c['hp_current'], max(1, c['hp_max']), hp_state(c['hp_current'], self._fate(c)[0])
        if c.get('side') == 'party':
            return f"{c['name']}: {now}/{c['hp_max']} HP" + ("" if state == 'ok' else f" ({state})")
        look = ('Dead' if state == 'dead' else 'Down' if now <= 0 else 'Critical' if now < most * .25
                else 'Bloodied' if now < most * .5 else 'Wounded' if now <= most * .75 else 'Healthy')
        return f"{c['name']}: [{look}]"

    def take_order(self, rolled: Dict[str, int]) -> bool:
        """The numbers of an initiative roll, written into the fight, so that the order on
        the player's screen is the one being played. Whoever did not roll goes last."""
        data = self._load()
        order = data.get('combatants') or []
        if not order:
            return False
        found = {}
        for who, number in rolled.items():
            c = self._find(data, who) or next((c for c in order if first_name(c['name']) == first_name(who)), None) \
                or next((c for c in order if who.lower() in c['name'].lower().split()), None)
            if c:
                found[id(c)] = number
        if not found:
            return False
        last = (max(found.values()) + 1) if self._low_first() else (min(found.values()) - 1)
        for c in order:
            c['initiative'] = int(found.get(id(c), last))
        self._sort(data)
        sheets = self._sheets()
        data['turn_index'] = next((i for i, c in enumerate(order) if self._acts(self._with_sheet_hp(c, sheets))), 0)
        self._save(data)
        return True

    def set_condition(self, name: str, action: str, condition: str) -> Optional[Dict[str, Any]]:
        data = self._load()
        c = self._find(data, name)
        if c is None:
            return None
        if action == 'remove' and find_condition(c['conditions'], condition) is None:
            raise ValueError(f"{c['name']} has no {condition!r}: {', '.join(c['conditions']) or 'nothing at all'}")
        c['conditions'] = (add_condition(c['conditions'], condition) if action == 'add'
                           else remove_condition(c['conditions'], condition))
        self._save(data)
        return c

    # Conditions that mean the combatant is no longer here.
    LEFT = {'escaped', 'fled', 'gone', 'left', 'captured', 'surrendered'}

    def _left(self, c) -> bool:
        return bool(c.get('left')) or any(str(x).strip().lower() in self.LEFT for x in c.get('conditions') or [])

    def _acts(self, c) -> bool:
        """Does this one still get turns? Fallen enemies don't; a hero does until
        dead, because someone who is dying still rolls for it."""
        if self._left(c):
            return False
        hp, state = c.get('hp_current', 1), hp_state(c.get('hp_current', 1), self._fate(c)[0])
        if c.get('side', 'enemy') == 'party':
            return state != 'dead'
        return hp > 0 or state == 'disabled'

    def leave(self, name: str) -> Optional[Dict[str, Any]]:
        """Take someone who fled or gave up out of the order (they stay on record)."""
        data = self._load()
        c = self._find(data, name)
        if c is None:
            return None
        c['left'] = True
        self._save(data)
        return c

    def _advance(self, data, target: int) -> None:
        """Move the turn on to `target`, past everyone in between; a new round begins when
        the order wraps. Effects counted in rounds lose one as their bearer's turn begins."""
        order = data['combatants']
        at, begins = data.get('turn_index', 0), []
        while True:
            at = (at + 1) % len(order)
            if at == 0:
                data['round'] = data.get('round', 1) + 1
            begins.append(order[at])
            if at == target:
                break
        data['turn_index'] = target
        if not self.kit.edition().get('count_rounds'):
            return
        pc = self.json_ops.load_json("character.json") or {}
        npcs = self.json_ops.load_json("npcs.json") or {}
        sheets, changed = self._sheets(pc, npcs), False
        for c in begins:
            for holder in (c, self._sheet(c, sheets)):
                left, gone = count_down(holder.get('conditions'))
                if left != (holder.get('conditions') or []):
                    holder['conditions'] = left
                    changed = changed or holder is not c
                    self.ran_out += [f"{c['name']}: {x}" for x in gone]
        if changed:
            if pc:
                self.json_ops.save_json("character.json", pc)
            if npcs:
                self.json_ops.save_json("npcs.json", npcs)

    def next_round(self) -> Dict[str, Any]:
        """Everyone has acted: straight to the top of the next round."""
        data = self._load()
        if data.get('combatants'):
            sheets, before = self._sheets(), data.get('round', 1)
            first = next((i for i, c in enumerate(data['combatants'])
                          if self._acts(self._with_sheet_hp(c, sheets))), 0)
            self._advance(data, first)
            if data['round'] == before:             # called before the first had acted
                self._advance(data, first)
            self._save(data)
        return data

    def turn_of(self, name: str) -> Optional[Dict[str, Any]]:
        """Straight to someone's turn; a new round begins if theirs had passed."""
        data = self._load()
        c = self._find(data, name)
        if c is None:
            return None
        self._advance(data, data['combatants'].index(c))
        self._save(data)
        return data

    def _recover(self) -> List[str]:
        """End the effects this edition ties to the fight, on every hero's sheet."""
        patterns = self.kit.edition().get('ends_with_fight') or []
        ended: List[str] = []

        def clean(sheet) -> bool:
            conditions = sheet.get('conditions') or []
            gone = [x for x in conditions if any(re.search(p, str(x).strip(), re.I) for p in patterns)
                    and not is_spell(sheet, x)]
            if gone:
                sheet['conditions'] = [x for x in conditions if x not in gone]
                ended.extend(str(x) for x in gone)
            return bool(gone)

        if patterns:
            pc = self.json_ops.load_json("character.json") or {}
            if clean(pc):
                self.json_ops.save_json("character.json", pc)
            npcs = self.json_ops.load_json("npcs.json") or {}
            if any([clean(n['character_sheet']) for n in npcs.values() if isinstance(n, dict)
                    and n.get('is_party_member') and isinstance(n.get('character_sheet'), dict)]):
                self.json_ops.save_json("npcs.json", npcs)
        return ended

    def _sheets(self, pc=None, npcs=None) -> Dict[str, Dict[str, Any]]:
        """Sheets of the heroes by lowercase name, for their AC as it is now."""
        out = {}
        pc = self.json_ops.load_json("character.json") or {} if pc is None else pc
        npcs = self.json_ops.load_json("npcs.json") or {} if npcs is None else npcs
        if pc.get('name'):
            out[pc['name'].lower()] = pc
        for name, npc in npcs.items():
            if isinstance(npc, dict) and npc.get('is_party_member') and npc.get('status') != 'dead' \
                    and 'dead' != (npc.get('character_sheet') or {}).get('status'):
                out[name.lower()] = npc.get('character_sheet') or {}
        return out

    @staticmethod
    def _sheet(c, sheets) -> Dict[str, Any]:
        """The sheet behind a hero in the order: same name, or the same first name."""
        if c.get('side') != 'party':
            return {}
        name = c['name'].lower()
        return sheets.get(name) or next((s for n, s in sheets.items() if first_name(n) == first_name(name)), {})

    def _with_sheet_hp(self, c, sheets) -> Dict[str, Any]:
        """A hero's hit points live on the sheet; the tracker's copy would go stale."""
        hp = self._sheet(c, sheets).get('hp')
        if not isinstance(hp, dict) or not isinstance(hp.get('current'), int):
            return c
        return {**c, 'hp_current': hp['current'], 'hp_max': hp.get('max', c['hp_max'])}

    def _ac(self, c, sheets) -> str:
        """The tracker's AC for an enemy, the sheet's with its effects for a hero."""
        base, conditions = c['ac'], c.get('conditions') or []
        if c.get('side') == 'party':
            sheet = self._sheet(c, sheets)
            if isinstance(sheet.get('ac'), int):
                base = sheet['ac']
            conditions = conditions + list(sheet.get('conditions') or [])
        return live_ac(base, conditions, low_is_good=self._low_first())

    # Effects that don't help against a touch, or when caught flat-footed.
    NOT_TOUCH = re.compile(r"armou?r|shield(?! of faith)|barkskin|natural|vestment", re.I)
    NOT_FLAT = re.compile(r"haste|dodge|defen[sc]", re.I)

    def set_ac(self, name: str, **values: Optional[int]) -> Optional[Dict[str, Any]]:
        """Write a combatant's AC, touch or flat-footed AC during the fight."""
        data = self._load()
        c = self._find(data, name)
        if c is None:
            return None
        c.update({k: v for k, v in values.items() if v is not None})
        self._save(data)
        return c

    def _other_ac(self, c, touch: bool, flat: bool) -> int:
        """Touch or flat-footed AC with the active effects that count for it."""
        sheet = self._sheet(c, self._sheets())
        text = str(c.get('stats') or '')

        def base(key: str, field: str, word: str) -> int:
            said = re.search(rf"\b{word}(?:-footed)?\s*:?\s*(\d+)", text, re.I)
            value = sheet.get(field) if isinstance(sheet.get(field), int) else c.get(key)
            if value is None and said:
                value = int(said.group(1))
            if value is None:
                raise ValueError(f"{c['name']}'s {'touch' if key == 'touch' else 'flat-footed'} AC is not written: "
                                 f"gm-combat.sh ac \"{c['name']}\" --{key} N")
            return value

        values = [base('touch', 'ac_touch', 'touch')] if touch else []
        values += [base('flat', 'ac_flat_footed', 'flat')] if flat else []
        full = sheet['ac'] if isinstance(sheet.get('ac'), int) else c['ac']
        # Both at once: what touch loses and what flat-footed loses are different bonuses.
        total = sum(values) - (full if len(values) == 2 else 0)
        effects = [str(x) for x in (c.get('conditions') or []) + (list(sheet.get('conditions') or []))
                   if not (touch and self.NOT_TOUCH.search(str(x)))
                   and not (flat and self.NOT_FLAT.search(str(x)))]
        return total + effect_bonus(effects, "AC").get("", 0)

    SAVES = {'fort': r"F(?:ort(?:itude)?)?", 'ref': r"R(?:ef(?:lex)?)?", 'will': r"W(?:ill)?"}

    def save_bonus(self, name: str, which: str) -> tuple:
        """(bonus, is it secret) of someone in the fight: a hero's from the sheet, an
        enemy's from the 'F+3 R+0 W-2' in their stats."""
        c = self._find(self._load(), name)
        if c is None:
            raise ValueError(f"no {name!r} in the tracked fight; write \"{name}:+3\"")
        sheet = self._sheet(c, self._sheets())
        conditions = (c.get('conditions') or []) + list(sheet.get('conditions') or [])
        said = re.search(rf"\b{self.SAVES[which]}\s*:?\s*([+-]\d+)", str(c.get('stats') or ''))
        saves = sheet.get('saves')
        value = saves.get(which) if isinstance(saves, dict) else None
        if not isinstance(value, int):
            value = int(said.group(1)) if said else None
        if value is None:
            raise ValueError(f"{c['name']}'s saves are not written; put 'F+3 R+0 W-2' in --stats, or write \"{name}:+3\"")
        return value + effect_bonus(conditions, "saves").get("", 0), c.get('side', 'enemy') == 'enemy'

    def armor_class(self, name: str, touch: bool = False, flat: bool = False) -> int:
        """Someone's AC right now, for an attack that must not print it."""
        c = self._find(self._load(), name)
        if c is None:
            raise ValueError(f"no {name!r} in the tracked fight; add them, or give --ac")
        if touch or flat:
            return self._other_ac(c, touch, flat)
        return int(re.match(r"-?\d+(?: → (-?\d+))?", str(self._ac(c, self._sheets()))).group(0).split(" → ")[-1])

    def next_turn(self) -> Dict[str, Any]:
        data = self._load()
        n = len(data.get('combatants', []))
        if n == 0:
            return data
        sheets, at = self._sheets(), data.get('turn_index', 0)
        line = [(at + step) % n for step in range(1, n + 1)]            # past the fallen and the fled
        self._advance(data, next((i for i in line if self._acts(self._with_sheet_hp(data['combatants'][i], sheets))), at))
        self._save(data)
        return data

    def end(self) -> Dict[str, Any]:
        data = self._load()
        summary = {
            'rounds': data.get('round', 1),
            'combatants': [c['name'] for c in data.get('combatants', [])],
            'left': [c['name'] for c in data.get('combatants', []) if self._left(c)],
            # Allies without a sheet: nothing else keeps their wounds for the next fight.
            'allies': [f"{c['name']} {c['hp_current']}/{c['hp_max']}" for c in data.get('combatants', [])
                       if c.get('side') == 'party' and not self._sheet(c, self._sheets())],
            'defeated': [c['name'] for c in data.get('combatants', []) if c.get('hp_current', 1) <= 0],
        }
        # Who may have something on them, as 'Gnoll x3'; a block that prints its treasure is skipped.
        kinds: Dict[str, int] = {}
        for c in data.get('combatants', []):
            if c['name'] in summary['defeated'] and c.get('side', 'enemy') == 'enemy' \
                    and not re.search(r'treasure', str(c.get('stats') or ''), re.I):
                kind = re.sub(r'\s+(\d+|[A-Z])$', '', c['name'])
                kinds[kind] = kinds.get(kind, 0) + 1
        summary['to_search'] = [f"{k} x{n}" if n > 1 else k for k, n in kinds.items()] \
            if self.kit.edition().get('treasure_types') else []
        self._save({})  # clear — combat is over
        summary['recovered'] = self._recover()
        return summary

    def header(self, full: bool = False) -> str:
        """The fight at a glance. Attack lines are shown for whoever acts now, or for
        everyone (once per distinct line) with `full`."""
        data = self._load()
        if not data.get('combatants'):
            return "(no active combat)"
        lines = [f"⚔ COMBAT — Round {data.get('round', 1)}"
                 + (" (lowest initiative first; re-roll each round)" if self._low_first() else "")]
        shown, fallen, gone, sheets = set(), [], [], self._sheets()
        # On the first line, where it is seen: a companion left out of the order never acts.
        out = [n.title() for n in sheets if not any(
            c.get('side') == 'party' and first_name(c['name']) == first_name(n) for c in data['combatants'])]
        if out:
            lines[0] += f" · NOT IN THIS FIGHT: {', '.join(out)}"
        for i, c in enumerate(data['combatants']):
            c = self._with_sheet_hp(c, sheets)
            if self._left(c):
                gone.append(c['name'])
                continue
            if c.get('side', 'enemy') == 'enemy' and not self._acts(c):
                lethality, floor = self._fate(c)
                dying = floor < 0 and hp_state(c['hp_current'], lethality) == 'dying'
                fallen.append(c['name'] + (f" [dying, {c['hp_current']}]" if dying else ""))
                continue
            marker = '>' if i == data.get('turn_index', 0) else ' '
            # Only a negative-hp kit has states between standing and dead.
            lethality, floor = self._fate(c)
            down = {'ok': '', 'disabled': ' [disabled]', 'dead': ' 💀',
                    'dying': ' [dying]' if floor < 0 else ' 💀'}[hp_state(c.get('hp_current', 1), lethality)]
            cond = f" [{', '.join(c['conditions'])}]" if c.get('conditions') else ""
            lines.append(f"{marker} {c['name']}: {c['hp_current']}/{c['hp_max']} HP, AC {self._ac(c, sheets)}{cond}{down}")
            able = can_do(self._sheet(c, sheets), 300) if full else ""
            if able:
                lines.append(f"    can: {able}")
            note = self.kit.edition().get('dying_note')
            if note and i == data.get('turn_index', 0) and hp_state(c['hp_current'], lethality) == 'dying' \
                    and not any(re.match(r"\s*stable", str(x), re.I) for x in
                                (c.get('conditions') or []) + list(self._sheet(c, sheets).get('conditions') or [])):
                lines.append(f"    {note}")
            stats = c.get('stats')
            if stats and (i == data.get('turn_index', 0) or (full and stats not in shown)):
                shown.add(stats)
                lines.append(f"    {stats}")
        if fallen:
            lines.append(f"  💀 {', '.join(fallen)}")
        if gone:
            lines.append(f"  Left: {', '.join(gone)}")
        return "\n".join(lines)


def main():
    import argparse
    import json
    from cli_output import wants_json, strip_json_flag, emit, emit_error

    parser = argparse.ArgumentParser(description="Persisted combat state")
    sub = parser.add_subparsers(dest='action')
    sub.add_parser('start')
    p = sub.add_parser('add-enemy'); p.add_argument('name'); p.add_argument('hp', type=int)
    p.add_argument('--ac', type=int, default=10); p.add_argument('--init', type=int, default=0)
    p.add_argument('--side', choices=['enemy', 'party'], default='enemy')
    p.add_argument('--stats', help='attack, saves, specials: kept with the fight, shown on its turn')
    p.add_argument('--touch', type=int, help='touch AC (3.5: rays, touch spells)')
    p.add_argument('--flat', type=int, help='flat-footed AC')
    p.add_argument('--max', type=int, help='full hit points, for someone who comes in wounded')
    p.add_argument('--kind', choices=CombatManager.KINDS,
                   help='undead and constructs are destroyed at 0 HP; none of these takes critical or sneak damage')
    p.add_argument('--count', type=int, default=1, help='several alike: "Orc 1", "Orc 2", ...')
    p = sub.add_parser('initiative', help='set new numbers: "Orc=4" "Thora=9"'); p.add_argument('values', nargs='+')
    p = sub.add_parser('hp'); p.add_argument('name'); p.add_argument('delta', type=int)
    p = sub.add_parser('condition'); p.add_argument('name'); p.add_argument('op', choices=['add', 'remove']); p.add_argument('condition')
    p = sub.add_parser('ac', help='write or change AC during the fight'); p.add_argument('name')
    for kind in ('ac', 'touch', 'flat'):
        p.add_argument(f'--{kind}', type=int)
    sub.add_parser('next-turn')
    sub.add_parser('next-round')
    p = sub.add_parser('turn', help="go straight to someone's turn"); p.add_argument('name')
    p = sub.add_parser('leave', help='fled or surrendered: out of the order'); p.add_argument('names', nargs='+')
    sub.add_parser('header')
    sub.add_parser('status')
    sub.add_parser('end')

    json_mode = wants_json()
    args = parser.parse_args(strip_json_flag(sys.argv[1:]))
    if not args.action:
        parser.print_help(); sys.exit(1)

    m = CombatManager()
    out = None
    if args.action == 'start':
        if m.is_active():
            sys.exit(emit_error("a fight is on; gm-combat.sh end closes it first", json_mode=json_mode))
        out = m.start()
    elif args.action == 'add-enemy':
        if not args.name.strip() or args.hp < 1 or args.count < 1:
            sys.exit(emit_error("add-enemy needs a name, at least 1 HP and a --count of 1 or more", json_mode=json_mode))
        names = [args.name] if args.count < 2 else [f"{args.name} {n + 1}" for n in range(args.count)]
        try:
            out = [m.add_combatant(n, args.hp, ac=args.ac, initiative=args.init, side=args.side,
                                   stats=args.stats, touch=args.touch, flat=args.flat, kind=args.kind,
                                   most=args.max) for n in names]
        except ValueError as e:
            sys.exit(emit_error(str(e), json_mode=json_mode))
        out = out[0] if len(out) == 1 else out
    elif args.action == 'initiative':
        try:
            out = m.set_initiative({n.strip(): int(v) for n, _, v in (x.rpartition('=') for x in args.values)})
        except ValueError:
            sys.exit(emit_error('write initiative as "Name=4"', json_mode=json_mode))
    elif args.action == 'hp':
        hero = next((c for c in m._load().get('combatants', []) if c['name'].lower() == args.name.lower()), None)
        if hero and m._sheet(hero, m._sheets()):
            sys.exit(emit_error(f"{hero['name']}'s hit points are on the sheet, not here: "
                                "gm-player.sh hp (hero) or gm-npc.sh hp (companion)", json_mode=json_mode))
        out = m.modify_hp(args.name, args.delta)
    elif args.action == 'ac':
        out = m.set_ac(args.name, ac=args.ac, touch=args.touch, flat=args.flat)
    elif args.action == 'condition':
        try:
            out = m.set_condition(args.name, args.op, args.condition)
        except ValueError as e:
            sys.exit(emit_error(str(e), json_mode=json_mode))
    elif args.action == 'next-turn':
        out = m.next_turn()
    elif args.action == 'next-round':
        out = m.next_round()
    elif args.action == 'turn':
        out = m.turn_of(args.name)
    elif args.action == 'leave':
        here = m._load()
        unknown = [n for n in args.names if m._find(here, n) is None]
        out = None if unknown else [m.leave(n) for n in args.names]
    elif args.action == 'end':
        out = m.end()
    elif args.action in ('header', 'status'):
        print(m.header(full=args.action == 'status')); return

    if out is None:
        if json_mode:
            sys.exit(emit_error("combatant not found", json_mode=True))
        print("[ERROR] combatant not found", file=sys.stderr); sys.exit(1)
    if json_mode:
        emit(out, json_mode=True)
    else:
        if args.action == 'end':
            print(f"Combat over after {out['rounds']} round(s). Down: {', '.join(out['defeated']) or 'nobody'}"
                  + (f". Left: {', '.join(out['left'])}" if out['left'] else "")
                  + (f". Allies with no sheet, start their next fight there (--max): {', '.join(out['allies'])}" if out['allies'] else "")
                  + (f". Over with the fight: {', '.join(out['recovered'])}" if out['recovered'] else ""))
            if out.get('to_search'):
                print(f"IF SEARCHED: {', '.join(out['to_search'])}. What the module says they have, or else "
                      "gm-adnd2e.sh treasure \"<book name>\" --count N [--lair]")
        else:
            print(m.header())
            if m.ran_out:
                print(f"Ran out: {'; '.join(m.ran_out)}")


if __name__ == "__main__":
    main()
