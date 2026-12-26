#!/usr/bin/env python3
"""Note/fact management module for GM tools."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add lib directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from campaign_manager import CampaignManager
from json_ops import JsonOperations


class NoteManager:
    """Manage campaign facts and notes."""

    def __init__(self, world_state_dir: str = "world-state"):
        self.campaign_mgr = CampaignManager(world_state_dir)
        self.campaign_dir = self.campaign_mgr.get_active_campaign_dir()

        if self.campaign_dir is None:
            raise RuntimeError("No active campaign. Run /new-game or /import first.")

        self.json_ops = JsonOperations(str(self.campaign_dir))

        # Ensure facts file exists
        facts_path = self.campaign_dir / "facts.json"
        if not facts_path.exists():
            self.json_ops.save_json("facts.json", {})

    def add_fact(self, category: str, fact: str) -> bool:
        """Add a fact to the specified category."""
        facts = self.json_ops.load_json("facts.json")

        if category not in facts:
            facts[category] = []

        timestamp = datetime.now(timezone.utc).isoformat()
        facts[category].append({
            'fact': fact,
            'timestamp': timestamp
        })

        if not self.json_ops.save_json("facts.json", facts):
            print(f"[ERROR] Failed to save fact")
            return False

        print(f"[SUCCESS] Recorded fact in {category}: {fact}")
        return True

    def fix_fact(self, words: str, new: str) -> bool:
        """Replace the newest fact that contains `words`; an empty `new` removes it.
        A wrong fact left beside its correction would be recalled as true."""
        facts = self.json_ops.load_json("facts.json") or {}
        wanted = words.strip().lower()
        found = [(item.get('timestamp', ''), category, i)
                 for category, items in facts.items() if isinstance(items, list)
                 for i, item in enumerate(items)
                 if isinstance(item, dict) and wanted and wanted in str(item.get('fact', '')).lower()]
        if not found:
            print(f"[ERROR] No fact contains: {words}")
            return False
        _, category, i = max(found)
        old = facts[category][i]['fact']
        if new.strip():
            facts[category][i]['fact'] = new.strip()
        else:
            del facts[category][i]
        if not self.json_ops.save_json("facts.json", facts):
            print("[ERROR] Failed to save fact")
            return False
        print(f"[SUCCESS] {'Replaced' if new.strip() else 'Removed'} in {category}: {old[:80]}")
        return True

    def get_facts(self, category: str = None) -> dict:
        """Get facts, optionally filtered by category."""
        facts = self.json_ops.load_json("facts.json")
        if category:
            return {category: facts.get(category, [])}
        return facts

    def list_categories(self) -> list:
        """List all fact categories."""
        facts = self.get_facts()
        return list(facts.keys())


def main():
    """CLI interface for note management."""
    if len(sys.argv) < 2:
        print("Usage: python lib/note_manager.py add <category> <fact>")
        print("       python lib/note_manager.py fix <words from the old fact> <new fact>")
        print("       python lib/note_manager.py get [category]")
        print("       python lib/note_manager.py categories")
        sys.exit(1)

    action = sys.argv[1]

    try:
        manager = NoteManager()

        if action == 'add':
            if len(sys.argv) < 4:
                print("Usage: python lib/note_manager.py add <category> <fact>")
                sys.exit(1)
            category = sys.argv[2]
            fact = sys.argv[3]
            if not manager.add_fact(category, fact):
                sys.exit(1)

        elif action == 'fix':
            if len(sys.argv) != 4:
                print("Usage: python lib/note_manager.py fix <words from the old fact> <new fact>")
                sys.exit(1)
            if not manager.fix_fact(sys.argv[2], sys.argv[3]):
                sys.exit(1)

        elif action == 'get':
            category = sys.argv[2] if len(sys.argv) > 2 else None
            facts = manager.get_facts(category)
            print(json.dumps(facts, indent=2))

        elif action == 'categories':
            categories = manager.list_categories()
            for cat in categories:
                print(f"  - {cat}")

        else:
            print(f"Unknown action: {action}")
            sys.exit(1)

    except RuntimeError as e:
        print(f"[ERROR] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
