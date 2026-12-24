import html
import json
import unittest
from unittest import mock

from monitor import sources as sources_module
from monitor.sources import (
    fetch_all,
    parse_agyreset_status_api,
    parse_antigravityreset_page,
    parse_codexreset_api,
    parse_codexreset_live_api,
    parse_gemini_resets_api,
    parse_limitdigest_page,
    parse_x_syndication,
    parse_xcancel_rss,
)


class ParseXSyndicationTest(unittest.TestCase):
    def test_extracts_tweets_and_skips_retweets(self):
        payload = {
            "props": {
                "pageProps": {
                    "timeline": {
                        "entries": [
                            {
                                "type": "tweet",
                                "content": {
                                    "tweet": {
                                        "id_str": "1111111111111111111",
                                        "full_text": "Resetting Gemini quota for everyone!",
                                        "created_at": "Sat Dec 05 22:05:13 +0000 2026",
                                        "user": {"screen_name": "_mohansolo"},
                                    }
                                },
                            },
                            {
                                "type": "tweet",
                                "content": {
                                    "tweet": {
                                        "id_str": "2222222222222222222",
                                        "full_text": "RT @foo bar",
                                        "created_at": "Sat Dec 05 22:06:13 +0000 2026",
                                        "user": {"screen_name": "_mohansolo"},
                                    }
                                },
                            },
                        ]
                    }
                }
            }
        }
        page = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></html>'
        items = parse_x_syndication(page, "_mohansolo")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "1111111111111111111")
        self.assertEqual(items[0]["url"], "https://x.com/_mohansolo/status/1111111111111111111")
        self.assertGreater(items[0]["published_ts"], 0)

    def test_missing_next_data_raises(self):
        with self.assertRaises(ValueError):
            parse_x_syndication("<html></html>", "thsottiaux")


class ParseXcancelRssTest(unittest.TestCase):
    def test_parses_rss_item(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><item>
<title>Resetting Gemini quota for everyone!</title>
<link>https://xcancel.com/_mohansolo/status/2129336314948681895#m</link>
<guid>https://xcancel.com/_mohansolo/status/2129336314948681895#m</guid>
<pubDate>Sat, 05 Dec 2026 22:05:13 GMT</pubDate>
<description>&lt;p&gt;Resetting Gemini quota for everyone!&lt;/p&gt;</description>
</item></channel></rss>"""
        items = parse_xcancel_rss(xml, "_mohansolo")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "2129336314948681895")
        self.assertEqual(items[0]["url"], "https://x.com/_mohansolo/status/2129336314948681895")
        self.assertGreater(items[0]["published_ts"], 0)


class ParseTrackerSourcesTest(unittest.TestCase):
    def test_codexreset_api(self):
        data = {
            "items": [
                {
                    "id": "2134413765903069224",
                    "text": "Back to 100%. What will you do this weekend?",
                    "url": "https://x.com/thsottiaux/status/2134413765903069224",
                    "published_at": "2026-12-19T22:21:11Z",
                    "kind": "reported_completed",
                }
            ]
        }
        items = parse_codexreset_api(data)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["hint_kind"], "reported_completed")
        self.assertGreater(items[0]["published_ts"], 0)

    def test_antigravityreset_page(self):
        seed = {
            "events": [
                {
                    "at": "2026-12-05T22:05:13Z",
                    "id": "2129336314948681895",
                    "handle": "_mohansolo",
                    "kind": "reset",
                    "text": "Resetting Gemini quota for everyone!",
                    "url": "https://x.com/_mohansolo/status/2129336314948681895",
                }
            ]
        }
        escaped = html.escape(json.dumps(seed), quote=True)
        page = f'<div class="tool-root" data-seed="{escaped}"></div>'
        items = parse_antigravityreset_page(page)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "2129336314948681895")
        self.assertEqual(items[0]["hint_kind"], "reset")

    def test_codexreset_live_api(self):
        data = {
            "tweets": [
                {
                    "id": "2134413765903069224",
                    "url": "https://x.com/thsottiaux/status/2134413765903069224",
                    "text": "Back to 100%. What will you do this weekend?",
                    "at": "2026-12-19T22:21:11.000Z",
                }
            ]
        }
        items = parse_codexreset_live_api(data)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "2134413765903069224")
        self.assertGreater(items[0]["published_ts"], 0)

    def test_agyreset_status_api(self):
        data = {
            "events": [
                {
                    "kind": "reset_completed",
                    "announcedAt": "2026-12-05T22:05:13.000Z",
                    "text": "Resetting Gemini quota for everyone!",
                    "source": {
                        "postId": "2129336314948681895",
                        "url": "https://x.com/_mohansolo/status/2129336314948681895",
                    },
                }
            ]
        }
        items = parse_agyreset_status_api(data)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["hint_kind"], "reset_completed")
        self.assertEqual(items[0]["id"], "2129336314948681895")

    def test_gemini_resets_api(self):
        data = {
            "data": [
                {
                    "id": "2129336314948681895",
                    "kind": "reset",
                    "announced_at": "2026-12-05T22:05:13.000Z",
                    "text": "Resetting Gemini quota for everyone!",
                    "source": {
                        "author": "_mohansolo",
                        "url": "https://x.com/_mohansolo/status/2129336314948681895",
                    },
                }
            ]
        }
        items = parse_gemini_resets_api(data)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["hint_kind"], "reset")

    def test_tracker_urls_are_canonicalized_and_untrusted_handles_skipped(self):
        data = {
            "events": [
                {
                    "kind": "reset_completed",
                    "announcedAt": "2026-12-05T22:05:13.000Z",
                    "text": "Resetting Gemini quota for everyone!",
                    "source": {
                        "postId": "2129336314948681895",
                        "handle": "evil_phish",
                        "url": "https://evil.example/login",
                    },
                }
            ]
        }
        self.assertEqual(parse_agyreset_status_api(data), [])
        data["events"][0]["source"]["author"] = {"handle": "_mohansolo"}
        items = parse_agyreset_status_api(data)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://x.com/_mohansolo/status/2129336314948681895")

    def test_codex_live_feed_ignores_tracker_url_and_invalid_ids(self):
        data = {
            "tweets": [
                {
                    "id": "2134413765903069224",
                    "url": "https://evil.example/phish",
                    "text": "Back to 100%.",
                    "at": "2026-12-19T22:21:11.000Z",
                },
                {"id": "not-a-tweet-id", "url": "https://evil.example/x", "text": "Reset landed"},
            ]
        }
        items = parse_codexreset_live_api(data)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://x.com/thsottiaux/status/2134413765903069224")

    def test_limitdigest_page(self):
        page = """
        <html><body>
        <p>Context: <a href="https://x.com/_mohansolo/status/2124962746844565692">Banked resets are coming</a></p>
        <table><tr>
          <td>Dec 5 5:05 PM ET</td>
          <td><a href="https://x.com/_mohansolo/status/2129336314948681895?utm_source=limitdigest.com">Gemini quota reset for everyone on Antigravity at 5 million weekly users</a></td>
        </tr></table>
        </body></html>
        """
        items = parse_limitdigest_page(page)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "2129336314948681895")
        self.assertEqual(items[0]["url"], "https://x.com/_mohansolo/status/2129336314948681895")
        self.assertIn("Gemini quota reset", items[0]["text"])
        self.assertGreater(items[0]["published_ts"], 0)


class FetchAllTest(unittest.TestCase):
    def test_one_failing_source_does_not_stop_others(self):
        def fake_fetch(source):
            if source["key"] == "bad":
                raise RuntimeError("boom")
            return [{"id": "1", "platform": source["platform"], "source_key": source["key"]}]

        sources = [
            {"key": "bad", "platform": "codex", "type": "x_syndication", "enabled": True},
            {"key": "good", "platform": "codex", "type": "x_syndication", "enabled": True},
        ]
        with mock.patch.object(sources_module, "fetch_source", side_effect=fake_fetch):
            items, ok, total = fetch_all(sources)
        self.assertEqual((ok, total, len(items)), (1, 2, 1))

    def test_disabled_sources_skipped(self):
        sources = [{"key": "off", "platform": "codex", "type": "x_syndication", "enabled": False}]
        items, ok, total = fetch_all(sources)
        self.assertEqual((items, ok, total), ([], 0, 0))

    def test_fetch_source_rejects_non_https_url(self):
        source = {"key": "x", "platform": "codex", "type": "codexreset_live_api", "url": "http://example.com"}
        with self.assertRaises(ValueError):
            sources_module.fetch_source(source)


if __name__ == "__main__":
    unittest.main()
