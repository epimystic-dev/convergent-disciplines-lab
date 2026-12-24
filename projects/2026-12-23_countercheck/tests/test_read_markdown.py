"""Markdown: tables are read; anything else that announces claims blocks the verdict `healthy`."""

from __future__ import annotations

import unittest
from typing import Any, List, Tuple

from countercheck import InputError, ReadOptions, read
from tests.support import MD, Files

#: name, text, the claims expected as "id|claim|what counts against it"
TABLES: List[Tuple[str, str, List[str]]] = [
    ("marks, alignment, an escaped pipe, empty cells",
     "| **Claim** | Against | Due |\n|:--|:-:|--:|\n| `x` \\| y | [z](http://q) | 2026-01-01 |\n| only | | |\n", ["|x | y|z", "|only|"]),
    ("without outer pipes", "Claim | Against\n--- | ---\nOne | x\n", ["|One|x"]),
    ("ended by a list or a quotation", "| Claim |\n|---|\n| One |\n- item\n\n| Claim |\n|---|\n| Two |\n> quoted\n", ["|One|", "|Two|"]),
    ("ended by a heading", "| Claim |\n|---|\n| One |\n## Next\ntext\n", ["|One|"]),
    ("inside a quotation", "> | Claim | Against |\n> |---|---|\n> | One | x |\n", ["|One|x"]),
    ("two tables with different columns",
     "| ID | Claim | Falsifier |\n|---|---|---|\n| A | One | x |\n\ntext\n\n| Kill criteria | Hypothesis |\n|---|---|\n| few | Two |\n",
     ["A|One|x", "|Two|few"]),
    ("a table of something else beside it", "| Term | Meaning |\n|---|---|\n| a | b |\n\n" + MD, ["A1|Texts help|8 percent are missed"]),
    ("a table inside a code fence is no table", "```\n| Claim |\n|---|\n| Code |\n```\n\n| Claim |\n|---|\n| One |\n", ["|One|"]),
    ("a table inside a comment is no table", "<!--\n| Claim |\n|---|\n| Old |\n-->\n\n| Claim |\n|---|\n| One |\n", ["|One|"]),
    ("the last line without a line break", "| Claim |\n|---|\n| One |", ["|One|"]),
    ("directly below a heading", "# Plan\n| Claim |\n|---|\n| One |\n", ["|One|"]),
]

#: headings and labels that announce claims, with the table that holds them: read, and nothing blocks
ANNOUNCED = {
    "a heading": "## Assumptions\n\n" + MD,
    "a heading with fillers": "## 3.1 Our key assumptions\n\n" + MD,
    "an underlined heading": "Assumptions\n-----------\n\n" + MD,
    "a sentence between them": "## Hypotheses\n\nWritten down in July.\n\n" + MD,
    "a sentence after the table": "## Hypotheses\n\n" + MD + "\nWe go through them every month.\n",
    "a deeper heading": "# Assumption log\n\n## Clinic\n\n" + MD,
    "a label": "Assumptions:\n\n" + MD,
    "a bold line": "**Assumptions**\n\n" + MD,
    "two headings, two tables": "## Assumptions\n\n" + MD + "\n## Hypotheses\n\n" + MD.replace("A1", "H1").replace("Texts", "Letters"),
}

#: forms in which claims are announced but not kept in a table
UNREAD = {
    "a list under a heading": "## Assumptions\n\n- Letters help\n- Calls help\n",
    "a numbered list under a heading": "## Hypotheses\n\n1. Letters help\n2. Calls help\n",
    "a list with fields": "## Assumptions\n\n- Letters help\n  - Kill criteria: few reply\n  - Due: 2027-01-31\n",
    "a list under an underlined heading": "Assumptions\n-----------\n\n- Letters help\n",
    "a list under a deeper heading": "## Assumptions\n\n### Technical\n\n- Letters help\n",
    "a list under a label": "Assumptions:\n\n- Letters help\n",
    "a list under a bold label": "**Assumptions:**\n- Letters help\n",
    "a list under a bold line": "**Hypotheses**\n- Letters help\n",
    "sentences under a heading": "## Assumptions\n\nWe assume that letters help.\n",
    "headings that are claims": "## Hypotheses\n\n### H1: Letters help\n\n- **Kill criteria:** few reply\n- **Review date:** 2027-01-31\n",
    "a numbered heading": "### Hypothesis 3: Letters help\n\n- Kill criteria: few reply\n",
    "a labelled line": "Claim: Letters help\nAgainst: few reply\n",
    "a bold label": "**Hypothesis:** Letters help\n\n**Kill criteria:** few reply\n",
    "a label in a list": "- **Assumption:** Letters help\n  - Kill criteria: few reply\n",
    "a label with an id": "Assumption A7: Letters help\nKill criteria: few reply\n",
    "a labelled line in a quotation": "> Claim: Letters help\n> Against: few reply\n",
    "claims on one line": "Assumptions: letters help; calls help\n",
    "another table under the heading": "## Assumptions\n\n| Item | Weight |\n|---|---|\n| Letters | 3 |\n",
    "an HTML table": "<table>\n<tr><th>Claim</th><th>Falsifier</th></tr>\n<tr><td>Letters help</td><td>few</td></tr>\n</table>\n",
}

NOTHING = {
    "no register": "# Hello\n\nworld\n", "only code": "```\n| Claim |\n|---|\n| One |\n```\n",
    "no claim column": "| Name | Value |\n|---|---|\n| a | b |\n", "a header without rows": "| Claim | Due |\n|---|---|\n",
}


def reg(text: str, **kw: Any) -> Any:
    return read(text, "markdown", "x.md", ReadOptions(**kw))


class Tables(Files):
    def test_tables(self) -> None:
        for name, text, want in TABLES:
            with self.subTest(name):
                r = reg(text)
                self.assertEqual(["%s|%s|%s" % (c.id, c.text, c.against) for c in r.claims], want)
                self.assertEqual(r.problems, [])

    def test_lines(self) -> None:
        self.assertEqual([c.line for c in reg("# Log\n\n" + MD + "| A2 | Letters help | few reply | 2027-01-31 | open |\n").claims], [5, 6])

    def test_every_column_arrives(self) -> None:
        c = reg("| No | Claim | Falsifier | Due | Status | Result | Source |\n|---|---|---|---|---|---|---|\n"
                "| 7 | One | x | 2027-01-31 | confirmed | 5 of 6 | log |\n").claims[0]
        self.assertEqual((c.id, c.text, c.against, c.by[0].raw, c.outcome, c.result, len(c.sources)),
                         ("7", "One", "x", "2027-01-31", "for", "5 of 6", 1))

    def test_line_ends_and_suffixes(self) -> None:
        for name in ("a.md", "a.markdown", "a.qmd", "a.txt", "A.MD"):
            for end in ("\n", "\r\n", "\r"):
                with self.subTest(name=name, end=ascii(end)):
                    self.assertEqual(self.run_on(name, MD.replace("\n", end))[0], 0)

    def test_a_row_that_does_not_fit(self) -> None:
        for text, lines in (("| Claim | Against |\n|---|---|\n| a | b | c |\n", [3]), ("| Claim | Against |\n|---|---|\n| a |\n", [3]),
                            ("| Claim | Against |\n|---|---|\n| a | b |\nloose\n", [4])):
            with self.subTest(text):
                self.assertEqual([p.line for p in reg(text + "\n" + MD).problems], lines)

    def test_unknown_columns_are_listed(self) -> None:
        out = self.run_on("x.md", "| Claim | Falsifier | Due | Status | Owner |\n|---|---|---|---|---|\n| a | b c | 2027-01-31 | open | K |\n")[1]
        self.assertIn("not used: Owner", out)

    def test_map_and_where(self) -> None:
        text = ("| Type | What | Falsifier | Due | Status |\n|---|---|---|---|---|\n| Risk | It rains | wet | 2027-01-31 | open |\n"
                "| Assumption | Texts help | few reply | 2027-01-31 | open |\n")
        rc, out, _ = self.run_on("x.md", text, "--map", "claim=What", "--where", "Type=Assumption")
        self.assertEqual(rc, 0, out)
        self.assertIn("1 claim(s)", out)
        self.assertIn("1 row(s) left out by --where", out)


class OnlyTables(Files):
    def test_announced_and_kept_in_a_table(self) -> None:
        for name, text in ANNOUNCED.items():
            with self.subTest(name):
                rc, out, _ = self.run_on("x.md", text)
                self.assertEqual(rc, 0, out)

    def test_announced_and_not_in_a_table(self) -> None:
        """Alone in the file: unknown, and the hint says what to do."""
        for name, text in UNREAD.items():
            with self.subTest(name):
                result = self.run_on("x.md", text)
                self.assert_not_read(result, name)
                self.assertRegex(result[1] + result[2], "(?i)table")
                self.assertRegex(result[1] + result[2], "(?i)csv")

    def test_the_words_that_announce_claims(self) -> None:
        for title in ("Assumptions", "ASSUMPTIONS", "Assumptions ##", "**Assumptions**", "Assumptions:", "Hypotheses", "Hypothesis", "Claims", "Bets",
                      "Predictions", "Forecasts", "Beliefs", "Our key assumptions", "Assumption log", "Hypotheses (v2)", "2.1 List of assumptions"):
            with self.subTest(title):
                self.assert_not_read(self.run_on("x.md", MD + "\n## " + title + "\n\n- Letters help\n"), title)

    def test_a_heading_that_mentions_claims(self) -> None:
        """A list below it is reported as unread; a sentence is not."""
        for title in ("Assumptions and risks", "Product assumptions", "Assumptions for next year"):
            with self.subTest(title):
                self.assert_not_read(self.run_on("x.md", MD + "\n## " + title + "\n\n- Letters help\n"), title)
                self.assertEqual(self.run_on("x.md", MD + "\n## " + title + "\n\nWe meet on Mondays.\n")[0], 0)

    def test_announced_beside_a_healthy_table(self) -> None:
        """A table elsewhere in the file does not excuse claims that nobody read, whichever comes first."""
        for name, text in UNREAD.items():
            for both in (MD + "\n" + text, text + "\n## Log\n\n" + MD):
                with self.subTest(name, text=both):
                    self.assert_not_read(self.run_on("x.md", both), name)

    def test_nothing_that_could_be_a_register(self) -> None:
        for name, text in NOTHING.items():
            with self.subTest(name):
                self.assertRaises(InputError, reg, text)
                self.assert_not_read(self.run_on("x.md", text), name)

    def test_no_claims_come_out_of_the_dropped_forms(self) -> None:
        for name, text in UNREAD.items():
            with self.subTest(name):
                d = self.report("x.md", MD + "\n" + text)
                self.assertEqual(d["summary"]["claims"], 1)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
