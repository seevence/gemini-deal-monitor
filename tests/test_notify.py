import unittest

from monitor.notify import build_email


class BuildEmailTest(unittest.TestCase):
    def test_builds_subject_and_bodies(self):
        items = [
            {
                "source_key": "s",
                "source_name": "Src",
                "title": "Gemini free <b>",
                "link": "https://e.com/?a=1&b=2",
                "published": "today",
                "hits": ["gemini", "free"],
                "startup": False,
            }
        ]
        pages = [{"page_key": "p", "name": "Page", "url": "https://p", "diff": ["+Free for students"]}]
        subject, html_body, text_body = build_email(items, pages)
        self.assertIn("1 条新优惠信息", subject)
        self.assertIn("1 个页面变化", subject)
        self.assertIn("https://e.com/?a=1&amp;b=2", html_body)
        self.assertIn("&lt;b&gt;", html_body)
        self.assertIn("Free for students", text_body)

    def test_feeds_only(self):
        items = [
            {
                "source_key": "s",
                "source_name": "Src",
                "title": "t",
                "link": "https://e.com",
                "published": "",
                "hits": ["gemini"],
                "startup": True,
            }
        ]
        subject, html_body, _ = build_email(items, [])
        self.assertIn("1 条新优惠信息", subject)
        self.assertNotIn("页面变化", subject)
        self.assertIn("启动快照", html_body)

    def test_non_http_links_are_not_rendered(self):
        items = [
            {
                "source_key": "s",
                "source_name": "Src",
                "title": "t",
                "link": "javascript:alert(1)",
                "published": "",
                "hits": ["gemini"],
                "startup": False,
            }
        ]
        _, html_body, _ = build_email(items, [])
        self.assertNotIn("javascript:alert(1)", html_body)
        self.assertIn("<li>t", html_body)


if __name__ == "__main__":
    unittest.main()