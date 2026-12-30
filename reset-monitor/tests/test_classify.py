import unittest

from monitor.classify import classify_reset


class ClassifyResetTest(unittest.TestCase):
    def assertCategory(self, text: str, expected: str | None):
        result = classify_reset(text)
        actual = result.category if result else None
        self.assertEqual(actual, expected, text)

    def test_confirmed_historical_tweets(self):
        samples = [
            "Resetting Gemini quota for everyone!",
            "Resetting Gemini quota on AGY for all users 🚀 Some of the models like Gemini 3.8 Flash and Argon are leaving AGY.",
            "Back to 100%. What will you do this weekend? https://t.co/gjEoQM5ZWq",
            "Happy GPT-6.3 Astra day. Reset landed. https://t.co/OX5wriCWkq",
            "Reset everyone’s Gemini quota on Antigravity. The caching improvements have increased the amount you get.",
            "To mark a week of relentless shipping, we’re resetting everyone’s Gemini quota on Antigravity!",
            "One more thing… In honor of Antigravity turning 1, we’re resetting quota for everyone across all models!",
            "Codex usage limits have now been reset across all paid plans. Enjoy the weekend!",
            "Codex 1-year anniversary: let Codex reset its own rate limits across all plans.",
            "9M active users: another reset, restoring 100% weekly usage limit.",
            "8M active users across Codex and ChatGPT Work: reset for all, and still no 5h rate limit, to explore GPT-5.6 Sol.",
            "Enjoy a full reset of your usage limits for ChatGPT Work and Codex. Propagating in the next hour.",
            "The Codex usage limits have been reset for all paid ChatGPT subscriptions.",
            "Reset all propagated. Enjoy.",
            "Hi. It is done. This completed the reset promised for Monday; the weekly usage card returned to 100% remaining.",
            "额度已重置，可以继续使用了",
        ]
        for sample in samples:
            self.assertCategory(sample, "confirmed")

    def test_official_preview_tweets(self):
        samples = [
            "OK fine. Reset landing tomorrow by 4pm PST. Merry GPT-6.3 Astra.",
            "Reset lands before 1pm PST today. Hope you have a fabulous day.",
            "How about I reset every single day for a few days. Also, merry Christmas Chubby.",
            "I'll press the reset button if this gets enough likes",
            "OK, Codex is back and stable. Reset button pressed, should see it in a bit",
            "You have come to expect it, but yes, that means we will be reseting rate limits in a bit.",
            "Full reset within the hour plus one additional banked reset, after usage was being consumed faster than expected.",
            "The banked reset has been activated and should land in everyones accounts sometime soon!",
            "10M users: new usage reset for paid Codex and ChatGPT Work users, landing within the hour.",
            "We will reset again tomorrow",
            "We thought about shipping some spyware, but instead we're going to stick to the script and ship a reset by 4pm PST. Enjoy.",
            "At 4pm PST today, something was pressed. It takes 10-15 minutes for the world to notice.",
            "OK. We're going, will be propagated by 6pm PST. Last one for a bit, make it count and happy holidays to you all.",
            "明天将重置 Codex 额度",
            "We are planning to reset limits soon",
            "A reset is coming later tonight",
        ]
        for sample in samples:
            self.assertCategory(sample, "preview")

    def test_unrelated_or_negated_tweets_ignored(self):
        samples = [
            "Sound on. You can now generate sound for all your animation work (generating one for my reset button right now).",
            "I'm not resetting anything",
            "No reset today, sorry",
            "We did not reset limits.",
            "We are not resetting limits tomorrow",
            "Gemini Helium is now available in Antigravity across all tiers.",
            "We're rolling out a change to increase cache hit rate on Neon by around 4% on Antigravity.",
            "Day 23/ Much requested iCloud Main & Calendar plugins.",
            "Banked reset is online",
            "Talking about 5h limit on Plus 20 plan?",
            "Some of you noticed limits drained faster in Codex, we root caused it to an optimization that we rolled back.",
        ]
        for sample in samples:
            self.assertCategory(sample, None)

    def test_tracker_kind_fallback(self):
        self.assertEqual(classify_reset("some neutral wording", "reported_completed").category, "confirmed")
        self.assertEqual(classify_reset("some neutral wording", "reset_completed").category, "confirmed")
        self.assertEqual(classify_reset("some neutral wording", "planned").category, "preview")
        self.assertIsNone(classify_reset("some neutral wording", "limits"))
        self.assertIsNone(classify_reset("some neutral wording", "signal"))
        self.assertIsNone(classify_reset("", "reported_completed"))


if __name__ == "__main__":
    unittest.main()
