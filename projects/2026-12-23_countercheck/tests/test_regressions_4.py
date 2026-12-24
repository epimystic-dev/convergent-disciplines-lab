"""The fourth round: what 'yes' means under 'Hit?', 'Met?' or 'Triggered?' depends on the mark beside it."""

from __future__ import annotations

import itertools
import unittest

from countercheck.columns import yes_means
from tests.support import Files
from tests.test_regressions import ids, lines
from tests.test_regressions_2 import HEALTHY, UNREAD, data

AGAINST, PASS = ("Kill criteria", "Wrong if", "Falsifier", "What would change our mind"), ("Success criteria", "Target", "Acceptance criteria")
FIRED, MET = ("Triggered", "Tripped", "Fired", "Breached", "Crossed"), ("Hit", "Met", "Reached", "Satisfied", "Fulfilled", "Observed", "Happened", "Occurred")
YES, NO = ("Yes", "Y", "true"), ("No", "N", "false")


class WhichMarkWasReached(Files):
    def state(self, header: str, *cells: str) -> str:
        return self.run_on("a.csv", lines(header, ",".join(cells)))[1].split("  states: ")[1].split("\n")[0]

    def test_a_mark_against_the_claim(self) -> None:
        for mark, name, form in itertools.product(AGAINST, FIRED + MET, ("%s?", "%s (Y/N)", "Was it %s?")):
            header = "Assumption,%s,%s,Result" % (mark, form % name)
            with self.subTest(header):
                for yes in YES:
                    self.assertEqual(self.state(header, "Patients book online", "fewer than 50 of 100", yes, "41 of 100 booked"), "1 came out against")
                for no in NO:
                    self.assertEqual(self.state(header, "Patients book online", "fewer than 50 of 100", no, "71 of 100 booked"), "1 came out for")

    def test_a_mark_for_the_claim(self) -> None:
        for mark, name in itertools.product(PASS, MET + ("Achieved",)):
            header = "Assumption,%s,%s?,Result" % (mark, name)
            with self.subTest(header):
                self.assertEqual(self.state(header, "Patients book online", "over 70 of 100", "Yes", "78 of 100 booked"), "1 came out for")
                self.assertEqual(self.state(header, "Patients book online", "over 70 of 100", "No", "41 of 100 booked"), "1 came out against")

    def test_what_nobody_can_know_is_asked(self) -> None:
        """Both marks, a forecast that can come true, a word that says more about the claim than about the mark, or no mark at all."""
        cases = [("Assumption,Success criteria,Kill criteria,%s?" % n, ("x", "over 70", "under 50")) for n in MET]
        cases += [("Prediction,Wrong if,%s?" % n, ("Rents rise", "rents fall")) for n in MET]
        cases += [("Assumption,Kill criteria,Achieved?", ("x", "under 50")), ("Assumption,Triggered?", ("x",)), ("Assumption,Target,Tripped?", ("x", "over 70"))]
        for header, cells in cases:
            for answer in YES + NO:
                with self.subTest(header=header, answer=answer):
                    text = lines(header, ",".join(cells + (answer,)))
                    self.assertIn("CTR-015", ids(text))
                    self.assertIn("--word %s=failed" % answer, self.run_on("a.csv", text)[1])
        text = lines("Assumption,Success criteria,Kill criteria,Hit?,Result,Decision", "x,over 70,under 50,Yes,41 of 100,Dropped")
        self.assertIn("1 came out against", self.run_on("a.csv", text, "--word", "Yes=failed")[1])

    def test_words_that_leave_no_doubt_beside_both_marks(self) -> None:
        header = "Assumption,Success criteria,Kill criteria,%s?,Result"
        self.assertEqual(self.state(header % "Triggered", "x", "over 70", "under 50", "Yes", "41 of 100"), "1 came out against")
        self.assertEqual(self.state(header % "Achieved", "x", "over 70", "under 50", "Yes", "78 of 100"), "1 came out for")
        self.assertEqual(yes_means("Not met?", frozenset(["pass"])), "yes-is-failed")
        self.assertEqual(yes_means("Not hit?", frozenset(["against"])), "no-is-failed")

    def test_true_and_false_in_json(self) -> None:
        for name in ("hit", "met", "triggered", "happened", "kill_criteria_hit"):
            record = {"claim": "Patients book online", "kill_criteria": "fewer than 50 of 100", name: True, "status": "in use", "due": "2027-02-01"}
            with self.subTest(name):
                self.assertIn("CTR-009", ids(data(record), "json"))
                self.assertEqual(ids(data(dict(record, **{name: False})), "json"), HEALTHY)
        self.assertEqual(ids(data(dict(record, observed=True)), "json"), UNREAD)              # 'observed' is a name for the result itself

    def test_a_name_that_is_no_question_is_not_passed_over(self) -> None:
        for name in ("Triggered", "Tripped", "Hit", "Reached"):
            text = lines("Assumption,Kill criteria,%s,Due,Status" % name, "Patients book online,fewer than 50 of 100,%s,2027-01-31,In use")
            with self.subTest(name):
                self.assertEqual((ids(text % "Yes"), ids(text % "No")), (UNREAD, HEALTHY))
        text = lines("Assumption,Kill criteria,Achieved,Due,Status", "Patients book online,fewer than 50 of 100,Yes,2027-01-31,In use")
        self.assertNotEqual(ids(text), HEALTHY)

    def test_a_check_under_way_is_not_finished_by_a_no(self) -> None:
        text = lines("Assumption,Kill criteria,Hit?,Due,Status,Result", "Guests return,fewer than 10 of 50,No,2027-02-28,In progress,6 of 20 so far")
        self.assertIn("1 waiting", self.run_on("a.csv", text)[1])


class LaterEntries(Files):
    def test_a_failure_behind_in_use(self) -> None:
        for status in ("in use - failed Nov 2026", "active, failed Nov", "in use - failed twice", "in use - failed again", "live - refuted November", "open; failed in May"):
            with self.subTest(status):
                self.assertIn("1 came out against", self.run_on("a.csv", lines("Assumption,Kill criteria,Status,Due", 'Maps help,fewer than 3,"%s",2026-12-31' % status))[1])

    def test_what_may_be_a_failure_is_reported(self) -> None:
        for status in ("in use - failed pilot", "active, rejected offers", "open; refuted claims"):
            with self.subTest(status):
                self.assertEqual(ids(lines("Assumption,Kill criteria,Status,Due", 'Maps help,fewer than 3,"%s",2027-01-31' % status)), ["CTR-015"])
        for status in ("in use - wrong colour", "in use; missed 2 meetings", "dropped - failed pilot", "in use since May"):
            with self.subTest(status):
                self.assertEqual(ids(lines("Assumption,Kill criteria,Status,Due", 'Maps help,fewer than 3,"%s",2027-01-31' % status)), HEALTHY)

    def test_a_comma_and_a_semicolon_are_one(self) -> None:
        for sep in (",", ";"):
            for entry in ("failed 3 of 10", "failed Nov", "failed twice"):
                with self.subTest(sep + entry):
                    self.assertIn("CTR-009", ids(lines("Assumption,Kill criteria,Status,Result,Due", 'Maps help,fewer than 3,in use,"pending (Aug)%s %s",2026-12-31' % (sep, entry))))
        self.assertEqual(ids(lines("Assumption,Kill criteria,Status,Result", 'Maps help,fewer than 30,in use,"confirmed: 71 came, failed on 2"')), HEALTHY)

    def test_checks_without_any_date_are_shown(self) -> None:
        record = {"claim": "Texts cut visits", "against": "over 8", "due": "2027-02-01", "checks": [{"text": "did not work"}, {"text": "2 of 10 booked"}]}
        out = self.run_on("a.json", [record])[1]
        self.assertIn("the checks: no date: did not work; no date: 2 of 10 booked", out)
        self.assertEqual(ids(data(record), "json"), HEALTHY)

    def test_words_of_everyday_lists(self) -> None:
        for word in ("On track", "At risk", "Off track", "Behind schedule", "Delayed", "Postponed", "Doing", "WIP", "Won't do"):
            with self.subTest(word):
                self.assertEqual(ids(lines("Assumption,Kill criteria,Status,Due", "Maps help,fewer than 3,%s,2027-01-31" % word)), HEALTHY)
        self.assertIn("1 came out against", self.run_on("a.csv", lines("Assumption,Kill criteria,Status,Result", "Maps help,fewer than 3,Miss,2 came"))[1])


if __name__ == "__main__":
    unittest.main()
