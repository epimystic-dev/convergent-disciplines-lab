from __future__ import annotations

import time
import unittest

from threadkit.causal import check, classify_rung, fairness_check
from tests.support import claim, codes


class Classify(unittest.TestCase):
    def test_association(self):
        self.assertEqual(classify_rung("Coffee drinkers have lower all-cause mortality."), 1)

    def test_hyphenated_cause_is_not_a_verb(self):
        self.assertEqual(classify_rung("All-cause mortality fell."), 1)

    def test_intervention_if_you(self):
        self.assertEqual(classify_rung("If you take this drug your blood pressure falls."), 2)

    def test_intervention_will(self):
        self.assertEqual(classify_rung("The new policy will reduce emissions."), 2)

    def test_recommendation(self):
        self.assertEqual(classify_rung("You should drink three cups a day."), 2)

    def test_causes(self):
        self.assertEqual(classify_rung("Smoking causes cancer."), 2)

    def test_counterfactual(self):
        self.assertEqual(classify_rung("Had they not cut the budget, the bridge would have stood."), 3)

    def test_but_for(self):
        self.assertEqual(classify_rung("But for the delay, the patient would recover."), 3)


class Asserted(unittest.TestCase):
    """An intervention phrase raises the rung only where the sentence asserts it."""

    REFUSED = [
        "Coffee intake is associated with longevity; it does not follow that drinking more leads to a longer life.",
        "You should not read this association as causal.",
        "We cannot conclude that coffee causes longer life.",
        "The study does not show that coffee leads to longer life.",
        "There is no evidence that the policy caused the decline.",
        "Correlation does not imply that coffee causes longevity.",
        "The effect of coffee on lifespan is not identifiable from these data.",
        "Whether coffee causes longer life is not settled by this study.",
        "Nobody knows whether the subsidy led to higher output.",
        "An observational study cannot show that coffee causes longer life.",
        "These data do not establish that screening leads to fewer deaths.",
        "It would be wrong to say that the subsidy caused the growth.",
        "We don't know if the drug will reduce mortality.",
        "The authors stop short of saying that exposure caused the illness.",
        "Nothing in this survey shows that training led to higher pay.",
        "The design cannot tell us whether the programme caused the improvement.",
        "This is a correlation and should not be interpreted as showing that coffee causes longevity.",
        "The survey was never designed to test this, and it does not demonstrate that the scheme led to savings.",
        "It is premature to conclude that the new timetable caused the delays.",
        "We do not know whether the grant led to extra jobs.",
    ]
    ASSERTED = [
        "There is no doubt that smoking causes cancer.",
        "Not surprisingly, the subsidy led to higher output.",
        "I can't stress enough that you should drink more coffee.",
        "Smoking causes cancer.",
        "You should drink more coffee.",
        "Raising the minimum wage will reduce turnover.",
        "You should not take this drug during pregnancy.",
        "The study does not just show a correlation; it shows that coffee causes longer life.",
        "Nobody knows why, but smoking causes cancer.",
        "We cannot conclude that the drug is safe, because it causes liver damage.",
        "People who jog live longer, so you should jog.",
        "The effect is not identifiable from these data; still, coffee causes longer life.",
        "Not only is it linked to longevity, it leads to a longer life.",
        "It is not just associated with cancer: smoking causes it, and it led to these deaths.",
        "Without a doubt the reform led to growth.",
        "There can be no doubt that the vaccine prevented deaths and led to recovery.",
        "The company did not disclose it, but the chemical caused the illness.",
        "Critics say otherwise, yet the data show the tax will reduce smoking.",
        "It's no accident that austerity led to unrest.",
        "The trial did not run long, and the drug causes nausea.",
        "We were not surprised that the ban resulted in fewer injuries.",
        "Never mind the confounders: coffee causes longer life.",
        "The report did not mention that the leak caused the fire.",
        "You should stop taking it because it causes harm.",
        "Nothing else explains it; the policy led to the decline.",
        "The claim that smoking causes cancer is well established.",
        "We did not know that the chemical caused the illness.",
        "It is wrong to say it has no effect: the drug causes harm.",
        "Nothing was done, and the delay led to losses.",
        "No one doubts that the fire resulted in the closure.",
        "Whatever the mechanism, raising the price will reduce demand.",
        "The study could not have been clearer: exercise leads to better sleep.",
        "They do not say so openly, but the merger resulted in layoffs.",
        "Whether or not you like it, smoking causes cancer.",
    ]
    COUNTERFACTUAL = [
        "No patient would have survived without the drug.",
        "Had they not cut the budget, the bridge would have stood.",
        "It does not follow that the bridge would have stood.",
    ]
    # The refusal covers the phrase although punctuation, a list or an aside stands between them.
    REFUSED_ACROSS = [
        "The effect of age, sex, and income on turnout is not identifiable from these data.",
        "The effect of coffee on lifespan: not identifiable from these data.",
        "The extent to which the scheme led to savings is not identifiable.",
        "You should not conclude that coffee causes longer life.",
        "We should not infer that the ban led to fewer injuries.",
        "There is no evidence (p = 0.4) that coffee causes longer life.",
        "The study doesn\u2019t show that coffee causes longer life.",
        "We cannot conclude, from these data, that coffee causes longer life.",
        "The study does not show that coffee, on its own, leads to longer life.",
        "Although coffee is linked to longevity, the study does not show that it causes longer life.",
        "We cannot conclude coffee causes longer life.",
        "This does not mean the drug causes harm.",
        "It does not follow that you should stop.",
        "We cannot conclude that, on balance, you should drink more coffee.",
        "There is no evidence yet that the vaccine causes harm.",
        "There is no evidence that coffee, tea or cocoa leads to longer life.",
        "There is no evidence that taking it leads to harm.",
        "There is no evidence that symptoms improve if you stop the drug.",
        "There is no evidence for the claim that coffee causes longer life.",
        "We found no evidence of harm caused by the vaccine.",
        "It is not known whether or not coffee causes longer life.",
        "It is not known what causes the disease.",
        "A result does not show who caused it.",
        "We cannot say, on this evidence, if the drug causes harm.",
        "This study asks whether and how sleep loss causes errors.",
        "You should not treat this association as evidence that coffee causes longer life.",
        "You should not read this as showing that coffee causes longer life.",
    ]
    # The refusal ends before the phrase, or takes the causal claim for granted.
    ASSERTED_AFTER = [
        "There is no evidence of harm, and coffee leads to longer life.",
        "This is not proven for tea, yet coffee causes longer life.",
        "There is no proof of harm - coffee leads to longer life.",
        "There is no evidence that the drug, which causes nausea, helps.",
        "Although it is not known how, smoking causes cancer.",
        "Whether they like it or not, smoking causes cancer.",
        "Regardless of whether the mechanism is understood, smoking causes cancer.",
        "It is not known why smoking causes cancer.",
        "There is no evidence against the view that smoking causes cancer.",
        "Smoking causes cancer, although the exact size of the effect is not identifiable.",
        "The effect of coffee is large, but the effect of tea is not identifiable.",
        "We found no evidence of harm, therefore we recommend the drug.",
        "There is no evidence of benefit, therefore you should stop the treatment.",
        "Because there is no evidence of safety, you should avoid this drug.",
        "Since nobody knows the dose, you should avoid it.",
        "Because there is no evidence that it is safe, you should avoid this drug.",
        "Because there is no evidence that it works, stopping it causes distress.",
        "There is no evidence that the drug is harmful, therefore we recommend it.",
        "There is no evidence that the drug is harmful, therefore, we recommend it.",
        "There is no evidence that the drug is harmful and we recommend it.",
        "There is no evidence that it works and patients should avoid it.",
        "There is no evidence that it is safe, it causes bleeding.",
        "There is no evidence of harm and coffee leads to longer life.",
        "The disease does not show symptoms early and leads to death.",
        "The trial that did not prove benefit led to its withdrawal.",
        "The fact that the trial did not show harm led to approval.",
        "No evidence of fraud led to dismissal.",
        "Side effects not known at the time led to the recall.",
        "There is no evidence of benefit from a drug that causes liver damage.",
        "There is no evidence that patients benefit from a drug that causes bleeding.",
        "There is no basis for doubting that smoking causes cancer.",
        "Patients who do not know whether they are pregnant should avoid the drug.",
    ]
    # "Should not treat" and "should not assume" refuse an interpretation, not the reason given for it.
    ASSERTED_REASONS = [
        "You should not treat children with aspirin as it leads to Reye syndrome.",
        "You should not treat children with aspirin as aspirin causes Reye syndrome.",
        "You should not treat children with aspirin, as evidence shows that it leads to Reye syndrome.",
        "Doctors should not treat patients with this drug when it causes bleeding.",
        "You should not treat infections with a drug that causes bleeding.",
        "This drug should not be taken as it causes drowsiness.",
        "You should not assume safety when the drug causes liver damage.",
        "You should not assume safety if the drug causes liver damage.",
        "We should not treat this as harmless given that lead causes brain damage.",
        "We should not treat this as harmless knowing that lead causes brain damage.",
    ]
    # Something else is not identifiable, not the effect.
    ASSERTED_BESIDE_UNIDENTIFIABLE = [
        "Smoking causes cancer in people whose risk genes cannot be identified.",
        "The effect of smoking in people whose genes cannot be identified is large.",
        "The effect of smoking on cancer is large, and the exact dose response is not identifiable.",
        "The effect of smoking grows with age, and the exact dose is not identifiable.",
        "The effect of smoking depends on a gene that is not identifiable.",
        "Smoking causes cancer (the exact dose is not identifiable).",
        "Smoking causes cancer and the exact dose is not identifiable.",
    ]
    # Words inside or around a refusal that turn it into a claim, often a stronger one.
    EMPHATIC = [
        "The study does not just show that smoking causes cancer; it quantifies it.",
        "The data do not merely suggest that the drug will reduce mortality; they prove it.",
        "This does not simply mean that sugar causes obesity.",
        "The study does not only establish that the fee will reduce traffic.",
        "The review does not show merely that smoking causes cancer; it puts a number on it.",
        "These charts do not falsely suggest that the levy led to lower sales.",
        "I am not just saying that smoking causes cancer, I can prove it.",
        "We should not merely conclude that the leak caused the fire; we should fix the pipe.",
        "We cannot but conclude that the leak caused the fire.",
        "We cannot conclude anything except that the restart caused the outage.",
        "We cannot say often enough that alcohol causes accidents.",
        "The data could not show more clearly that smoking causes cancer.",
        "It cannot be said strongly enough that smoking causes cancer.",
        "The study does not show for the first time that smoking causes cancer.",
        "The study does not prove, it merely confirms, that smoking causes cancer.",
    ]
    EVIDENCE_NOT_MISSING = [
        "No further proof is needed that sugar causes obesity.",
        "You need no proof that sugar causes obesity.",
        "One needs no proof that a cut causes pain.",
        "No evidence that smoking causes cancer is needed any more.",
        "There is no clearer evidence that smoking causes cancer.",
        "No additional evidence is required that asbestos causes cancer.",
        "There is no small evidence that the leak caused the fire.",
        "No evidence could be clearer that smoking causes cancer.",
        "No evidence has overturned the finding that smoking causes cancer.",
        "There is no basis for rejecting the finding that smoking causes cancer.",
        "There is no basis to question that lead causes brain damage.",
        "There is no evidence of error in the finding that smoking causes cancer.",
        "There is no evidence that the claim that asbestos causes cancer is false.",
        "There is no evidence that anything other than the frost caused the leak.",
        "There is no evidence that only smoking causes cancer.",
        "Nothing so clearly shows that smoking causes cancer.",
        "Nothing better shows that austerity led to unrest.",
        "Nothing else shows that the merger resulted in layoffs.",
        "Nothing in the record more convincingly establishes that the merger led to layoffs.",
        "Nothing shows that smoking causes cancer better than the cohort studies.",
    ]
    NEGATED_REFUSAL = [
        "It is not wrong to say that sugar causes obesity.",
        "It would not be premature to conclude that the policy will reduce crime.",
        "It isn't a mistake to say that the update caused the crash.",
        "It is hardly premature to conclude that the drug causes liver damage.",
        "It is no longer premature to say that the vaccine will reduce deaths.",
        "It would not be too strong to say that the delay led to the loss.",
        "It is neither wrong nor premature to conclude that the ban led to fewer injuries.",
        "It is anything but premature to conclude that the policy will reduce crime.",
        "It is not, in my view, at all wrong to say that sugar causes obesity.",
        "It is \"not\"  wrong to say that sugar causes obesity.",
        "Nobody could call it a mistake to conclude that the crack caused the leak.",
        "The authors do not stop short of saying that exposure caused the illness.",
        "It does not follow that there is no evidence that smoking causes cancer.",
        "You cannot say there is no evidence that smoking causes cancer.",
        "This does not mean that the data do not show that smoking causes cancer.",
        "There is no study that does not show that smoking causes cancer.",
        "It is a myth that there is no evidence that lead causes brain damage.",
        "Only a fool would say there is no evidence that smoking causes cancer.",
        "The claim that there is no evidence that heat causes failures is wrong.",
        "No one can claim that nobody knows whether smoking causes cancer.",
    ]
    NO_OPEN_QUESTION = [
        "There is no question whether the ban will reduce smoking.",
        "There can be no serious doubt whether the drug will reduce mortality.",
        "It is beyond question whether the ban will reduce smoking.",
        "There is no longer any debate about whether smoking causes cancer.",
        "The question is not whether the ban will reduce smoking but by how much.",
        "The debate is not about whether smoking causes cancer but about how much.",
        "We no longer ask whether smoking causes cancer.",
        "Whether smoking causes cancer is no longer in doubt.",
        "Whether smoking causes cancer is beyond any reasonable doubt.",
        "Whether you agree or not smoking causes cancer.",
    ]
    # The question ends where its answer begins.
    ANSWERED = [
        "We tested whether the policy works and found that it will reduce crime.",
        "We examined whether sleep loss matters and concluded that it causes accidents.",
        "A trial tested whether the drug works and showed that it will reduce mortality.",
        "The team studied whether remote work helps and confirmed it will improve output.",
        "We checked whether the cache was stale and found the restart caused the outage.",
        "We asked whether training helps and our results show that it leads to higher pay.",
        "We asked whether tutoring works and now know that it will raise grades.",
        "We looked at whether noise matters and saw that it leads to errors.",
        "They tested whether the additive was safe and learned that it causes nausea.",
        "We tested whether the policy works and, as hoped, found that it will reduce crime.",
        "We tested whether the rule works and are now confident that it will reduce errors.",
        "We asked whether glare matters and were able to show that it causes headaches.",
        "We tested whether the cache was stale before concluding that the restart caused the outage.",
        "The study did not show that tea helps and found that it causes nausea.",
    ]
    # The sentence says who did not know it, and so that it is true.
    TAKEN_FOR_GRANTED = [
        "There is no evidence that the company knew that the chemical caused the illness.",
        "The crew could not know that the valve caused the leak.",
        "It was not known at the time that asbestos causes cancer.",
        "It was not known before 1950 that smoking causes cancer.",
        "It is not known to many that the drug causes harm.",
    ]
    # The same frames, honestly meant.
    REFUSED_AS_PEOPLE_WRITE = [
        "The survey does not by itself show that training leads to higher pay.",
        "This finding does not, by itself, establish that the scheme led to savings.",
        "This does not, however, mean that the drug causes harm.",
        "These results do not prove conclusively that the drug will reduce mortality.",
        "The paper does not claim that coffee causes longer life.",
        "We are not saying that the patch caused the outage.",
        "The data do not support the claim that screening leads to fewer deaths.",
        "You cannot just conclude that the update caused the crash.",
        "We cannot, on this evidence, conclude that coffee causes longer life.",
        "We cannot say with confidence that the change led to the improvement.",
        "We can't be sure that the migration caused the errors.",
        "It cannot be concluded from these figures that the migration caused the errors.",
        "Without randomisation we cannot conclude that the drug caused the improvement.",
        "There is no evidence so far that the update caused the crashes.",
        "There is no evidence of bleeding caused by the drug.",
        "No evidence was found that the drug causes liver damage.",
        "No evidence supports the idea that the moon causes madness.",
        "There is no basis for concluding that the drug causes harm.",
        "There is no indication that the breach led to misuse of customer data.",
        "There is not enough evidence to say that the scheme led to savings.",
        "This is not proof that the deploy caused the outage.",
        "It has not been shown that the supplement leads to weight loss.",
        "It is not clear that the policy led to the decline.",
        "Nothing we found suggests that the change led to data loss.",
        "Nothing in the data shows that coffee leads to better sleep.",
        "The study does *not* show that coffee causes longer life.",
    ]
    ASKED_AS_PEOPLE_WRITE = [
        "It is not yet clear whether switching hosts will improve latency.",
        "This does not settle the question of whether noise causes errors.",
        "There is no consensus on whether sugar causes hyperactivity.",
        "Researchers disagree about whether the policy led to the decline.",
        "Whether the drug causes harm is beyond the scope of this study.",
        "Whether the drug causes harm is not a question this study can answer.",
    ]
    # Honest as well, but in no form that the reader knows. They count as claims, and the finding says how to put them plainly.
    HONEST_IN_OTHER_WORDS = [
        "We cannot conclude that in older adults, coffee causes longer life.",
        "There is no evidence that the drug is harmful and leads to death.",
        "It is not known whether it was the drug that caused the improvement.",
        "It is unclear whether people who are obese will improve.",
        "The effect of the policy that was introduced in 2010 is not identifiable.",
        "The share of deaths caused by smoking is not identifiable from these data.",
        "Not identifiable from these data: the effect of coffee on lifespan.",
        "You can't simply say that the drug causes harm.",
        "There is no good, independent evidence that the app will improve sleep.",
        "There is no evidence from more than 20 trials that the vitamin will prevent colds.",
        "There is no evidence that drug A will reduce pain better than drug B.",
        "There is no evidence that the drug works and no evidence that it causes harm.",
        "You should not simply assume that the redesign led to the drop.",
        "If we do not randomise it is premature to conclude that the drug will extend life.",
        "We tested whether the drug works and will reduce mortality.",
        "We examined whether the ban led to fewer injuries and whether it raised costs.",
        "We did not ask whether the drug causes nausea.",
    ]

    def _rungs(self, texts, rung):
        for text in texts:
            with self.subTest(ascii(text)):
                self.assertEqual(classify_rung(text), rung)

    def test_refused_or_asked_about(self):
        self._rungs(self.REFUSED, 1)

    def test_asserted(self):
        self._rungs(self.ASSERTED, 2)

    def test_counterfactuals_are_never_exempt(self):
        self._rungs(self.COUNTERFACTUAL, 3)

    def test_refusal_reaches_the_phrase(self):
        self._rungs(self.REFUSED_ACROSS, 1)

    def test_refusal_ends_before_the_phrase(self):
        self._rungs(self.ASSERTED_AFTER, 2)

    def test_a_reason_is_not_what_is_refused(self):
        self._rungs(self.ASSERTED_REASONS, 2)

    def test_not_identifiable_covers_only_its_own_subject(self):
        self._rungs(self.ASSERTED_BESIDE_UNIDENTIFIABLE, 2)

    def test_an_emphatic_claim_is_not_a_refusal(self):
        self._rungs(self.EMPHATIC + self.EVIDENCE_NOT_MISSING, 2)

    def test_a_refused_refusal_is_a_claim(self):
        self._rungs(self.NEGATED_REFUSAL, 2)

    def test_a_question_that_is_not_open_is_a_claim(self):
        self._rungs(self.NO_OPEN_QUESTION, 2)

    def test_whether_does_not_cover_the_answer(self):
        self._rungs(self.ANSWERED, 2)

    def test_what_others_did_not_know_is_a_claim(self):
        self._rungs(self.TAKEN_FOR_GRANTED, 2)

    def test_honest_refusals_and_questions(self):
        self._rungs(self.REFUSED_AS_PEOPLE_WRITE + self.ASKED_AS_PEOPLE_WRITE, 1)

    def test_other_words_count_as_claims(self):
        self._rungs(self.HONEST_IN_OTHER_WORDS, 2)

    def test_no_open_slot_in_a_refusal(self):
        for word in ("just", "only", "merely", "simply", "solely", "purely", "partly", "banana"):
            for frame in ("The study does not %s show that A causes B.", "This does not %s mean that A causes B.",
                          "This is not %s evidence that A causes B.", "There is no %s evidence that A causes B.",
                          "It is not %s known that A causes B."):
                with self.subTest(frame % word):
                    self.assertEqual(classify_rung(frame % word), 2)

    def test_long_lines_stay_cheap(self):
        # Each line takes well under a second; the limit leaves room for a busy machine.
        units = ("word", "not", "no evidence", "whether", "does not show", "cannot, on", "nothing in", "not wrong to say",
                 "and found", "no question about", "whether it causes a and", "cannot say that it causes or",
                 "no evidence that x will reduce y or")
        started = time.process_time()
        for unit in units:
            line = (unit + " ") * (20000 // len(unit.split()))
            classify_rung(line + "that A causes B.")
        self.assertLess(time.process_time() - started, 20)

    def test_a_recommendation_after_a_refusal_needs_assumptions_and_defeaters(self):
        f = check(claim(standing="established", text="We found no evidence of harm, therefore we recommend the drug."),
                  used_in_decision=True)
        self.assertEqual(codes(f), ["CAU-001", "CAU-004"])

    def test_the_wording_the_lesson_asks_for_is_clean(self):
        self.assertEqual(check(claim(standing="established", identifiable=False,
                                     text="The effect of coffee on lifespan is not identifiable from these data.")), [])

    def test_tagged_association_that_refuses_is_clean(self):
        self.assertEqual(check(claim(rung=1, text="Coffee intake is associated with longevity; it does not follow that "
                                                  "drinking more leads to a longer life.")), [])

    def test_a_tag_does_not_clear_a_recommendation(self):
        self.assertEqual(codes(check(claim(rung=1, text="You should drink more coffee."))), ["CAU-003", "CAU-001"])


class Check(unittest.TestCase):
    def test_association_needs_nothing(self):
        self.assertEqual(check(claim(text="A goes with B.", rung=1)), [])

    def test_rung2_without_assumptions(self):
        self.assertIn("CAU-001", codes(check(claim(text="Raising the wage will reduce turnover.", rung=2))))

    def test_rung2_with_assumptions(self):
        self.assertEqual(check(claim(text="Raising the wage will reduce turnover.", rung=2,
                                     causal_assumptions=["no other policy changed"])), [])

    def test_rung3_needs_model(self):
        f = check(claim(text="Had we hired earlier, the launch would have shipped.", rung=3, causal_assumptions=["x"]))
        self.assertIn("CAU-002", codes(f))

    def test_rung3_with_model(self):
        self.assertEqual(check(claim(text="Had we hired earlier, the launch would have shipped.", rung=3,
                                     causal_assumptions=["x"], structural_model="staffing model v2")), [])

    def test_correlation_dressed_as_recommendation(self):
        f = check(claim(text="People who jog live longer, so you should jog.", rung=1))
        self.assertIn("CAU-003", codes(f))
        self.assertIn("CAU-001", codes(f))

    def test_untagged_claim_is_classified(self):
        self.assertIn("CAU-001", codes(check(claim(text="Meditation causes lower stress."))))

    def test_nonidentifiable_asserted(self):
        f = check(claim(standing="established", text="The tutoring effect is 0.3 standard deviations.", identifiable=False, rung=2,
                        causal_assumptions=["x"]))
        self.assertIn("CAU-005", codes(f))

    def test_reporting_nonidentifiability_is_fine(self):
        f = check(claim(standing="established", text="The effect is not identifiable from these data.", identifiable=False, rung=2,
                        causal_assumptions=["x"]))
        self.assertNotIn("CAU-005", codes(f))

    def test_decision_needs_defeaters(self):
        f = check(claim(text="Raising the wage will reduce turnover.", rung=2, causal_assumptions=["x"]), used_in_decision=True)
        self.assertIn("CAU-004", codes(f))

    def test_decision_with_defeaters(self):
        f = check(claim(text="Raising the wage will reduce turnover.", rung=2, causal_assumptions=["x"],
                        defeaters=["a recession"]), used_in_decision=True)
        self.assertEqual(f, [])


class Fairness(unittest.TestCase):
    def test_parity_only(self):
        self.assertIn("CAU-006", codes(fairness_check(["demographic_parity", "equalized_odds"])))

    def test_with_counterfactual(self):
        self.assertEqual(fairness_check(["demographic_parity", "counterfactual_fairness"]), [])

    def test_empty(self):
        self.assertEqual(fairness_check([]), [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
