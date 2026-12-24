"""The second round of lists that once got the wrong answer: a failure called healthy, or an alarm about an honest list."""

from __future__ import annotations

import json
import re
import time
import unittest
from datetime import date
from typing import Any, List, Tuple

from countercheck import Options, read, scan_register
from countercheck.columns import announces_claims, roles_of
from tests.support import TODAY, Files
from tests.test_regressions import ids, lines

UNREAD, HEALTHY = ["CTR-000"], []         # type: Tuple[List[str], List[str]]


def data(*records: Any, **more: Any) -> str:
    return json.dumps(more or list(records))


class EarlyResults(unittest.TestCase):
    """A result settles its due date, also when it came early; that date is not the next check as well."""

    H = "ID,Assumption,Kill criteria,Due date,Status,Result,Decision"

    def test_a_due_date_that_is_not_over(self) -> None:
        for due, status, decision, want in (
            ("2026-Q4", "failed", "", ["CTR-010"]), ("2026-12-31", "failed", "", ["CTR-010"]), ("2027-01-31", "failed", "", ["CTR-010"]),
            ("2026-Q4", "unclear", "", ["CTR-010"]), ("2026-Q4", "failed", "keep: the sample was small", HEALTHY),
            # a day that has not begun can be the date of a check that is not finished
            ("2027-05-01", "unclear", "", HEALTHY),
        ):
            with self.subTest(due=due, status=status, decision=decision):
                self.assertEqual(ids(lines(self.H, "A1,Texts help,more than 8 percent missed,%s,%s,9 percent missed,%s" % (due, status, decision))), want)

    def test_an_early_check_settles_its_due_date_for_good(self) -> None:
        text = lines("ID,Assumption,Kill criteria,Due date,Date checked,Status,Result,Decision,Next check",
                     "A1,Users book online,fewer than 50 of 100,2026-10-15,2026-10-12,In use,failed: 41 of 100,keep: one clinic was closed that week,2027-01-20")
        for day, want in ((date(2026, 10, 15), HEALTHY), (date(2026, 10, 16), HEALTHY), (date(2027, 1, 20), HEALTHY), (date(2027, 1, 21), ["CTR-004"])):
            self.assertEqual([f.rule_id for f in scan_register(read(text, "csv", "x"), Options(today=day))[0]], want, day)

    def test_a_date_that_names_the_next_check(self) -> None:
        for column in ("Next check", "Review date"):
            text = lines(self.H.replace("Due date", column), "A1,Texts help,more than 8 percent missed,2027-03-01,failed,9 percent missed,")
            self.assertEqual(ids(text), HEALTHY, column)


class MarksAndWhetherTheyWereMet(Files):
    """'Kill criteria' is the mark, 'Kill criteria hit?' says how the check came out."""

    H = "ID,Assumption,Kill criteria,Next check,%s"

    def test_failures(self) -> None:
        for column, cell in (
            ("Acceptance criteria met?", "No"), ("Acceptance criteria met?", "Failed"), ("Success criteria achieved?", "No"), ("Success criterion met?", "No"),
            ("Expected result met?", "No"), ("Expected result reached?", "No - 48 percent"), ("Did we meet the success criteria?", '"No, 48 percent"'),
            ("Kill criteria hit?", "Yes"), ("Kill criteria hit?", '"Yes, 48 percent"'), ("Kill criteria reached?", "Yes"), ("Kill criteria triggered?", "Yes on 2 Oct"),
            ("Falsifier observed?", "Yes"), ("Kill criteria met?", "Met"), ("Kill criteria status", "Reached"), ("Success criteria status", "failed: 9 percent"),
            ("Success criteria status", "not reached"), ("Kill criteria outcome", "failed"), ("Success criteria result", "failed: 41 of 100"), ("Kill criteria result", "Yes"),
            ("Outcome vs. expected", '"failed: 48 percent, expected 60"'), ("Expected vs actual", '"failed: 60 expected, 48 actual"'), ("Validation criteria met?", "failed"),
            ("Kill criteria not met?", "No"), ("Success criteria missed?", "Yes"), ("Success criteria (met?)", "no"), ("Kill threshold crossed?", "yes"),
        ):
            with self.subTest(column=column, cell=cell):
                self.assertIn("1 came out against", self.run_on("a.csv", lines(self.H % column, "A1,Texts help,over 8 percent,2027-03-01," + cell))[1])

    def test_the_mark_was_not_touched(self) -> None:
        for column, cell in (("Kill criteria hit?", "No"), ("Kill criteria hit?", "Not yet"), ("Kill criteria met?", "Not met"), ("Kill criteria hit?", "")):
            with self.subTest(column=column, cell=cell):
                self.assertEqual(ids(lines(self.H % (column + ",Status"), "A1,Texts help,over 8 percent,2027-03-01,%s,in use" % cell)), HEALTHY)

    def test_names_that_stay_marks(self) -> None:
        for name, role in (("Expected result", "pass"), ("Expected outcome", "pass"), ("Expected hit rate", "pass"), ("Success criteria to be met", "pass"),
                           ("What result would change our mind", "against"), ("Fails if not reached", "against"), ("Result that would count against it", "against"),
                           ("Acceptance criteria", "pass"), ("What are the kill criteria?", "against")):
            with self.subTest(name):
                self.assertEqual(roles_of(name)[0], [role])

    def test_a_failure_written_under_a_mark(self) -> None:
        text = "ID,Assumption,Success criteria,Next check\nA1,Texts help,%s,2027-03-01\n"
        for cell, want in (("failed: 41 of 100", UNREAD), ("Failed", ["CTR-000", "CTR-001"]), ("Failed deliveries stay under 5", HEALTHY), ("Yes", ["CTR-000", "CTR-001"])):
            with self.subTest(cell):
                self.assertEqual(ids(text % cell), want)

    def test_yes_and_no_are_no_mark(self) -> None:
        """Beside a real mark such a column may say that the claim failed, so that the file is not called healthy."""
        for mark, column, cell in (("Success criteria", "Success criteria?", "No"), ("Kill criteria", "Has the kill criterion fired?", "Yes"),
                                   ("Kill criteria", "Kill criteria tripped", "Yes"), ("Kill criteria", "Kill criteria check", "triggered")):
            text = lines("ID,Assumption,%s,%s,Status,Next check" % (mark, column), "A1,Short form helps,60 percent finish,%s,in use,2027-03-01" % cell)
            with self.subTest(column):
                out = self.run_on("a.csv", text)[1]
                self.assertIn("not used: " + column, out)
                self.assertIn("verdict: unknown", out)
                self.assertIn("1 came out against", self.run_on("a.csv", text, "--map", "result=" + column)[1])
                self.assertEqual(ids(text.replace("," + cell + ",", ",under 5 of 10 finish,")), HEALTHY)
        mixed = lines("ID,Assumption,Kill criteria,Wrong if,Status,Next check", "A1,x,above 5,Yes,open,2027-03-01", "A2,y,above 5,above 6,open,2027-03-01")
        self.assertEqual(ids(mixed), UNREAD)
        records = [{"claim": "x", "against": "above 5", "kill_criteria": "yes", "status": "in use", "next_check": "2027-03-01"}]
        self.assertEqual(ids(data(*records), "json"), UNREAD)

    def test_in_json(self) -> None:
        for key, met, want in (("kill_criteria", True, "against"), ("kill_criteria", False, "waiting"), ("success_criteria", False, "against"), ("success_criteria", True, "for")):
            record = {"id": "A1", "claim": "Texts help", key: {"text": "over 8 percent", "met": met}, "result": "", "status": "in use", "review_date": "2027-03-01"}
            with self.subTest(key=key, met=met):
                self.assertRegex(self.run_on("a.json", [record])[1], "states: 1 (?:came out |confirmed )?%s" % want.replace("for", "on paper"))
        self.assertEqual(ids(data({"claim": "Texts help", "kill_criteria": {"text": "over 8 percent", "met": False}, "status": "confirmed", "result": "6 percent"}), "json"), HEALTHY)


class NamesOfVerdicts(Files):
    """A column or field that asks for a verdict is one, however the question is put."""

    def test_columns(self) -> None:
        for column in ("Test passed?", "Did it pass?", "Target achieved?", "Successful?", "Still valid?", "Valid?", "Still true?", "Pass?", "Threshold met?", "Target hit?",
                       "Has the assumption held?", "Did it hold up?"):
            text = lines("ID,Assumption,Kill criteria,Next check,Status,%s" % column, "A1,Texts help,over 8 percent,2027-03-01,in use,%s")
            with self.subTest(column):
                self.assertIn("1 came out against", self.run_on("a.csv", text % "No")[1])
        for column in ("Still valid?", "Valid?", "Still true?"):                      # that it still stands is no result
            text = lines("ID,Assumption,Kill criteria,Next check,Status,%s" % column, "A1,Texts help,over 8 percent,2027-03-01,open,Yes")
            self.assertEqual(ids(text), HEALTHY, column)

    def test_true_and_false(self) -> None:
        base = {"id": "C1", "claim": "Texts help", "against": "over 8 percent", "next_check": "2027-03-01", "status": "in use"}
        for extra in ({"test_passed": False}, {"valid": False}, {"is_failed": True}, {"hasFailed": True}, {"success": False}, {"ok": False}, {"held": False}, {"pass": False},
                      {"last_run": {"success": False}}, {"pilot_passed": False}, {"validation": {"valid": False}},
                      {"checks": [{"date": "2026-10-02", "success": False, "rate": 0.48}]}, {"checks": [{"date": "2026-10-02", "validated": False}]}):
            with self.subTest(ascii(extra)):
                self.assertNotEqual(ids(data(dict(base, **extra)), "json"), HEALTHY)
        for extra in ({"test_passed": None}, {"valid": True}, {"validated": False}, {"in_scope": False}, {"archived": False}):
            with self.subTest(ascii(extra)):
                self.assertEqual(ids(data(dict(base, **extra)), "json"), HEALTHY)

    def test_no_beside_a_result(self) -> None:
        head = "ID,Assumption,Wrong if,Next review,Validated?,Result"
        for row, want in (("A1,Bike is free,booked twice,2027-03-01,No,booked on 3 Mondays", ["CTR-005"]),
                          ("A1,Tram is free,booked twice,2027-03-01,No - booked on 3 of 8 Mondays,", HEALTHY), ("A1,Bus is free,booked twice,2027-03-01,No,", HEALTHY)):
            self.assertEqual(ids(lines(head, row)), want)
        self.assertEqual(ids(lines(head.replace("Result", "Evidence"), "A1,Bike is free,booked twice,2027-03-01,No,the 2025 log")), HEALTHY)


class NamesOfTheFalsifier(unittest.TestCase):
    def test_natural_names(self) -> None:
        for column in ("What would invalidate it", "What would disprove this", "What would falsify this", "What would prove this wrong", "What would change our minds",
                       "What would make us change our minds", "How would we know we're wrong?", "How we'd know it's wrong", "Assumption fails when", "Invalid if"):
            with self.subTest(column):
                found = ids(lines("ID,Assumption,%s,Status,Review date" % column, "A1,The van passes inspection,fails the inspection,in use,2027-03-01"))
                self.assertEqual(found, ["CTR-002"])                  # a note; it was CTR-000 and CTR-001

    def test_what_happens_then_is_no_falsifier(self) -> None:
        for column in ("Impact if it is wrong", "What happens if this is wrong", "Consequence if the assumption is wrong"):
            self.assertEqual(ids(lines("ID,Assumption,%s,Status,Review date" % column, "A1,The van is free,late opening,in use,2027-03-01")), ["CTR-001"], column)


class ColumnsBesideTheClaim(Files):
    H = "ID,Assumption,Wrong if,%s,Status,Review date"

    def test_everyday_entries(self) -> None:
        for column, cell in (
            ("Impact if wrong", "Failed launch"), ("Impact if wrong", '"Missed opening date, 40 refunds"'), ("Impact if wrong", "Wrong stock levels in all shops"),
            ("Impact", "Invalid orders pile up"), ("Risk", "Failed launch"), ("Mitigation", "Confirmed backup hall by phone"), ("Mitigation", "Supported by second van"),
            ("Rationale", "Supported by the 2025 survey"), ("Confidence", "Unclear"), ("Risk level", "Undecided"), ("Category", "Validated learning"),
            ("Tags", '"failed-deliveries, transport"'), ("Area", "Failed payments"),
        ):
            with self.subTest(column=column, cell=cell):
                self.assertEqual(ids(lines(self.H % column, "A1,The van is free,booked twice,%s,open,2027-03-01" % cell)), HEALTHY)

    def test_a_verdict_is_still_one(self) -> None:
        for column, cell in (("Latest look", "Failed in October"), ("Latest look", "Failed 9 percent"), ("Impact", "failed: 3 of 10")):
            out = self.run_on("a.csv", lines(self.H % column, "A1,The van is free,booked twice,%s,open,2027-03-01" % cell))[1]
            self.assertIn("CTR-000 line 2", out)

    def test_the_hint_offers_the_mark(self) -> None:
        out = self.run_on("a.csv", "ID,Assumption,Bad sign,Review date\nA1,The van passes,Fails in the inspection,2027-03-01\n")[1]
        self.assertIn('--map "against=Bad sign"', out)


class SeveralStatusColumns(Files):
    def test_the_options_that_are_offered_hide_nothing(self) -> None:
        text = lines("ID,Assumption,Wrong if,Review date,Status,Approval status", "1,Suppliers deliver,3 of 10 later,2027-02-01,Failed: 5 of 10 late,Approved")
        out = self.run_on("a.csv", text)[1]
        self.assertIn("verdict: unknown", out)
        args = [x for option in re.findall(r'--map "([^"]*)"', out)[:2] for x in ("--map", option)]
        self.assertIn("1 came out against", self.run_on("a.csv", text, *args)[1])


class RowsWithoutAPlace(unittest.TestCase):
    H = "ID,Assumption,Kill criteria,Due date,Status,Result,Decision"
    OPEN = "A1,Texts help,more than 8 percent missed,2027-03-01,open,,"

    def test_a_lone_cell(self) -> None:
        for row, want in ((",,,,,failed: 3 of 10,", UNREAD), (",,,,failed,,", UNREAD), ("failed,,,,,,", UNREAD), (",,or fewer than 5 reply,,,,", UNREAD),
                          ("Phase two,,,,,,", HEALTHY), (",,,,,-,", HEALTHY)):
            with self.subTest(row):
                self.assertEqual(ids(lines(self.H, self.OPEN, row)), want)

    def test_rows_above_the_header(self) -> None:
        for row, want in (("B1,Letters help,over 8 percent,2026-03-01,failed,9 percent,", UNREAD), ("B1,Letters help,over 8 percent,2027-03-01,open,,", UNREAD),
                          ("B1,,,,failed,9 percent,", UNREAD), ("Assumption log,,,,,,", HEALTHY), ("Owner,Kim,,Date,2026-12-01,,", HEALTHY)):
            with self.subTest(row):
                self.assertEqual(ids(lines(row, self.H, self.OPEN)), want)


class OtherLists(Files):
    """A result that stands in another table or list, and names its claim by number, by key or by its wording."""

    TOP = "| %s | Hypothesis | Kill criteria | Due date |\n|---|---|---|---|\n| 1 | Texts help people | more than 8 percent missed | 2027-01-31 |\n\n"

    def test_tables(self) -> None:
        for no, table, want in (
            ("ID", "| ID | Outcome |\n|---|---|\n| 1 | failed: 9 percent |\n", UNREAD), ("No", "| No | Date | Result |\n|---|---|---|\n| 1 | 2026-08-01 | failed: 41 |\n", UNREAD),
            ("ID", "| Test | Outcome |\n|---|---|\n| Texts help people | failed: 9 percent |\n", UNREAD), ("ID", "| ID | Passed? |\n|---|---|\n| 1 | no |\n", UNREAD),
            # another list that is numbered from 1 as well
            ("No", "| No | Risk | Status |\n|---|---|---|\n| 1 | Rain | Rejected |\n", HEALTHY), ("ID", "| Weeks | Meaning |\n|---|---|\n| 1 | failed |\n", HEALTHY),
        ):
            with self.subTest(table):
                self.assertEqual(ids(self.TOP % no + table, "markdown"), want)

    def test_json(self) -> None:
        for number, results, want in (
            (1, [{"claim_id": 1, "outcome": "failed: 9 percent"}], UNREAD), ("C1", {"C1": "failed"}, UNREAD), ("C1", {"C1": {"verdict": "failed", "date": "2026-10-01"}}, UNREAD),
            ("C1", {"C1": "failed: 14 of 60"}, UNREAD), ("C1", [{"claim_id": "C1", "passed": False}], UNREAD), (1, {"1": "failed"}, UNREAD), ("C1", {"failed": ["C1"]}, UNREAD),
            ("C1", {"round one": [{"claim_id": "C9", "result": "failed"}, {"claim_id": "C1", "result": {"verdict": "failed"}}]}, UNREAD),
            ("C1", {"C2": "failed"}, HEALTHY), (1, [{"id": 1, "risk": "Rain", "status": "rejected"}], HEALTHY),
        ):
            with self.subTest(ascii(results)):
                claim = {"id": number, "claim": "Texts help", "against": "over 8 percent", "by": "2027-03-01", "status": "in use"}
                self.assertEqual(ids(data(claims=[claim], results=results), "json"), want)


class Histories(Files):
    BASE = {"id": "A1", "claim": "Texts help", "against": "more than 8 percent missed", "by": "2027-03-01"}

    def out(self, *checks: Any, **more: Any) -> str:
        return self.run_on("a.json", [dict(self.BASE, checks=list(checks), **more)])[1]

    def test_a_plan_does_not_replace_a_result(self) -> None:
        for said in ("pending", "in progress", "not yet", "n/a", "planned"):
            with self.subTest(said):
                self.assertIn("1 came out against", self.out({"date": "2026-05-01", "outcome": "failed: 2 of 10"}, {"date": "2026-07-01", "outcome": said}))

    def test_a_verdict_under_another_name(self) -> None:
        good = {"date": "2026-04-01", "result": "confirmed: 9 of 10"}
        self.assertIn("1 came out against", self.out(good, {"date": "2026-12-23", "note": "failed: 2 of 10"}))
        for other in ({"date": "2026-05-01", "summary": "did not work in the second clinic"}, {"date": "2026-12-01", "n": 41}):
            with self.subTest(ascii(other)):
                out = self.out(good, other)
                self.assertIn("CTR-005", out)
                self.assertIn(str(other.get("summary", 41)), out.split("the checks: ")[1])
                self.assertIn("1 came out for", self.out(good, other, status="confirmed"))      # the status is a verdict of its own
        self.assertIn("1 waiting", self.out({"date": "2027-02-01", "note": "in the second clinic"}))      # its day has not come
        self.assertIn("1 came out for", self.out(good, {"date": "2027-02-01", "note": "in the second clinic"}))

    def test_every_check_is_listed(self) -> None:
        out = self.out({"date": "2026-01-01", "result": "failed: 2 of 10"}, {"date": "2026-02-01", "result": "unclear"}, {"date": "2026-04-01", "result": "confirmed: 9 of 10"},
                       {"date": "2027-04-01", "result": "pending"}, {"passed": None, "note": "asked Kim"})
        self.assertIn("record 1 (A1): the checks: 2026-01-01: failed: 2 of 10; 2026-02-01: unclear; 2026-04-01: confirmed: 9 of 10; 2027-04-01: pending; no date: asked Kim", out)
        self.assertIn("verdict: healthy", out)

    def test_a_plan_in_one_record_and_a_check_in_another(self) -> None:
        """The same field name holds the day of a check here and the day of a plan there."""
        found = ids(data(dict(self.BASE, checks=[{"date": "2026-10-02", "result": "confirmed: 9 of 10"}]),
                         dict(self.BASE, id="A2", claim="Letters help", by=None, checks=[{"date": "2027-02-01", "result": None}])), "json")
        self.assertEqual(found, HEALTHY)

    def test_a_first_check_that_is_planned(self) -> None:
        self.assertEqual(ids(data({"id": "C1", "claim": "Texts help", "against": "over 8 percent", "status": "open", "checks": [{"date": "2027-02-01", "result": None}]}), "json"), HEALTHY)
        self.assertEqual(ids(data({"id": "C1", "claim": "Texts help", "against": "over 8 percent", "status": "open", "checks": [{"date": "2026-02-01", "result": "pending"}]}), "json"), ["CTR-004"])

    def test_the_number_of_a_check_is_not_that_of_the_claim(self) -> None:
        for key in ("id", "no", "ref"):
            records = [dict(self.BASE, id=i, claim=i + " helps", checks=[{key: 1, "claim": i, "date": "2026-10-02", "result": "confirmed: 66 percent"}]) for i in ("A1", "A2")]
            with self.subTest(key):
                self.assertEqual(ids(data(*records), "json"), HEALTHY)
                self.assertEqual([c.id for c in read(data(*records), "json", "x").claims], ["A1", "A2"])
        self.assertIn("CTR-000", self.out({"date": "2026-10-02", "claim": "Letters help", "status": "confirmed"}))      # that is another claim


class SeveralEntriesInOneResult(Files):
    """The tool does not work out which entry of a cell is the latest; a status that is a verdict settles it."""

    H = "ID,Assumption,Kill criteria,Status,Result,Decision"

    def test_both_rounds_in_one_cell(self) -> None:
        for result in ("failed: 41 of 100 (Aug); confirmed: 78 of 100 (Nov)", "failed: 41 of 100 (Aug); 78 of 100 (Nov)", "failed: 41 of 100 in August, 78 of 100 in November",
                       "confirmed: 78 of 100 (Nov). Failed: 41 of 100 (Aug)", "Failed in August, 78 of 100 in November"):
            with self.subTest(result):
                rc, out, _ = self.run_on("a.csv", lines(self.H, 'A1,Parents read texts,under 60 reply,Confirmed,"%s",' % result))
                self.assertEqual((rc, 'marked "Confirmed" beside the result "%s' % result[:40] in out), (0, True), out)
        for status in ("in use", "", "open"):
            self.assertEqual(ids(lines(self.H, "A1,Parents read texts,under 60 reply,%s,failed: 41 of 100 (Aug); confirmed: 78 of 100 (Nov)," % status)), ["CTR-005"])
            self.assertIn("1 came out against", self.run_on("a.csv", lines(self.H, "A1,Parents read texts,under 60 reply,%s,failed: 8.4 percent; 8.1 before," % status))[1])

    def test_one_entry_against_the_status(self) -> None:
        self.assertEqual(ids(lines(self.H, "A1,Parents read texts,under 60 reply,Confirmed,failed: 41 of 100,")), ["CTR-009"])


class TwoVersions(unittest.TestCase):
    H = "ID,Assumption,Kill criteria,Due date,Status,Result,Decision,Notes"
    KEPT = "B1,Leaflets help,fewer than 5 read it,2027-03-01,%s,,,%s"

    def both(self, old: str, *new: str) -> List[Tuple[str, str]]:
        """(rule, severity) of what is found by comparing."""
        found = scan_register(read(lines(self.H, *new), "csv", "new"), Options(today=TODAY), read(lines(self.H, self.KEPT % ("open", ""), old), "csv", "old", earlier=True))[0]
        return [(f.rule_id, f.severity) for f in found if f.rule_id in ("CTR-000", "CTR-012", "CTR-013")]

    def test_a_deleted_row(self) -> None:
        for cells, severity in ((",,,Too many missed so we stopped", "MEDIUM"), (",,,failed in May", "MEDIUM"), (",,,", "MEDIUM"), ("failed,,,", "HIGH"), (",failed: 9 percent,,", "HIGH"),
                                ("Invalidated 3 Oct - only 12 replied,,,", "HIGH")):
            with self.subTest(cells):
                self.assertEqual(self.both("A1,Texts help,over 8 percent,2027-03-01," + cells, self.KEPT % ("open", "")), [("CTR-013", severity)])

    OLD = "A1,Parents read texts,under 60 reply,2026-07-31,Failed,failed: 41 of 100,,"
    KEEPS = "A1,Parents read texts,under 60 reply,2026-07-31,Confirmed,%s,%s,%s"

    def test_an_honest_retest(self) -> None:
        """Whatever the words, new text beside the claim sends the change to a person instead of raising an alarm."""
        old = lines(self.H, self.OLD)
        for note in ("failed in August (41 of 100), passed in November", "Another test in November", "Redone with the right phone list", "Aug: failed 41/100. Nov: 78/100", "second attempt"):
            for cells in (("confirmed: 41 of 100", "", note), ("confirmed: 41 of 100", note, "")):
                with self.subTest(cells):
                    self.assertEqual(ids(lines(self.H, self.KEEPS % tuple('"%s"' % c for c in cells)), old=old), HEALTHY)
        for result in ("confirmed: 78 of 100", "failed: 41 of 100 (Aug); confirmed: 78 of 100 (Nov)", "41 of 100, then 78 of 100", "78 of 100 (second attempt)", "failed: 41 of 100; 2026-11-20: 78 of 100"):
            with self.subTest(result):
                found, info = scan_register(read(lines(self.H, self.KEEPS % ('"%s"' % result, "", "")), "csv", "n"), Options(today=TODAY), read(old, "csv", "o"))
                self.assertEqual(found, [])
                self.assertIn('the result was "failed: 41 of 100" and is now "%s' % result[:40], info.to_read[-1]["message"])
        for result in ("confirmed: 41 of 100", "41 of 100", ""):
            with self.subTest(result):
                found = scan_register(read(lines(self.H, self.KEEPS % (result, "", "")), "csv", "n"), Options(today=TODAY), read(old, "csv", "o"))[0]
                self.assertIn(("CTR-013", "HIGH"), [(f.rule_id, f.severity) for f in found])
                self.assertIn("no new result and no new note", " ".join(f.message for f in found))

    def test_an_assumption_that_was_revised_in_its_row(self) -> None:
        old = lines(self.H, "A2,Two nurses are enough,wait over 30 minutes,2026-08-31,Failed,5 of 10 days over 30 minutes,,")
        new = "A2,Three nurses are enough,wait over 30 minutes,2027-02-28,Open,,%s,%s"
        for text in ("Changed: third nurse hired", "Third nurse hired", "Updated after August", "Split: under 50 only", "Limited to the north", "Scope reduced"):
            for cells in ((text, ""), ("", text)):
                with self.subTest(cells):
                    self.assertEqual(ids(lines(self.H, new % cells), old=old), HEALTHY)
        self.assertEqual(ids(lines(self.H, new % ("", "")), old=old), ["CTR-013"])

    def test_notes_on_what_became_of_an_entry(self) -> None:
        for note in ("split from A1 on 5 Oct", "A1 split into A9 and A10", "was A1", "A1, A2 and A3 dropped in May", "see A1", "Texts help was given up"):
            with self.subTest(note):
                self.assertEqual(self.both("A1,Texts help,over 8 percent,2026-07-31,failed,82 in town,,", self.KEPT % ("open", '"%s"' % note)), [])

    def test_text_outside_the_table_counts_too(self) -> None:
        """A change log below the table, another table, and what stands beside the list in JSON."""
        table = "| ID | Claim | Wrong if | Due | Status |\n|---|---|---|---|---|\n| B1 | Leaflets help | few read it | 2027-03-01 | open |\n"
        old = table + "| A1 | Texts help | few reply | 2026-03-01 | failed: 2 of 10 |\n"
        for more, want in (("\nA1 was dropped on 3 May.\n", HEALTHY), ("\n| No | Dropped on |\n|---|---|\n| A1 | 3 May |\n", HEALTHY), ("\nOne was dropped.\n", ["CTR-013"])):
            with self.subTest(more):
                self.assertEqual(ids(table + more, "markdown", old), want)
        claims = [{"id": i, "claim": i + " helps", "against": "few reply", "by": "2027-03-01", "status": s} for i, s in (("B1", "open"), ("A1", "failed"))]
        self.assertEqual(ids(data(claims=claims[:1], archive=[{"id": "A1", "on": "3 May"}]), "json", data(claims=claims)), HEALTHY)
        self.assertEqual(ids(data(claims=claims[:1]), "json", data(claims=claims)), ["CTR-013"])


class SmallThings(Files):
    def test_the_message_comes_from_the_right_separator(self) -> None:
        out = self.run_on("r.csv", "ID;Type;Description;Owner\nA1;Assumption;It stays;KL\nR1;Risk;It slips, again;KL\n")[1]
        self.assertIn('--where "Type=Assumption"', out)

    def test_names_from_published_templates(self) -> None:
        for name, role in (("To verify that we will", "how"), ("And measure", "how"), ("Next update due", "next"), ("Next review/update due on", "next"), ("Date of last review/update", "checked")):
            self.assertEqual(roles_of(name)[0], [role])
        for heading in ("Assumptions made", "Working assumptions"):
            self.assertTrue(announces_claims(heading))

    def test_time_grows_with_the_size(self) -> None:
        for name, text in (("a.md", "-" * 100000 + "|x\n"), ("b.json", data(*({"item %d" % i: "x"} for i in range(15000))))):
            start = time.process_time()                             # not the clock on the wall: other programs run too
            self.assert_not_read(self.run_on(name, text))
            self.assertLess(time.process_time() - start, 12, name)

    def test_a_large_list_that_was_replaced(self) -> None:
        old, new = (lines("ID,Claim", *("%s%d,We believe that number %d of %s is right" % (x, n, n, x) for n in range(15000))) for x in "PQ")
        path = self.write("old.csv", old)
        start = time.process_time()
        self.assertIn("15000 gone", self.run_on("new.csv", new, "--before", path)[1])
        self.assertLess(time.process_time() - start, 30)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
