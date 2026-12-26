#!/bin/bash
# gm-combat.sh - Persisted combat state (optional; for fights worth tracking)
#
#   gm-combat.sh start
#   gm-combat.sh add-enemy "Orc Warrior" 22 --ac 17 --init 12
#   gm-combat.sh add-enemy "Orc" 9 --ac 13 --init 8 --count 3 --stats "falchion +4, 2d4+4, 18-20/x2; F+3 R+0 W-2"
#   gm-combat.sh add-enemy "Mira" 43 --ac 21 --init 15 --side party   # a hero in the order
#   gm-combat.sh hp "Orc Warrior" -5
#   gm-combat.sh condition "Orc Warrior" add prone
#   gm-combat.sh next-turn     # skips the fallen and the fled
#   gm-combat.sh turn "Mira"    # straight to her turn (new round if it had passed)
#   gm-combat.sh next-round    # everyone acted: top of the next round
#   gm-combat.sh leave "Orc 2" "Orc 3"   # fled or surrendered
#   gm-combat.sh initiative "Orc Warrior=4" "Ally=9"   # new numbers, order re-sorted
#   gm-combat.sh header        # render the combat header
#   gm-combat.sh status        # the same with every attack line
#   gm-combat.sh end           # clear state (award XP/loot via gm-player afterwards)
#
# Add --json to any command for a structured envelope.

source "$(dirname "$0")/common.sh"

require_active_campaign

$PYTHON_CMD "$LIB_DIR/combat_manager.py" "$@"
