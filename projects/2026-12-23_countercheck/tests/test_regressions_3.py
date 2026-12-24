"""The third round of lists that once got the wrong answer: a failure called healthy, or an alarm about an honest list."""

from __future__ import annotations

import json
import time
import unittest
from typing import Any, List

from countercheck.columns import is_answer, roles_of, yes_means
from tests.support import AT, Files, run_main
from tests.test_regressions import ids, lines
from tests.test_regressions_2 import HEALTHY, UNREAD, data

VERDICT_NAMES = ("Refuted", "Falsified", "Failed", "Disproved", "Disproven", "Invalidated", "Rejected", "Validated", "Confirmed", "Verified", "Still valid",
                 "Passed", "Met", "Achieved", "Assumption refuted", "Assumption validated")


class YesAndNo(Files):
    """What 'yes' means depends on the name of the column, however the name is written."""

    def test_brackets_and_small_words_change_nothing(self) -> None:
        for name in VERDICT_NAMES:
            for more in ("? (Y/N)", " (Y/N)", " (yes/no)", " (true/false)", " Y/N", " [yes or no]", " yet?", " so far?"):
                with self.subTest(name + more):
                    self.assertEqual((roles_of(name + more)[0], yes_means(name + more)), (["status"], yes_means(name + "?")))
        self.assertEqual(yes_means("checks.failed (2)"), "yes-is-failed")                    # a number that the tool itself adds

    def test_bad_news(self) -> None:
        for name in ("Refuted (Y/N)", "Failed (yes/no)", "Has the assumption failed? (yes/no)", "Disproven?", "Wrong?", "Invalid?", "Went wrong?", "Missed?", "Lost?"):
            text = lines("ID,Assumption,Wrong if,Due,%s,Result" % name, "A1,Lift is free,over 5 late,2026-06-30,%s,9 late")
            for yes in ("Yes", "Y", "true"):
                with self.subTest(name=name, yes=yes):
                    self.assertEqual(ids(text % yes), ["CTR-010"])
            self.assertIn("1 came out against", self.run_on("a.csv", text % "Yes", "--map", "status=" + name)[1])

    def test_good_news(self) -> None:
        for name in ("Achieved?", "Reached?", "Hit?", "Win?", "Won?", "On target?", "Pass/Fail", "Target met (Y/N)"):
            for no in ("No", "N") if name != "Pass/Fail" else ("Fail",):
                with self.subTest(name=name, no=no):
                    self.assertEqual(ids(lines("Bet,Target,%s,Actual,Status" % name, "Short form,5 more,%s,1 more,Confirmed" % no)), ["CTR-009"])
        for key in ("achieved", "reached", "hit", "won"):
            self.assertIn("CTR-009", ids(data({"claim": "S", "target": "5 more", key: False, "status": "in use", "due": "2027-02-01"}), "json"))
        # 'Reached' alone may be a number of people, so it is not read, but a plain 'no' there is not passed over
        self.assertEqual(ids(lines("Bet,Target,Reached,Status,Due", "Short form,500 people,No,In use,2027-02-01")), UNREAD)
        self.assertEqual(ids(lines("Bet,Target,Reached,Status,Due", "Short form,500 people,212,In use,2027-02-01")), HEALTHY)

    def test_not_yet_validated_is_no_failure(self) -> None:
        for name, cell in (("Validated (Y/N)", "No"), ("Verified (Yes/No)", "No"), ("Confirmed? (Y/N)", "N"), ("Still valid (Y/N)", "Yes")):
            with self.subTest(name):
                self.assertEqual(ids(lines("Assumption,Wrong if,Due,%s,Status" % name, "Lift is free,over 5 late,2027-02-01,%s,In use" % cell)), HEALTHY)

    def test_letters(self) -> None:
        text = lines("Assumption,Wrong if,Due,Validated?,Evidence", "Lift is free,over 5 late,2026-10-31,Y,count: 2 late", "Door is shut,open twice,2027-02-01,N,")
        self.assertEqual(ids(text), HEALTHY)
        self.assertIn("1 came out for, 1 waiting", self.run_on("a.csv", text)[1])

    def test_a_question_that_nobody_can_know(self) -> None:
        """--map says that 'Broken?' is the status, and not what 'yes' means there."""
        text = lines("ID,Assumption,Kill criteria,Due date,Broken?", "A1,The van holds,over 8,2027-06-30,Yes")
        for args, part in (((), "'Yes' can mean here that the claim held or that it failed"), (("--word", "Yes=failed"), "1 came out against")):
            self.assertIn(part, self.run_on("a.csv", text, "--map", "status=Broken?", *args)[1])

    def test_two_checks_of_one_day(self) -> None:
        checks = [{"date": "2026-08-20", "failed": False, "result": "9 of 10"}, {"date": "2026-08-20", "failed": True, "result": "1 of 10"}]
        for pair in (checks, checks[1:] * 2):
            self.assertEqual(ids(data({"claim": "Texts help", "against": "over 8", "checks": pair}), "json"), ["CTR-010"])


class AnswersUnderAMark(Files):
    def test_an_answer_with_more_behind_it(self) -> None:
        for cell in ("No (41 of 100)", "No, only 41", "No - 41 of 100", "Yes: 41 of 100", "YES - stopped", "N", "Y", "Partly", "Partly met", "hit in May", "Triggered in August",
                     "triggered: 41", "\u274c"):
            with self.subTest(ascii(cell)):
                self.assertTrue(is_answer(cell))
                self.assertEqual(ids(lines("Assumption,Kill criteria,Success criteria?,Status,Due", 'Texts help,over 8,"%s",open,2027-01-31' % cell)), UNREAD)

    def test_a_mark_that_begins_like_one(self) -> None:
        for cell in ("Yes from 50 of 100", "No more than 5", "No. of visits below 5", "Partial, late or lost orders above 5", "Reached: 60 percent of patients", "Seen in 3 of 5 clinics",
                     "Hit rate under 5", "n: 40 per group, fewer than 10 reply", "Reached by June"):
            with self.subTest(cell):
                self.assertEqual(ids(lines("Assumption,Success criteria,Status,Due", 'Texts help,"%s",open,2027-01-31' % cell)), HEALTHY)


class SeveralEntries(Files):
    """A verdict behind a word that is none counts; two different verdicts disagree."""

    H = "ID,Assumption,Kill criteria,Due,Status,Result,Decision"

    def one(self, status: str, result: str = "", decision: str = "") -> List[str]:
        return ids(lines(self.H, 'A1,Patients book online,fewer than 50 of 100,2027-01-31,"%s","%s",%s' % (status, result, decision)))

    def test_a_running_log_in_the_result(self) -> None:
        for result in ("in progress (Aug); failed: 41 of 100 (Nov)", "pending; failed: 3 of 10", "ongoing; failed in 3 of 5 clinics"):
            with self.subTest(result):
                self.assertEqual((self.one("in use", result), self.one("open", result), self.one("", result)), (["CTR-009"], ["CTR-010"], ["CTR-010"]))
        for result in ("new: failed", "ongoing (failed)"):
            self.assertEqual(self.one("in use", result), ["CTR-005", "CTR-009"])
        self.assertEqual(self.one("", "in progress; failed: 41 (Aug); confirmed: 78 (Nov)"), ["CTR-005"])
        self.assertEqual(self.one("", "confirmed: 78 (Nov); failed in August"), ["CTR-005"])
        self.assertEqual(self.one("", "confirmed: 78 of 100, failed in none"), HEALTHY)                 # after a comma it may be the same entry

    def test_in_the_status(self) -> None:
        for status, want in (("in use - failed", ["CTR-005", "CTR-009"]), ("in use since May; failed in June", ["CTR-009"]), ("open (failed)", ["CTR-005", "CTR-010"]),
                             ("confirmed; failed in June", ["CTR-005"]), ("in use; failed in May; confirmed", ["CTR-005"]), ("in use; missed 2 meetings", HEALTHY),
                             ("dropped - failed", HEALTHY), ("open - blocked", HEALTHY), ("in use - supported by IT", HEALTHY)):
            with self.subTest(status):
                self.assertEqual(self.one(status), want)
        self.assertIn('Status says "confirmed; failed in June"', self.run_on("a.csv", lines(self.H, "A1,x,few,2027-01-31,confirmed; failed in June,,"))[1])

    def test_a_figure_that_is_not_final_is_shown(self) -> None:
        """While the check is open, and for a claim that was given up: no finding, and not passed over either."""
        for status, result in (("open", "6 of 20 so far"), ("In progress", "6 of 20 so far"), ("in use", "pending: 41 of 100"), ("", "in progress: 41 of 100"), ("Dropped", "41 of 100"),
                               ("Killed", "41 of 100"), ("Archived", "41 of 100"), ("Stopped", "41 of 100")):
            with self.subTest(status=status, result=result):
                rc, out, _ = self.run_on("a.csv", lines(self.H, "A1,Users book online,under 50 of 100,2027-01-31,%s,%s," % (status, result)))
                self.assertEqual(rc, 0, out)
                self.assertIn('"%s"' % result, out.split("for you to read")[1])
        for status in ("in use", "", "done", "closed"):
            self.assertEqual(self.one(status, "41 of 100"), ["CTR-005"])
        for result in ("2 of 100 (failed)", "In May: failed", "Test failed: 9 percent missed", "pending: 41 of 100 (failed)"):       # that says more than a figure
            self.assertEqual(self.one("open", result), ["CTR-005"])
        late = self.run_on("a.csv", lines(self.H, "A1,Users book online,under 50 of 100,2026-10-31,In progress,6 of 20 so far,"))[1]
        self.assertIn("what is on record is marked as unfinished", late)
        self.assertIn("1 overdue", late)

    def test_a_mark_that_moved_beside_such_a_figure(self) -> None:
        row = "A1,Users book online,under %d of 100,2027-01-31,Open,41 of 100,"
        self.assertEqual(ids(lines(self.H, row % 30), old=lines(self.H, row % 50)), ["CTR-012"])
        row = "A1,Users book online,under %d of 100,2027-01-31,Open,pending (Kim is away),"
        self.assertEqual(ids(lines(self.H, row % 30), old=lines(self.H, row % 50)), HEALTHY)

    def test_a_result_that_begins_with_what_was_done(self) -> None:
        for result in ("Shipped: 4 percent more", '"Scaled, 41 of 100 replied"', "Live: 40 percent use it", "Accepted: 41 of 100", "Revised: 41 of 100"):
            with self.subTest(result):
                self.assertEqual(self.one("open", result.strip('"')), ["CTR-005"])
        self.assertEqual(self.one("failed", "Pivot: 2 of 100 replied", "new form"), HEALTHY)
        self.assertEqual(self.one("open", "Shipped"), HEALTHY)

    def test_partly(self) -> None:
        for word in ("Partially confirmed", "Partially validated", "Partly met", "partially true"):
            with self.subTest(word):
                text = lines(self.H, "A1,Lift is free,over 5 late,2026-10-31,%s,2 on weekdays,%s")
                self.assertEqual((ids(text % (word, "count Mondays")), ids(text % (word, ""))), (HEALTHY, ["CTR-010"]))


class ListsOfChecks(Files):
    BASE = {"id": "A1", "claim": "The filter removes lead", "against": "above 5"}

    def ids(self, *checks: Any, **more: Any) -> List[str]:
        return ids(data(dict(self.BASE, checks=list(checks), **more)), "json")

    def test_a_check_without_a_day(self) -> None:
        good = {"date": "2026-07-01", "result": "confirmed: 1.8"}
        for other in ({"date": "03/10/2026", "text": "did not work"}, {"date": "October", "text": "did not work"}, {"date": "2026-06-31", "text": "did not work"}, {"text": "did not work"},
                      {"date": "03/04/2026", "result": "pending"}, {"date": "October", "result": "9 in two homes"}):
            with self.subTest(ascii(other)):
                self.assertEqual(self.ids(good, other), UNREAD)
                if "date" in other:
                    self.assertIn("CTR-000", self.ids(other))
        out = self.run_on("a.json", [dict(self.BASE, due="2027-01-31", checks=[{"date": "03/04/2026", "note": "did not work"}])])[1]
        self.assertIn("Add --dates dmy or --dates mdy", out)
        out = self.run_on("a.json", [dict(self.BASE, checks=[{"date": "03/04/2026", "note": "did not work"}])], "--dates", "dmy")[1]
        self.assertIn("CTR-005", out)
        self.assertEqual(self.ids(good, {"passed": None, "note": "asked Kim"}), HEALTHY)
        self.assertEqual(ids(data(dict(self.BASE, due="2027-01-31", tests=[{"name": "form B", "tool": "survey"}])), "json"), HEALTHY)      # tests that are only described

    def test_a_list_of_remarks(self) -> None:
        good = {"date": "2026-11-01", "result": "confirmed: 2"}
        self.assertEqual(self.ids(good, {"date": "2026-12-01", "notes": ["9 in two homes"]}), ["CTR-005"])
        self.assertEqual(self.ids({"date": "2026-12-01", "notes": ["9 in two homes"]}), ["CTR-005"])

    def test_a_result_that_begins_with_what_was_done(self) -> None:
        good = {"date": "2026-11-01", "result": "confirmed: 2"}
        self.assertEqual(self.ids(good, {"date": "2026-12-01", "result": "shipped: 4 percent more"}), ["CTR-005"])
        self.assertEqual(self.ids(good, {"date": "2026-12-01", "result": "pending; failed: 9 in two homes"}), ["CTR-010"])

    def test_a_verdict_and_a_remark(self) -> None:
        for check in ({"status": "confirmed", "comment": "2 late"}, {"verdict": "confirmed", "summary": "2 late"}, {"passed": True, "notes": "2 late"}, {"passed": True, "value": 2},
                      {"status": "confirmed", "details": ["2 late"]}):
            with self.subTest(ascii(check)):
                self.assertEqual(self.ids(dict(check, date="2026-11-20")), HEALTHY)
        for check in ({"status": "confirmed"}, {"status": "confirmed", "method": "survey"}, {"status": "confirmed", "checked_by": "Kim"}):
            self.assertEqual(self.ids(dict(check, date="2026-11-20")), ["CTR-005"], check)
        self.assertEqual(self.ids({"date": "2026-11-20", "status": "confirmed", "comment": "failed: 9 late"}), ["CTR-005"])


class OtherColumns(Files):
    def test_a_state_that_is_a_place(self) -> None:
        text = lines("ID,Assumption,State,Kill criteria,Due,Status", "A1,Texts help,Ohio,over 5,2027-02-01,open", "A2,Maps help,NY,over 3,2027-02-01,open")
        rc, out, _ = self.run_on("a.csv", text)
        self.assertEqual((rc, "not used: State\n" in out), (0, True), out)
        self.assertEqual(ids(text.replace("Ohio", "failed")), ["CTR-005", "CTR-010", "CTR-015"])
        record = {"claim": "Texts help", "against": "over 5", "due": "2027-02-01", "status": "open", "state": "Texas"}
        self.assertEqual(ids(data(record), "json"), HEALTHY)
        self.assertEqual(ids(lines("Assumption,Kill criteria,Due,State", "Texts help,over 5,2027-02-01,Parked")), ["CTR-015"])       # it is the only status here

    def test_a_column_without_a_name_is_listed(self) -> None:
        text = lines("ID,Assumption,Kill criteria,Due,Status,", "A1,Texts help,over 8,2027-02-01,open,%s")
        self.assertIn("not used: (column 6 without a name)", self.run_on("a.csv", text % "did not work: 12 percent missed")[1])
        self.assertNotIn("not used", self.run_on("a.csv", text % "")[1])
        self.assertIn("without a name", self.run_on("a.json", [{"claim": "x", "against": "few", "due": "2027-02-01", "": "did not work"}])[1])

    def test_a_table_whose_header_is_a_row(self) -> None:
        text = "| ID | Assumption | Kill criteria | Due |\n|---|---|---|---|\n| A1 | Maps help | 3 or fewer | 2027-02-01 |\n\n| A1 | %s |\n|---|---|\n"
        self.assertEqual((ids(text % "failed", "markdown"), ids(text % "Kim", "markdown")), (UNREAD, HEALTHY))


class TwoVersions(Files):
    def both(self, old: Any, new: Any, name: str = "a.csv") -> str:
        """The report on the new version."""
        return self.run_on(name, new, "--before", self.write("old-" + name, old))[1]

    def test_a_retest_in_the_list_of_checks(self) -> None:
        base = {"id": "A1", "claim": "Texts cut missed visits", "against": "over 8 percent"}
        for first, second in (({"result": "failed"}, {"result": "confirmed"}), ({"passed": False, "n": 100}, {"passed": True, "n": 100}), ({"passed": False, "note": "count"}, {"passed": True, "note": "count"})):
            first, second = dict(first, date="2026-07-01"), dict(second, date="2026-10-01")
            with self.subTest(ascii(second)):
                old = [dict(base, checks=[first])]
                out = self.both(old, [dict(base, checks=[first, second])], "a.json")
                self.assertNotIn("CTR-013", out)
                self.assertIn('the last check was "2026-07-01" and is now "2026-10-01"', out)
                self.assertIn("CTR-013", self.both(old, [dict(base, checks=[second])], "a.json"))        # the failed check is gone

    def test_a_later_check_or_another_source(self) -> None:
        head = "ID,Assumption,Kill criteria,Status,Last checked,Source"
        old = lines(head, "A1,Patients book online,fewer than 50,Failed,2026-07-01,count July")
        for cells, want in (("2026-10-01,count July", False), ("2026-07-01,count October", False), ("2026-07-01,count July", True), ("2026-06-01,count July", True), ("2027-01-15,count July", True)):
            with self.subTest(cells):
                out = self.both(old, lines(head, "A1,Patients book online,fewer than 50,Confirmed," + cells))
                self.assertEqual("CTR-013" in out, want, out)
                self.assertEqual('the status was "Failed" and is now "Confirmed"' in out, not want, out)
        # what counts against the claim may still not change without a word
        self.assertIn("CTR-012", self.both(old, lines(head, "A1,Patients book online,fewer than 30,Confirmed,2026-10-01,count July")))

    def test_a_status_that_says_revised(self) -> None:
        head = "ID,Assumption,Wrong if,Status,Result"
        rows = ["A1,Lift is free%s,over 5 late,%s,failed: 9 late" % x for x in (("", "Failed"), (" after 9", "Revised"), (" after 10", "Revised"))]
        out = self.both(lines(head, rows[0]), lines(head, rows[1]))
        self.assertIn("verdict: healthy", out)
        self.assertIn('the claim was "Lift is free" and is now "Lift is free after 9"', out)
        self.assertIn("CTR-012", self.both(lines(head, rows[1]), lines(head, rows[2])))

    def test_what_is_no_new_text(self) -> None:
        head = "ID,%s,Wrong if,Due,Status,Result"
        for kind, old, new in (("Assumption", "Failed,Failed in 41 of 100", "Confirmed,Confirmed in 41 of 100"), ("Assumption", "Failed,41 of 100 booked", 'Confirmed,"41 of 100, booked"'),
                               ("Assumption", "Failed,Failed in 41 of 100", "Confirmed,confirmed: 41 of 100"), ("Prediction", ",no", ",yes"), ("Prediction", ",resolved no", ",came true")):
            with self.subTest(new):
                text = lines(head % kind, "A1,Rents rise,rents fall,2026-06-30,%s")
                self.assertEqual(ids(text % new, old=text % old), ["CTR-013"])
        self.assertEqual(ids(text.replace("fall", "fall by 5 percent") % ",yes", old=text % ",no"), ["CTR-012", "CTR-013"])
        records = [{"id": "F1", "forecast": "The line opens before " + month, "wrong_if": "it is shut", "outcome": said} for month, said in (("June", "no"), ("December", "yes"))]
        self.assertEqual(ids(data(records[1]), "json", data(records[0])), ["CTR-012", "CTR-013"])

    def test_a_note_that_stands_for_the_result(self) -> None:
        """It is the same note, although the tool takes it for the result once the claim has a verdict."""
        text = lines("ID,Assumption,Kill criteria,Due date,Status,Notes", "A1,Patients book online,fewer than %s of 100 book,2026-12-31,%s,41 of 100 booked%s")
        old = text % ("50", "Open", "")
        self.assertEqual(ids(text % ("30", "Confirmed", ""), old=old), ["CTR-012"])
        self.assertEqual(ids(text % ("30", "Confirmed", "; mark changed in May"), old=old), HEALTHY)

    def test_what_names_an_entry_that_is_gone(self) -> None:
        head = "ID,Assumption,Kill criteria,Due date,Status,Result,Notes"
        kept = "%s,Leaflets help,under 5,%s,Open,,%s"
        for gone, due, note, named in (
            ("H1", "H1 2027", "", False), ("H1", "2027-03-01", "moved to H1 2027", False), ("H1", "2027-03-01", "moved to 2027-H1", False), ("H1", "2027-03-01", "H1 dropped in May", True),
            ("Q3", "2027-03-01", "wait for Q3 2027", False), ("A-1", "2027-03-01", "Gave a 1 percent lift", False), ("A-1", "2027-03-01", "A-1 dropped", True), ("A-1", "2027-03-01", "see A1", True),
            ("A1", "2027-03-01", "(A-1) dropped", True), ("1.2", "2027-03-01", "up by 1.2 percent", False), ("1.2", "2027-03-01", "no. 1.2 dropped", True), ("Exp 3", "2027-03-01", "Exp 3 dropped", True),
            ("A1", "2027-03-01", "Texts help was dropped", True),
        ):
            with self.subTest(gone=gone, due=due, note=note):
                old = lines(head, "%s,Texts help,over 8,2026-06-30,Failed,9 percent," % gone, kept % ("B2", "2026-12-31", ""))
                self.assertEqual(ids(lines(head, kept % ("B2", due, note)), old=old), HEALTHY if named else ["CTR-013"])


class TheReport(Files):
    def test_strict_shows_what_counts(self) -> None:
        text = lines("ID,Assumption,Kill criteria,Due date,Status,Result", "A1,Texts help,over 8,2026-06-30,Confirmed,no complaints")
        rc, out, _ = self.run_on("a.csv", text, "--strict")
        self.assertEqual((rc, "INFO   CTR-006 line 2" in out, "changes no verdict" in out), (1, True, False), out)
        rc, out, _ = self.run_on("a.csv", text)
        self.assertEqual((rc, "CTR-006" in out, "changes no verdict" in out), (0, False, True), out)

    def test_an_unknown_word_may_be_no_status(self) -> None:
        self.assertIn('--map "note=COLUMN"', self.run_on("a.csv", lines("Assumption,Kill criteria,Due,State", "Texts help,over 5,2027-02-01,Ohio"))[1])


class Time(Files):
    def seconds(self, *args: str) -> float:
        start = time.process_time()                                 # not the clock on the wall: other programs run too
        self.assertIn(run_main("scan", *args, *AT)[0], (0, 1, 2))
        return time.process_time() - start

    def test_many_claims_that_end_alike(self) -> None:
        head = "ID,Assumption,Kill criteria,Due date,Status\n"
        old, new = (self.write(name, head + "".join("%s%d,%s %d same words here again now,m%s,2027-01-01,open\n" % (name[0], i, name[0], i, i if name == "o.csv" else "") for i in range(8000)))
                    for name in ("o.csv", "n.csv"))
        self.assertLess(self.seconds(new, "--before", old), 12)      # it was 25 seconds and more

    def test_many_dated_remarks(self) -> None:
        checks = [{"date": "2026-01-%02d" % (i % 28 + 1), "text": "seen %d" % i} for i in range(20000)]
        self.assertLess(self.seconds(self.write("a.json", json.dumps([{"claim": "x", "against": "over 5", "checks": checks}]))), 9)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
