#!/bin/bash
# gm-gates.sh - What the module itself holds back (thin wrapper for book_gates.py)
#
#   gm-gates.sh chapter 24-2590 --levels 1-3 [--total 9]
#                                     The part of the book in play; prints every passage in it
#                                     that holds something back, with its line numbers
#   gm-gates.sh hold 1874-1882 ...    Keep those passages in the scene context (A, B, C...)
#   gm-gates.sh hold --note "..."     The same for a world with no book
#   gm-gates.sh open A                It was earned: it leaves the scene context
#   gm-gates.sh list                  What is still held
#   gm-gates.sh scan [lines] [--about "Old Cemetery"]
#
# The player sees the commands: line numbers and letters give nothing away.
# All commands accept --json.

source "$(dirname "$0")/common.sh"

require_active_campaign

$PYTHON_CMD "$LIB_DIR/book_gates.py" "$@"
