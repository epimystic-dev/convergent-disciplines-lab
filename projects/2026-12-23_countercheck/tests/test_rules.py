"""For every rule: rows that fire exactly that rule, and rows that must stay quiet."""

from __future__ import annotations

import json
import unittest
from datetime import date, timedelta

from tests.support import ALL_IDS, SEVERITIES, TODAY, codes, row, scan, without

HELD_FAILURE = dict(status="failed", result="9 percent", checked="2026-10-31", due="2026-10-31")
GOOD = dict(status="confirmed", result="6 percent")

#: rule id -> rows; each row alone must give that rule and nothing else
FIRES = {
    "CTR-001": [row(against=t) for t in ("", "none", "TBD", "-", "if we are wrong", "The opposite happens", "\u2605")],
    "CTR-002": [row(against="Reminder texts do not cut missed appointments")],
    "CTR-003": [row(due=t) for t in ("", "TBD", "eventually", "after launch", "2026-02-30")]
               + [row(due="", checked="2026-06-01"), row(due="", source="trial report 4")],
    "CTR-004": [row(due=t) for t in ("2026-12-22", "2026-11", "2026-Q3", "2025")]
               + [row(due="2026-12-15", checked="2026-06-01", written="2026-07-01"), row(due="2026-06-30", next_check="2027-01-01"),
                  row(next_check="2026-06-30", checked="2026-06-29"),
                  row(due="", next_check="2026-06-01", checked="2026-01-01", **GOOD),
                  row(due="", next_check="2026-06-01", **GOOD)],
    "CTR-005": [row(status="confirmed"), row(status="confirmed", notes="Kim is on leave"), row(status="closed"), row(status="", result="fewer than before"),
                row(status="closed", notes="Confirmed: the pilot with 40 users"),         # a note is not read
                row(status="in use", result="41 of 100"), row(status="open", result="41 of 100 (failed)"), row(result="shipped: 41 of 100"),
                row(against="", success_criteria="three signed contracts", status="completed", result="two signed"),
                row(against="", success_criteria="+10 percent", status="completed", result="+14 percent"),
                row(status="", result="\u2705"), row(status="confirmed", result="unclear: 7 percent"),
                row(status="unclear", result="failed: 9 percent", decision="dropped")],
    "CTR-006": [row(status="confirmed", result=t) for t in
                ("no complaints so far", "signed off by the board", "12,000 downloads", "consistent with our strategy")]
               + [without(row(status="confirmed", notes="no complaints so far"), "result")],
    "CTR-007": [row(source="Report A; report a.", **GOOD), row(source="Report B (based on Report A); Report A", **GOOD),
                row(source=["https://www.example.org/a#x", "http://example.org/a/"], **GOOD),
                row(sources=[{"ref": "B", "based_on": "A"}, {"ref": "C", "based_on": "A"}], **GOOD),
                row(sources=[{"ref": "B", "based_on": "C"}, {"ref": "C", "based_on": "B"}], **GOOD)],
    "CTR-008": [row(written="2026-10-02", checked="2026-10-01", **GOOD)],
    "CTR-009": [row(status="in use", result="failed: 9 percent", due="2026-10-31"),
                row(status="in use", result="failed: 9 percent", due="", next_check="2027-02-28"),
                row(status="confirmed", result="failed: 9 percent"), row(status="failed", result="confirmed: 6 percent")],
    "CTR-010": [row(status="failed", result="9 percent", due="2026-10-31"),
                row(status="inconclusive", result="7 to 9 percent", due="2026-10-31")],
    "CTR-011": [row(testable="no", **GOOD), row(testable=False, status="failed", result="9 percent")],
    "CTR-015": [row(status=t) for t in ("Parked", "Confirmed?", "\u2705", "\u0441onfirmed")]
               + [row(checked="last spring", **GOOD), row(checked="2027-01-02", **GOOD), row(testable="perhaps"),
                  row(due="soon", next_check="2027-01-01"), row(next_check="spring", **GOOD)],
}

#: rule id -> (earlier rows, new rows)
FIRES_BEFORE = {
    "CTR-012": [([row(**GOOD)], [row(against="missed appointments stay at 9 percent or more", **GOOD)]),
                ([row(**GOOD)], [row(claim="Reminder texts cut missed appointments in town", **GOOD)]),
                ([row(against="", **GOOD)], [row(**GOOD)])],
    "CTR-013": [([row(status="failed", result="9 percent"), row(id="B", claim="Letters work", against="few reply")],
                 [row(id="B", claim="Letters work", against="few reply")]),
                ([row(status="failed", result="9 percent")], [row(status="confirmed", result="9 percent")]),
                ([row(status="", result="failed: 9 percent")], [row(status="", result="confirmed: 9 percent")]),
                ([row(status="failed", result="9 percent")], [row(claim="Reminder texts cut missed appointments in town")])],
    "CTR-014": [([row(due="2026-06-30")], [row()])],
}

QUIET = [
    row(), row(due="2026-12-23"), row(due="2026-12"), row(due="2026"), row(against="", success_criteria="under 6 percent"),
    row(against="", status="dropped"), row(against="", due="", status="by definition"),
    row(claim="Texts cut missed appointments to 6", against="Texts do not cut missed appointments to 6"),
    row(**GOOD), row(due="2026-01-01", **GOOD), row(status="confirmed", source="report 4"), row(status="Pending"),
    row(status="backlog"), row(due="2026-06-01", checked="2026-05-30"), row(due="2026-06-01", checked="2026-06-02"),
    without(row(status="confirmed", notes="pilot with 40 users in May"), "result"),
    row(status="", result="no result yet"), row(result="n/a", decision="\u2014", notes="..."),
    row(status="confirmed", result="asked 40 patients, no complaints"), 
    row(source="Report A; Report B", **GOOD), row(written="2026-10", checked="2026-10-01", **GOOD),
    row(decision="keep", **HELD_FAILURE), row(notes="see the minutes", **dict(HELD_FAILURE, status="in use", result="failed: 9 percent")),
    row(status="failed", result="confirmed: 6 percent", notes="the first count was wrong"),
    row(decision="dropped", **HELD_FAILURE), row(status="rejected", result="9 percent"),
    row(status="failed", result="9 percent", decision="send letters instead"),
    row(status="inconclusive", result="7 to 9 percent", checked="2026-10-31", due="2027-03-01"),
    row(testable="no", against="", due=""),
    row(result="41 of 100"), row(status="in progress", result="41 of 100"), row(result="pending: 41 of 100"),      # these are shown for a person to read
    row(status="dropped", result="41 of 100"), row(status="stopped", result="41 of 100"),
]

QUIET_BEFORE = [
    ([row()], [row(against="Missed  appointments stay at **8 percent** or more.", **GOOD)]),
    ([row()], [row(against="missed appointments stay at 9 percent or more")]),              # no result yet
    ([row()], [row(against="missed appointments stay at 9 percent or more", notes="mark raised on 2 May", **GOOD)]),
    ([row(status="failed", result="9 percent")], [row(status="dropped")]),
    ([row(status="failed", result="9 percent")], [row(**GOOD)]),                             # a new result
    ([row()], [row(against="missed appointments stay at 9 percent or more", **GOOD)]),      # came with the change
    ([row(status="failed", result="9 percent")],
     [row(claim="Reminder texts cut missed appointments in town", notes="narrowed after the miss of October")]),
    ([row(due="2026-12-31")], [row()]),
    ([row(due="2026-06-30")], [row(notes="postponed: the texts start in January")]),
]


class EveryRule(unittest.TestCase):
    def test_no_rule_is_untested(self):
        self.assertEqual(sorted(list(FIRES) + list(FIRES_BEFORE)), ALL_IDS)

    def test_the_code_has_exactly_these_rules(self):
        from countercheck import ALL_RULES
        self.assertEqual([r.id for r in ALL_RULES], ALL_IDS)

    def test_fires(self):
        for rule, rows in FIRES.items():
            for r in rows:
                with self.subTest(rule=rule, row=ascii(r)):
                    self.assertEqual(codes([r]), [rule])

    def test_fires_against_an_earlier_version(self):
        for rule, pairs in FIRES_BEFORE.items():
            for old, new in pairs:
                with self.subTest(rule=rule, new=ascii(new)):
                    self.assertEqual(codes(new, old=old), [rule])

    def test_quiet(self):
        for r in QUIET:
            with self.subTest(row=ascii(r)):
                self.assertEqual(codes([r]), [])

    def test_quiet_against_an_earlier_version(self):
        for old, new in QUIET_BEFORE:
            with self.subTest(new=ascii(new)):
                self.assertEqual(codes(new, old=old), [])


class WithoutToday(unittest.TestCase):
    def test_says_what_it_cannot_judge(self):
        found, _ = scan([row(), row(id="A2", claim="Letters work", against="few reply")], today=None)
        self.assertEqual([(f.rule_id, f.line) for f in found], [("CTR-004", 0)])
        self.assertIn("2 claim(s) have a date", found[0].message)

    def test_moved_dates_too(self):
        self.assertEqual(codes([row()], old=[row(due="2026-06-30")], today=None), ["CTR-004", "CTR-014"])


class OnceForTheTable(unittest.TestCase):
    ROWS = [{"claim": "Claim number %d" % n, "status": "open"} for n in range(4)]

    def test_what_the_whole_table_lacks_is_said_once(self):
        found, _ = scan(self.ROWS)
        self.assertEqual([(f.rule_id, f.line) for f in found], [("CTR-001", 0), ("CTR-003", 0)])

    def test_a_column_with_gaps_is_reported_row_by_row(self):
        found, _ = scan([dict(r, against="", due="2027-01-31") for r in self.ROWS])
        self.assertEqual([(f.rule_id, f.line) for f in found], [("CTR-001", n) for n in (1, 2, 3, 4)])


class Settings(unittest.TestCase):
    def test_a_house_word(self):
        self.assertEqual(codes([row(status="Parked")], words={"parked": ("none", "")}), [])

    def test_settings_that_change_the_result_are_in_the_report(self):
        from countercheck import Options, ReadOptions, read, scan_register
        opts = Options(today=TODAY, disabled=("CTR-006",), reading=ReadOptions(words={"parked": ("none", "")}))
        text = json.dumps([row(status="confirmed", result="no complaints so far")])
        found, info = scan_register(read(text, "json", "new.json", opts.reading), opts)
        self.assertEqual(found, [])
        self.assertEqual(info.settings, {"dates": "", "words": {"parked": "open"}, "rules_off": ["CTR-006"],
                                         "left_out": 1})

    def test_a_date_that_could_be_two_days_is_not_used(self):
        other = row(id="A2", claim="Letters work", against="few reply", due="14/02/2027")
        found, _ = scan([row(due="03/04/2027"), other])
        self.assertEqual([f.rule_id for f in found], ["CTR-000"])
        self.assertIn("1 date(s) such as '03/04/2027'", found[0].message)
        self.assertIn("--dates dmy if that is right: '14/02/2027'", found[0].hint)
        self.assertEqual(codes([row(due="03/04/2027"), other], order="dmy"), [])

    def test_an_id_used_twice(self):
        self.assertEqual(codes([row(), row(claim="Letters work", against="few reply")]), ["CTR-015"])

    def test_note_when_nothing_ever_failed(self):
        rows = [row(id=str(n), claim="Text number %d helps" % n, **GOOD) for n in range(10)]
        self.assertIn("every one is confirmed", scan(rows)[1].notes[0])
        self.assertEqual(scan(rows[:9])[1].notes, [])
        self.assertEqual(scan(rows[:9] + [row(id="z", decision="dropped", **HELD_FAILURE)])[1].notes, [])


class Severities(unittest.TestCase):
    def test_each_rule_has_the_severity_of_the_design(self):
        from countercheck import ALL_RULES
        self.assertEqual({r.id: r.severity for r in ALL_RULES}, {i: SEVERITIES.get(i, "MEDIUM") for i in ALL_IDS})

    def test_findings_carry_the_severity_of_their_rule(self):
        for rule, rows in FIRES.items():
            with self.subTest(rule):
                self.assertEqual({f.severity for f in scan([rows[0]])[0]}, {SEVERITIES.get(rule, "MEDIUM")})
        for rule, pairs in FIRES_BEFORE.items():
            with self.subTest(rule):
                self.assertEqual({f.severity for f in scan(pairs[0][1], old=pairs[0][0])[0]}, {SEVERITIES.get(rule, "MEDIUM")})


#: more near misses: one step away from a finding
NEAR = {
    "CTR-001: the claim failed and was dropped": row(against="", decision="dropped", **HELD_FAILURE),
    "CTR-001: labelled untestable in a column": row(against="", testable="no"),
    "CTR-001: a pass mark instead": row(against="none", resolution_criteria="at least 10 shops sign"),
    "CTR-002: the claim holds a figure": row(claim="Texts save 5 visits", against="Texts do not save 5 visits"),
    "CTR-002: one word of its own": row(against="Reminder texts do not cut missed appointments in winter"),
    "CTR-002: a pass mark beside it": row(against="Reminder texts do not cut missed appointments",
                                          success_criteria="under 6 percent"),
    "CTR-003: the next check has a date": row(due="", next_check="2027-03-01"),
    "CTR-003: dropped": row(due="", status="dropped"),
    "CTR-004: dropped": row(due="2026-01-01", status="dropped"),
    "CTR-004: untestable": row(due="2026-01-01", testable="no"),
    "CTR-004: checked, and only the first date has passed": row(due="2026-01-01", checked="2026-01-01",
                                                                next_check="2027-01-01", **GOOD),
    "CTR-006: the result came out against": row(status="failed", result="no complaints so far", decision="dropped"),
    "CTR-007: one source": row(source="Report A", **GOOD),
    "CTR-007: one of three has its own origin": row(sources=[{"ref": "B", "based_on": "A"}, {"ref": "A"}, {"ref": "D"}], **GOOD),
    "CTR-008: the same day": row(written="2026-10-01", checked="2026-10-01", **GOOD),
    "CTR-008: nothing came back": row(written="2026-10-02", checked="2026-10-01"),
    "CTR-009: no check date, but a later due date": row(status="failed", result="9 percent", due="2027-02-28",
                                                        decision="keep: a strike distorted that month"),
    "CTR-010: only a note": row(status="failed", result="9 percent", due="2026-10-31", notes="told the clinics"),
    "CTR-011: labelled, and only open": row(testable="no", status="open"),
    "CTR-011: labelled in words": row(status="value judgement", against="", due=""),
    "CTR-004: a check came back before the date passed": row(due="2026-01-01", checked="2026-01-01", **GOOD),
}


class NearMisses(unittest.TestCase):
    def test_near_misses(self):
        for name, r in NEAR.items():
            with self.subTest(name):
                self.assertEqual(codes([r]), [])

    def test_the_due_day_itself_is_not_late(self):
        """An interval is late only when its last day is over."""
        for due, last in (("2026-12-15", date(2026, 12, 15)), ("2026-11", date(2026, 11, 30)),
                          ("2026-Q3", date(2026, 9, 30)), ("2026", date(2026, 12, 31))):
            with self.subTest(due):
                self.assertEqual(codes([row(due=due)], today=last), [])
                self.assertEqual(codes([row(due=due)], today=last + timedelta(days=1)), ["CTR-004"])

    def test_any_text_is_an_answer_and_an_empty_mark_is_none(self):
        """What the text says is for a person to judge."""
        for text, want in (("no", []), ("bad month", []), ("ship anyway", []), ("n/a", ["CTR-009"]), ("-", ["CTR-009"]), ("", ["CTR-009"])):
            for name in ("notes", "decision"):
                with self.subTest(text=text, column=name):
                    self.assertEqual(codes([row(**dict(HELD_FAILURE, status="in use", result="failed: 9 percent", **{name: text}))]), want)

    def test_figures_are_not_compared(self):
        """Neither a hit nor a miss: only the entry can say which way it came out."""
        for result in ("6 percent", "9 percent", "much better", "see page 8"):
            self.assertEqual(codes([row(status="closed", result=result)]), ["CTR-005"])


class Messages(unittest.TestCase):
    """The parts of a message that tell the reader what was seen."""

    def one(self, r, *parts, **kw):
        found, _ = scan([r], **kw)
        self.assertEqual(len(found), 1, [f.rule_id for f in found])
        for part in parts:
            self.assertIn(part, found[0].message)
        self.assertNotEqual(found[0].hint, "")
        return found[0]

    def test_messages(self):
        for r, parts in (
            (row(against="if we are wrong"), ['"if we are wrong" names nothing anyone could look for']),
            (row(against="", validation_method="ask in the spring survey"), ['"ask in the spring survey"', "not which result"]),
            (row(against=""), ["nothing says what would count against this claim"]),
            (row(due="eventually"), ['"eventually" is not a date']),
            (row(due="", checked="2026-06-01"), ["2026-06-01"]),
            (row(due="2026-12-15"), ["2026-12-15", "8 day(s) ago", "none is on record"]),
            (row(due="", next_check="2026-12-15", checked="2026-06-01"), ["2026-12-15", "2026-06-01"]),
            (row(status="confirmed", result="unclear: 7 percent"), ["disagree", "confirmed", "unclear"]),
            (row(status="confirmed"), ['marked "confirmed"', "nothing says what came back"]),
            (row(status="Closed"), ['"Closed" is on record', "for or against"]),
            (row(status="confirmed", result="no complaints so far"), ["silence", '"no complaints"']),
            (row(written="2026-10-02", checked="2026-10-01", **GOOD), ["2026-10-02", "2026-10-01"]),
            (row(testable="no", **GOOD), ["labelled untestable", '"confirmed"']),
        ):
            with self.subTest(parts[0]):
                self.one(r, *parts)

    def test_ctr_009_names_only_what_is_missing(self):
        held = dict(status="in use", result="failed: 9 percent", checked="2026-10-31")
        self.one(row(**held), "no reason", "no later check")
        self.assertNotIn("later check", self.one(row(next_check="2027-02-28", **held), "no reason").message)

    def test_ctr_012_shows_both_wordings(self):
        self.one(row(against="missed appointments stay at 9 percent or more", **GOOD),
                 "missed appointments stay at 8 percent or more", "missed appointments stay at 9 percent or more", old=[row(**GOOD)])

    def test_ctr_013_names_the_earlier_file_and_line(self):
        found, _ = scan([row(id="B", claim="Letters work", against="few reply")],
                        old=[row(id="B", claim="Letters work", against="few reply"), row(status="failed", result="9 percent")])
        self.assertEqual([f.rule_id for f in found], ["CTR-013"])
        self.assertIn("old.json", found[0].path + " " + found[0].message)

    def test_an_unknown_word_is_said_once_with_its_count(self):
        rows = [row(id=str(n), claim="Text %d helps" % n, status="Parked") for n in range(3)]
        found, _ = scan(rows)
        self.assertEqual([f.rule_id for f in found], ["CTR-015"])
        self.assertIn("Parked", found[0].message)
        self.assertIn("3", found[0].message)

    def test_no_claim_can_be_checked(self):
        notes = scan([row(testable="no"), row(id="A2", claim="Letters work", status="dropped")])[1].notes
        self.assertIn("no claim in this list can be checked", " ".join(notes).lower())


class States(unittest.TestCase):
    """Every claim is in exactly one state; the first that fits, in the order of the design."""

    CASES = [
        ("overdue", row(due="2026-12-15")),
        ("waiting", row()),
        ("open", row(due="")),
    ]

    def test_named_in_the_library(self):
        for name, r in self.CASES:
            with self.subTest(name):
                self.assertEqual(scan([r])[1].states[name], 1)

    def test_exactly_one(self):
        rows = [r for _, r in self.CASES] + [
            row(testable="no", **GOOD), row(status="failed", result="9 percent"), row(status="dropped"), row(**GOOD),
            row(status="confirmed"), row(status="unclear"), row(status="closed")]
        seen = []
        for r in rows:
            states = {k: v for k, v in scan([r])[1].states.items() if v}
            with self.subTest(ascii(r)):
                self.assertEqual(list(states.values()), [1])
            seen += states
        self.assertEqual(len(set(seen)), 10)
        together = [dict(r, id=str(n), claim="%s in clinic %d" % (r["claim"], n)) for n, r in enumerate(rows)]
        self.assertEqual({k: v for k, v in scan(together)[1].states.items() if v}, {k: 1 for k in seen})


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
