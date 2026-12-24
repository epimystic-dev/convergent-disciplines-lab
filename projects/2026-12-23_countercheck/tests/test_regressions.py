"""Lists that once got the wrong answer: a gap called healthy, or an alarm about an honest list. Each stands as it was reported."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time
import unittest
from datetime import date
from typing import List, Sequence

from countercheck import InputError, Options, read, scan_paths, scan_register
from countercheck.scan import NEEDS_BEFORE
from tests.support import ALL_IDS, AT, CSV, MD, RECORD, TODAY, Files, run_main


def ids(text: str, fmt: str = "csv", old: str = "") -> List[str]:
    """The rules that report something, one entry for each finding."""
    opts = Options(today=TODAY)
    return sorted(f.rule_id for f in scan_register(read(text, fmt, "new"), opts, read(old, fmt, "old", earlier=True) if old else None)[0])


def lines(head: str, *rows: str) -> str:
    return "\n".join((head,) + rows) + "\n"


class Lists(unittest.TestCase):
    """(name, header, rows, the findings)"""

    H = "ID,Hypothesis,Kill criteria,Due date,Status,Result,Decision"
    #: a cell about what was done next is never read; beside a failed check any text in it is an answer
    ACTIONS = [
        ("a revised form", "H1,Shorter form raises completion,,2026-09-30,In progress,,Revised form sent to the clinics", ["CTR-001", "CTR-004"]),
        ("a changed form", "H1,Shorter form raises completion,,2026-09-30,In progress,,Changed the form and waiting for traffic", ["CTR-001", "CTR-004"]),
        ("a drop by", "H1,Shorter form raises completion,,,open,,Drop by the clinics and ask ten patients", ["CTR-001", "CTR-003"]),
        ("one word against an open status", "H1,Shorter form raises completion,,,open,,Revised.", ["CTR-001", "CTR-003"]),
        ("a status that only says reworded", "H1,Shorter form raises completion,,2026-03-01,Revised,,", ["CTR-001", "CTR-004"]),
        ("a test that ended", "H1,Shorter form raises completion,below 5 points,2026-03-01,Stopped,,", ["CTR-005"]),
        ("scaled back", "H1,Evening sessions help,under 50 more,2026-09-30,Failed,11 more,Scaled back to the old timetable", []),
        ("held a meeting", "H1,Evening sessions help,under 50 more,2026-09-30,Failed,11 more,Held a meeting and ended the letter", []),
        ("keep the old form", "H1,Short forms help,under 5 points,2026-09-30,Failed,0.4 points,Keep the old form", []),
        ("dropped the claim", "H1,Short forms help,under 5 points,2026-09-30,Failed,0.4 points,Dropped the claim", []),
        ("as planned", "H1,Texts help,8 percent,2026-09-30,Failed,8.4 percent,Proceed as planned", []),
        ("nothing at all", "H1,Texts help,8 percent,2026-09-30,Failed,8.4 percent,", ["CTR-010"]),
        ("no follow up", "H1,Patients book online,fewer than 30 of 100,2026-09-30,confirmed,41 of 100 booked,No", []),
        ("action taken", "H1,Patients book online,fewer than 30 of 100,2027-01-31,open,,Yes", []),
    ]

    def test_actions(self) -> None:
        for name, row, want in self.ACTIONS:
            with self.subTest(name):
                self.assertEqual(ids(lines(self.H, row)), want)

    #: in a result, 'Lost 3 of 120 people' says what was counted and not how the claim fared
    RESULTS = [
        ("confirmed", "Lost 3 of 120 participants", []), ("confirmed", "Failed in 2 of 5000 payments", []),
        ("confirmed", "Missed 12 of 400 visits (3 percent)", []), ("confirmed", "No 500 errors in 30 days", []),
        ("confirmed", "Flat in week 1 and +14% over the month", []), ("confirmed", "No. of broken parts: 2 of 100", []),
        ("closed", "Passed 6 of 10 checks", ["CTR-005"]), ("closed", "Won 2 of 10", ["CTR-005"]),
        ("", "Correct in 43% of cases", ["CTR-005"]),
        # figures are not compared, so a miss beside its mark is never healthy
        ("", "1.8% of 640 opened it", ["CTR-005"]), ("closed", "see report 14", ["CTR-005"]), ("", "talk to Kim in week 3", ["CTR-005"]),
        # a letter that nobody can see, and one that looks like another
        ("in use", "Fai\u00adled: 3 of 10", ["CTR-009"]), ("in use", "F\u0430iled: 3 of 10", ["CTR-005"]),
        ("confirmed", "\u200b", ["CTR-005"]), ("confirmed", "\u2705", []),
    ]

    def test_results(self) -> None:
        for status, result, want in self.RESULTS:
            with self.subTest(status=status, result=ascii(result)):
                row = "H1,Few people drop out,more than 10 of 100 drop out,2026-10-31,%s,%s," % (status, result)
                self.assertEqual(ids(lines(self.H, row)), want)

    def test_an_invisible_decision(self) -> None:
        self.assertEqual(ids(lines(self.H, "H1,Texts help,8 percent,2026-09-30,Failed,9 percent,\u200b")), ["CTR-010"])

    #: header, row, findings
    DATES = [
        ("ID,Assumption,Wrong if,Status,Result,Last reviewed,Review date", "A1,Parking is enough,full on 5 days,Validated,full on 2 days,2025-06-02,2026-06-02",
         []),
        ("ID,Assumption,Wrong if,Status,Result,Last reviewed,Next review", "A1,Parking is enough,full on 5 days,Validated,full on 2 days,2025-06-02,2026-06-02",
         ["CTR-004"]),
        ("ID,Assumption,Wrong if,Status,Result,Date closed,Due date", "A1,Parking is enough,full on 5 days,Validated,full on 2 days,2026-10-12,2026-10-31", []),
        ("ID,Assumption,Wrong if,Last checked,Status,Result,Decision,Review date",
         "A1,Texts help,8 percent,2025-06-01,failed,8.4 percent,Keep: the summer was unusual and the sample small,2025-12-01", []),
        # an early check meets its due date for good, and the next check has a date of its own
        ("ID,Assumption,Wrong if,Due date,Date checked,Status,Result,Decision,Next check",
         "A1,Users book online,fewer than 50 of 100,2026-10-15,2026-10-12,In use,failed: 41 of 100,keep: one clinic was closed that week,2027-01-20", []),
        ("ID,Assumption,Wrong if,Due date,Date checked,Status", "A1,Users book online,fewer than 50 of 100,2026-10-15,2026-10-12,In use", []),
        ("ID,Assumption,Wrong if,Date checked,Next review,Status,Result,Decision",
         "A1,Users book online,fewer than 50 of 100,2026-05-01,2026-11-01,dropped,failed: 41 of 100,Dropped in May", []),
        ("ID,Assumption,Wrong if,Date checked,Next review,Status,Result,Decision",
         "A1,Users book online,fewer than 50 of 100,2026-05-01,2026-11-01,failed,failed: 41 of 100,Dropped in May", ["CTR-004"]),      # the status does not say so
        ("ID,Assumption,Wrong if,Date checked,Next review,Status,Result,Decision",
         "A1,Users book online,fewer than 50 of 100,2026-05-01,2026-11-01,rejected,41 of 100,Dropped in May", []),      # what the hint proposes
        ("ID,Assumption,Wrong if,Date raised,Due date,Date checked,Status", "A1,x,above 5,2026-06-01,2026-10-15,2026-05-01,Open", ["CTR-004"]),
        ("ID,Assumption,Wrong if,Date checked,Status,Result,Due date", "A1,Texts help,8 percent,2026-10-12,failed,8.4 percent,2026-10-31", ["CTR-010"]),
        ("ID,Assumption,Wrong if,Review date,End date,Status", "A1,Volunteers come,three empty shifts,2026-08-31,2028-12-31,Open", ["CTR-004"]),
        ("ID,Assumption,Wrong if,Last reviewed,Completed on,Review date,Status", "A1,Volunteers come,three empty shifts,2026-01-05,2027-05-01,2026-08-31,Open", ["CTR-015"]),
        # what stands under 'Evidence' may be the reason for the claim
        ("ID,Assumption,Wrong if,Review date,Status,Evidence", "A1,Most have a phone,fewer than 70%,2026-06-30,Active,2023 survey: 81% of 400", ["CTR-004"]),
        ("ID,Assumption,Wrong if,Review date,Status,Evidence", "A1,Most have a phone,fewer than 70%,2026-06-30,Assumed,2023 survey: 81% of 400", ["CTR-004"]),
        ("ID,Assumption,Wrong if,Review date,Evidence", "A1,Most have a phone,fewer than 70%,2026-06-30,2023 survey: 81% of 400", ["CTR-004"]),
        ("ID,Assumption,Wrong if,Review date,Status,Evidence", "A1,Most have a phone,fewer than 70%,2027-06-30,Active,2023 survey: 81% of 400", []),
        ("ID,Assumption,Wrong if,Source,Status", "A1,The council pays,council announces a cut,Project charter,Open", ["CTR-003"]),
        ("ID,Assumption,Kill criteria,Date raised,Due date,Status", "1,Demand holds,under 200 visits,02-Mar-26,31-Jan-27,Open", []),
        ("ID,Assumption,Kill criteria,End date,Status", "1,Demand holds,under 200 visits,2026-10-01 - 2027-01-31,Open", []),
        ("ID,Assumption,Kill criteria,By when,Status", "1,Demand holds,under 200 visits,5000 visitors,Open", ["CTR-003"]),
    ]

    def test_dates(self) -> None:
        for head, row, want in self.DATES:
            with self.subTest(row):
                self.assertEqual(ids(lines(head, row)), want)

    def test_an_overdue_basis_is_counted_as_overdue(self) -> None:
        text = lines("ID,Assumption,Wrong if,Review date,Status,Evidence", "A1,Most have a phone,fewer than 70%,2026-06-30,Active,2023 survey: 81% of 400")
        self.assertEqual(scan_register(read(text, "csv", "x"), Options(today=TODAY))[1].states["overdue"], 1)

    def test_resolved_predictions(self) -> None:
        """'Yes' and 'No' are all that can come back, so that nothing is asked row by row."""
        self.assertEqual(ids(lines("Prediction,Confidence,Resolves,Outcome", "The bridge opens before July,80%,2026-07-01,Yes",
                                   "Inflation is above 3% in June,40%,2026-07-20,No", "At least 3 clinics join,70%,2026-12-15,Yes")), ["CTR-001"])
        self.assertEqual(ids('[{"prediction":"Rain in May","resolution_criteria":"1 mm","status":"resolved","outcome":"no"}]', "json"), [])
        self.assertEqual(ids("Assumption,Wrong if,Result\nUsers want it,few do,Yes\n"), ["CTR-005"])

    def test_a_mark_inside_the_claim(self) -> None:
        text = "Hypothesis,Due,Status\n\"We believe texts help. %s when fewer than 5% miss a visit.\",2027-01-31,open\n"
        for know in ("We will know we are right", "We'll know this is true"):
            with self.subTest(know):
                self.assertEqual(ids(text.replace("%s", know)), [])
        self.assertEqual(ids(text.replace("%s", "We hope")), ["CTR-001"])

    def test_numbered_sources(self) -> None:
        for sources in ("Interview #1; Interview #2", "Ticket #12; Ticket #15"):
            self.assertEqual(ids("Claim,Wrong if,Status,Result,Source\nIt is easy,under 5,confirmed,8 of 10,%s\n" % sources), [])


class NothingIsIgnoredQuietly(Files):
    """A verdict in a place that is not read as one makes the file unknown, and the hint names the option that settles it."""

    H = "ID,Hypothesis,Kill criteria,Due date,Status,%s"
    ROW = "H1,Users open chat,under 5%%,2027-01-31,%s,\"%s\""

    def one(self, column: str, status: str, cell: str, *args: str) -> str:
        return self.run_on("a.csv", lines(self.H % column, self.ROW % (status, cell)), *args)[1]

    def test_columns_that_are_known_by_a_part_of_their_name(self) -> None:
        for column in ("Test result", "Latest result", "Final result", "Test outcome", "Outcome of test"):
            with self.subTest(column):
                self.assertIn("CTR-009", self.one(column, "in use", "failed: 1.8%"))

    def test_a_verdict_in_an_unknown_column(self) -> None:
        for column, status, cell in (("Latest look", "in use", "failed: 1.8%"), ("Latest look", "open", "Failed in October"), ("Latest look", "open", "**REFUTED**"),
                                     ("Latest look", "", "failed, 2 of 100"), ("Latest look", "open", "failed 2 of 100"),
                                     ("Latest look", "open", "confirmed"), ("Latest look", "confirmed", "not supported"), ("Test", "in use", "failed: 1.8%"), ("Source", "in use", "failed, see report 3"),
                                     ("Last check", "in use", "failed: 2026-08-01")):
            with self.subTest(column=column, status=status, cell=ascii(cell)):
                out = self.one(column, status, cell)
                self.assertIn("CTR-000 line 2", out)
                self.assertIn('--map "result=%s"' % column, out)
                self.assertNotIn("CTR-000", self.one(column, status, cell, "--map", "result=" + column))
                self.assertNotIn("CTR-000", self.one(column, status, cell, "--map", "note=" + column))

    def test_what_is_no_verdict_there(self) -> None:
        for column, status, cell in (("In scope", "open", "yes"), ("Region", "open", "mixed"), ("Kind", "open", "pass/fail test"), ("Background", "open", "The old form failed"),
                                     ("Latest look", "dropped", "failed"), ("Latest look", "confirmed", "confirmed"), ("Latest look", "open", "failed?"),
                                     ("Metric", "open", "Failed payments per week"), ("Failed", "open", "no")):
            with self.subTest(column=column, cell=cell):
                self.assertNotIn("CTR-000", self.one(column, status, cell))

    def test_a_column_named_after_a_verdict(self) -> None:
        for column, cell, state in (("Failed?", "yes", "against"), ("Failed?", "no", ""), ("Kill criteria met?", "Yes", "against"), ("Kill criteria met?", "no", ""),
                                    ("Success criteria met", "no", "against"), ("Hypothesis supported?", "No", "against"), ("Hypothesis supported?", "Yes", "on paper"),
                                    ("Validated?", "no", ""), ("Works?", "no", "against")):
            with self.subTest(column=column, cell=cell):
                out = self.one(column, "open", cell)
                self.assertIn({"against": "1 came out against", "on paper": "1 confirmed on paper only", "": "1 waiting"}[state], out)

    def test_a_column_without_a_name(self) -> None:
        self.assertRegex(self.one("", "in use", "failed"), "CTR-000 line 2: a column without a name .*'failed'")

    def test_a_failure_in_a_result_is_not_hidden_by_an_open_status(self) -> None:
        for column, status, cell in (("Result", "open", "Failed in 3 of 5 clinics"), ("Evidence", "in use", "Failed in the spring trial")):
            self.assertIn("1 came out against", self.one(column, status, cell))
        for cell in ("41 of 100", "2 of 100 (failed)", "3 of 20 interviews done"):
            for status in ("open", "in progress", "in use", "dropped", "closed", ""):
                out = self.one("Result", status, cell)
                if status == "dropped" or status in ("open", "in progress") and "failed" not in cell:       # for a person to read
                    self.assertIn('marked "%s" beside the result "%s"' % (status, cell), out)
                else:
                    self.assertIn("CTR-005", out)
            self.assertNotIn("CTR-005", self.one("Result", "confirmed", cell))

    def test_the_older_version_too(self) -> None:
        old = self.write("old.csv", lines(self.H % "Latest look", self.ROW % ("in use", "failed")))
        self.assertIn("CTR-000 line 2", self.run_on("a.csv", lines(self.H % "Owner", self.ROW % ("in use", "Kim")), "--before", old)[1])

    def test_no_column_of_claims(self) -> None:
        """The refusal gives the two options that turn a log of several kinds into a list of claims."""
        text = lines("ID,Type,Description,Status", "R1,Risk,Supplier may slip,Open", "A1,Assumption,Export format stays,Open", "I1,Issue,Data incomplete,Closed")
        markdown = "| Type | Description | Status |\n|---|---|---|\n| Risk | It rains | Open |\n| Assumption | It stays | Open |\n"
        for name, data in (("a.csv", text), ("a.md", markdown), ("a.json", [{"type": "Risk", "description": "x"}, {"type": "Assumption", "description": "y"}])):
            with self.subTest(name):
                out = self.run_on(name, data)[1]
                key = "type" if name == "a.json" else "Type"
                self.assertIn('--where "%s=Assumption"' % key, out)
                self.assertIn('--map "claim=%s"' % ("description" if name == "a.json" else "Description"), out)
        out = self.run_on("a.csv", text, "--map", "claim=Description", "--where", "Type=Assumption")[1]
        self.assertIn("1 claim(s)", out)
        self.assertIn('--where "COLUMN=VALUE"', self.run_on("a.csv", "ID,Description\n1,x\n")[1])


class Decisions(Files):
    """No sentence is read. Text beside a failed check is an answer, and the report shows it to a person."""

    H = "ID,Hypothesis,Kill criteria,Status,Result,Decision,Notes"

    def test_text_is_an_answer_and_is_shown(self) -> None:
        for said in ("Dropped in May", "Changed to letters", "Stopped the rollout", "Replaced by A2", "No decision yet", "Ship anyway", "Continue", "Kept because the hall was closed", "No"):
            for cells in ('"%s",', ',"%s"'):
                for status in ("Failed", "Unclear"):
                    with self.subTest(said=said, cells=cells, status=status):
                        rc, out, _ = self.run_on("a.csv", lines(self.H, "H1,Sessions help,under 50 more,%s,11 more,%s" % (status, cells % said)))
                        self.assertEqual((rc, "verdict: healthy" in out), (0, True), out)
                        self.assertRegex(out, 'for you to read .*\n    line 2 \\(H1\\): .*"11 more".*"%s"' % said)

    def test_no_text_is_no_answer(self) -> None:
        for cells in (",", "-,n/a", "TBC,", ",\u200b"):
            with self.subTest(ascii(cells)):
                self.assertEqual(ids(lines(self.H, "H1,Sessions help,under 50 more,Failed,11 more," + cells)), ["CTR-010"])
                self.assertEqual(ids(lines(self.H, "H1,Sessions help,under 50 more,In use,failed: 11 more," + cells)), ["CTR-009"])

    def test_a_status_that_gives_the_claim_up_needs_no_other_answer(self) -> None:
        for status in ("Dropped", "Dropped in May", "Rejected", "Retired: too few came", "Revised"):
            self.assertEqual(ids(lines(self.H, "H1,Sessions help,under 50 more,%s,failed: 11 more,," % status)), [], status)

    def test_a_remark_behind_the_status_word_is_text_too(self) -> None:
        self.assertEqual(ids(lines(self.H, "H1,Sessions help,under 50 more,In use: the hall was closed,failed: 11 more,,")), [])
        self.assertEqual(ids(lines(self.H, "H1,Sessions help,under 50 more,In progress: 3 sites so far,,,").replace("Notes", "Due").replace(",,,", ",,,2027-03-01")), [])


class TwoVersions(unittest.TestCase):
    H = "ID,Assumption,Kill criteria,Status,Result,Decision,Notes"

    def both(self, old: Sequence[str], new: Sequence[str]) -> List[str]:
        return [i for i in ids(lines(self.H, *new), old=lines(self.H, *old)) if i in NEEDS_BEFORE + ("CTR-015",)]

    LEAFLET = "A1,Leaflets bring members,fewer than %s per 1000,%s,%s,%s,%s"

    def test_honest_changes(self) -> None:
        north, south = "A1,Parking is enough,full on 5 days,Confirmed,full on 1 day,,", "A2,Parking is enough,full on 8 days,Failed,full on 9 days,dropped,"
        blue, photo = "E1,The blue button helps,no difference,confirmed,5 percent,ship,", "E3,Large photos help,no difference,confirmed,5 percent,ship,"
        failed = self.LEAFLET % ("10", "Failed", "3 per 1000", "Try a new design and test again in November", "")
        for name, old, new in (
            ("sorted, with equal wordings", [north, south], [south, north]),
            ("sorted, without numbers", [north[2:], south[2:]], [south[2:], north[2:]]),
            ("one archived, another added", [blue], [photo + "E1 was archived"]),
            ("a retest", [failed], [self.LEAFLET % ("10", "Confirmed", "14 per 1000", "Print more", "")]),
            ("another way to write a number", ['A1,x,"more than 1,000 leave",confirmed,2,,'], ["A1,x,more than 1000 leave,confirmed,2,,"]),
            ("another sign", ["A1,x,calls >= 5,confirmed,2,,"], ["A1,x,calls \u22655,confirmed,2,,"]),
            ("a new note", ["A1,x,calls above 5,confirmed,2,,"], ["A1,x,the calls above 5,confirmed,2,,Spelling and wording fixed"]),
        ):
            with self.subTest(name):
                self.assertEqual(self.both(old, new), [])

    def test_an_unknown_word_in_the_earlier_version(self) -> None:
        """The change of the status is shown, whatever the old word meant."""
        kept, busted = "A1,Patients book,fewer than 30,confirmed,41,keep,", "A8,Texts help,8 percent,%s,8.4 percent,,"
        self.assertEqual(self.both([kept, busted % "busted"], [kept]), ["CTR-013"])
        self.assertEqual(self.both([busted % "busted"], [busted % "confirmed"]), [])

    def test_every_changed_term_is_named(self) -> None:
        old, new = "A1,All book,fewer than 50,confirmed,41,,", "A1,Those under 60 book,fewer than 30,confirmed,41,,"
        found = scan_register(read(lines(self.H, new), "csv", "n"), Options(today=TODAY), read(lines(self.H, old), "csv", "o"))[0]
        self.assertEqual([f.rule_id for f in found], ["CTR-012"])
        for part in ('"All book"', '"Those under 60 book"', '"fewer than 50"', '"fewer than 30"'):
            self.assertIn(part, found[0].message)

    def test_the_first_of_two_dates_was_moved(self) -> None:
        head = "ID,Claim,Wrong if,Review date,End date,Status"
        self.assertEqual(ids(lines(head, "A1,x,above 5,2027-02-28,2028-12-31,open"), old=lines(head, "A1,x,above 5,2026-08-31,2028-12-31,open")), ["CTR-014"])


class Json(Files):
    BASE = {"claim": "People read it", "against": "fewer than 5 of 10 do", "by": "2027-01", "status": "in use"}

    def test_a_known_key_with_a_shape_that_is_not_read(self) -> None:
        for extra in ({"status": [{"name": "Failed"}]}, {"result": [{"verdict": "failed"}]}, {"decision": [{"text": "keep"}]}, {"source": {"writer": "x"}},
                      {"result": [{"date": "soon", "verdict": "failed"}]}, {"result": ["failed", {"date": "2026-08-01", "verdict": "passed"}]}):
            with self.subTest(ascii(extra)):
                self.assert_not_read(self.run_on("a.json", [dict(self.BASE, **extra)]))

    def test_a_result_inside_an_object_or_a_list_of_checks(self) -> None:
        """Whatever the shape, the failure is read. The first two were healthy because the date hid the verdict beside it."""
        for extra in ({"result": {"date": "2026-08-01", "summary": "Failed: 2 of 10"}}, {"result": {"verdict": "failed", "date": "2026-01-01"}},
                      {"result": {"passed": False}}, {"passed": False}, {"failed": True}, {"result": {"refuted": "yes"}}, {"result": {"note": "Failed: 2 of 10", "n": 10}}, {"latest_check": {"result": "failed: 1"}},
                      {"test": {"result": "failed: 1"}}, {"fields": {"status": {"name": "Failed", "id": "4"}}}, {"test_result": "failed: 1"},
                      {"checks": [{"date": "2026-10-01", "result": "failed: 14 of 60"}]}, {"result": [{"date": "2026-08-01", "verdict": "failed"}]},
                      {"runs": [{"when": "2026-08", "outcome": {"verdict": "failed"}}]}):
            with self.subTest(ascii(extra)):
                self.assertIn("CTR-009", self.run_on("a.json", [dict(self.BASE, **extra)])[1])

    def test_a_verdict_in_any_other_shape(self) -> None:
        for extra in ({"history": [{"status": "failed"}]}, {"checks": [{"date": "2026-10-01", "result": "ok"}, {"result": "failed"}]}, {"tags": ["failed"]},
                      {"log": [{"date": "2026-10-01", "text": "Failed: 2 of 10"}]}, {"last_look": {"deep": {"words": "refuted"}}},
                      {"runs": [{"n": 1, "failed": True}]}, {"runs": [{"n": 1, "passed": False}]}, {"runs": [{"n": 1, "result": "lost"}]}):
            with self.subTest(ascii(extra)):
                self.assert_not_read(self.run_on("a.json", [dict(self.BASE, **extra)]))
        self.assertEqual(self.run_on("a.json", [dict(self.BASE, history=[{"status": "failed"}])], "--map", "note=history")[0], 0)

    def test_the_latest_check_counts(self) -> None:
        def out(*checks: dict, **more: object) -> str:
            return self.run_on("a.json", [dict(self.BASE, checks=list(checks), **more)])[1]
        failed, passed = {"date": "2026-03-01", "result": "failed: 2 of 10"}, {"date": "2026-10-01", "result": "confirmed: 7 of 10"}
        for checks in ((failed, passed), (passed, failed)):
            self.assertIn("1 came out for", out(*checks))
        self.assertIn("checked = checks.date", out(failed, passed))
        self.assertIn("1 came out against", out(failed, dict(passed, date="2026-01-01")))
        self.assertIn("CTR-009", out(dict(failed, date="2026-10"), passed))                  # which came last cannot be told
        self.assertIn("CTR-000", out(dict(failed, date="03/04/2026"), dict(passed, date="04/05/2026")))
        self.assertIn("no reason is given\n", out(failed, {"date": "2027-05-01", "result": ""}))      # the next check is planned
        self.assertIn("CTR-004", out(passed, {"date": "2026-11-01", "result": None}))

    def test_a_list_beside_the_claims(self) -> None:
        data = {"assumptions": [dict(self.BASE, id="A1")], "results": [{"for": "A1", "said": "failed"}]}
        self.assert_not_read(self.run_on("a.json", data))
        self.assertEqual(self.run_on("a.json", dict(data, results=[{"for": "A2", "said": "failed"}]))[0], 0)

    def test_it_spoils_only_its_own_record(self) -> None:
        d = self.report("a.json", [dict(self.BASE, result=[{"x": 1}]), dict(self.BASE, claim="People pay", result="Failed: 1 of 10")])
        self.assertEqual([(f["rule_id"], f["line"]) for f in d["findings"]], [("CTR-000", 1), ("CTR-009", 2)])

    def test_a_file_with_a_description(self) -> None:
        inner = {"id": "A1", "statement": "Patients book online", "falsifier": "", "status": "in use", "result": "failed: 2 of 9"}
        head = {"description": "Assumptions behind online booking", "created": "2026-01-05", "status": "archived"}
        for key in ("entries", "assumptions"):
            with self.subTest(key):
                d = self.report("a.json", dict(head, **{key: [inner]}))
                self.assertEqual((d["summary"]["claims"], "CTR-009" in [f["rule_id"] for f in d["findings"]]), (1, True))
        self.assertEqual(self.report("a.json", {"description": "Texts help", "falsifier": "8 percent", "due": "2027-01-31"})["summary"]["verdict"], "healthy")

    def test_a_nested_list_under_another_name_for_the_claim(self) -> None:
        self.assert_not_read(self.run_on("a.json", [dict(RECORD, more=[{"statement": "Letters help", "status": "failed", "decision": "keep"}])]))


#: beside a table that was read: name, text
UNREAD = {
    "a list under the table": "## Assumptions\n\n" + MD + "\n- Letters help\n- Calls help\n",
    "a list in another part": "## Hypotheses\n\n### Search\n\n" + MD + "\n### Checkout\n\n- Letters help\n",
    "riskiest": MD + "\n## Riskiest assumptions\n\n1. Letters help\n",
    "beliefs about": MD + "\n## Our beliefs about users\n\n- Letters help\n",
    "what we assume": MD + "\n## What we assume\n\n- Letters help\n",
    "a label with more words": "Assumptions about users:\n\n- Letters help\n\n## Assumptions log\n\n" + MD,
    "a second table with a failure": MD + "\n| No | Outcome |\n|---|---|\n| A1 | failed: 9 percent |\n",
    "another table under such a heading": MD + "\n## Business assumptions\n\n| Item | Weight |\n|---|---|\n| Letters help | 3 |\n",
    "a row that is too short": MD + "| A2 | Letters help | few reply | 2027-01-31 |\n",
}


class Markdown(Files):
    def test_what_was_not_read(self) -> None:
        for name, text in UNREAD.items():
            with self.subTest(name):
                self.assert_not_read(self.run_on("a.md", text), name)

    def test_the_title_of_a_page_does_not_claim_every_list(self) -> None:
        rc, out, _ = self.run_on("a.md", "# Assumption log\n\n" + MD + "\n## How to use it\n\n- add a row\n")
        self.assertEqual((rc, "passed over: the list under 'How to use it'" in out), (0, True), out)

    def test_code_within_a_line_opens_no_fence(self) -> None:
        text = MD + "\n```make plan``` builds this page.\n\n" + MD.replace("A1", "A2").replace("Texts", "Letters") + "\n```bash\nls\n```\n"
        self.assertIn("2 claim(s)", self.run_on("a.md", text)[1])

    def test_two_tables_may_be_numbered_alike(self) -> None:
        self.assertEqual(self.run_on("a.md", MD + "\n" + MD.replace("Texts", "Letters"))[0], 0)
        self.assertIn("CTR-015", self.run_on("a.md", MD + "| A1 | Letters help | few reply | 2027-01-31 | open |\n")[1])


class OneColumn(Files):
    def test_a_plain_list(self) -> None:
        for text, claims in (("Claim\nPeople read it\nPeople pay\n", 2), ("Log\nAssumption\nPeople read it; often\nPeople pay\n", 2), ("Claim\n\"One, two\"\n", 1)):
            with self.subTest(text):
                d = self.report("a.csv", text)
                self.assertEqual((d["summary"]["claims"], [f["rule_id"] for f in d["findings"]]), (claims, ["CTR-001", "CTR-003"]))

    def test_a_title_above_an_unknown_table_is_no_list(self) -> None:
        for sep in ";\t":
            self.assert_not_read(self.run_on("a.csv", "Assumptions\nNr%sWhat\n1%sx\n" % (sep, sep)))
        self.assert_not_read(self.run_on("a.csv", "Assumptions\nNr,What\n1,x\n"))


class Settings(Files):
    def test_no_rule_that_could_report_anything(self) -> None:
        path = self.write("a.csv", CSV.replace("open", "failed"))
        off = [x for i in ALL_IDS if i not in NEEDS_BEFORE for x in ("--disable", i)]
        self.assert_not_read(run_main("scan", path, *AT, *off))
        self.assertEqual(run_main("scan", path, "--before", path, *AT, *off)[0], 0)
        with self.assertRaises(InputError):
            scan_register(read(CSV, "csv", "x"), Options(disabled=tuple(i for i in ALL_IDS if i not in NEEDS_BEFORE)))

    def test_options_given_twice_or_cut_short(self) -> None:
        path = self.write("a.csv", CSV)
        for args in (["--before", "nope.csv", "--before", path], ["--today", "2020-01-01"], ["--dates", "dmy", "--dates", "mdy"],
                     ["--format", "csv", "--format", "csv"], ["--word", "Parked=open", "--word", "Parked=confirmed"], ["--disab", "CTR-009"], ["--inc"]):
            with self.subTest(args):
                rc, out, err = run_main("scan", path, *AT, *args)
                self.assertEqual((rc, out), (2, ""))
                self.assertIn(args[0], err)

    def test_an_empty_value(self) -> None:
        path = self.write("a.csv", CSV)
        for option in ("--before", "--at"):
            self.assertEqual(run_main("scan", path, *AT, option, "")[:2], (2, ""))

    def test_a_word_of_your_own_wins_over_an_empty_cell(self) -> None:
        text = CSV.replace(",Status\n", ",Status,Result\n").replace("open", "Unknown,9 percent")
        self.assertIn("CTR-009", ids(text.replace("Unknown,9 percent", "in use,failed: 9 percent")))
        self.assertIn("1 came out against", self.run_on("a.csv", text, "--word", "Unknown=failed")[1])

    def test_nobody_is_selected(self) -> None:
        text = CSV.replace("Status", "Status,Owner").replace("open", "open,Kim")
        for column in ("Owner", "owner"):
            rc, out, err = self.run_on("a.csv", text, "--where", column + "=Kim")
            self.assertEqual((rc, out), (2, ""))
            self.assertIn("names people", err)

    def test_an_unknown_column_gets_the_names_there_are(self) -> None:
        self.assertIn("the columns are: ID, Claim, Falsifier, Due, Status", self.run_on("a.csv", CSV, "--map", "note=Nope")[1])

    def test_nothing_to_do(self) -> None:
        self.assertEqual(run_main()[0], 2)


class Reports(Files):
    def test_a_column_that_was_not_recognised(self) -> None:
        out = self.run_on("a.csv", "Assumption,Bad news,Check by,Status,Owner\nIt fits,above 1%,2027-11-30,open,Kim\nIt runs,above 2%,2027-11-30,open,Kim\n")[1]
        self.assertIn('--map "against=COLUMN"', out)
        self.assertIn("not used: Bad news, Owner", out)
        self.assertNotIn("--map", self.run_on("a.csv", "Assumption,Check by,Owner\nIt fits,2027-11-30,Kim\nIt runs,2027-11-30,Kim\n")[1])

    def test_a_log_of_several_kinds(self) -> None:
        text = "ID,Type,Description,Status,Due\nR1,Risk,It slips,Open,\nA1,Assumption,It stays,Open,\nI1,Issue,No data,Closed,\n"
        self.assertIn('add --where "Type=Assumption"', self.run_on("a.csv", text)[1])
        self.assertNotIn("--where", self.run_on("a.csv", text, "--where", "Type=Assumption")[1].split("passed over")[0])

    def test_many_findings_of_one_rule_are_five_lines_and_a_number(self) -> None:
        big = "ID,Assumption,Wrong if,Due date,Status\n" + "".join("A%d,Text %d helps,under %d,2026-%02d-15,open\n" % (n, n, n, 1 + n % 11) for n in range(60))
        out = self.run_on("a.csv", big)[1]
        self.assertEqual((out.count("CTR-004 line"), out.count("CTR-004 and 55 more"), out.count("\n")), (5, 1, 11), out)
        self.assertEqual(len(self.report("a.csv", big)["findings"]), 60)

    def test_an_unknown_word_is_described_as_it_is_treated(self) -> None:
        out = self.run_on("a.csv", CSV.replace("open", "Shelved"))[1]
        self.assertIn("counts neither as a verdict nor as dropped", out)

    def test_the_verdict_word_is_cut_where_it_ends(self) -> None:
        out = self.run_on("a.csv", "Claim,Status,Testable\nx,Confirmed (41 of 100),no\n")[1]
        self.assertIn('"Confirmed"', out)

    def test_a_spreadsheet_is_recognised_whatever_its_name(self) -> None:
        for name, start in (("a.xlsx", b"PK\x03\x04"), ("a.xls", b"\xd0\xcf\x11\xe0")):
            self.assertIn("export the sheet as CSV", self.run_on(name, start + b"\0" * 9)[1])

    def test_a_folder(self) -> None:
        self.assertIn("this is a folder", run_main("scan", self.dir, *AT)[1])

    def test_a_file_named_twice_is_read_once(self) -> None:
        path = self.write("a.csv", CSV)
        self.assertEqual(run_main("scan", path, path, *AT)[1].count("1 claim(s)"), 1)

    def test_a_reader_that_has_gone(self) -> None:
        """The exit code is one of those in the README, and no message comes from the interpreter."""
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            r = subprocess.run([sys.executable, "-m", "countercheck", "scan", self.write("a.csv", CSV), *AT], stdout=write_end, stderr=subprocess.PIPE,
                               cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=60)
        finally:
            os.close(write_end)
        self.assertEqual((r.returncode, b"Exception ignored" in r.stderr), (2, False), r.stderr)
        self.assertIn(b"could not be written", r.stderr)


class Comparing(Files):
    def test_dates_of_the_earlier_file_that_need_an_order(self) -> None:
        old = self.write("old.csv", CSV.replace("2027-01-31", "03/04/2027"))
        self.assert_not_read(self.run_on("a.csv", CSV, "--before", old))

    def test_no_common_claim(self) -> None:
        old = self.write("old.csv", "ID,Claim\nZ9,Something else\n")
        self.assertIn("no claim of the earlier version was found", self.run_on("a.csv", CSV, "--before", old)[1])


class Library(Files):
    def test_the_same_answer_twice(self) -> None:
        reg = read("Claim,Wrong if,Due,Status,Result,Checked\nIt works,under 5,2027-01-01,confirmed,7 of 10,2027-05-01\n", "csv", "x")
        for today, want in ((TODAY, ["CTR-015"]), (TODAY, ["CTR-015"]), (date(2027, 6, 1), [])):
            self.assertEqual([f.rule_id for f in scan_register(reg, Options(today=today))[0]], want)

    def test_a_check_in_the_future_hides_no_overdue_one(self) -> None:
        self.assertEqual(ids("Claim,Wrong if,Due,Status,Checked\nIt works,under 5,2026-01-31,open,2027-05-01\n"), ["CTR-004", "CTR-015"])

    def test_paths(self) -> None:
        path = pathlib.Path(self.write("a.csv", CSV))
        self.assertEqual(scan_paths([path], Options(today=TODAY), before=path).verdict, "healthy")      # type: ignore[list-item, arg-type]
        self.assertEqual(scan_paths(["a\0.csv"], Options(today=TODAY)).verdict, "unknown")


class Time(Files):
    def test_wide_tables_with_short_rows_and_many_small_tables(self) -> None:
        """Each of these took minutes when the time grew with the square of the size."""
        wide = "|claim" + "|a" * 3999 + "\n" + "|-" * 4000 + "\n" + "|x\n" * 8000
        many = "".join("| Claim | c%d |\n|---|---|\n| x | y |\n\n" % n for n in range(12000))
        for text in (wide, many):
            start = time.perf_counter()
            self.run_on("a.md", text)
            self.assertLess(time.perf_counter() - start, 30)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
