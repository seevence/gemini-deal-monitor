import unittest

from monitor.diffing import change_signal, normalize_lines, page_hash

WATCH = ["gemini", "ai pro", "free", "student", "offer", "price", "免费", "学生"]


class NormalizeTest(unittest.TestCase):
    def test_compacts_whitespace_and_drops_short_lines(self):
        lines = normalize_lines("  hello   world \n\n ok \n  Google AI Pro   ")
        self.assertEqual(lines, ["hello world", "Google AI Pro"])

    def test_hash_is_stable(self):
        self.assertEqual(page_hash(["a line", "b line"]), page_hash(["a line", "b line"]))
        self.assertNotEqual(page_hash(["a line"]), page_hash(["b line"]))


class ChangeSignalTest(unittest.TestCase):
    def test_price_change_alerts(self):
        should, diff = change_signal(["Google AI Pro ₹1,950/mo"], ["Google AI Pro ₹0/mo"], WATCH)
        self.assertTrue(should)
        self.assertTrue(any(line.startswith("+") for line in diff))

    def test_offer_keyword_change_alerts(self):
        should, _ = change_signal(["Plans for everyone"], ["Plans for everyone", "Free for students"], WATCH)
        self.assertTrue(should)

    def test_minor_unrelated_change_is_silent(self):
        should, _ = change_signal(["Google AI Pro", "Sign in"], ["Google AI Pro", "Sign in now"], WATCH)
        self.assertFalse(should)

    def test_structural_change_alerts(self):
        old = ["Google AI Pro", "Sign in"]
        new = ["Google AI Pro", "Sign in", "Privacy", "Terms", "Help"]
        should, _ = change_signal(old, new, WATCH)
        self.assertTrue(should)

    def test_identical_text_is_silent(self):
        should, diff = change_signal(["same"], ["same"], WATCH)
        self.assertFalse(should)
        self.assertEqual(diff, [])

    def test_word_boundary_avoids_ideal_noise(self):
        should, _ = change_signal(["Gemini plan ideal"], ["Gemini plan idealer"], ["deal"])
        self.assertFalse(should)


if __name__ == "__main__":
    unittest.main()