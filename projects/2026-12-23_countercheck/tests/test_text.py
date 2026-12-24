"""From bytes to text, and how text from a file is echoed."""

from __future__ import annotations

import json
import unittest

from countercheck.text import norm_label, norm_text, visible
from tests.support import CSV, RECORD, Files

LIMIT = 5 * 1024 * 1024


class Echo(unittest.TestCase):
    def test_visible(self) -> None:
        for raw, want in (("a", "a"), (" ~", " ~"), ("\uff53", "<U+FF53>"), ("e\u0301", "e<U+0301>"), ("\u00e9", "<U+00E9>"), ("\u202e", "<U+202E>"),
                          ("\u200b", "<U+200B>"), ("\ufeff", "<U+FEFF>"), ("\U0001f600", "<U+1F600>"), ("\0", "<U+0000>"),
                          ("\x1b", "<U+001B>"), ("\x7f", "<U+007F>"), ("\x9b", "<U+009B>"), ("a\nb", "a<U+000A>b"),
                          ("a\tb", "a<U+0009>b"), ("a\rb", "a<U+000D>b"), ("\u2028", "<U+2028>")):
            with self.subTest(want):
                self.assertEqual(visible(raw), want)

    def test_names(self) -> None:
        for raw, want in (("Kill_Criteria?", "kill criteria"), ("reviewDate", "review date"), ("forecast.window.to", "forecast window to")):
            self.assertEqual(norm_label(raw), want)

    def test_wording(self) -> None:
        self.assertEqual(norm_text("**Fewer**  than 50 %."), norm_text("fewer than 50 %"))
        self.assertNotEqual(norm_text("< 5"), norm_text("> 5"))
        self.assertNotEqual(norm_text("50 of 100"), norm_text("30 of 100"))


class Decoding(Files):
    TEXT = CSV.replace("Texts", "Gr\u00fc\u00dfe")

    def test_read(self) -> None:
        for name, data in {
            "utf-8": self.TEXT.encode("utf-8"), "with a mark": b"\xef\xbb\xbf" + self.TEXT.encode("utf-8"),
            "utf-16 le": b"\xff\xfe" + self.TEXT.encode("utf-16-le"), "utf-16 be": b"\xfe\xff" + self.TEXT.encode("utf-16-be"),
            "crlf": self.TEXT.replace("\n", "\r\n").encode("utf-8"), "cr": self.TEXT.replace("\n", "\r").encode("utf-8"),
        }.items():
            with self.subTest(name):
                rc, out, _ = self.run_on("a.csv", data)
                self.assertEqual(rc, 0, out)
                self.assertIn("1 claim(s)", out)

    def test_refused(self) -> None:
        for name, data in {
            "empty": b"", "only white space": b" \n\t\r\n", "only a mark": b"\xef\xbb\xbf", "utf-16 without a mark": CSV.encode("utf-16-le"),
            "utf-32": b"\xff\xfe\x00\x00" + CSV.encode("utf-32-le"), "utf-32 be": b"\x00\x00\xfe\xff" + CSV.encode("utf-32-be"),
            "windows-1252": self.TEXT.encode("cp1252"), "half a utf-16 character": b"\xff\xfe" + CSV.encode("utf-16-le")[:-1],
            "a nul": CSV.encode("utf-8").replace(b"help", b"he\0lp"), "a spreadsheet": b"PK\x03\x04" + b"\0" * 40,
        }.items():
            for suffix in ("csv", "md", "json"):
                with self.subTest(name, suffix=suffix):
                    self.assert_not_read(self.run_on("a." + suffix, data), name)

    def test_the_place_of_a_bad_byte_is_named(self) -> None:
        data = self.TEXT.encode("cp1252")
        _, out, err = self.run_on("a.csv", data)
        at = data.index(b"\xfc")
        self.assertRegex(out + err, "byte (?:%d|%d)" % (at, at + 1))

    def test_a_spreadsheet_gets_its_own_hint(self) -> None:
        _, out, err = self.run_on("a.csv", b"PK\x03\x04" + b"\0" * 40)
        self.assertRegex(out + err, "(?i)spreadsheet|archive")

    def test_the_size_limit(self) -> None:
        data = json.dumps(RECORD).encode("ascii")
        full = data + b" " * (LIMIT - len(data))
        self.assertEqual(self.run_on("a.json", full)[0], 0)
        self.assert_not_read(self.run_on("a.json", full + b" "))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
