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
        self.assertIn("Codex · 已确认重置", text_body)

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


if __name__ == "__main__":
    unittest.main()
