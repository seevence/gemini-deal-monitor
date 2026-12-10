import json
import tempfile
import unittest
from pathlib import Path

from monitor.filtering import KeywordRules, entry_id, is_relevant, load_keyword_rules
from monitor.state import SEEN_LIMIT, mark_seen, seen_ids


def make_rules(
    product_terms: list[str],
    offer_terms: list[str],
    gemini_term: str = "gemini",
    subscription_hints: list[str] | None = None,
) -> KeywordRules:
    return KeywordRules(
        product_terms=product_terms,
        gemini_term=gemini_term,
        subscription_hints=subscription_hints or [],
        offer_terms=offer_terms,
    )


RULES = make_rules(
    ["google ai pro", "gemini advanced", "ai pro"],
    ["free", "student", "优惠", "学生", "免费"],
)


class RelevanceTest(unittest.TestCase):
    def test_english_offer_hit(self):
        ok, hits = is_relevant("Google AI Pro is free for students in the US", RULES)
        self.assertTrue(ok)
        self.assertIn("free", hits)

    def test_chinese_offer_hit(self):
        ok, _ = is_relevant("谷歌 AI Pro 学生免费一年", RULES)
        self.assertTrue(ok)

    def test_gemini_requires_subscription_hint(self):
        no_hint = make_rules(["google ai pro"], ["free"], subscription_hints=["subscription"])
        ok, _ = is_relevant("Gemini free tier limits explained", no_hint)
        self.assertFalse(ok)
        with_hint = make_rules(["google ai pro"], ["free"], subscription_hints=["subscription"])
        ok, _ = is_relevant("Jio offers free Gemini subscription for 18 months", with_hint)
        self.assertTrue(ok)

    def test_product_without_offer_is_ignored(self):
        ok, _ = is_relevant("Google AI Pro gets a new model", RULES)
        self.assertFalse(ok)

    def test_offer_without_product_is_ignored(self):
        ok, _ = is_relevant("Free shipping on all orders", RULES)
        self.assertFalse(ok)

    def test_word_boundaries_avoid_substring_noise(self):
        noise = make_rules(["ai pro"], ["deal"])
        ok, _ = is_relevant("OpenAI Pro is ideal for freemium apps", noise)
        self.assertFalse(ok)

    def test_hardware_listing_is_ignored(self):
        hardware = make_rules(
            ["google ai pro"],
            ["free"],
            subscription_hints=["advanced", "subscription", "membership", "plan", "premium"],
        )
        ok, _ = is_relevant(
            "Google Pixel 11 Pro XL with Gemini, unlocked smartphone, free shipping", hardware
        )
        self.assertFalse(ok)

    def test_keyword_rules_are_lowercased(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keywords.json"
            payload = {
                "product_terms": ["Gemini"],
                "gemini_term": "GEMINI",
                "subscription_hints": ["PLAN"],
                "offer_terms": ["FREE"],
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            loaded = load_keyword_rules(path)
            self.assertEqual(loaded.product_terms, ["gemini"])
            self.assertEqual(loaded.gemini_term, "gemini")
            self.assertEqual(loaded.subscription_hints, ["plan"])
            self.assertEqual(loaded.offer_terms, ["free"])

    def test_openai_pro_offer_is_ignored_with_real_config(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "keywords.json"
        rules = load_keyword_rules(config_path)
        ok, _ = is_relevant("OpenAI Pro is free for students this week", rules)
        self.assertFalse(ok)

    def test_real_config_matches_official_offer_wording(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "keywords.json"
        rules = load_keyword_rules(config_path)
        ok, _ = is_relevant("Google AI Pro is free for students in India for 18 months", rules)
        self.assertTrue(ok)
        ok, _ = is_relevant("Jio offers free Gemini subscription with new plans", rules)
        self.assertTrue(ok)

    def test_watch_terms_deduplicated(self):
        rules = make_rules(["gemini"], ["free"], gemini_term="gemini", subscription_hints=["gemini", "plan"])
        self.assertEqual(rules.watch_terms.count("gemini"), 1)


class EntryIdTest(unittest.TestCase):
    def test_id_prefers_guid(self):
        first = entry_id({"id": "tag:guid-1", "link": "https://x"})
        second = entry_id({"id": "tag:guid-1", "link": "https://y"})
        self.assertEqual(first, second)

    def test_id_falls_back_to_link(self):
        self.assertEqual(entry_id({"link": "https://x"}), entry_id({"link": "https://x"}))


class SeenStateTest(unittest.TestCase):
    def test_mark_seen_dedupes_and_caps(self):
        state = {"feeds": {}, "pages": {}}
        ids = [f"id-{i}" for i in range(SEEN_LIMIT + 20)]
        mark_seen(state, "src", ids)
        self.assertEqual(len(seen_ids(state, "src")), SEEN_LIMIT)
        self.assertNotIn("id-0", seen_ids(state, "src"))

    def test_mark_seen_keeps_recent(self):
        state = {"feeds": {}, "pages": {}}
        mark_seen(state, "src", ["a", "b"])
        mark_seen(state, "src", ["b", "c"])
        self.assertEqual(seen_ids(state, "src"), {"a", "b", "c"})


if __name__ == "__main__":
    unittest.main()