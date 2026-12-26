#!/usr/bin/env python3
"""
gm-rules.sh: rules text of the D&D edition being played.

The active campaign's kit picks the source; `--edition dnd35|adnd2e` overrides it
(and is needed when no campaign, or one of another kit, is active).
`setup-2e <dump>` builds the 2e index, once.
"""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from editions import EDITIONS

SOURCES = {kit: e["rules_source"] for kit, e in EDITIONS.items() if e.get("rules_source")}


def active_kit() -> str:
    try:
        from world_kit import WorldKit
        return WorldKit().kit()
    except Exception:
        return ""


def main() -> int:
    argv = sys.argv[1:]
    if argv[:1] == ["setup-2e"]:
        from wiki2e import setup
        return setup(argv[1:])
    if "--edition" in argv:
        i = argv.index("--edition")
        kit = argv[i + 1] if i + 1 < len(argv) else ""
        del argv[i:i + 2]
    else:
        kit = active_kit()
    if kit not in SOURCES:
        print(f"[ERROR] no rules text for kit '{kit or 'none'}'. "
              f"Choose one: --edition {'|'.join(SOURCES)}", file=sys.stderr)
        return 2
    sys.argv = ["gm-rules.sh", *argv]
    return importlib.import_module(SOURCES[kit]).main()


if __name__ == "__main__":
    sys.exit(main())
