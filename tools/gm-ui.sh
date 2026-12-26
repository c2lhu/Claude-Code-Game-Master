#!/bin/bash
# gm-ui.sh - Graphical panel beside the game (read-only, this computer only)
#
#   gm-ui.sh                 start it and open the browser
#   gm-ui.sh --port 8400     another port
#   gm-ui.sh --no-open       only start it

source "$(dirname "$0")/common.sh"

$PYTHON_CMD "$LIB_DIR/ui_server.py" "$@"
