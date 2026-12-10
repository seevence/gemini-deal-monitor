import unittest

from monitor.notify import build_email

STATS = {
    "feeds_ok": 14,
    "feeds_total": 16,
    "pages_ok": 0,
    "pages_total": 0,
    "window_days": 30,
    "raw_count": 2,
}


class BuildEmailTest(unittest.TestCase):
    def test_builds_subject_and_bodies(self):
        items = [
            {
                "source_key": "s",
                "source_name": "Src",
                "media": "ZDNET",
                "title": "Gemini free <b>",
                "link": "https://e.com/?a=1&b=2",
                "published_ts": 1.0,
                "published_display": "12-10 18:00",
                "hits": ["gemini", "free"],
                "startup": False,
            }
        ]
        pages = [{"page_key": "p", "name": "Page", "url": "https://p", "diff": ["+Free for students"]}]
        subject, html_body, text_body = build_email(items, pages, STATS)
        self.assertIn("近 30 天 1 条优惠情报", subject)
        self.assertIn("1 个页面变化", subject)
        self.assertIn("https://e.com/?a=1&amp;b=2", html_body)
        self.assertIn("&lt;b&gt;", html_body)
        self.assertIn("12-10 18:00 · ZDNET", html_body)
        self.assertIn("抓取 14/16 源", html_body)
        self.assertIn("原始 2 条", html_body)
        self.assertIn("12-10 18:00 · ZDNET", text_body)
        self.assertIn("Free for students", text_body)

    def test_feeds_only(self):
        items = [
            {
                "source_key": "s",
                "source_name": "Src",
                "media": "Src",
                "title": "t",
                "link": "https://e.com",
                "published_ts": 1.0,
                "published_display": "12-10 18:00",
                "hits": ["gemini"],
                "startup": True,
            }
        ]
        subject, html_body, _ = build_email(items, [], dict(STATS, raw_count=1))
        self.assertIn("近 30 天 1 条优惠情报", subject)
        self.assertNotIn("页面变化", subject)
        self.assertIn("Gemini 优惠情报", html_body)
        self.assertNotIn("原始", html_body)

    def test_non_http_links_are_not_rendered(self):
        items = [
            {
                "source_key": "s",
                "source_name": "Src",
                "media": "Src",
                "title": "t",
                "link": "javascript:alert(1)",
                "published_ts": 1.0,
                "published_display": "12-10 18:00",
                "hits": ["gemini"],
                "startup": False,
            }
        ]
        _, html_body, _ = build_email(items, [], STATS)
        self.assertNotIn("javascript:alert(1)", html_body)
        self.assertIn("<li>t", html_body)


if __name__ == "__main__":
    unittest.main()