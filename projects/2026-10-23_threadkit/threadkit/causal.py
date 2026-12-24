"""The ladder of causation as a claim discipline.

Implements R4: label each causal claim with its rung (1 association, 2 intervention,
3 counterfactual); a rung-2 claim needs explicit causal assumptions and a rung-3 claim a
structural model; an effect that is not identifiable is reported as such, not asserted; and an
inference used in a decision lists the conditions that would defeat it.

The phrasing classifier is a backstop for untagged claims, not a parser of causal language. It
errs toward a higher rung, because the costly mistake is a correlation dressed as a
recommendation, not the reverse. An intervention phrase that the sentence refuses or asks about
("does not show that A causes B", "whether A causes B", "the effect of A on B is not
identifiable") is not an assertion and does not raise the rung. A refusal covers only the clause
it refuses, not a recommendation or a reason that follows it in the same sentence.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from typing import Any, Iterable, Iterator, List, Mapping, Match, Pattern, Tuple

from .findings import Finding

_COUNTERFACTUAL = re.compile(
    r"(?<![a-z-])(would have|would not have|wouldn't have|had (it|they|we|you|he|she) not|if [a-z ,]{0,40} had|"
    r"but for|were it not for|could have been prevented)(?![a-z-])", re.I)
_INTERVENTION = re.compile(
    r"(?<![a-z-])(if (you|we|they|one|the [a-z]+) (take|takes|give|gives|set|sets|raise|raises|lower|lowers|increase|"
    r"increases|decrease|decreases|introduce|introduces|ban|bans|deploy|deploys|switch|switches|adopt|adopts|stop|stops)|"
    r"will (increase|decrease|reduce|raise|lower|cause|improve|worsen|prevent|extend|shorten)|"
    r"(causes|caused|leads? to|led to|results? in|resulted in|the effect of|effective (at|in) (reducing|increasing)|"
    r"should (take|use|adopt|avoid|stop)|we recommend|you should))(?![a-z-])", re.I)
_NONIDENTIFIABLE = re.compile(r"(?<![a-z-])(not identifiable|cannot be identified|is not identified|unidentifiable|"
                              r"cannot be estimated from|not estimable)(?![a-z-])", re.I)

# Frames that refuse a claim or ask about it. What they cover is decided by `_governs`: a refusal of
# "evidence of harm" says nothing about a recommendation further on in the sentence.
_REFUSED = re.compile(
    r"\b(?:"
    # may be followed by the claim with or without "that"
    r"(?P<saying>(?:does|do|did)(?: not|n't) (?:\w+ )?(?:follow|show|prove|imply|mean|establish|demonstrate|suggest)|"
    r"(?:cannot|can't|can not|could not|couldn't) (?:\w+ )?(?:conclude|show|tell|say|establish|prove|infer|determine|know)|"
    r"(?:is|are|was)(?: not|n't) evidence|no (?:\w+ )?(?:evidence|basis|proof)|"
    r"nothing (?:\w+ ){0,5}(?:shows?|suggests?|proves?|establish(?:es)?)|"
    r"should(?: not|n't) (?:\w+ )?(?:conclude|infer|assume)|"
    r"(?:wrong|a mistake|premature|too strong) to (?:say|claim|conclude|infer|assume)|"
    r"(?:stop|stops|stopped) short of (?:saying|claiming|concluding))|"
    # needs "that"
    r"(?P<status>not (?:shown|proven|established|known|identifiable|estimable)|(?:no one|nobody) knows|"
    r"cannot be (?:identified|estimated)|unidentifiable)|"
    # is itself the link to the claim
    r"(?P<asking>whether(?! or not)(?: (?:and|or) how)?|(?:do|does|did)(?: not|n't) know if)|"
    # needs "as showing that", "as evidence that"
    r"(?P<reading>(?:should|must|can)(?: not|n't) be (?:read|taken|interpreted|treated|understood)(?= as\b)|"
    r"should(?: not|n't) (?:\w+ )?(?:read|treat|interpret))"
    r")\b", re.I)
_NOT_READ_AS = re.compile(r"you should(?: not|n't) (?:\w+ )?(?:(?:read|interpret|conclude|infer|assume)\b|"
                          r"treat\b(?=[^,]{0,120}\s(?:as|like)\b))", re.I)
_AS_SAYING = re.compile(
    r"^[^,]*?\bas (?:(?:show|mean|prov|imply|establish|demonstrat|suggest|indicat|confirm|say|conclud)ing\b|if\b|"
    r"(?:(?:a|an|any|clear|direct|strong) ){0,2}(?:evidence|proof|sign|indication|confirmation|demonstration)"
    r"(?= (?:for the (?:claim|view|idea|conclusion) )?that\b))", re.I)
_LINK = re.compile(r"\b(?:that|whether or not)\b|^\s*(?:us |you |me )?(?:if\b|(?=(?:what|who|which)\b))", re.I)
_PREPOSITION = r"(?:of|for|from|in|on|at|by|with|without|among|across|about|under|after|before|during|over|within|between)\b"
_STARTS_WITH_PREPOSITION = re.compile(r"\s*" + _PREPOSITION, re.I)
_INTRODUCTION = re.compile(r"\s*(?:" + _PREPOSITION + r"|if\b|when\b)[^,]*,", re.I)
# Words after which the sentence no longer states what is refused, or takes the claim for granted.
_BREAK = re.compile(
    r"\b(?:and|yet|then|therefore|thus|hence|consequently|accordingly|if|when|while|where|as|given|now|despite|knowing|"
    r"fact|why|how|against|doubt\w*|den(?:y|ies|ied|ying)|disput\w+|contradict\w*|refut\w+)\b", re.I)
_BREAK_IN_CLAIM = re.compile(r"\b(?:(?:given|now|knowing|fact) that|despite|why|how|"
                             r"(?:doubt|deny|denies|disput|contradict|refut)\w* (?:\w+ ){0,4}that)\b", re.I)
_CONCLUSION = re.compile(r"(?:,|\band)\s+(?:therefore|thus|hence|consequently|accordingly|then)\b\W*\w", re.I)
_EMBEDDED = re.compile(r"\b(?:that|who|which|whose|what|with|without|having)\b", re.I)
_ADVERBS = r"(?:\s*\b(?:\w+ly|also|often|sometimes|always|never|still|then|now|even|not|be|been|being|have)\b)*\s*$"
_ONLY_ADVERBS = re.compile("^" + _ADVERBS, re.I)
_ENDS_IN_RELATIVE = re.compile(r"\w\s+(?:that|which|who)\b" + _ADVERBS, re.I)
_PREDICATE_NOUN = re.compile(r"^\s*(?:it|there) (?:is|are|was|were)\b|\b(?:is|are|was|were) (?:not )?(?:a|an|the|one|something)\b"
                             r"(?: \w+){0,4} (?:that|which|who)\b" + _ADVERBS, re.I)
_ENDS_IN_NEW_SUBJECT = re.compile(
    r"(?:,|\b(?:and|as|when|while|where|if|once|therefore|thus|hence|then)\b)\s*"
    r"(?:it|they|this|these|those|we|you|he|she)\b" + _ADVERBS, re.I)
_FINITE = r"(?:is|are|was|were|has|have|had|does|do|did|can|could|may|might|must|would)\b"
# A finite verb that already has its subject, so that a causal verb behind it belongs to an outer clause.
_OWN_VERB = re.compile(r"(?<!that )(?<!which )(?<!who )\b" + _FINITE + r"(?!" + _ADVERBS + r")"
                       r"(?!.*\b(?:and|or|that|who|which|what|whether|if|than)\b)", re.I)
_BE = re.compile(r"\b(?:is|are|was|were|be|been|being)" + _ADVERBS, re.I)
_ASIDE = re.compile(r"\([^()]*\)|,[^,]*,")
_DEGREE = re.compile(r"\b(?:to which|how (?:much|far|many|often|strongly))\b[^,]*$", re.I)
_RELATIVE_SUBJECT = re.compile(r"\b(?:(?:that|which|who)|(?:whose|where)(?: \w+){0,4})\s*$", re.I)
_COPULA = re.compile(r"\W*(?:\b(?:is|are|was|were|has|have|been|remains?|still|therefore|simply|also|\w+ly)\b\W*)*$", re.I)
_REACH = 300  # characters between a refusal and the phrase it may cover

# Where a new clause begins, and with it the end of what a refusal covers: punctuation, a
# conjunction, or the comma that closes an opening subordinate clause ("Although ..., A causes B").
_BOUNDARY = re.compile(
    r"\.(?!\d)|[;:!?\n\u2014]|\s(?:--?|\u2013)\s|"
    r",?\s(?:but|so|because|since|although|though|whereas)\s|,\s(?:and|yet|while|which|who)\s|"
    r"(?:^|(?<=[.;:!?\n]))[ \t]{0,4}(?:(?:even |al)?though|(?:even )?if|while|whereas|despite|"
    r"regardless|irrespective|no matter|whether [^,.;:!?]{0,80}\bor)\b[^,.;:!?]{0,120},", re.I)
# Where a statement about "the effect of A" ends.
_STATEMENT_END = re.compile(
    r"\.(?!\d)|[;!?\n]|,?\s(?:but|so|because|since|although|though|whereas)\s|,\s(?:yet|while)\s", re.I)

PARITY_METRICS = frozenset(["demographic_parity", "statistical_parity", "equal_opportunity", "equalized_odds",
                            "equalised_odds", "predictive_parity", "disparate_impact"])


def _kind(text: str, m: Match[str]) -> str:
    """What the phrase is in its clause: a condition, a noun, advice with or without its own subject, or a verb."""
    phrase = m.group(0).lower()
    if phrase.startswith("if "):
        return "condition"
    if phrase == "the effect of" or (phrase == "caused" and text[m.end():m.end() + 4].lower() == " by "
                                     and not _BE.search(text[max(0, m.start() - 40):m.start()])):
        return "noun"
    if phrase in ("we recommend", "you should"):
        return "advice"
    return "should" if phrase.startswith("should ") else "verb"


def _in_claim(claim: str, kind: str) -> bool:
    """Whether the phrase after `claim` still belongs to the clause that `claim` begins."""
    if _BREAK_IN_CLAIM.search(claim) or _CONCLUSION.search(claim + ("x" if kind == "advice" else "")):
        return False
    claim = re.sub(r"^\s*,[^,]*,", " ", claim) if kind == "advice" else _ASIDE.sub(" ", claim)
    if "(" in claim:
        return False
    if kind in ("advice", "should") and re.search(r"\band\b", claim, re.I):
        return False
    introduction = _INTRODUCTION.match(claim)
    if introduction:
        claim = claim[introduction.end():]
    if "," in claim and (kind != "verb" or not re.search(r"\b(?:and|or|nor)\b", claim[claim.rindex(","):], re.I)):
        return False
    if kind not in ("verb", "should"):
        return True
    if not claim.strip() or (_ENDS_IN_RELATIVE.search(claim) and not _PREDICATE_NOUN.search(claim)):
        return False
    return not (_ENDS_IN_NEW_SUBJECT.search(claim) or _OWN_VERB.search(claim))


def _governs(clause: str, refusal: Match[str], phrase: Match[str], kind: str) -> bool:
    """Whether the refusal covers the phrase: what is refused must be the clause the phrase stands in."""
    gap = clause[refusal.end():phrase.start()]
    if refusal.group("asking"):
        return _in_claim(gap, kind)
    if refusal.group("reading"):
        if phrase.group(0).lower() == "the effect of" and re.search(r"\bas\s*$", gap, re.I):
            return True
        saying = _AS_SAYING.match(gap)
        if not saying:
            return False
        gap = gap[saying.end():]
    before = _ASIDE.sub(" ", gap)
    link = _LINK.search(before)
    if link:
        lead = re.sub(r"^\W+$|\s+(?:yet\s+)?$", "", before[:link.start()], flags=re.I)
        if "," in lead or "(" in lead or _BREAK.search(lead):
            return False
        if refusal.group("status") and lead and not _STARTS_WITH_PREPOSITION.match(lead):
            return False
        first = None if lead else _LINK.search(gap)
        claim = gap[first.end():] if first else before[link.end():]  # with its asides where possible
        if lead and _ONLY_ADVERBS.match(claim) and kind in ("verb", "should"):
            return False  # "no evidence of benefit from a drug that causes harm"
        return _in_claim(claim, kind)
    # Without a link, the refused clause must follow at once ("does not mean coffee causes ...").
    if refusal.group("status") or "," in before or "(" in before or _BREAK.search(before):
        return False
    if kind == "noun":
        return True
    if kind == "advice":
        return not before.strip()
    outer = clause[max(0, refusal.start() - _REACH):refusal.start()]
    if kind == "condition" or _STARTS_WITH_PREPOSITION.match(before) or _EMBEDDED.search(outer):
        return False
    return _in_claim(gap, kind)


def _not_identifiable(statement: str, phrase: Match[str], kind: str) -> bool:
    """Whether the statement says of this very effect that it is not identifiable."""
    if kind != "noun" and not _DEGREE.search(statement[max(0, phrase.start() - _REACH):phrase.start()]):
        return False
    report = _NONIDENTIFIABLE.search(statement, phrase.end(), phrase.end() + _REACH)
    if report:
        between = _COPULA.sub("", re.sub(r"\([^()]*\)", " ", statement[phrase.end():report.start()]))
        last = between.rfind(", and ")
        return not ("(" in between or _RELATIVE_SUBJECT.search(between) or (last >= 0 and "," not in between[:last])
                    or re.search(r"(?<!that )(?<!which )(?<!who )\b" + _FINITE, between, re.I))
    for report in _NONIDENTIFIABLE.finditer(statement, max(0, phrase.start() - _REACH), phrase.start()):
        between = statement[report.end():phrase.start()]
        if not ("," in between or "(" in between or _BREAK.search(between) or re.search(r"\b" + _FINITE, between, re.I)):
            return True
    return False


def _split(text: str, boundary: Pattern[str]) -> Iterator[Tuple[int, str]]:
    """The pieces of `text` between boundaries, each with its position."""
    start = 0
    for m in boundary.finditer(text):
        yield start, text[start:m.end()]
        start = m.end()
    yield start, text[start:]


def _asserts_intervention(text: str) -> bool:
    """True if at least one intervention phrase is asserted rather than refused or asked about."""
    text = text.replace("\u2019", "'")
    reported = set()  # positions of phrases whose effect is said not to be identifiable
    for start, statement in _split(text, _STATEMENT_END):
        if _NONIDENTIFIABLE.search(statement):
            reported.update(start + m.start() for m in _INTERVENTION.finditer(statement)
                            if _not_identifiable(statement, m, _kind(statement, m)))
    for start, clause in _split(text, _BOUNDARY):
        refusals = list(_REFUSED.finditer(clause))
        ends = [r.end() for r in refusals]
        for m in _INTERVENTION.finditer(clause):
            if start + m.start() in reported or _NOT_READ_AS.match(clause, m.start()):
                continue
            kind = _kind(clause, m)
            near = refusals[bisect_left(ends, m.start() - _REACH):bisect_right(ends, m.start())]
            if not any(_governs(clause, r, m, kind) for r in near):
                return True
    return False


def classify_rung(text: str) -> int:
    """Guess the rung a sentence claims, from its phrasing."""
    if _COUNTERFACTUAL.search(text):
        return 3
    if _asserts_intervention(text):
        return 2
    return 1


def check(claim: Mapping[str, Any], *, used_in_decision: bool = False) -> List[Finding]:
    out: List[Finding] = []
    cid = str(claim.get("id", "?"))
    declared = claim.get("rung")
    phrased = classify_rung(claim["text"])
    rung = declared if declared is not None else phrased
    if declared is not None and phrased > declared:
        out.append(Finding("CAU-003", "MEDIUM", cid,
                           "tagged rung %d but phrased as rung %d; a correlation dressed as %s"
                           % (declared, phrased, "a recommendation" if phrased == 2 else "a counterfactual"), "R4"))
        rung = phrased
    if rung >= 2 and not claim.get("causal_assumptions"):
        out.append(Finding("CAU-001", "HIGH", cid,
                           "a rung-%d claim with no causal assumptions declared; data alone cannot license it" % rung, "R4"))
    if rung == 3 and not claim.get("structural_model"):
        out.append(Finding("CAU-002", "HIGH", cid, "a counterfactual claim with no structural model behind it", "R4"))
    if (claim.get("identifiable") is False and claim["standing"] in ("settled", "established")
            and not _NONIDENTIFIABLE.search(claim["text"])):
        out.append(Finding("CAU-005", "MEDIUM", cid,
                           "the effect is marked not identifiable but asserted as %s; report it as not identifiable"
                           % claim["standing"], "R4"))
    if rung >= 2 and used_in_decision and not claim.get("defeaters"):
        out.append(Finding("CAU-004", "MEDIUM", cid,
                           "a causal claim used in a decision lists no defeating conditions", "R4"))
    return out


def fairness_check(metrics: Iterable[str]) -> List[Finding]:
    """A parity-only fairness audit answers a rung-3 question with rung-1 surrogates."""
    names = {m.strip().lower() for m in metrics}
    if names and names <= PARITY_METRICS:
        return [Finding("CAU-006", "MEDIUM", "fairness audit",
                        "only parity metrics (%s); counterfactual fairness needs a causal model of attribute, qualification and decision"
                        % ", ".join(sorted(names)), "R4")]
    return []
