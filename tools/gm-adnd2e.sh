#!/bin/bash
# gm-adnd2e.sh - AD&D 2e calculator (kit adnd2e). Rolls and computes; persists nothing.
#
#   gm-adnd2e.sh attack --thac0 15 --ac 3 --dmg 1d8+3 [--hit 2] [--attacks 2] [--mult 3]
#   gm-adnd2e.sh save "Thora:fighter 10 +3" "Troll:hd 6+6" --vs spell [--half 28]
#   gm-adnd2e.sh check "Strength:16" "Swimming:14-2"
#   gm-adnd2e.sh pct "Magic resistance:90"
#   gm-adnd2e.sh init "Thora:5" "Trolls:6"       (lowest first; "Party/Thora:5" = one die a side)
#   gm-adnd2e.sh build "fighter 5/mage 5" --abilities str=18/76,dex=16,con=15
#   gm-adnd2e.sh thief --dex 17 --race elf --armor none
#   gm-adnd2e.sh monster 8+4
#   gm-adnd2e.sh treasure "Orc" --count 5 [--lair]     (or the module's letters: --type "M (D)")
#
# Add --json for an envelope.

source "$(dirname "$0")/common.sh"

$PYTHON_CMD "$LIB_DIR/adnd2e.py" "$@"
