"""Two versions of one register: which rows belong together, and what a list may do without an alarm."""

from __future__ import annotations

import csv
import io
import re
import unittest
from typing import Any, Dict, List

from tests.support import Files, codes, row, scan

GOOD = dict(status="confirmed", result="6 percent")
FAILED = dict(status="failed", result="9 percent", decision="dropped")
LETTERS = dict(id="A2", claim="Letters are read", against="fewer than 20 of 100 reply")
CALLS = dict(id="A3", claim="Calls get shorter", against="calls stay above 5 minutes")


class Pairing(Files):
    def compared(self, old: List[Dict[str, Any]], new: List[Dict[str, Any]]) -> str:
        before = self.write("old.json", old)
        out = self.run_on("new.json", new, "--before", before)[1]
        return next(x for x in out.split("\n") if "compared with" in x).split("json: ")[1]

    def test_counts(self) -> None:
        a, b, c = row(), row(**LETTERS), row(**CALLS)
        for old, new, want in (([a, b], [a, b], "2 matched, 0 new, 0 gone"), ([a], [a, b, c], "1 matched, 2 new, 0 gone"),
                               ([a, b, c], [c], "1 matched, 0 new, 2 gone"), ([a, b, c], [c, a, b], "3 matched, 0 new, 0 gone")):
            with self.subTest(want):
                self.assertEqual(self.compared(old, new), want)

    def test_wording_comes_before_the_id(self) -> None:
        """A sorted and renumbered list must not look like a rewritten one."""
        old = [row(id=1), row(**dict(LETTERS, id=2)), row(**dict(CALLS, id=3))]
        new = [row(**dict(CALLS, id=1, **GOOD)), row(id=2, **GOOD), row(**dict(LETTERS, id=3, **GOOD))]
        self.assertEqual(self.compared(old, new), "3 matched, 0 new, 0 gone")
        self.assertEqual(codes(new, old=old), [])

    def test_a_reworded_claim_is_found_by_its_id(self) -> None:
        self.assertEqual(self.compared([row()], [row(claim="Reminder texts cut missed visits")]), "1 matched, 0 new, 0 gone")

    def test_without_ids(self) -> None:
        """The entry on what counts against it still tells which claim it is, unless two claims share it."""
        self.assertEqual(self.compared([row(id="")], [row(id="", claim="Something else")]), "1 matched, 0 new, 0 gone")
        self.assertEqual(self.compared([row(id="")], [row(id="", claim="Something else", against="few reply")]), "0 matched, 1 new, 1 gone")
        self.assertEqual(self.compared([row(id=""), row(id="", claim="Calls fall")], [row(id="", claim="Something else")]), "0 matched, 1 new, 2 gone")

    def test_equal_wordings_pair_in_order(self) -> None:
        old = [row(id="", against="a sign %d is seen" % n) for n in (1, 2)]
        new = [dict(r, **GOOD) for r in old]
        self.assertEqual(codes(new, old=old), [])
        self.assertEqual(codes(list(reversed(new)), old=old), [])            # the mark tells them apart
        self.assertEqual(codes([dict(new[0], against="a sign 3 is seen"), new[1]], old=new), ["CTR-012"])


class ChangedTerms(unittest.TestCase):
    NINE = "missed appointments stay at 9 percent or more"

    def test_a_moved_pass_mark(self) -> None:
        old, new = row(success_criteria="at least 50 of 100", **GOOD), row(success_criteria="at least 30 of 100", **GOOD)
        self.assertEqual(codes([new], old=[old]), ["CTR-012"])

    def test_text_that_was_there_before_explains_nothing(self) -> None:
        said = dict(GOOD, notes="changed the form in May", decision="keep")
        self.assertEqual(codes([row(against=self.NINE, **said)], old=[row(**said)]), ["CTR-012"])
        self.assertEqual(codes([row(against=self.NINE, **dict(said, notes="keep", decision="changed the form in May"))], old=[row(**said)]), ["CTR-012"])
        self.assertEqual(codes([row(against=self.NINE, **dict(said, notes=""))], old=[row(**said)]), ["CTR-012"])

    def test_any_new_text_sends_the_change_to_a_person(self) -> None:
        """Whatever it says: both wordings and the new text stand side by side in the report."""
        for name, text in (("notes", "mark lowered on 2 May"), ("notes", "Kim is on leave"), ("decision", "moved to production"), ("result", "6 percent in all 3 clinics")):
            with self.subTest(text):
                found, info = scan([row(against=self.NINE, **dict(GOOD, **{name: text}))], old=[row(**GOOD)])
                self.assertEqual(found, [])
                self.assertEqual(len(info.to_read), 1)
                for part in ("8 percent or more", "9 percent or more", text):
                    self.assertIn(part, info.to_read[0]["message"])

    def test_a_mark_that_moved_and_then_failed(self) -> None:
        """Changed terms matter whichever way the result came out."""
        new = row(against="missed appointments stay at 7 percent or more", **FAILED)
        self.assertEqual(codes([new], old=[row(**FAILED)]), ["CTR-012"])


MARK = "missed appointments stay at 8 percent or more in three clinics"


class CorrectedTyping(unittest.TestCase):
    """A corrected typing error raises no alarm and is named in the report; a figure or a number word is no typing error."""

    def test_a_corrected_word_is_named(self) -> None:
        for was in ("missed apointments stay at 8 percent or more in three clinics",
                    "missed appointments stay at 8 pecent or more in three clinics",
                    "missed appointments stay at 8 precent or more in three clinics",
                    "misssed appointmants stay at 8 percent or more in three clinics"):
            with self.subTest(was):
                found, info = scan([row(against=MARK, **GOOD)], old=[row(against=was, **GOOD)])
                self.assertEqual([f.rule_id for f in found], [])
                self.assertRegex(info.to_read[0]["message"], 'only the spelling of the entry .* differs: "[a-z]+" is now "[a-z]+"')

    def test_the_claim_itself(self) -> None:
        self.assertEqual(codes([row(**GOOD)], old=[row(claim="Reminder texts cut mised appointments", **GOOD)]), [])

    def test_other_ways_to_write_the_same(self) -> None:
        for was in (MARK.replace("8 percent", "8 %"), MARK.replace("8 percent", "8%"), MARK.replace("8 percent", "8 per cent"),
                    MARK.replace("or more in", "or more, in"), MARK.replace("percent or", "percent-or")):
            with self.subTest(was):
                self.assertEqual(codes([row(against=MARK, **GOOD)], old=[row(against=was, **GOOD)]), [])

    def test_what_is_no_typing_error(self) -> None:
        for was in ("missed appointments stay at 9 percent or more in three clinics",        # a figure
                    "missed appointments stay at 80 percent or more in three clinics",
                    "missed appointments stay at 8 percent or more in seven clinics",        # a number word
                    "missed appointments stay at 8 percent or more in clinics",              # a word more
                    "missed appointments stay at 8 percent or less in three clinics",
                    "missed appointments stay at 8 or more in three clinics"):
            with self.subTest(was):
                self.assertEqual(codes([row(against=MARK, **GOOD)], old=[row(against=was, **GOOD)]), ["CTR-012"])
        for was, now in (("eight", "eighty"), ("fifty", "fifth"), ("million", "millions 2"), ("now", "not"), ("0.5", "0,5"), ("-5", "5"),
                         ("group A", "group B"), ("under", "over"), ("above", "about"), ("legal", "illegal"), ("< 5", "> 5")):
            with self.subTest(was=was, now=now):
                old, new = row(against="calls rise to %s in May" % was, **GOOD), row(against="calls rise to %s in May" % now, **GOOD)
                self.assertEqual(codes([new], old=[old]), ["CTR-012"])

    def test_an_open_claim_needs_no_mention(self) -> None:
        self.assertEqual(scan([row(against=MARK)], old=[row(against=MARK.replace("percent", "pecent"))])[1].to_read, [])


class RenamedColumn(unittest.TestCase):
    def test_the_hint_speaks_of_the_name_even_for_one_row(self) -> None:
        for rows in ([row(**GOOD)], [row(**GOOD), row(**dict(LETTERS, **GOOD))]):
            new = [{("stop signal" if k == "against" else k): v for k, v in r.items()} for r in rows]
            found = [f for f in scan(new, old=rows)[0] if f.rule_id == "CTR-012"]
            with self.subTest(len(rows)):
                self.assertEqual(len(found), 1)
                self.assertIn("name of the column", found[0].hint)

    def test_the_note_that_a_hint_proposes_clears_the_finding(self) -> None:
        for old in (row(against="missed appointments stay at 9 percent or more", **GOOD), {k: v for k, v in row(**GOOD).items() if k != "against"}):
            hint = [f.hint for f in scan([row(**GOOD)], old=[old])[0] if f.rule_id == "CTR-012"][0]
            note = re.findall("'([^']+)'", hint)[-1]
            with self.subTest(note):
                self.assertEqual(codes([row(notes=note, **GOOD)], old=[old]), [])


class Failures(unittest.TestCase):
    def test_a_failure_marked_as_dropped_stays_quiet(self) -> None:
        for new in (row(**FAILED), row(status="dropped"), row(status="revised", due="2027-03-01")):
            self.assertEqual(codes([new], old=[row(status="failed", result="9 percent")]), [])

    def test_every_entry_that_is_gone_is_missed(self) -> None:
        """HIGH only when the old entry has the verdict that it failed."""
        for change, severity in ((dict(), "MEDIUM"), (GOOD, "MEDIUM"), (dict(status="dropped"), "MEDIUM"), (dict(status="busted"), "MEDIUM"), (dict(status=""), "MEDIUM"),
                                 (dict(status="", result="9 percent missed"), "MEDIUM"), (dict(status="open", notes="it was refuted in May"), "MEDIUM"),
                                 (dict(status="", result="Failed: 9 percent missed"), "HIGH"), (FAILED, "HIGH")):
            gone = row(**dict(LETTERS, **change))
            with self.subTest(ascii(change)):
                found = scan([row()], old=[row(), gone])[0]
                self.assertEqual([(f.rule_id, f.severity, f.claim) for f in found], [("CTR-013", severity, "A2")])
                found, info = scan([row(notes="A2 dropped in May, see the minutes")], old=[row(), gone])
                self.assertEqual((found, [(t["path"], t["claim"]) for t in info.to_read]), ([], [("old.json", "A2")]))

    def test_new_text_has_to_name_it(self) -> None:
        """What the text says of it is for a person to judge; a plain number needs a word such as 'no.' before it."""
        for number, note, want in (("A2", "A2 dropped", []), ("A2", "see (a2).", []), ("A2", "A21 was dropped", ["CTR-013"]), ("A2", "one was dropped", ["CTR-013"]),
                                   ("2", "2 clinics closed", ["CTR-013"]), ("2", "No. 2 was archived", []), ("2", "merged with #2", []), ("B", "plan B", ["CTR-013"]),
                                   ("A2", "Letters are read: this was given up", []), ("", "Letters are read: this was given up", [])):
            with self.subTest(number=number, note=note):
                self.assertEqual(codes([row(notes=note)], old=[row(), row(**dict(LETTERS, id=number))]), want)

    def test_text_that_was_there_before_does_not_count(self) -> None:
        self.assertEqual(codes([row(notes="waits for A2")], old=[row(notes="waits for A2"), row(**LETTERS)]), ["CTR-013"])

    def test_the_hint_clears_it(self) -> None:
        for number in ("A2", "2", "H 1", "Hypothesis 1", "#7", "A:1"):
            old = [row(), row(**dict(LETTERS, id=number))]
            note = re.findall("'([^']+)'", scan([row()], old=old)[0][0].hint)[-1]
            self.assertEqual(codes([row(notes=note)], old=old), [], note)
        self.assertEqual(scan([row()], old=[row(), row(**dict(LETTERS, id=""))])[0][0].hint, "Keep the row and mark it dropped.")
        self.assertIn("with its verdict", scan([row()], old=[row(), row(**dict(LETTERS, **FAILED))])[0][0].hint)

    def test_a_failure_that_turned_into_something_else(self) -> None:
        old = [row(status="failed", result="9 percent", decision="dropped for now")]
        for change in (dict(), dict(status="confirmed", result="9 percent"), dict(status="unclear", result="9 percent"), dict(decision="dropped for now"),
                       dict(status="value judgement"), dict(status="Shelved")):
            with self.subTest(ascii(change)):
                self.assertIn("CTR-013", codes([row(**change)], old=old))


class NothingChangesWithoutATrace(unittest.TestCase):
    """A change of a status or a result is a finding or stands in the section for a person to read."""

    def seen(self, old: Dict[str, Any], new: Dict[str, Any]) -> str:
        found, info = scan([new], old=[old])
        return " ".join([f.message for f in found if f.rule_id in ("CTR-012", "CTR-013")] + [t["message"] for t in info.to_read])

    def test_every_change(self) -> None:
        for was, now, parts in (
            (dict(status="", result="41 of 100"), dict(status="confirmed", result="62 of 100"), ("blank", '"confirmed"', '"41 of 100"', '"62 of 100"')),
            (dict(status="open", result="Test failed, 9 percent"), dict(status="open"), ('"Test failed, 9 percent"', "blank")),
            (dict(status="busted", result="9 percent"), dict(status="confirmed", result="9 percent"), ('"busted"', '"confirmed"')),
            (dict(status="confirmed", result="6 percent"), dict(status="open"), ('"confirmed"', '"open"', '"6 percent"')),
            (dict(status="", result="confirmed: 41"), dict(status="", result="failed: 41"), ('"confirmed: 41"', '"failed: 41"')),
        ):
            with self.subTest(was=was, now=now):
                message = self.seen(row(**was), row(**now))
                for part in parts:
                    self.assertIn(part, message)

    def test_what_did_not_change_is_not_listed(self) -> None:
        for r in (row(), row(**GOOD)):
            self.assertEqual(self.seen(r, dict(r, notes="told the clinics")), "")

    def test_a_check_that_is_gone_from_the_list_of_checks(self) -> None:
        failed, passed = {"date": "2026-04-01", "result": "failed: 9"}, {"date": "2026-10-01", "result": "confirmed: 3"}
        self.assertIn("the list of checks no longer has 2026-04-01: failed: 9", self.seen(row(checks=[failed, passed]), row(checks=[passed])))
        self.assertNotIn("no longer", self.seen(row(checks=[failed]), row(checks=[failed, passed])))

    def test_a_postponed_check_with_a_note(self) -> None:
        self.assertIn("was 2026-06-30 and is now 2027-01-31; new: note \"Kim is on leave\"", self.seen(row(due="2026-06-30"), row(notes="Kim is on leave")))


class MovedDates(unittest.TestCase):
    def test_an_earlier_date_is_no_delay(self) -> None:
        self.assertEqual(codes([row(due="2027-01-15")], old=[row(due="2027-01-31")]), [])

    def test_a_check_came_back(self) -> None:
        new = row(next_check="2027-06-30", **GOOD)
        self.assertEqual(codes([new], old=[row(due="2026-06-30")]), [])

    def test_a_newer_check_is_on_record(self) -> None:
        self.assertEqual(codes([row(checked="2026-06-29", due="2027-01-31")], old=[row(due="2026-06-30")]), [])


def table(head: str, *rows: str) -> str:
    return "\n".join((head,) + rows) + "\n"


class OtherShapes(Files):
    def test_the_older_file_has_another_format(self) -> None:
        old = self.write("old.md", "| Claim | Falsifier | Due | Status |\n|---|---|---|---|\n"
                                   "| Texts help | 5 percent are missed | 2027-01-31 | confirmed: 6 percent |\n")
        new = "Claim,Falsifier,Due,Status,Result\nTexts help,8 percent are missed,2027-01-31,confirmed,6 percent\n"
        rc, out, _ = self.run_on("new.csv", new, "--before", old)
        self.assertEqual((rc, "CTR-012" in out), (2, True), out)

    def test_the_older_file_may_lack_a_mapped_column(self) -> None:
        old = self.write("old.csv", "Claim,Falsifier,Due,Status\nTexts help,8 percent,2027-01-31,open\n")
        new = "Claim,Falsifier,Due,Status,Kim says\nTexts help,8 percent,2027-01-31,open,fine\n"
        self.assertEqual(self.run_on("new.csv", new, "--before", old, "--map", "note=Kim says")[0], 0)

    def test_an_older_file_that_cannot_be_read(self) -> None:
        """It must never look as if there were nothing to report."""
        from tests.support import CSV
        for name, data in (("empty.csv", ""), ("other.csv", "a,b\n1,2\n"), ("latin.csv", b"Claim,Falsifier\n\xe9,x\n"),
                           ("broken.json", "{"), ("short.csv", CSV + "A2,Letters help\n")):
            with self.subTest(name):
                self.assert_not_read(self.run_on("new.csv", CSV, "--before", self.write(name, data)), name)
        self.assert_not_read(self.run_on("new.csv", CSV, "--before", self.write("x.csv", CSV) + ".gone"))


class ALogOverSixMonths(Files):
    """A list kept the way teams keep them. Each step is honest; none may raise an alarm about two versions."""

    JULY = table("No,Assumption,Falsifier,Due date,Status,Outcome,Comments",
                 "1,Texts cut missed visits,8 percent or more are missed,2026-09-30,Open,,",
                 "2,Staff like the new screen,booking takes over 40 seconds,2026-10-31,Open,,",
                 "3,The old system can go,a clinic needs it on 15 November,2026-11-15,Open,,",
                 "4,A leaflet is enough,fewer than half have heard of it,2026-08-31,Open,,")
    #: a result came in, one failed, a row was added on top and everything renumbered
    SEPTEMBER = table("No,Assumption,Falsifier,Due date,Status,Outcome,Comments",
                      "1,Links in texts work,fewer than 50 of 100 book,2026-12-31,Open,,new this month",
                      "2,Texts cut missed visits,8 percent or more are missed,2026-09-30,Confirmed,6.1 percent,",
                      "3,Staff like the new screen,booking takes over 40 seconds,2026-10-31,Open,,",
                      "4,The old system can go,a clinic needs it on 15 November,2026-11-15,Open,,",
                      "5,A leaflet is enough,fewer than half have heard of it,2026-08-31,Failed,19 of 80,letters go out instead")
    #: columns renamed and moved, sorted by status, a date postponed with a note, the failure closed
    NOVEMBER = table("No,Status,Hypothesis,Kill criteria,Review date,Result,Notes,Owner",
                     "1,Confirmed,Texts cut missed visits,8 percent or more are missed,2026-09-30,6.1 percent,,IT",
                     "2,Confirmed,Staff like the new screen,booking takes over 40 seconds,2026-10-31,median 28 seconds,,IT",
                     "3,Dropped,A leaflet is enough,fewer than half have heard of it,2026-08-31,19 of 80,letters go out instead,IT",
                     "4,Open,Links in texts work,fewer than 50 of 100 book,2026-12-31,,new this month,IT",
                     "5,Open,The old system can go,a clinic needs it on 15 November,2027-02-28,,postponed: the north clinic moves in January,IT")
    #: a finished success was moved to an archive, and a note says so
    DECEMBER = "".join(x for x in io.StringIO(NOVEMBER) if "Staff like" not in x).replace("new this month", "no. 2 was archived in December")

    def test_no_alarm(self) -> None:
        steps = [("2026-07-31", self.JULY), ("2026-09-30", self.SEPTEMBER), ("2026-11-30", self.NOVEMBER), ("2026-12-23", self.DECEMBER)]
        for n, (day, text) in enumerate(steps):
            for m in range(2 if n == 3 else 0, n):                  # the note names a number of November
                with self.subTest(day=day, before=steps[m][0]):
                    old = self.write("old.csv", steps[m][1])
                    out = self.run_on("new.csv", text, "--today", day, "--before", old)[1]
                    self.assertEqual([i for i in ("CTR-012", "CTR-013", "CTR-014", "CTR-000") if i in out], [], out)

    def test_an_archived_success_without_a_note_is_named(self) -> None:
        rc, out, _ = self.run_on("new.csv", self.DECEMBER.replace("no. 2 was archived in December", ""), "--before", self.write("old.csv", self.NOVEMBER))
        self.assertEqual((rc, out.count("CTR-01")), (1, 1), out)
        self.assertRegex(out, 'MEDIUM CTR-013 line 3 of .*old.csv \\(2\\): this entry is gone .* had "Confirmed"')

    def test_the_same_log_with_one_mark_lowered(self) -> None:
        new = self.NOVEMBER.replace("8 percent or more", "9 percent or more")
        rc, out, _ = self.run_on("new.csv", new, "--before", self.write("old.csv", self.SEPTEMBER))
        self.assertEqual((rc, out.count("CTR-012")), (2, 1), out)

    def test_the_same_log_with_the_failure_taken_out(self) -> None:
        new = "".join(x for x in io.StringIO(self.NOVEMBER) if "leaflet" not in x)
        rc, out, _ = self.run_on("new.csv", new, "--before", self.write("old.csv", self.SEPTEMBER))
        self.assertEqual((rc, out.count("CTR-013")), (2, 1), out)

    def test_every_order_of_the_rows_gives_the_same_findings(self) -> None:
        head, *rows = list(csv.reader(io.StringIO(self.NOVEMBER)))
        old = self.write("old.csv", self.SEPTEMBER)
        for turn in range(len(rows)):
            buf = io.StringIO()
            csv.writer(buf, lineterminator="\n").writerows([head] + rows[turn:] + rows[:turn])
            with self.subTest(turn):
                out = self.run_on("new.csv", buf.getvalue(), "--before", old)[1]
                self.assertNotIn("CTR-01", out)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
