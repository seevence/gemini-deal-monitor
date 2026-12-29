import unittest
from unittest import mock

from monitor.translate import translate_to_zh


class TranslateToZhTest(unittest.TestCase):
    def test_skips_text_without_latin_letters(self):
        self.assertEqual(translate_to_zh("已重置"), "")
        self.assertEqual(translate_to_zh(""), "")

    def test_joins_translated_segments(self):
        response = mock.Mock()
        response.json.return_value = [
            [["重置已", "Reset", None, None, 1], ["完成", " landed", None, None, 1]]
        ]
        with mock.patch("monitor.translate.requests.get", return_value=response):
            self.assertEqual(translate_to_zh("Reset landed"), "重置已完成")

    def test_returns_empty_when_translation_equals_source(self):
        response = mock.Mock()
        response.json.return_value = [[["Reset landed", "Reset landed", None, None, 1]]]
        with mock.patch("monitor.translate.requests.get", return_value=response):
            self.assertEqual(translate_to_zh("Reset landed"), "")

    def test_returns_empty_on_failure(self):
        with mock.patch("monitor.translate.requests.get", side_effect=RuntimeError("network down")):
            self.assertEqual(translate_to_zh("Reset landed"), "")

    def test_product_names_survive_translation(self):
        response = mock.Mock()
        response.json.return_value = [
            [["我们正在为每个人重置 ZXQ1ZXQ 配额", "We are resetting ZXQ1ZXQ quota for everyone", None, None, 1]]
        ]
        with mock.patch("monitor.translate.requests.get", return_value=response) as get_mock:
            result = translate_to_zh("We are resetting Gemini quota for everyone")
        self.assertEqual(result, "我们正在为每个人重置 Gemini 配额")
        self.assertIn("ZXQ1ZXQ", get_mock.call_args.kwargs["params"]["q"])


if __name__ == "__main__":
    unittest.main()
