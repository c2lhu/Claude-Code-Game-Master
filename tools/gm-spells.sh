#!/bin/bash
# gm-spells.sh - spell slots and prepared spells of the hero and the companions
#
#   gm-spells.sh set "Vex" '{"slots": {"0": 6, "1": 7}, "known": {"1": "magic missile, shield"}}'
#   gm-spells.sh set "Mira" '{"prepared": {"1": "magic missile x2, shield", "3": "fireball x2"}}'
#   gm-spells.sh cast "Mira" "Fireball"          # refuses when none is left
#   gm-spells.sh cast "Vex" "Magic Missile" --level 2
#   gm-spells.sh cast "Bram" "Cure Serious Wounds" --instead-of "Prayer"
#   gm-spells.sh restore "Mira" "Fireball"       # a mistake, a pearl of power
#   gm-spells.sh set "Bram" prepared.2="bull's strength, web" uses."turn undead"=3 charges."wand of web"=37/50
#   gm-spells.sh use "Bram" "turn undead"        # daily uses, power points, charges
#   gm-spells.sh rest --all
#   gm-spells.sh show ["Mira"]

source "$(dirname "$0")/common.sh"

require_active_campaign

$PYTHON_CMD "$LIB_DIR/spells.py" "$@"
