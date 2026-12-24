import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from monitor import main as main_module
from monitor.clustering import ClusterRules
from monitor.filtering import KeywordRules, entry_id

RULES = KeywordRules(
    product_terms=["google ai pro", "gemini advanced"],
    gemini_term="gemini",
    subscription_hints=["subscription", "plan"],
    offer_terms=["free", "student"],
)

CLUSTER = ClusterRules(
    entity_terms=["jio"],
    event_terms={"ended": ["stop", "close", "discontinue"], "launch": ["launch", "unveil", "announce"]},
    similarity_threshold=0.5,
)


def make_entry(entry_key: str, title: str, ts: float = 0.0) -> dict:
    entry = {"id": entry_key, "title": title, "link": f"https://e/{entry_key}", "summary": ""}
    if ts:
        entry["published_parsed"] = datetime.fromtimestamp(ts, tz=timezone.utc).timetuple()
    return entry


class CollectFeedItemsTest(unittest.TestCase):
    def _collect(
        self,
        entries: list[dict],
        state: dict,
        source_key: str = "s",
        window_days: int = 30,
        rules: KeywordRules | None = None,
    ):
        sources = [{"source_key": source_key, "name": "Src", "url": "https://feed"}]
        with mock.patch.object(main_module, "fetch_feed", return_value=b"x"), mock.patch.object(
            main_module, "parse_entries", return_value=entries
        ):
            return main_module.collect_feed_items(sources, state, rules or RULES, window_days)

    def test_all_relevant_items_in_window_collected(self):
        entries = [make_entry(f"id-{i}", "Google AI Pro free for students") for i in range(8)]
        state = {"version": 1, "feeds": {}, "pages": {}}
        items, ok = self._collect(entries, state)
        self.assertEqual(ok, 1)
        self.assertEqual(len(items), 8)
        self.assertTrue(all(item["is_new"] for item in items))
        self.assertEqual(len(state["feeds"]["s"]["seen"]), 8)

    def test_existing_items_kept_but_not_new(self):
        entry = make_entry("a", "Google AI Pro free offer")
        state = {"version": 1, "feeds": {"s": {"seen": {entry_id(entry): 100.0}, "last_run_at": None}}, "pages": {}}
        items, _ = self._collect([entry], state)
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["is_new"])
        self.assertEqual(items[0]["first_seen_ts"], 100.0)

    def test_new_item_marked_new(self):
        entries = [make_entry("c", "Gemini Advanced free for students")]
        state = {"version": 1, "feeds": {"s": {"seen": {}, "last_run_at": None}}, "pages": {}}
        items, _ = self._collect(entries, state)
        self.assertEqual([item["title"] for item in items], ["Gemini Advanced free for students"])
        self.assertTrue(items[0]["is_new"])

    def test_old_entries_filtered(self):
        old_ts = (datetime.now(timezone.utc) - timedelta(days=40)).timestamp()
        entries = [make_entry("old", "Google AI Pro free for students", ts=old_ts)]
        state = {"version": 1, "feeds": {}, "pages": {}}
        items, _ = self._collect(entries, state)
        self.assertEqual(items, [])
        self.assertEqual(len(state["feeds"]["s"]["seen"]), 0)

    def test_recent_entries_kept_with_metadata(self):
        recent_ts = (datetime.now(timezone.utc) - timedelta(days=2)).timestamp()
        entries = [make_entry("new", "Google AI Pro free for students", ts=recent_ts)]
        state = {"version": 1, "feeds": {}, "pages": {}}
        items, _ = self._collect(entries, state)
        self.assertEqual(len(items), 1)
        self.assertGreater(items[0]["published_ts"], 0)
        self.assertTrue(items[0]["is_new"])
        self.assertEqual(items[0]["media"], "Src")
        self.assertIn("duration", items[0])

    def test_blocked_media_entries_skipped(self):
        rules = KeywordRules(
            product_terms=["google ai pro"],
            gemini_term="gemini",
            subscription_hints=["plan"],
            offer_terms=["free"],
            blocked_media=["gamsgo"],
        )
        blocked = make_entry("blocked", "Google AI Pro free ways to save")
        blocked["source"] = SimpleNamespace(title="GamsGo")
        allowed = make_entry("allowed", "Google AI Pro free for students")
        allowed["source"] = SimpleNamespace(title="Android Authority")
        state = {"version": 1, "feeds": {}, "pages": {}}
        items, _ = self._collect([blocked, allowed], state, rules=rules)
        self.assertEqual([item["title"] for item in items], ["Google AI Pro free for students"])
        self.assertEqual(len(state["feeds"]["s"]["seen"]), 1)


class SelectEmailItemsTest(unittest.TestCase):
    def test_newest_first_and_link_deduped(self):
        now = datetime.now(timezone.utc).timestamp()
        items = [
            {
                "link": "https://news.google.com/rss/articles/ABC?oc=5",
                "title": "Jio stops free AI Pro",
                "published_ts": now - 100,
            },
            {
                "link": "https://news.google.com/rss/articles/ABC?oc=5&hl=en-IN",
                "title": "Jio stops free AI Pro - Beebom",
                "published_ts": now - 50,
            },
            {"link": "https://x/1", "title": "Google AI Pro free for students", "published_ts": now},
        ]
        selected = main_module.select_email_items(items, CLUSTER)
        self.assertEqual(len(selected), 2)
        self.assertEqual(selected[0]["title"], "Google AI Pro free for students")
        self.assertEqual(selected[1]["title"], "Jio stops free AI Pro - Beebom")

    def test_title_dedupes_different_links(self):
        items = [
            {"link": "https://x/1", "title": "Jio Stops Free Google AI Pro Sign-Ups", "published_ts": 2},
            {"link": "https://y/2", "title": "Jio Stops Free Google AI Pro Sign-Ups!", "published_ts": 1},
        ]
        self.assertEqual(len(main_module.select_email_items(items, CLUSTER)), 1)

    def test_capped_at_max(self):
        items = [{"link": f"https://x/{i}", "title": f"t{i}", "published_ts": i} for i in range(45)]
        self.assertEqual(len(main_module.select_email_items(items, CLUSTER)), 40)

    def test_items_without_ts_sort_last(self):
        items = [
            {"link": "https://x/1", "title": "no ts", "published_ts": 0},
            {"link": "https://x/2", "title": "with ts", "published_ts": 123.0},
        ]
        self.assertEqual(main_module.select_email_items(items, CLUSTER)[0]["title"], "with ts")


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
            "media": "Src",
            "title": "Gemini free",
            "link": "https://e",
            "published_ts": 1.0,
            "published_display": "12-10 18:00",
            "first_seen_ts": 1.0,
            "is_new": True,
            "age_days": 0.0,
            "duration": "",
            "hits": ["gemini", "free"],
        }
        with TemporaryDirectory() as tmp:
            code, state_path = self._run(["--dry-run"], [item], [], tmp)
            self.assertEqual(code, 0)
            self.assertFalse(state_path.exists())

    def test_missing_smtp_returns_3_and_does_not_save(self):
        item = {
            "source_key": "s",
            "source_name": "Src",
            "media": "Src",
            "title": "Gemini free",
            "link": "https://e",
            "published_ts": 1.0,
            "published_display": "12-10 18:00",
            "first_seen_ts": 1.0,
            "is_new": True,
            "age_days": 0.0,
            "duration": "",
            "hits": ["gemini", "free"],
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