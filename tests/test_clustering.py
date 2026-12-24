import unittest
from pathlib import Path

from monitor.clustering import ClusterRules, cluster_items, load_cluster_rules

RULES = ClusterRules(
    entity_terms=["jio", "verizon", "pixel"],
    event_terms={
        "ended": ["discontinue", "stop", "close", "end"],
        "launch": ["launch", "unveil", "announce"],
    },
    similarity_threshold=0.5,
)


def item(title: str, link: str) -> dict:
    return {"title": title, "link": link}


class ClusterItemsTest(unittest.TestCase):
    def test_same_event_different_media_merged(self):
        items = [
            item("Jio Discontinues Free Google AI Pro Subscription for New Users - Beebom Gadgets", "https://a"),
            item("Jio Stops New Signups For Free Google AI Pro Subscription - Inc42", "https://b"),
            item("Jio Closes Free Google AI Pro Sign-Ups Worth ₹35,100 a User - FourWeekMBA", "https://c"),
        ]
        self.assertEqual(len(cluster_items(items, RULES)), 1)

    def test_stop_and_launch_events_not_merged(self):
        items = [
            item("Jio Discontinues Free Google AI Pro Subscription for New Users", "https://a"),
            item("Reliance Jio launches anniversary offer on ₹3,599 annual plan, bundled Gemini Pro", "https://b"),
        ]
        self.assertEqual(len(cluster_items(items, RULES)), 2)

    def test_same_launch_event_merged(self):
        items = [
            item("Jio launches anniversary plan with Gemini Pro", "https://a"),
            item("Jio Unveils Year-Long Prepaid Plan With Free Gemini Pro", "https://b"),
            item("Reliance Jio announces youth plan with free Gemini Pro", "https://c"),
        ]
        self.assertEqual(len(cluster_items(items, RULES)), 1)

    def test_unrelated_items_kept(self):
        items = [
            item("Google AI Pro free for students in the US", "https://a"),
            item("Pixel 11 Pro price drops by 30 percent", "https://b"),
            item("Coursera bundle gives three months of Google AI Pro", "https://c"),
        ]
        self.assertEqual(len(cluster_items(items, RULES)), 3)

    def test_kept_item_is_newest_first(self):
        items = [
            item("Jio Discontinues Free Google AI Pro Subscription for New Users", "https://new"),
            item("Jio Stops New Signups For Free Google AI Pro Subscription", "https://old"),
        ]
        kept = cluster_items(items, RULES)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["link"], "https://new")

    def test_brand_tokens_do_not_force_merge(self):
        items = [
            item("Google AI Pro adds Gemini model", "https://a"),
            item("Google AI Pro drops Gemini model", "https://b"),
        ]
        with_ignore = ClusterRules(
            entity_terms=["google"],
            event_terms={},
            similarity_threshold=0.5,
            similarity_ignore_tokens=["google", "ai", "pro", "gemini"],
        )
        without_ignore = ClusterRules(
            entity_terms=["google"],
            event_terms={},
            similarity_threshold=0.5,
        )
        self.assertEqual(len(cluster_items(items, with_ignore)), 2)
        self.assertEqual(len(cluster_items(items, without_ignore)), 1)


REAL_RULES = load_cluster_rules(Path(__file__).resolve().parent.parent / "config" / "clustering.json")


class RealConfigClusterTest(unittest.TestCase):
    def test_cross_language_refund_news_merged(self):
        items = [
            item(
                "Some Google AI Pro subscribers are unexpectedly losing their $99.99 Black Friday deals - Android Authority",
                "https://new",
            ),
            item(
                "谷歌大模型取消 Google AI Pro 黑五优惠订阅，多国用户遭遇强制退款 - www.me.news",
                "https://b",
            ),
            item(
                "谷歌集中清退部分 AI Pro 违规订阅用户，黑五 99 美元优惠购买后也遭退款 - DoNews",
                "https://c",
            ),
        ]
        kept = cluster_items(items, REAL_RULES)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["link"], "https://new")

    def test_german_black_friday_duplicates_merged(self):
        items = [
            item("Google AI Pro zum halben Preis am Black Friday - CHIP", "https://a"),
            item(
                "Google One: Google AI Pro Abo jetzt zum halben Preis! 50 Prozent Rabatt auf Speicherplatz, Gemini und mehr - GoogleWatchBlog",
                "https://b",
            ),
        ]
        self.assertEqual(len(cluster_items(items, REAL_RULES)), 1)

    def test_refund_news_not_merged_with_bundle_deal(self):
        items = [
            item(
                "Some Google AI Pro subscribers are unexpectedly losing their $99.99 Black Friday deals - Android Authority",
                "https://a",
            ),
            item(
                "Google AI Pro: Chromebook-Plus-Kunden erhalten bis zu 12 Monate gratis - ad-hoc-news.de",
                "https://b",
            ),
        ]
        self.assertEqual(len(cluster_items(items, REAL_RULES)), 2)


class LoadClusterRulesTest(unittest.TestCase):
    def test_real_config_loads(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "clustering.json"
        rules = load_cluster_rules(config_path)
        self.assertGreater(len(rules.entity_terms), 0)
        self.assertIn("ended", rules.event_terms)
        self.assertTrue(0 < rules.similarity_threshold <= 1)

    def test_terms_are_normalized(self):
        config_path = Path(__file__).resolve().parent.parent / "config" / "clustering.json"
        rules = load_cluster_rules(config_path)
        self.assertIn("tmobile", rules.entity_terms)
        self.assertNotIn("t-mobile", rules.entity_terms)


if __name__ == "__main__":
    unittest.main()