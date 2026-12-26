#!/bin/bash
# gm-note.sh - Record world facts (wrapper for note_manager.py)

source "$(dirname "$0")/common.sh"

if [ "$#" -lt 1 ]; then
    echo "Usage: gm-note.sh <category> <fact>"
    echo "       gm-note.sh fix <words from the old fact> <new fact>   (\"\" removes it)"
    echo "       gm-note.sh categories"
    echo ""
    echo "Categories: session_events, plot_local, plot_regional, plot_world,"
    echo "            player_choices, npc_relations, lore, rules"
    echo ""
    echo "Example: gm-note.sh \"volcano\" \"The volcano god demands royal blood\""
    exit 1
fi

require_active_campaign

if [ "$1" = "categories" ]; then
    echo "Fact Categories:"
    $PYTHON_CMD "$LIB_DIR/note_manager.py" categories
    exit $?
elif [ "$1" = "fix" ] && [ "$#" -eq 3 ]; then
    $PYTHON_CMD "$LIB_DIR/note_manager.py" fix "$2" "$3"
    exit $?
elif [ "$1" != "fix" ] && [ "$#" -eq 2 ]; then
    $PYTHON_CMD "$LIB_DIR/note_manager.py" add "$1" "$2"
    exit $?
else
    echo "Usage: gm-note.sh <category> <fact>  |  gm-note.sh fix <words from the old fact> <new fact>"
    exit 1
fi
