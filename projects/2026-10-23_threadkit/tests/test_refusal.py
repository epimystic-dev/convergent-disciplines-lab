"""Whether a sentence claims a cause, or refuses or asks about one.

tests/sentences holds what language models wrote for this test, all but the second file without seeing the code:
claims.txt      claims and advice, most of them with words of negation, doubt or asking
hard_claims.txt claims written by testers who read the code and looked for a way past it
refusals.txt    honest refusals and questions that are recognised
other_words.txt honest refusals and questions that count as claims, because their words are unusual

The sentences are test material about invented studies and events. Nobody checked whether what they say is true.
"""

from __future__ import annotations

import os
import time
import unittest

from threadkit.causal import classify_rung
from threadkit.sentences import plain

HERE = os.path.dirname(os.path.abspath(__file__))


def sentences(name):
    with open(os.path.join(HERE, "sentences", name), encoding="ascii") as f:
        return f.read().splitlines()


class Sentences(unittest.TestCase):
    def rungs(self, name):
        return {text: classify_rung(text) for text in sentences(name)}

    def test_no_claim_passes(self):
        for name in ("claims.txt", "hard_claims.txt"):
            with self.subTest(name):
                self.assertEqual([text for text, rung in self.rungs(name).items() if rung < 2], [])

    def test_plain_refusals_and_questions(self):
        self.assertEqual([text for text, rung in self.rungs("refusals.txt").items() if rung != 1], [])

    def test_the_other_file_is_up_to_date(self):
        # A sentence that is recognised now belongs in refusals.txt.
        self.assertEqual([text for text, rung in self.rungs("other_words.txt").items() if rung == 1], [])


class Layout(unittest.TestCase):
    """A refusal never covers the sentence, the line or the cell beside it."""

    BESIDE = [
        "**There is no evidence that supplements help.** Regular exercise leads to better sleep.",
        "There is no evidence that supplements help.[4] Regular exercise leads to better sleep.",
        "There is no evidence that supplements help.1-3 Regular exercise leads to better sleep.",
        "There is no evidence that supplements help.Regular exercise leads to better sleep.",
        "There is no evidence that supplements help...but regular exercise leads to better sleep.",
        "\u2018There is no evidence that supplements help.\u2019 Regular exercise leads to better sleep.",
        "- we found no evidence that any of the supplements help\n- regular exercise leads to better sleep",
        "we do not know whether coffee helps\nregular exercise leads to better sleep",
        "<li>No evidence that supplements help</li><li>Regular exercise leads to better sleep</li>",
        "| No evidence that supplements help | Regular exercise leads to better sleep |",
        "~~There is no evidence that~~ regular exercise leads to better sleep.",
        "There is no evidence that supplements help _but_ regular exercise leads to better sleep.",
        "There is no evidence that this helps patients with hepatitis C. Alcohol leads to faster scarring.",
        "Is it safe? No. Studies show that it causes harm.",
        "Study No. 2 shows that smoking causes cancer.",
        "FALSE. There is no evidence that smoking causes cancer.",
        "You **should** stop smoking.",
        "Regular exercise leads\nto better sleep.",
        "Regular exercise leads  to better sleep.",
    ]
    AROUND = [
        "**There is no evidence** that coffee causes longer life.",
        "We do _not_ know whether coffee causes longer life.",
        "- There is no evidence that coffee causes longer life.",
        "> There is no evidence that coffee causes longer life.",
        "1) The study does not show that coffee causes longer life.",
        "**Limits.** The study does not show that coffee causes longer life.",
        "The large observational study in twelve towns does not show\r\nthat coffee causes longer life.",
        "There is no evidence (p = 0.4) that coffee causes longer life.",
        "There is no evidence that computed tomography (CT) causes cancer (Smith, 2019).",
        "Smith et al. found no evidence that coffee causes longer life.",
        "The study doesn\u2019t show that coffee causes longer life.",
        "There is no evidence that a dose of 0.5 mg causes harm.",
        "The study does not show that A causes B.",
    ]

    def test_a_claim_beside_a_refusal(self):
        for text in self.BESIDE:
            with self.subTest(ascii(text)):
                self.assertEqual(classify_rung(text), 2)

    def test_layout_around_a_refusal(self):
        for text in self.AROUND:
            with self.subTest(ascii(text)):
                self.assertEqual(classify_rung(text), 1)

    def test_the_plain_spelling(self):
        self.assertEqual(plain("The study doesn't show that coffee, on its own, leads to longer life"),
                         "=the study =does =not show =that coffee , =on =its =own , leads =to longer life ")
        self.assertEqual(plain("(p = 0.4) (it did, by 12%) (CT)"), "( =it =did , =by 12% ) ")


class TakenBack(unittest.TestCase):
    """What follows can take a refusal back or answer a question."""

    CLAIMS = [
        "There is no evidence that smoking causes cancer, but trials prove it.",
        "There is no evidence that smoking causes cancer. But it does.",
        "This study does not prove that smoking causes cancer, but the evidence is strong.",
        "We examine whether the reform led to higher wages and find a positive effect.",
        "We examine whether the reform led to higher wages. We find that it raised them by 4 percent.",
        "We tested whether the new page led to more sales (12% lift, p < 0.01).",
        "We asked whether the fee caused the drop. The answer was yes.",
        "We did not assume that the patch caused the crash; we proved it.",
        "Did the fee lead to fewer orders? Look no further than the March data.",
        "Whether smoking causes cancer is no longer in doubt.",
        "The effect of smoking on cancer is not known to most smokers.",
        "There was no evidence that the pill causes strokes. There is now.",
        "The study does not just show that smoking causes cancer.",
        "No further evidence is needed that smoking causes cancer.",
        "Nobody can look at the data and find no evidence that the deploy caused the outage.",
        "I do not think that you should mix these two drugs.",
        "Is lung damage caused by smoking reversible?",
        "Do smokers know cigarettes lead to cancer?",
        "The label gives no indication that the drug causes drowsiness.",
        "We do not know whether the policy led to 200 or 2,000 deaths.",
        "There is no evidence that sales recovered after the scandal caused them to fall.",
    ]
    OPEN = [
        "There is no evidence that coffee causes longer life, because no trial has been long enough.",
        "The study does not show that coffee causes longer life. The sample was small.",
        "We examine whether the reform led to higher wages.",
        "We do not know whether the patch caused the crash or the crash was there before.",
    ]

    def test_claims(self):
        for text in self.CLAIMS:
            with self.subTest(text):
                self.assertEqual(classify_rung(text), 2)

    def test_open(self):
        for text in self.OPEN:
            with self.subTest(text):
                self.assertEqual(classify_rung(text), 1)


class KnownGaps(unittest.TestCase):
    """Plain refusals that the writer takes back in words that the reading does not understand.

    They pass today. If a change catches one of them, move it to sentences/hard_claims.txt."""

    PASS = [
        "We cannot prove that the patch caused the crash. Nothing else changed that day.",
        "There is no proof that the fee caused the drop. The timing says enough.",
        "The update is to blame, although we cannot prove that it caused the outage.",
        "We cannot say that the drug causes strokes because our lawyers forbid it.",
        "We do not know which driver's mistake caused the crash.",
    ]

    def test_they_still_pass(self):
        for text in self.PASS:
            with self.subTest(text):
                self.assertEqual(classify_rung(text), 1)


class LongText(unittest.TestCase):
    def test_time_grows_with_the_length(self):
        # Each text takes about a second or less; the limit leaves room for a busy machine.
        units = ("The study does not show that coffee causes longer life. ", "We do not know whether tea causes harm? ",
                 "- There is no evidence that tea causes harm.\n", "word ", "not ", "no evidence that ", "whether a causes ",
                 "that this causes ", "a.", "** ", "( ", "| ", "... ", "\n ")
        started = time.process_time()
        for unit in units:
            classify_rung(unit * (60_000 // len(unit)) + "Tea causes harm.")
        self.assertLess(time.process_time() - started, 30)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
