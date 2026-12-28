#!/usr/bin/env python3
"""
Simple dice rolling library for D&D
Supports standard notation: 1d20, 3d6+2, 2d20kh1 (advantage), etc.
"""

import random
import re
import sys
from typing import List, Tuple, Dict

# Import colors for formatted output
try:
    from lib.colors import Colors, format_roll_result
except ImportError:
    # Fallback if running directly
    try:
        from colors import Colors, format_roll_result
    except ImportError:
        # No colors available - use plain text
        class Colors:
            RESET = ""
            RED = ""
            GREEN = ""
            YELLOW = ""
            CYAN = ""
            BOLD = ""
            BOLD_RED = ""
            BOLD_GREEN = ""
            BOLD_YELLOW = ""
            BOLD_CYAN = ""
            DIM = ""

        def format_roll_result(notation, rolls, total, is_crit=False, is_fumble=False):
            rolls_str = '+'.join(str(r) for r in rolls)
            base = f"🎲 {notation}: [{rolls_str}] = {total}"
            if is_crit:
                base += " ⚔️ NATURAL 20"
            elif is_fumble:
                base += " 💀 NATURAL 1"
            return base

class DiceRoller:
    def __init__(self):
        # Regex patterns for different dice notations
        self.simple_pattern = re.compile(r'(\d+)d(\d+)([+-]\d+)?')
        self.advantage_pattern = re.compile(r'(\d+)d(\d+)kh(\d+)([+-]\d+)?')  # keep highest
        self.disadvantage_pattern = re.compile(r'(\d+)d(\d+)kl(\d+)([+-]\d+)?')  # keep lowest
        
    def roll(self, notation: str) -> Dict:
        """
        Roll dice based on notation and return detailed results
        
        Returns dict with:
        - notation: original notation
        - rolls: individual die results
        - total: final total
        - natural_20: True if d20 rolled natural 20
        - natural_1: True if d20 rolled natural 1
        """
        notation = notation.strip().lower()
        if any(int(n) > 1000 for n in re.findall(r"(\d+)d", notation)):
            raise ValueError(f"Invalid dice notation: {notation} (at most 1000 dice)")
        
        # Check for advantage (keep highest)
        match = self.advantage_pattern.fullmatch(notation)
        if match:
            count, sides, keep = int(match.group(1)), int(match.group(2)), int(match.group(3))
            if sides < 1:
                raise ValueError(f"Invalid die size: d{sides} (must be at least 1)")
            modifier = int(match.group(4)) if match.group(4) else 0
            rolls = sorted([random.randint(1, sides) for _ in range(count)], reverse=True)
            kept = rolls[:keep]
            return {
                'notation': notation,
                'rolls': rolls,
                'kept': kept,
                'discarded': rolls[keep:],
                'modifier': modifier,
                'total': sum(kept) + modifier,
                'type': 'advantage'
            }
        
        # Check for disadvantage (keep lowest)
        match = self.disadvantage_pattern.fullmatch(notation)
        if match:
            count, sides, keep = int(match.group(1)), int(match.group(2)), int(match.group(3))
            if sides < 1:
                raise ValueError(f"Invalid die size: d{sides} (must be at least 1)")
            modifier = int(match.group(4)) if match.group(4) else 0
            rolls = sorted([random.randint(1, sides) for _ in range(count)])
            kept = rolls[:keep]
            return {
                'notation': notation,
                'rolls': rolls,
                'kept': kept,
                'discarded': rolls[keep:],
                'modifier': modifier,
                'total': sum(kept) + modifier,
                'type': 'disadvantage'
            }
        
        # Standard roll
        match = self.simple_pattern.fullmatch(notation)
        if match:
            count, sides = int(match.group(1)), int(match.group(2))
            if sides < 1:
                raise ValueError(f"Invalid die size: d{sides} (must be at least 1)")
            modifier = int(match.group(3)) if match.group(3) else 0

            rolls = [random.randint(1, sides) for _ in range(count)]
            total = sum(rolls) + modifier
            
            result = {
                'notation': notation,
                'rolls': rolls,
                'modifier': modifier,
                'total': total,
                'type': 'standard'
            }
            
            # Check for natural 20/1 on d20
            if sides == 20 and count == 1:
                if rolls[0] == 20:
                    result['natural_20'] = True
                elif rolls[0] == 1:
                    result['natural_1'] = True
                    
            return result
        
        return self._roll_sum(notation)

    def _roll_sum(self, notation: str) -> Dict:
        """Several dice and numbers added up: '8d6+4d4', '2d6 + 1d8 + 5', '4d6kh3+2'."""
        text, pos = re.sub(r'\s*([+-])\s*', r'\1', notation), 0
        result = {'notation': notation, 'rolls': [], 'modifier': 0, 'total': 0, 'type': 'standard'}
        while pos < len(text):
            m = re.compile(r'([+-]?)(?:(\d*)d(\d+)(?:k([hl])(\d+))?|(\d+))').match(text, pos)
            if not m or (pos and not m.group(1)) or m.group(3) == '0':
                raise ValueError(f"Invalid dice notation: {notation}")
            sign = -1 if m.group(1) == '-' else 1
            if m.group(3):
                rolls = [random.randint(1, int(m.group(3))) for _ in range(int(m.group(2) or 1))]
                if m.group(4):
                    rolls = sorted(rolls, reverse=m.group(4) == 'h')[:int(m.group(5))]
                result['rolls'] += [sign * r for r in rolls]
            else:
                result['modifier'] += sign * int(m.group(6))
            pos = m.end()
        if not result['rolls']:
            raise ValueError(f"Invalid dice notation: {notation}")
        result['total'] = sum(result['rolls']) + result['modifier']
        return result
    
    def format_result(self, result: Dict) -> str:
        """Format a roll result for display with colors"""
        if result['type'] == 'advantage':
            kept_str = '+'.join(str(r) for r in result['kept'])
            discarded_str = '+'.join(str(r) for r in result['discarded'])
            mod_str = f" {result.get('modifier', 0):+d}" if result.get('modifier', 0) != 0 else ""
            return f"🎲 {result['notation']}: {Colors.CYAN}[{kept_str}]{Colors.RESET} {Colors.DIM}(discarded: {discarded_str}){Colors.RESET}{mod_str} = {Colors.CYAN}{result['total']}{Colors.RESET}"

        elif result['type'] == 'disadvantage':
            kept_str = '+'.join(str(r) for r in result['kept'])
            discarded_str = '+'.join(str(r) for r in result['discarded'])
            mod_str = f" {result.get('modifier', 0):+d}" if result.get('modifier', 0) != 0 else ""
            return f"🎲 {result['notation']}: {Colors.CYAN}[{kept_str}]{Colors.RESET} {Colors.DIM}(discarded: {discarded_str}){Colors.RESET}{mod_str} = {Colors.CYAN}{result['total']}{Colors.RESET}"

        else:  # standard
            is_crit = result.get('natural_20', False)
            is_fumble = result.get('natural_1', False)

            rolls_str = '+'.join(str(r) for r in result['rolls']).replace('+-', '-')
            base = f"🎲 {result['notation']}: {Colors.CYAN}[{rolls_str}]{Colors.RESET}"

            if result['modifier'] != 0:
                mod_str = f"{result['modifier']:+d}"
                base += f" {mod_str}"

            base += f" = {Colors.CYAN}{result['total']}{Colors.RESET}"

            if is_crit:
                base += f" ⚔️ {Colors.BOLD_GREEN}NATURAL 20{Colors.RESET}"
            elif is_fumble:
                base += f" 💀 {Colors.BOLD_RED}NATURAL 1{Colors.RESET}"

            return base


# Module-level convenience functions
_roller = DiceRoller()

def roll(notation: str) -> int:
    """Quick roll that returns just the total. Use for simple checks."""
    return _roller.roll(notation)['total']

def roll_detailed(notation: str) -> Dict:
    """Roll with full details (rolls, modifiers, crits, etc.)"""
    return _roller.roll(notation)

def roll_formatted(notation: str) -> str:
    """Roll and return formatted string for display."""
    result = _roller.roll(notation)
    return _roller.format_result(result)


def plain_check(label: str, result: Dict) -> bool:
    """A 20 or 1 on what is not an attack or a save, in an edition where that means nothing."""
    if not (result.get('natural_20') or result.get('natural_1')) or not label.strip() \
            or re.search(r"attack|save|fort|ref|will|confirm|hit\b", label, re.I):
        return False
    try:
        import os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from world_kit import WorldKit
        return WorldKit().kit() == "dnd35"
    except Exception:
        return False


def main():
    """CLI interface for dice rolling"""
    import sys
    
    if len(sys.argv) < 2:
        print('Usage: dice.py "[label: ]<notation>" ...')
        print("Examples: 1d20, 3d6+2, 8d6+4d4, 2d20kh1 (advantage), 2d20kl1 (disadvantage)")
        print('Several at once: "Stealth DC 15: 1d20+7" "Guard: 1d20+2"')
        sys.exit(1)
    
    roller = DiceRoller()
    
    try:
        # Roll everything before printing: a typo in one shows no partial results.
        lines = []
        for arg in sys.argv[1:]:
            arg = re.sub("[\u2212\u2013\u2012](?=\\d)", "-", arg)      # a typographic minus
            label, sep, notation = arg.rpartition(':')
            result = roller.roll(notation)
            line = roller.format_result(result)
            if plain_check(label, result):          # a bare number: the total decides
                line = re.sub(r" (?:⚔️|💀) .*$", f" (natural {result['rolls'][0]}: no automatic result on a check)", line)
            lines.append(f"{label.strip()}: {line}" if sep else line)
        out = "\n".join(lines)
        if not sys.stdout.isatty():
            out = re.sub(r'\x1b\[[0-9;]*m', '', out)  # colour codes only cost tokens here
        print(out)
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()