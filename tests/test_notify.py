import unittest

from monitor.notify import build_email

STATS = {
    "feeds_ok": 14,
    "feeds_total": 16,
    "pages_ok": 0,
    "pages_total": 0,
    "window_days": 30,
    "raw_count": 2,
    "new_count": 1,
}


def make_item(**overrides) -> dict:
    item = {
        "source_key": "s",
        "source_name": "Src",
        "media": "ZDNET",
        "title": "Gemini free",
        "link": "https://e.com/?a=1&b=2",
        "published_ts": 1.0,
        "published_display": "12-10 18:00",
        "first_seen_ts": 1.0,
        "is_new": True,
        "age_days": 0.0,
        "duration": "until Dec 31",
        "hits": ["gemini", "free"],
    }
    item.update(overrides)
    return item


class BuildEmailTest(unittest.TestCase):
    def test_builds_subject_and_bodies(self):
        items = [make_item()]
        pages = [{"page_key": "p", "name": "Page", "url": "https://p", "diff": ["+Free for students"]}]
        subject, html_body, text_body = build_email(items, pages, STATS)
        self.assertIn("当前 1 个活动，新增 1 个", subject)
        self.assertIn("1 个页面变化", subject)
        self.assertIn("https://e.com/?a=1&amp;b=2", html_body)
        self.assertIn("活动期：until Dec 31", html_body)
        self.assertIn("新增", html_body)
        self.assertIn("近 30 天 1 个活动", html_body)
        self.assertIn("原始 2 条", html_body)
        self.assertIn("活动期：until Dec 31", text_body)
        self.assertIn("Free for students", text_body)

    def test_feeds_only(self):
        subject, html_body, _ = build_email([make_item()], [], dict(STATS, raw_count=1))
        self.assertIn("当前 1 个活动，新增 1 个", subject)
        self.assertNotIn("页面变化", subject)
        self.assertIn("Gemini 优惠情报", html_body)
        self.assertNotIn("原始", html_body)

    def test_existing_item_shows_age(self):
        item = make_item(is_new=False, age_days=3.0, duration="")
        subject, html_body, _ = build_email([item], [], dict(STATS, new_count=0))
        self.assertIn("当前 1 个活动，新增 0 个", subject)
        self.assertIn("已持续 4 天", html_body)

    def test_non_http_links_are_not_rendered(self):
        item = make_item(link="javascript:alert(1)", is_new=False, age_days=1.0)
        _, html_body, _ = build_email([item], [], STATS)
        self.assertNotIn("javascript:alert(1)", html_body)
        self.assertIn("<li>Gemini free", html_body)


if __name__ == "__main__":
    unittest.main()