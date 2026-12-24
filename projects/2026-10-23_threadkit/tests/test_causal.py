from __future__ import annotations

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
        "We cannot conclude that in older adults, coffee causes longer life.",
        "There is no evidence yet that the vaccine causes harm.",
        "There is no evidence that coffee, tea or cocoa leads to longer life.",
        "There is no evidence that the drug is harmful and leads to death.",
        "There is no evidence that taking it leads to harm.",
        "There is no evidence that symptoms improve if you stop the drug.",
        "There is no evidence for the claim that coffee causes longer life.",
        "We found no evidence of harm caused by the vaccine.",
        "It is not known whether or not coffee causes longer life.",
        "It is not known whether it was the drug that caused the improvement.",
        "It is not known what causes the disease.",
        "A result does not show who caused it.",
        "It is unclear whether people who are obese will improve.",
        "We cannot say, on this evidence, if the drug causes harm.",
        "This study asks whether and how sleep loss causes errors.",
        "You should not treat this association as evidence that coffee causes longer life.",
        "You should not read this as showing that coffee causes longer life.",
        "The effect of the policy that was introduced in 2010 is not identifiable.",
        "The share of deaths caused by smoking is not identifiable from these data.",
        "Not identifiable from these data: the effect of coffee on lifespan.",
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
