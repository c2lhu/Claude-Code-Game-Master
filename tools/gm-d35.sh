#!/bin/bash
# gm-d35.sh - D&D 3.5 calculator (kit dnd35). Rolls and computes; persists nothing.
#
#   gm-d35.sh attack --bonus +9/+4 --ac 17 --dmg 1d10+9 --crit 18-20/x2 [--extra 2d6]
#                    [--pa 3 --hands 2 [--pa-factor 3]] [--times 2] [--dr 5] [--miss 20]
#   gm-d35.sh save "Guard 1:+3" "Guard 2:+3" --dc 16 [--half 28] [--evasion]
#   gm-d35.sh check "Hide:+12" --dc 20          (or --vs "Guard Spot:+3")
#   gm-d35.sh xp --level 4 --cr 3 [--count 2] [--party 3]
#   gm-d35.sh build "swordsage 3, fighter 1" --abilities str=16,dex=20,con=10,int=12,wis=14,cha=8
#   gm-d35.sh ac armor=4 dex=5 wis=2
#
# --bonus includes everything except Power Attack. Add --json for an envelope.

source "$(dirname "$0")/common.sh"

$PYTHON_CMD "$LIB_DIR/d35.py" "$@"
