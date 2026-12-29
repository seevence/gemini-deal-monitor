import unittest

from monitor.notify import build_email


class BuildEmailTest(unittest.TestCase):
    def test_confirmed_alert_subject_and_body(self):
        items = [
            {
                "platform": "codex",
                "category": "confirmed",
                "published_ts": 1797728471.0,
                "text": "Back to 100%. What will you do this weekend?",
                "url": "https://x.com/thsottiaux/status/2134413765903069224",
            }
        ]
        subject, html_body, text_body = build_email(items)
        self.assertIn("已确认重置", subject)
        self.assertIn("Codex", subject)
        self.assertIn("Back to 100%", html_body)
        self.assertIn("https://x.com/thsottiaux/status/2134413765903069224", html_body)
        self.assertIn("【已确认重置】Codex", text_body)

    def test_mixed_categories_and_platforms(self):
        items = [
            {
                "platform": "agy",
                "category": "preview",
                "published_ts": 1797728471.0,
                "text": "Reset coming soon",
                "url": "https://x.com/_mohansolo/status/1",
            },
            {
                "platform": "codex",
                "category": "confirmed",
                "published_ts": 1797728000.0,
                "text": "Reset landed",
                "url": "https://x.com/thsottiaux/status/2",
            },
        ]
        subject, _, _ = build_email(items)
        self.assertIn("已确认重置 + 官方预告", subject)
        self.assertIn("Antigravity (AGY) + Codex", subject)

    def test_non_http_link_is_not_rendered(self):
        items = [
            {
                "platform": "codex",
                "category": "confirmed",
                "published_ts": 0.0,
                "text": "Reset landed",
                "url": "javascript:alert(1)",
            }
        ]
        _, html_body, _ = build_email(items)
        self.assertNotIn("javascript:", html_body)

    def test_post_time_in_pacific_and_beijing(self):
        items = [
            {
                "platform": "codex",
                "category": "confirmed",
                "published_ts": 1797728471.0,  # 2026-12-20 01:01:11 UTC
                "text": "Back to 100%. What will you do this weekend?",
                "url": "https://x.com/thsottiaux/status/2134413765903069224",
            }
        ]
        subject, html_body, text_body = build_email(items)
        self.assertIn("12-19 17:01 PST", text_body)
        self.assertIn("12-20 09:01", text_body)
        self.assertIn("周日", text_body)
        self.assertIn("太平洋时间", html_body)
        self.assertIn("北京时间", html_body)
        self.assertIn("12-19 17:01 PST", html_body)
        self.assertIn("12-20 09:01", html_body)
        self.assertIn("已确认重置", subject)

    def test_daylight_saving_uses_pdt(self):
        items = [
            {
                "platform": "agy",
                "category": "preview",
                "published_ts": 1792136246.0,  # 2026-10-16 07:37:26 UTC
                "text": "Reset landing tomorrow",
                "url": "https://x.com/_mohansolo/status/1",
            }
        ]
        _, _, text_body = build_email(items)
        self.assertIn("10-16 00:37 PDT", text_body)
        self.assertIn("10-16 15:37", text_body)
        self.assertIn("周五", text_body)

    def test_missing_timestamp_is_labelled_unknown(self):
        items = [
            {
                "platform": "codex",
                "category": "preview",
                "published_ts": 0.0,
                "text": "Reset coming",
                "url": "",
            }
        ]
        _, html_body, text_body = build_email(items)
        self.assertIn("发布时间：未知", text_body)
        self.assertIn("未知", html_body)

    def test_translation_is_rendered(self):
        items = [
            {
                "platform": "codex",
                "category": "confirmed",
                "published_ts": 1797728471.0,
                "text": "Back to 100%. What will you do this weekend?",
                "translation": "回到 100%。这个周末你打算做什么？",
                "url": "https://x.com/thsottiaux/status/2134413765903069224",
            }
        ]
        _, html_body, text_body = build_email(items)
        self.assertIn("译文", html_body)
        self.assertIn("回到 100%", html_body)
        self.assertIn("译 回到 100%", text_body)

    def test_translation_omitted_when_absent_or_identical(self):
        items = [
            {
                "platform": "codex",
                "category": "confirmed",
                "published_ts": 1797728471.0,
                "text": "Reset landed",
                "translation": "Reset landed",
                "url": "",
            }
        ]
        _, html_body, text_body = build_email(items)
        self.assertNotIn("译文", html_body)
        self.assertNotIn("译 ", text_body)


if __name__ == "__main__":
    unittest.main()
