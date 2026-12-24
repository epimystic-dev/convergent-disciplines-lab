"""CSV and TSV: which row is the header, which column holds the claims, and what happens to every other row."""

from __future__ import annotations

import unittest
from typing import Any

from countercheck import InputError, ReadOptions, read
from tests.support import CSV, Files

H = "ID,Assumption,Kill criteria,Due date,Status,Result\n"
RAID = "Type,What,Status,Due date\nRisk,It rains,open,2027-01-01\nAssumption,Texts help,open,2027-01-31\n"


def reg(text: str, fmt: str = "csv", **kw: Any) -> Any:
    return read(text, fmt, "x.csv", ReadOptions(**kw))


class ReadCsv(Files):
    def refused(self, text: str, part: str, **kw: Any) -> None:
        with self.assertRaises(InputError) as caught:
            reg(text, **kw)
        self.assertIn(part, str(caught.exception))
        self.assertIsInstance(caught.exception, ValueError)

    def test_fallback_names(self) -> None:
        """'Text' or 'Description' is a claim only in a table whose other columns are those of a register."""
        for head, ok in (("Text,Findings", False), ("Text,Read,Notes", False), ("ID,Description,Owner", False),
                         ("ID,Severity,Shape", False), ("ID,Description,Status,Due date", True), ("Text,Falsifier", True),
                         ("Statement,Success criteria", True), ("Position presupposed,Testable", True), ("Description,Assumption", True)):
            text = head + "\n" + ",".join("abcd"[:head.count(",") + 1]) + "\n"
            with self.subTest(head):
                if ok:
                    self.assertEqual(len(reg(text).claims), 1)
                else:
                    self.refused(text, "no column of claims found")

    def test_a_better_name_wins_over_a_fallback_name(self) -> None:
        self.assertEqual(reg("Description,Assumption,Falsifier\na,b,c\n").claims[0].text, "b")

    def test_separators(self) -> None:
        for sep in (",", ";", "\t"):
            with self.subTest(ascii(sep)):
                self.assertEqual([(c.id, c.text, c.outcome) for c in reg((H + "A1,x,few,2027-01-01,open,\n").replace(",", sep)).claims], [("A1", "x", "none")])
        self.assertEqual(reg(H.replace(",", ";") + "A1;x, if y;z;2027-01-01;open;\n").claims[0].text, "x, if y")
        self.assertEqual(reg(H.replace(",", "\t") + "A1\tx\ty\t2027-01-01\topen\t\n", "tsv").claims[0].text, "x")

    def test_title_rows_above_the_header(self) -> None:
        r = reg("Assumption log\nProject:,Bookings\n\n" + H + "A1,x,few,2027-01-01,open,\n")
        self.assertEqual((len(r.claims), r.claims[0].line, r.passed_over), (1, 5, ["2 row(s) above the header"]))

    def test_no_header(self) -> None:
        self.refused("Name,Value\na,b\n", "no column of claims found (first full row: Name, Value)")
        self.refused(H, "holds no claims")
        self.refused("Claim,Hypothesis\na,b\n", "several columns could hold the claims")
        self.refused("x,y\n" * 25 + H + "A1,x,few,2027-01-01,open,\n", "no column of claims found")

    def test_two_claim_columns_and_a_choice(self) -> None:
        self.assertEqual(reg("Claim,Hypothesis\na,b\n", columns={"Hypothesis": "claim"}).claims[0].text, "b")

    def test_a_log_of_several_types(self) -> None:
        """The word 'Assumption' in a column 'Type' is data, not a header."""
        self.refused(RAID, "no column of claims found")
        r = reg(RAID, columns={"What": "claim"}, where=(("Type", "assumption"),))
        self.assertEqual(([c.text for c in r.claims], r.passed_over), (["Texts help"], ["1 row(s) left out by --where"]))

    def test_names_that_do_not_occur(self) -> None:
        what = {"What": "claim"}
        self.refused(RAID, "no column named 'Nope'", columns={"What": "claim", "Nope": "note"})
        self.refused(RAID, "no column named 'Kind'", columns=what, where=(("Kind", "x"),))
        self.refused(RAID, "left every row out", columns=what, where=(("Type", "issue"),))

    def test_rows(self) -> None:
        r = reg(H + "A1,x,few,2027-01-01,open,,,,\n"              # 2: extra empty cells are fine
                "\n,,,,,\n"                                     # 3, 4: empty
                "Phase two,,,,,\n"                              # 5: a title
                "A2,x,y\n"                                      # 6: too few
                "A3,x,few,2027-01-01,open,a,b\n"                  # 7: too many
                ",,y,,open,\n"                                  # 8: no claim
                "\"A4\",\"two\nlines\",few,2027-01-01,open,\n"    # 9: a line break inside a cell
                "A5,\"a \"\"quoted\"\" word\",few,,open,\n")
        self.assertEqual([(c.id, c.text, c.line) for c in r.claims], [("A1", "x", 2), ("A4", "two lines", 9), ("A5", 'a "quoted" word', 11)])
        self.assertEqual([p.line for p in r.problems], [6, 7, 8])
        self.assertEqual(r.passed_over, ["1 row(s) with one filled cell and no claim (line 5)"])

    def test_broken_csv(self) -> None:
        self.refused(H + '"a"b,c,d,e,f,g\n', "not valid CSV at line 2")
        self.refused(H + "A1," + "x" * 140000 + ",,,,\n", "not valid CSV")
        self.refused(H + 'A1,"never closed,y,2027-01-01,open,\n', "not valid CSV")

    def test_several_columns_with_one_role(self) -> None:
        """Texts are joined; of the dates of writing the earliest counts, and every due date has to be kept."""
        c = reg("Claim,Falsifier,Kill criteria,Due,Deadline,Date raised,Date added,Notes,Comments\n"
                "x,a sign,b sign,2027-01-31,2027-03-31,2026-05-01,2026-04-01,n,m\n").claims[0]
        self.assertEqual((c.against, [w.raw for w in c.by]), ("a sign; b sign", ["2027-01-31", "2027-03-31"]))
        text = ("Claim,Falsifier,Date raised,Date added,Date checked,Status,Result\nTexts help,8 percent,%s,2026-10-05,2026-10-03,confirmed,6 percent\n")
        self.assertEqual(self.run_on("a.csv", text % "2026-10-01")[0], 0)
        self.assertIn("CTR-008", self.run_on("a.csv", text % "2026-10-04")[1])

    def test_where_ignores_case_but_not_the_value(self) -> None:
        text = "Type," + CSV.replace("\n", "\nAssumption,", 1) + "Risk,B1,It rains,wet,2027-01-31,open\n"
        rc, out, _ = self.run_on("x.csv", text, "--where", "type=ASSUMPTION")
        self.assertEqual((rc, "1 claim(s)" in out, "1 row(s) left out" in out), (0, True, True), out)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
