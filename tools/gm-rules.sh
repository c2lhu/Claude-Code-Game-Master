#!/bin/bash
# gm-rules.sh - rules text of the edition being played (kit dnd35 or adnd2e)
#
#   gm-rules.sh "mind flayer" fireball     short entries, several at once
#   gm-rules.sh --full fireball            the whole entry
#   gm-rules.sh --grep "coup de grace"     search the text
#   gm-rules.sh --edition adnd2e thief     another edition than the active campaign's
#
# Exit 1 when something was not found.

source "$(dirname "$0")/common.sh"

$PYTHON_CMD "$LIB_DIR/rules_text.py" "$@"
