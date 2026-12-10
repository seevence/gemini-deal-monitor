import unittest

from monitor.feeds import entry_text, parse_entries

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


if __name__ == "__main__":
    unittest.main()