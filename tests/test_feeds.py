import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from monitor.feeds import entry_media, entry_published_ts, entry_text, extract_duration, parse_entries

RSS = (
    b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item>'
    b"<title>Google AI Pro free</title><link>https://example.com/a</link>"
    b"<description><![CDATA[<b>student</b> offer]]></description><guid>g1</guid>"
    b"</item></channel></rss>"
)


class ParseEntriesTest(unittest.TestCase):
    def test_parses_single_entry(self):
        entries = parse_entries(RSS)
        self.assertEqual(len(entries), 1)

    def test_entry_text_strips_html(self):
        text = entry_text(parse_entries(RSS)[0])
        self.assertIn("Google AI Pro free", text)
        self.assertIn("student offer", text)
        self.assertNotIn("<b>", text)

    def test_html_error_page_raises(self):
        with self.assertRaises(ValueError):
            parse_entries(b"<html><body>blocked</body></html>")

    def test_empty_valid_feed_returns_empty(self):
        empty = b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title></channel></rss>'
        self.assertEqual(parse_entries(empty), [])


class EntryMetadataTest(unittest.TestCase):
    def test_published_parsed_wins(self):
        moment = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
        entry = {"published_parsed": moment.timetuple()}
        self.assertEqual(entry_published_ts(entry), moment.timestamp())

    def test_published_string_fallback(self):
        entry = {"published": "Wed, 10 Dec 2026 10:00:00 GMT"}
        expected = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc).timestamp()
        self.assertEqual(entry_published_ts(entry), expected)

    def test_missing_published_is_zero(self):
        self.assertEqual(entry_published_ts({}), 0.0)

    def test_invalid_published_is_zero(self):
        self.assertEqual(entry_published_ts({"published": "not a date"}), 0.0)

    def test_media_from_source(self):
        entry = {"source": SimpleNamespace(title="ZDNET")}
        self.assertEqual(entry_media(entry), "ZDNET")

    def test_media_missing(self):
        self.assertEqual(entry_media({}), "")


class ExtractDurationTest(unittest.TestCase):
    def test_until_phrase(self):
        self.assertIn("until Dec 31", extract_duration("Google AI Pro free until Dec 31, 2026 for students"))

    def test_through_finals_year(self):
        text = "Gemini Advanced is free for students through finals 2026"
        self.assertEqual(extract_duration(text), "through finals 2026")

    def test_for_months(self):
        self.assertIn("for 6 months", extract_duration("Get Google AI Pro free for 6 months"))

    def test_compound_months(self):
        self.assertEqual(extract_duration("Jio bundles a 6-month Google AI Pro plan"), "6-month")

    def test_plain_months(self):
        self.assertEqual(extract_duration("6 months of free Google AI Pro through Verizon perks"), "6 months")

    def test_through_non_date_is_ignored(self):
        self.assertEqual(extract_duration("Free Google AI Pro through Verizon perks"), "")

    def test_chinese(self):
        self.assertIn("截至", extract_duration("学生免费活动截至 12 月 31 日"))

    def test_missing_returns_empty(self):
        self.assertEqual(extract_duration("Google AI Pro gets a new model"), "")


if __name__ == "__main__":
    unittest.main()