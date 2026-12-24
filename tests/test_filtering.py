import json
import tempfile
import unittest
from pathlib import Path

from monitor.filtering import KeywordRules, entry_id, is_relevant, load_keyword_rules
from monitor.state import SEEN_LIMIT, load_state, mark_seen, seen_first_seen, seen_ids


def make_rules(
    product_terms: list[str],
    offer_terms: list[str],
    gemini_term: str = "gemini",
    subscription_hints: list[str] | None = None,
    exclude_terms: list[str] | None = None,
    explainer_terms: list[str] | None = None,
    activation_terms: list[str] | None = None,
) -> KeywordRules:
    return KeywordRules(
        product_terms=product_terms,
        gemini_term=gemini_term,
        subscription_hints=subscription_hints or [],
        offer_terms=offer_terms,
        exclude_terms=exclude_terms or [],
        explainer_terms=explainer_terms or [],
        activation_terms=activation_terms or [],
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

    def test_review_and_comparison_articles_are_excluded(self):
        rules = make_rules(
            ["ai pro"], ["free", "免费"], exclude_terms=["值不值得", "对比", "review", "worth it"]
        )
        ok, _ = is_relevant("Google AI pro 值不值得买，对比 Ultra 和免费版", rules)
        self.assertFalse(ok)
        ok, _ = is_relevant("Google AI Pro review: is it worth it?", rules)
        self.assertFalse(ok)

    def test_pixel_bundle_offers_match(self):
        rules = make_rules(
            ["gemini advanced", "google ai pro", "ai pro"],
            ["free", "bundle", "comes with", "赠送"],
        )
        samples = [
            "Pixel 10 comes with a year of Gemini Advanced",
            "Google Pixel 10a buyers get Google AI Pro free for 12 months",
            "Pixel 10 bundle includes 12 months of AI Pro",
            "购买 Pixel 10 赠送一年 Google AI Pro",
        ]
        for sample in samples:
            ok, _ = is_relevant(sample, rules)
            self.assertTrue(ok, sample)

    def test_keyword_rules_are_lowercased(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keywords.json"
            payload = {
                "product_terms": ["Gemini"],
                "gemini_term": "GEMINI",
                "subscription_hints": ["PLAN"],
                "offer_terms": ["FREE"],
                "exclude_terms": ["REVIEW"],
                "explainer_terms": ["WHAT IS"],
                "activation_terms": ["HOW TO GET"],
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            loaded = load_keyword_rules(path)
            self.assertEqual(loaded.product_terms, ["gemini"])
            self.assertEqual(loaded.gemini_term, "gemini")
            self.assertEqual(loaded.subscription_hints, ["plan"])
            self.assertEqual(loaded.offer_terms, ["free"])
            self.assertEqual(loaded.exclude_terms, ["review"])
            self.assertEqual(loaded.explainer_terms, ["what is"])
            self.assertEqual(loaded.activation_terms, ["how to get"])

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

    def test_real_config_matches_previously_missed_deals(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "keywords.json"
        rules = load_keyword_rules(config_path)
        samples = [
            "Google's AI Pro plan is a Black Friday steal at $100 a year - Android Police",
            "Pixel 11 Pro & Pixel Watch 5 for $480 - Bonus 6mo of Google AI Pro",
            "Google AI Pro zum Black Friday: Mit Jahresabo gibt es 50 Prozent Rabatt - WinFuture",
            "Google AI Pro: Chromebook-Plus-Kunden erhalten bis zu 12 Monate gratis",
            "Google AI Pro gratuit pour les étudiants",
            "ASUS lanza la Zenbook 14 que trae tres meses gratis de Google AI Pro",
            "「Google AI Pro」がブラックフライデーで最大50%オフ 未契約の人も割引の対象",
            "一年 Google AI Pro 限時免費領取，學生專屬優惠",
            "Google AI Pro kostenlose Testphase für neue Nutzer",
            "Les offres Google AI Pro gratuites pour les étudiants",
            "Descuentos en Google AI Pro para estudiantes",
            "Students get 50% off Google AI Pro offers",
        ]
        for sample in samples:
            ok, _ = is_relevant(sample, rules)
            self.assertTrue(ok, sample)

    def test_real_config_excludes_localized_worth_it_articles(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "keywords.json"
        rules = load_keyword_rules(config_path)
        ok, _ = is_relevant(
            "Google AI Pro, wann es sich gegenüber Ultra und Gratis-Gemini lohnt", rules
        )
        self.assertFalse(ok)

    def test_explainer_excluded_unless_activation_guide(self):
        rules = make_rules(
            ["google ai pro"],
            ["free"],
            explainer_terms=["what is"],
            activation_terms=["how to get"],
        )
        ok, _ = is_relevant("What is Google AI Pro and is it free?", rules)
        self.assertFalse(ok)
        ok, _ = is_relevant("What is Google AI Pro and how to get it free", rules)
        self.assertTrue(ok)

    def test_real_config_excludes_pure_explainers_and_petitions(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "keywords.json"
        rules = load_keyword_rules(config_path)
        samples = [
            "Gemini Plans and Prices: Free, AI Plus, Pro and Ultra - Digital Boom",
            'PARTIAL VICTORY: Google Unlocked Gemini 4 Hydrogen — But Free-Tier Limits Are NOT "Google AI Pro" - Change.org',
            "Google AI Pro 科普：免费版与 Pro 有什么区别",
            "Google AI Pro, was ist der Unterschied zwischen Gratis und Pro?",
            "Google AI Pro とは？無料プランとの違いを解説",
            "Google AI Pro, when it makes sense over Ultra and Base Gemini",
        ]
        for sample in samples:
            ok, _ = is_relevant(sample, rules)
            self.assertFalse(ok, sample)

    def test_real_config_keeps_actionable_activation_guides(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "keywords.json"
        rules = load_keyword_rules(config_path)
        samples = [
            "How to Get Gemini Pro Free in 2026 (10 Ways + Student Plan) - GamsGo",
            "Gemini Student Offer: Free AI Pro or Plus Year, Ends Dec 31 - Fello AI",
            "如何免费领取一年 Google AI Pro 学生会员",
            "Google AI Pro 学生优惠开通教程",
            "Cómo activar Google AI Pro gratis como estudiante",
            "Google AI Pro: So aktivieren Sie 12 Monate gratis",
        ]
        for sample in samples:
            ok, _ = is_relevant(sample, rules)
            self.assertTrue(ok, sample)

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
        mark_seen(state, "src", ids, 100.0)
        self.assertEqual(len(seen_ids(state, "src")), SEEN_LIMIT)
        self.assertNotIn("id-0", seen_ids(state, "src"))

    def test_mark_seen_keeps_first_seen(self):
        state = {"feeds": {}, "pages": {}}
        mark_seen(state, "src", ["a"], 100.0)
        mark_seen(state, "src", ["a", "b"], 200.0)
        self.assertEqual(seen_first_seen(state, "src"), {"a": 100.0, "b": 200.0})

    def test_load_state_migrates_list_seen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            payload = {"version": 1, "feeds": {"s": {"seen": ["a", "b"], "last_run_at": None}}, "pages": {}}
            path.write_text(json.dumps(payload), encoding="utf-8")
            state = load_state(path)
            self.assertEqual(seen_first_seen(state, "s"), {"a": 0.0, "b": 0.0})
            self.assertEqual(seen_ids(state, "s"), {"a", "b"})


if __name__ == "__main__":
    unittest.main()