#!/bin/bash
# gm-rules.sh - rules text of the edition being played (kit dnd35 or adnd2e)
#
#   gm-rules.sh "mind flayer" fireball     short entries, several at once
#   gm-rules.sh --full fireball            the whole entry
#   gm-rules.sh --grep "coup de grace"     search the text
#   gm-rules.sh --edition adnd2e thief     another edition than the active campaign's
#   gm-rules.sh setup-2e <dump.xml.7z>     build the 2e index, once
#
# Exit 1 when something was not found.

source "$(dirname "$0")/common.sh"

CALLER_PWD="$CALLER_PWD" $PYTHON_CMD "$LIB_DIR/rules_text.py" "$@"
