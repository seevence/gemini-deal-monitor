import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from monitor import main as main_module
from monitor.filtering import KeywordRules, entry_id

RULES = KeywordRules(
    product_terms=["google ai pro", "gemini advanced"],
    gemini_term="gemini",
    subscription_hints=["subscription", "plan"],
    offer_terms=["free", "student"],
)


def make_entry(entry_id: str, title: str) -> dict:
    return {"id": entry_id, "title": title, "link": f"https://e/{entry_id}", "summary": ""}


class CollectFeedItemsTest(unittest.TestCase):
    def _collect(self, entries: list[dict], state: dict, source_key: str = "s"):
        sources = [{"source_key": source_key, "name": "Src", "url": "https://feed"}]
        with mock.patch.object(main_module, "fetch_feed", return_value=b"x"), mock.patch.object(
            main_module, "parse_entries", return_value=entries
        ):
            return main_module.collect_feed_items(sources, state, RULES)

    def test_startup_snapshot_limited_but_all_relevant_marked_seen(self):
        entries = [make_entry(f"id-{i}", "Google AI Pro free for students") for i in range(8)]
        state = {"version": 1, "feeds": {}, "pages": {}}
        items, ok = self._collect(entries, state)
        self.assertEqual(ok, 1)
        self.assertEqual(len(items), 5)
        self.assertTrue(all(item["startup"] for item in items))
        self.assertEqual(len(state["feeds"]["s"]["seen"]), 8)

    def test_incremental_reports_only_new_relevant(self):
        seen_entry = make_entry("a", "Google AI Pro free offer")
        entries = [seen_entry, make_entry("b", "Gemini model update")]
        seen_id = entry_id(seen_entry)
        state = {"version": 1, "feeds": {"s": {"seen": [seen_id], "last_run_at": None}}, "pages": {}}
        items, _ = self._collect(entries, state)
        self.assertEqual(items, [])
        self.assertEqual(state["feeds"]["s"]["seen"], [seen_id])

    def test_incremental_new_item_included(self):
        entries = [make_entry("c", "Gemini Advanced free for students")]
        state = {"version": 1, "feeds": {"s": {"seen": [], "last_run_at": None}}, "pages": {}}
        items, _ = self._collect(entries, state)
        self.assertEqual([item["title"] for item in items], ["Gemini Advanced free for students"])
        self.assertFalse(items[0]["startup"])


class CollectPageChangesTest(unittest.TestCase):
    def test_empty_capture_keeps_baseline(self):
        state = {"version": 1, "feeds": {}, "pages": {"p": {"hash": "old", "lines": ["old line"]}}}
        pages = [{"page_key": "p", "name": "P", "url": "https://p"}]
        with mock.patch.object(main_module, "capture_pages", return_value={"p": None}):
            changes, ok = main_module.collect_page_changes(pages, state, RULES)
        self.assertEqual(changes, [])
        self.assertEqual(ok, 0)
        self.assertEqual(state["pages"]["p"]["hash"], "old")

    def test_first_capture_creates_baseline_silently(self):
        state = {"version": 1, "feeds": {}, "pages": {}}
        pages = [{"page_key": "p", "name": "P", "url": "https://p"}]
        with mock.patch.object(main_module, "capture_pages", return_value={"p": "Google AI Pro\nPlan details"}):
            changes, ok = main_module.collect_page_changes(pages, state, RULES)
        self.assertEqual(changes, [])
        self.assertEqual(ok, 1)
        self.assertIn("hash", state["pages"]["p"])

    def test_price_change_produces_alert(self):
        state = {"version": 1, "feeds": {}, "pages": {"p": {"hash": "old", "lines": ["Google AI Pro price $19.99"]}}}
        pages = [{"page_key": "p", "name": "P", "url": "https://p"}]
        with mock.patch.object(main_module, "capture_pages", return_value={"p": "Google AI Pro price $9.99"}):
            changes, ok = main_module.collect_page_changes(pages, state, RULES)
        self.assertEqual(ok, 1)
        self.assertEqual(len(changes), 1)
        self.assertTrue(any(line.startswith("+") for line in changes[0]["diff"]))


class MainExitCodeTest(unittest.TestCase):
    def _run(self, args: list[str], items: list[dict], page_changes: list[dict], tmp: str):
        env = {"SMTP_HOST": "", "SMTP_PORT": "", "SMTP_USER": "", "SMTP_PASS": "", "MAIL_TO": "", "MAIL_FROM": ""}
        state_path = Path(tmp) / "state.json"
        with mock.patch.dict("os.environ", env), mock.patch.object(
            main_module, "collect_feed_items", return_value=(items, 1)
        ), mock.patch.object(
            main_module, "collect_page_changes", return_value=(page_changes, 1)
        ), mock.patch.object(
            main_module, "STATE_PATH", state_path
        ), mock.patch("builtins.print"):
            return main_module.main(args), state_path

    def test_dry_run_does_not_save_state(self):
        item = {
            "source_key": "s",
            "source_name": "Src",
            "title": "Gemini free",
            "link": "https://e",
            "published": "",
            "hits": ["gemini", "free"],
            "startup": True,
        }
        with TemporaryDirectory() as tmp:
            code, state_path = self._run(["--dry-run"], [item], [], tmp)
            self.assertEqual(code, 0)
            self.assertFalse(state_path.exists())

    def test_missing_smtp_returns_3_and_does_not_save(self):
        item = {
            "source_key": "s",
            "source_name": "Src",
            "title": "Gemini free",
            "link": "https://e",
            "published": "",
            "hits": ["gemini", "free"],
            "startup": True,
        }
        with TemporaryDirectory() as tmp:
            code, state_path = self._run([], [item], [], tmp)
            self.assertEqual(code, 3)
            self.assertFalse(state_path.exists())

    def test_no_content_saves_state(self):
        with TemporaryDirectory() as tmp:
            code, state_path = self._run([], [], [], tmp)
            self.assertEqual(code, 0)
            self.assertTrue(state_path.exists())


if __name__ == "__main__":
    unittest.main()