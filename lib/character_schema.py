#!/usr/bin/env python3
"""
Character schema helpers + conversion between the flat and open shapes.

CANONICAL SHAPE = FLAT. The whole runtime (player_manager, session context,
campaign list, schema validation, and the bash/jq statusline) reads flat
top-level keys (name, race, class, level, hp, ac, stats, gold, equipment,
conditions, ...). `stats` is itself an OPEN, kit-defined dict, so flat is fully
kit-agnostic (no fixed six abilities) despite the legacy field names. Use
`to_flat()` to normalize any loaded character; it is the inverse of
`to_open_schema()` and migrates legacy open-schema files to canonical flat.

The OPEN shape below is retained only as a legacy input that `to_flat()` accepts
and converts; producers should write flat (see to_flat / to_open_schema):
{
  "identity":    {name, race, class, pronouns, background, alignment, traits, ...},
  "vitals":      {hp: {current,max}, ac},
  "attributes":  {<kit-defined stat>: value, ...},
  "progression": {level, xp, <resource>, ...},
  "inventory":   {gold, items: [...]},
  "conditions":  [...],
  "details":     {<preserved legacy extras: saves, skills, features, notes, ...>}
}

Validation lives in schemas.validate_character (shape-agnostic, kit-aware).
"""

from typing import Any, Dict, List

_IDENTITY_KEYS = ('name', 'race', 'class', 'pronouns', 'background',
                  'alignment', 'traits', 'ideals', 'bonds', 'flaws')
_DETAIL_KEYS = ('saves', 'skills', 'features', 'notes', 'id', 'current_location')


def is_open_schema(char: Any) -> bool:
    return isinstance(char, dict) and all(k in char for k in ('identity', 'vitals', 'attributes'))


def to_open_schema(char: Dict[str, Any]) -> Dict[str, Any]:
    """Migrate a flat (legacy) character to the structured open shape. Idempotent.

    Lossless inverse of to_flat: every flat key is routed to a known section, and
    any unrecognized top-level keys (kit vitals like water/heat/corruption, plus
    anything else) are swept into `details` so to_flat can restore them. Flat is
    the canonical persisted shape, so this is rarely needed at runtime — it exists
    so the flat<->open conversion pair is complete and lossless."""
    if not isinstance(char, dict) or is_open_schema(char):
        return char

    identity = {k: char[k] for k in _IDENTITY_KEYS if k in char}
    vitals = {}
    if 'hp' in char:
        vitals['hp'] = char['hp']
    if 'ac' in char:
        vitals['ac'] = char['ac']
    progression = {'level': char.get('level', 1)}
    if 'xp' in char:
        progression['xp'] = char['xp']
    inventory = {'gold': char.get('gold', 0), 'items': list(char.get('equipment', []))}

    # Everything not consumed above is preserved in details (lossless). This keeps
    # kit vitals (water/heat/corruption) and any extras from being dropped.
    consumed = set(_IDENTITY_KEYS) | {
        'hp', 'ac', 'level', 'xp', 'gold', 'equipment', 'conditions', 'stats'}
    details = {k: v for k, v in char.items() if k not in consumed}

    return {
        'identity': identity,
        'vitals': vitals,
        'attributes': dict(char.get('stats', {})),
        'progression': progression,
        'inventory': inventory,
        'conditions': list(char.get('conditions', [])),
        'details': details,
    }


# Structured sections of the open schema (everything else at the top level of an
# open character is an extra to be preserved verbatim, e.g. voice/origin/concept).
_OPEN_SECTIONS = ('identity', 'vitals', 'attributes', 'progression',
                  'inventory', 'conditions', 'details')


def to_flat(char: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten an open-schema character into the FLAT canonical runtime shape.

    Flat is the single canonical shape the whole runtime speaks — player_manager,
    session context, campaign list, schema validation, and the bash/jq statusline
    all read top-level keys (name, hp, stats, level, gold, ...). This is the
    inverse of to_open_schema and the normalizer applied on load so legacy
    open-schema characters (e.g. from identity_onboarding) read correctly and are
    migrated to flat on first touch.

    Idempotent: a character already in flat shape is returned unchanged.
    Lossless: every open section is spread to the top level, kit vitals
    (water/heat/corruption/...) included, and any unrecognized open keys are kept.
    """
    if not isinstance(char, dict) or not is_open_schema(char):
        return char

    flat: Dict[str, Any] = {}
    # Preserve unknown/extra top-level open keys first (voice, origin, concept...)
    for k, v in char.items():
        if k not in _OPEN_SECTIONS:
            flat[k] = v
    # details lifted to top level (saves, skills, features, notes, id, location...)
    details = char.get('details') or {}
    if isinstance(details, dict):
        flat.update(details)
    # identity -> top level (name, race, class, background, bonds, ...)
    identity = char.get('identity') or {}
    if isinstance(identity, dict):
        flat.update(identity)
    # vitals -> top level (hp, ac, + any kit vitals like water/heat/corruption)
    vitals = char.get('vitals') or {}
    if isinstance(vitals, dict):
        flat.update(vitals)
    # attributes -> stats (open, kit-defined dict)
    flat['stats'] = dict(char.get('attributes') or {})
    # progression -> level/xp + any extras (model, milestones, ...)
    prog = char.get('progression') or {}
    if isinstance(prog, dict):
        flat['level'] = prog.get('level', 1)
        for k, v in prog.items():
            if k != 'level':
                flat[k] = v
    # inventory -> gold/equipment
    inv = char.get('inventory') or {}
    if isinstance(inv, dict):
        flat['gold'] = inv.get('gold', 0)
        flat['equipment'] = list(inv.get('items', []))
    # conditions
    flat['conditions'] = list(char.get('conditions') or [])
    return flat


# The character validator lives in schemas.validate_character (shape-agnostic,
# kit-aware). The open-shape-only validator that used to live here reported a
# loaded flat sheet as entirely missing — deleted 2026-08-13.


def _label(line: str) -> str:
    """'Readied (5): A, B' -> 'readied': what a feature line is about."""
    head = str(line).split(':', 1)[0] if ':' in str(line) else str(line)
    return head.split('(')[0].strip().lower()


_TITLES = {"sir", "dame", "lord", "lady", "brother", "sister", "father", "mother", "captain", "master", "the"}


def first_name(name: str) -> str:
    """'Sir Cedric Ashby' -> 'cedric', so that a fight can call him Cedric."""
    words = str(name).lower().split()
    return next((w for w in words if w not in _TITLES), words[0] if words else "")


# Lines of a sheet that say what someone is, not what they can do.
_NOT_A_CHOICE = ("alignment", "infravision", "darkvision", "fort ", "immune", "spellbook", "feat", "speed")


def can_do(sheet: Dict[str, Any], limit: int = 0) -> str:
    """One line of what a companion can do: powers and spells, weapons, skills. Whoever
    plays them forgets what is not in front of them."""
    parts = [str(f) for f in sheet.get('features') or []
             if not str(f).lower().startswith(_NOT_A_CHOICE) and 'already counted' not in str(f)]
    parts += [str(e) for e in sheet.get('equipment') or []
              if any(d in str(e) for d in ('1d', '2d', '3d')) or str(e).lower().startswith(('wand', 'scroll', 'potion'))]
    for field in ('thief_skills', 'nonweapon_proficiencies'):
        skills = sheet.get(field)
        if isinstance(skills, dict) and skills:
            parts.append(', '.join(f"{k} {v}" for k, v in skills.items()))
    line = '; '.join(dict.fromkeys(parts))
    return line if not limit or len(line) <= limit else line[:limit].rsplit(' ', 1)[0] + ' …'


def patch_sheet(sheet: Dict[str, Any], patch: Dict[str, Any]) -> List[str]:
    """Write several fields of a flat sheet at once (a level-up). Returns what changed.

    Plain fields replace; dicts (stats, saves, skills, hp) merge. "hp_max" raises the
    current HP by the same amount. "+features" adds lines, and a line with a label
    already on the sheet ("Feats: ...", "Readied (6): ...") replaces that one.
    "-features" takes lines out; "+" and "-" work on any list ("+equipment").
    """
    if not isinstance(patch, dict) or not patch:
        raise ValueError("give a JSON object with the fields to change")
    protected = {'id', 'name', 'level_up_pending'} & set(patch)
    if protected:
        raise ValueError(f"not changed here: {', '.join(sorted(protected))}")
    for key in patch:
        if key[:1] in ('+', '-') and not isinstance(sheet.get(key[1:]) or [], list):
            raise ValueError(f"{key}: {key[1:]} is not a list; write {key[1:]} itself")
    changed = []
    for key in [k for k in sheet if k[:1] in ('+', '-')]:
        del sheet[key]                  # left by a version that stored them as fields
    for key, value in patch.items():
        if key == 'hp_max':
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError("hp_max must be a positive number")
            hp = dict(sheet.get('hp') or {})
            old = int(hp.get('max', value))
            hp['current'] = min(value, int(hp.get('current', old)) + max(0, value - old))
            hp['max'] = value
            sheet['hp'] = hp
        elif key == 'spells':
            from spells import set_spells
            set_spells(sheet, value)
        elif key[:1] == '+':
            field = key[1:]
            entries = list(sheet.get(field) or [])
            for line in [value] if isinstance(value, str) else list(value):
                at = [i for i, f in enumerate(entries)
                      if field == 'features' and ':' in str(line) and _label(f) == _label(line)]
                if at:
                    entries[at[0]] = line
                elif line not in entries:
                    entries.append(line)
            sheet[field] = entries
        elif key[:1] == '-':
            field = key[1:]
            entries = list(sheet.get(field) or [])
            lines = [value] if isinstance(value, str) else list(value)
            missing = [str(x) for x in lines if x not in entries]
            if missing:
                raise ValueError(f"not in {field}: {'; '.join(missing)}. It has: {'; '.join(map(str, entries))}")
            sheet[field] = [e for e in entries if e not in lines]
        elif key == 'xp' and isinstance(value, int) and not isinstance(value, bool):
            sheet[key] = value          # a level lost: what the next one needs follows from the level
        elif isinstance(sheet.get(key), dict):
            if not isinstance(value, dict):
                raise ValueError(f"{key} needs an object, not {value!r}")
            sheet[key] = {**sheet[key], **value}
            if key == 'saves' and {'fort', 'ref', 'will'} & set(value):
                # the six zeroes a new companion gets are another edition's saves
                sheet[key] = {k: v for k, v in sheet[key].items()
                              if v != 0 or k not in ('str', 'dex', 'con', 'int', 'wis', 'cha')}
            if key == 'hp' and all(isinstance(sheet[key].get(k), int) for k in ('current', 'max')):
                sheet[key]['current'] = min(sheet[key]['current'], sheet[key]['max'])
        elif key in ('ac', 'level', 'bab', 'ac_touch', 'ac_flat_footed') and not isinstance(value, int):
            raise ValueError(f"{key} needs a number, not {value!r}")
        else:
            sheet[key] = value
        if key.lstrip('+-') not in changed:
            changed.append(key.lstrip('+-'))
    if {'hp_max', 'class', 'level', 'bab', 'attack_bonus', 'saves'} & set(patch):
        sheet.pop('level_up_pending', None)     # new features alone are not a level-up
    return changed
