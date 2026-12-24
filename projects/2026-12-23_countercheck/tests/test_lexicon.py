"""How words are read: status words, empty entries, and results that are not a check."""

from __future__ import annotations

import unittest

from tests.support import Files, codes, register, row, without

#: from the table of the design
OUTCOMES = {
    "for": ("confirmed", "validated", "supported", "passed", "met", "true", "yes"),
    "against": ("failed", "refuted", "falsified", "not supported", "false", "no", "rejected", "invalidated", "no longer true"),
    "unclear": ("inconclusive", "mixed", "partial", "weak support"),
    "unsaid": ("closed", "done", "completed", "reviewed"),
    "none": ("open", "pending", "in progress", "backlog", "untested", "not yet", "in use", "active", "assumed", "accepted",
             "keep", "ship", "dropped", "retired", "superseded", "revised", "kill", "pivot"),
}
HELD = ("in use", "active", "assumed", "accepted", "keep", "ship")
GONE = ("dropped", "retired", "superseded", "kill", "pivot")
CHANGED = ("revised", "changed", "narrowed", "reworded")
UNTESTABLE = ("untestable", "by definition", "value judgement", "conceptual")


def outcome(**changes: object) -> str:
    return register([row(**changes)]).claims[0].outcome


class StatusWords(unittest.TestCase):
    def test_outcomes(self) -> None:
        for want, words in OUTCOMES.items():
            for word in words:
                with self.subTest(word):
                    self.assertEqual(outcome(status=word), want)
                    self.assertEqual(outcome(status="  %s " % word.upper()), want)
                    self.assertNotIn("CTR-015", codes([row(status=word)]))

    def test_held(self) -> None:
        for word in HELD:
            with self.subTest(word):
                self.assertEqual(codes([row(status=word, result="failed: 9 percent", due="2026-10-31")]), ["CTR-009"])

    def test_gone(self) -> None:
        for word in GONE:
            with self.subTest(word):
                self.assertEqual(codes([row(status=word, against="", due="")]), [])
                self.assertEqual(codes([row(status=word, result="failed: 9 percent")]), [])
        for word in ("rejected", "invalidated", "no longer true"):
            with self.subTest(word):
                self.assertEqual(codes([row(status=word, result="9 percent")]), [])

    def test_changed(self) -> None:
        """An answer to a failed check; a claim that was only reworded is judged like any other."""
        for word in CHANGED:
            with self.subTest(word):
                self.assertEqual(codes([row(status=word, result="failed: 9 percent")]), [])
                self.assertEqual(codes([row(status=word, against="", due="")]), ["CTR-001", "CTR-003"])

    def test_untestable(self) -> None:
        for word in UNTESTABLE:
            with self.subTest(word):
                self.assertEqual(codes([row(status=word, against="", due="")]), [])
                self.assertEqual(codes([row(status=word, result="confirmed: 6 percent")]), ["CTR-011"])

    def test_the_word_and_the_rest_of_the_cell(self) -> None:
        for cell, want in (("Failed: 0.4 points", "against"), ("Confirmed by survey", "for"), ("Closed - confirmed", "for"),
                           ("Confirmed in the pilot", "for"), ("Failed on 3 May", "against"), ("Not supported (p = 0.4)", "against")):
            with self.subTest(cell):
                self.assertEqual(outcome(status=cell), want)

    def test_a_word_inside_a_sentence_is_no_verdict(self) -> None:
        for cell in ("Failed to recruit enough users", "Confirmed?", "Failed?"):
            with self.subTest(cell):
                self.assertNotIn(outcome(status="", result=cell), ("for", "against"))
                self.assertNotIn(outcome(status=cell), ("for", "against"))

    def test_the_same_word_in_different_columns(self) -> None:
        self.assertEqual(outcome(status="", result="held"), "for")
        self.assertEqual(outcome(status="held"), "none")
        base = without(row(), "status")
        self.assertEqual(register([dict(base, **{"Validated?": "No"})]).claims[0].outcome, "none")
        self.assertEqual(register([dict(base, **{"Validated?": "Yes"})]).claims[0].outcome, "for")

    def test_the_beginning_of_a_result(self) -> None:
        """A verdict word that runs on into a sentence counts only where the status is no verdict."""
        for cell, want in (("Failed", "against"), ("failed: 41 of 100", "against"), ("Failed (41 of 100)", "against"), ("Failed 41 of 100", "against"), ("Failed in 3 of 5 clinics", "against"),
                           ("Confirmed by the audit", "for"), ("41 of 100 (failed)", "none"), ("In May: failed", "none"), ("Failed payments: 2 percent", "none"), ("Test failed: 41", "none"),
                           ("Lost 3 of 120 people", "none"), ("failed: 41 of 100 (Aug); 78 of 100 (Nov)", "against"), ("failed: 41 of 100; confirmed: 78 of 100", "unsaid")):
            with self.subTest(cell):
                self.assertEqual(outcome(status="open", result=cell), want)
                self.assertEqual(outcome(status="confirmed", result=cell), "against" if cell in ("Failed", "failed: 41 of 100", "Failed (41 of 100)") else "for")

    def test_decisions_and_notes_are_never_read(self) -> None:
        for name in ("decision", "notes"):
            for text in ("dropped", "failed: 9 percent", "confirmed", "keep", "no decision yet", "untestable"):
                with self.subTest(column=name, text=text):
                    self.assertEqual(codes([row(**{name: text})]), [])
                    self.assertEqual(outcome(**{name: text}), "none")

    def test_the_firmest_word_decides(self) -> None:
        self.assertEqual(outcome(status="confirmed", result="failed: 9 percent"), "against")
        self.assertEqual(outcome(status="confirmed", result="unclear: 7 percent"), "unclear")
        self.assertEqual(outcome(status="closed", result="confirmed: 6 percent"), "for")

    def test_words_nobody_taught_the_tool(self) -> None:
        for cell in ("Parked", "Bestaetigt", "\u2705", "\U0001f7e2", "\u0441onfirmed", "confirmed\u200b"):
            with self.subTest(ascii(cell)):
                self.assertEqual(codes([row(status=cell)]), ["CTR-015"])

    def test_words_that_switch_rules_off_match_exactly(self) -> None:
        for cell in ("dropped\u200b", "untestable\u200b", "dr\u043epped", "untestable?", "dropped?", "not dropped"):
            with self.subTest(ascii(cell)):
                self.assertIn("CTR-001", codes([row(status=cell, against="")]))

    def test_empty_cells(self) -> None:
        for cell in ("-", "n/a", "TBD", "none", "no result yet", "", "  "):
            with self.subTest(cell):
                self.assertEqual(codes([row(result=cell)]), [])
                if cell != "no result yet":
                    self.assertEqual(codes([row(against=cell)]), ["CTR-001"])


class WhatCountsAgainst(unittest.TestCase):
    CLAIM = "Users want to filter by year"
    SAYS_NOTHING = ("none", "nothing", "TBD", "?", "n/a", "if we are wrong", "If it is false.", "the claim is wrong", "it is not true",
                    "The opposite happens", "if this turns out to be false", "we are wrong")
    ONLY_NEGATES = ("Users do not want to filter by year", "users don't want to filter", "Users want no filter by year")
    SAYS_SOMETHING = ("fewer than 1 in 10 use it", "nobody opens the menu in May", "two shops cancel", "search stays the only entry",
                      "support gets letters about it", "below 5", "> 5")

    def test_entries(self) -> None:
        for entries, want in ((self.SAYS_NOTHING, ["CTR-001"]), (self.ONLY_NEGATES, ["CTR-002"]), (self.SAYS_SOMETHING, [])):
            for entry in entries:
                with self.subTest(entry):
                    self.assertEqual(codes([row(claim=self.CLAIM, against=entry)]), want)


class StandIns(Files):
    """Phrases that are often offered as a result. Finding one is only ever a note."""

    def test_phrases(self) -> None:
        for result, want in (("No complaints so far", True), ("no-one complained", True), ("Sign-off received", True), ("it is obvious", True), ("Best-seller", True),
                             ("asked 40 patients, no complaints", False), ("6 percent missed", False), ("Read 14 letters; none mentions parking", False), ("see report 14", False)):
            with self.subTest(result):
                self.assertEqual("CTR-006" in codes([row(status="confirmed", result=result)]), want)

    def test_the_four_kinds(self) -> None:
        for result in ("no complaints", "signed off by the board", "10,000 downloads", "won funding", "makes sense"):
            with self.subTest(result):
                self.assertEqual(codes([row(status="confirmed", result=result)]), ["CTR-006"])
                self.assertEqual(codes([row(status="", result=result)]), ["CTR-005"])           # nobody called it confirmed

    def test_it_is_a_note_that_a_person_always_sees(self) -> None:
        for options in ((), ("--strict",), ("--include-info",)):
            rc, out, _ = self.run_on("a.csv", "Claim,Wrong if,Status,Result\nIt is easy,three go back,confirmed,no complaints\n", *options)
            self.assertEqual((rc, out.count("silence"), "not shown" in out), (int("--strict" in options), 1, False), out)

    def test_a_stand_in_among_the_sources(self) -> None:
        self.assertEqual(codes([row(status="confirmed", result="", source="no complaints so far")]), ["CTR-006"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
