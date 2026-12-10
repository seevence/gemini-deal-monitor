import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from monitor.feeds import entry_media, entry_published_ts, entry_text, parse_entries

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


if __name__ == "__main__":
    unittest.main()