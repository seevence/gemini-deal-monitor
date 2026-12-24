import json
import tempfile
import unittest
from pathlib import Path

from monitor.state import is_seen, load_state, mark_seen, save_state, text_hash


class StateTest(unittest.TestCase):
    def test_load_missing_or_corrupt_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            self.assertEqual(load_state(path), {"version": 1, "initialized": False, "seen": {}})
            path.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_state(path), {"version": 1, "initialized": False, "seen": {}})

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            state = {"version": 1, "initialized": True, "seen": {"codex:1": 123.0}}
            save_state(path, state)
            self.assertEqual(load_state(path), state)

    def test_mark_seen_trims_oldest(self):
        state = {"version": 1, "initialized": True, "seen": {}}
        items = [{"platform": "codex", "id": str(i), "text": f"t{i}"} for i in range(5)]
        mark_seen(state, items, 100.0, limit=3)
        self.assertEqual(list(state["seen"].keys()), ["codex:2", "codex:3", "codex:4"])

    def test_is_seen_by_platform_and_id(self):
        state = {"version": 1, "initialized": True, "seen": {"codex:1": 1.0}}
        self.assertTrue(is_seen(state, {"platform": "codex", "id": "1", "text": "x"}))
        self.assertFalse(is_seen(state, {"platform": "agy", "id": "1", "text": "x"}))

    def test_text_hash_ignores_urls_case_and_spacing(self):
        first = text_hash("Reset  LANDED https://t.co/abc")
        second = text_hash("reset landed")
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
