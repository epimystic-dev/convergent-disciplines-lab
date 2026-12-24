"""Every form of a date, as an interval of days, and what is not guessed."""

from __future__ import annotations

import unittest
from datetime import date as d

from countercheck.dates import iso_day, read_date
from tests.support import Files

DAY = (d(2026, 9, 30), d(2026, 9, 30))
READ = {
    "2026-09-30": DAY, "2026-09-30T10:00:00Z": DAY, "2026/09/30": DAY, "2026/9/30": DAY, "30 Sep 2026": DAY,
    "30th September 2026": DAY, "Sept 30, 2026": DAY, "September 30, 2026": DAY, "2026-09-30.": DAY,
    "2026-09-30 (after the audit)": DAY, "2026-9-3": (d(2026, 9, 3),) * 2,
    "2026-02": (d(2026, 2, 1), d(2026, 2, 28)), "2028-02": (d(2028, 2, 1), d(2028, 2, 29)),
    "09/2026": (d(2026, 9, 1), d(2026, 9, 30)), "September 2026": (d(2026, 9, 1), d(2026, 9, 30)),
    "2026-Q3": (d(2026, 7, 1), d(2026, 9, 30)), "Q3 2026": (d(2026, 7, 1), d(2026, 9, 30)),
    "Q4 2026": (d(2026, 10, 1), d(2026, 12, 31)), "2026-Q1": (d(2026, 1, 1), d(2026, 3, 31)),
    "2026": (d(2026, 1, 1), d(2026, 12, 31)), "2028-02-29": (d(2028, 2, 29),) * 2,
    "9999-12-31": (d(9999, 12, 31),) * 2, "9999-12": (d(9999, 12, 1), d(9999, 12, 31)),
}
UNREADABLE = ("2026-02-30", "2027-02-29", "2026-13", "2026-00-10", "soon", "after launch", "Q5 2026", "31 Foo 2026", "26-09-30",
              "20260930", "0000-01-01", "\u0662\u0660\u0662\u0666-01-01", "13/14/2026", "31/02/2026", "0/4/2026")


class Dates(Files):
    def test_every_form(self) -> None:
        for text, want in READ.items():
            with self.subTest(text):
                got = read_date(text)
                self.assertEqual((got.lo, got.hi), want)

    def test_unreadable(self) -> None:
        for text in UNREADABLE:
            with self.subTest(ascii(text)):
                self.assertEqual(read_date(text).problem, "unreadable")

    def test_a_date_that_could_be_two_days_is_not_guessed(self) -> None:
        for text in ("3/4/2026", "04-05-2026", "1.2.2026"):
            with self.subTest(text):
                self.assertEqual(read_date(text).problem, "ambiguous")
                self.assertNotEqual(read_date(text, "dmy").lo, read_date(text, "mdy").lo)
        self.assertEqual(read_date("3/4/2026", "dmy").lo, d(2026, 4, 3))
        self.assertEqual(read_date("3/4/2026", "mdy").lo, d(2026, 3, 4))

    def test_a_date_that_only_one_order_can_produce(self) -> None:
        for text, day in (("13/04/2026", d(2026, 4, 13)), ("4/13/2026", d(2026, 4, 13)), ("5/5/2026", d(2026, 5, 5))):
            with self.subTest(text):
                self.assertEqual((read_date(text).lo, read_date(text).hi), (day, day))
        self.assertEqual(read_date("13/04/2026", "mdy").problem, "unreadable")
        self.assertEqual(read_date("13/14/2026", "mdy").problem, "unreadable")

    def test_the_day_given_with_an_option(self) -> None:
        self.assertEqual(iso_day("2026-12-23"), d(2026, 12, 23))
        for text in ("2026-12-23 ", "2026-12-23\n", "23.12.2026", "2026-12", "2026-02-30", ""):
            with self.subTest(ascii(text)):
                self.assertRaises(ValueError, iso_day, text)

    def test_one_message_for_all_dates_that_need_an_order(self) -> None:
        text = ("Claim,Falsifier,Due,Status\nTexts help,8 percent,03/04/2027,open\nLetters help,few reply,05/04/2027,open\n"
                "Calls help,nobody answers,14/02/2027,open\n")
        rc, out, _ = self.run_on("a.csv", text)
        self.assertEqual((rc, out.count("CTR-000")), (2, 1), out)
        self.assertIn("2 date(s)", out)
        self.assertIn("--dates dmy", out)
        self.assertEqual(self.run_on("a.csv", text, "--dates", "dmy")[0], 0)
        self.assertNotEqual(self.run_on("a.csv", text, "--dates", "mdy")[0], 0)      # there is no month 14


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
