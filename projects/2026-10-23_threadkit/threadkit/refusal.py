"""Whether a text claims a cause, or refuses or asks about one.

`asserts(text, phrases)` looks at each causal phrase in a text ("causes", "will reduce", "you
should"). A phrase does not count if its sentence is a plain refusal, a plain question or a plain
report that something is not known:

    refusal    the study does not show, there is no evidence, it has not been shown, we are unable
               to say, it would be wrong to conclude, nothing in the data suggests ... that A causes B;
               the claim that A causes B is not supported
    question   we test whether A causes B; does A lead to B?
    unknown    we do not know, it is unclear, nobody has tested ... whether A causes B; whether A
               causes B is an open question; the effect of A on B is not identifiable

Every other sentence with such a phrase counts as a claim, even an honest refusal in unusual words.
A claim that passes unseen is the costly mistake; a refusal can always be put plainly.

The clause in front of "that" or "whether" is first put in a standard form ("is unable to" becomes
"can not") and must then have one of the shapes in _REFUSES or _NOT_KNOWN from its first word to
its last. "Does not just show that", "no further proof is needed that" and "nobody can deny that"
have none, and so they are claims, although nobody listed "just", "further" or "deny" as
suspicious. The shapes name the words of grammar and the verbs of saying, showing and knowing that
may occur. Nouns, names and adjectives cannot be listed: where one may stand, any word passes that
is no word of grammar and on no list of exceptions such as _OPENERS.
"""

from __future__ import annotations

import re
from typing import Iterator, Match, Optional, Pattern, Tuple

from .sentences import (Sentence, any_of, as_list, clean, compiled, listed, mark, maybe, replace, replacements, some, split,
                        unmark, whole, within, words)

# -- the claim: [subject] phrase [object] ------------------------------------------------------------

_W = r"(?=[^ ]*[^\W_])[^=\s,;()\"\[\]{}|<>]+ "  # a noun, verb, adjective or number: any word without the mark
_THE = any_of(
    "the, a, an, this, these, those, that, its, their, his, her, our, your, my, any, some, such a, such an, "
    "any such, such, the same, either, one, more, less, fewer")
_OF = any_of(
    "of, in, on, at, from, to, for, with, among, between, during, after, before, over, under, within, across, "
    "near")
_COMMA = "(?:, )?"
_THESE_WORDS = "(?:" + _THE + some(_W, 5) + "|" + some(_W, 4) + ")"
_NOUN = _THESE_WORDS + maybe("between " + _W + "and " + _W + "|(?!after |before )" + _OF + maybe(_THE)
    + some(_W, 4), 2)
_APART = any_of(
    "on balance, on average, on its own, on their own, by itself, by themselves, in itself, in themselves, "
    "overall, in general, in turn, in fact, in this case, in this sample, in practice, for example")
_ASIDE = maybe(", (?:" + _APART + "|in " + some(_W, 3) + "), |" + _APART)
_ONE = maybe(any_of("the, a, an, its, their, his, her, our, your, my")) + _W
_FEW = maybe(_THE) + some(_W, 2)
_SUBJECT = "(?P<subject>" + _ASIDE + "(?:" + "|".join((
    any_of("it, they, this, that, these, those, he, she, we, you, one, the one, either"),
    r"(?=[^= ]+ing )" + _W + "(?:" + any_of("it, them, this, more, less") + "|" + _NOUN + ")",  # "stopping it"
    _NOUN + maybe("or " + _NOUN),
    _ONE + "and " + _ONE,  # plain "tea and cocoa" only, because "tea helps and cocoa" begins a new claim
    maybe(_FEW + ", ", 3) + _FEW + _COMMA + "or " + _FEW,
    "(?:" + _ONE + ", ){2,3}" + maybe("and ") + _ONE,
)) + ")?" + _ASIDE + maybe(any_of(
    "will, would, can, could, may, might, has, have, had, is, are, was, were, has been, have been, had been, "
    "may have, might have, could have, may be, might be, itself, actually, directly")) + ")"
# "That it causes harm or led to losses": what stands before the "or" may hold a phrase of its own.
_CLAIM = "(?P<first>(?:" + "|".join((_W, _THE, _OF)) + "){1,10}or )?" + _SUBJECT
_CAUSE = any_of("causes, caused, lead to, leads to, led to, result in, results in, resulted in") + "|will " + any_of(
    "increase, decrease, reduce, raise, lower, cause, improve, worsen, prevent, extend, shorten")
# These open a clause of their own: "people realise | alcohol causes cancer".
_OPENERS = words(
    "know knows knew realise realises realised realize realizes realized understand understands understood "
    "think thinks thought believe believes believed say says said claim claims claimed find finds found notice "
    "notices noticed learn learned learnt see sees saw hear heard remember remembers forget forgets forgot "
    "admit admits admitted agree agrees agreed accept accepts accepted show shows showed shown prove proves "
    "proved proven suggest suggests suggested mean means meant hope hopes fear fears doubt doubts guess "
    "suppose assume assumes assumed worry worries decide decides decided appreciate appreciates appreciated "
    "recognise recognises recognised recognize recognizes recognized forgotten grasp grasps acknowledge "
    "acknowledges acknowledged concede concedes conceded report reports reported argue argues argued insist "
    "insists insisted deny denies denied explain explains explained teach teaches taught tell tells told hide "
    "hides warn warns warned disclose discloses disclosed confirm confirms confirmed state states stated works "
    "worked fails failed")
_NEEDS_OBJECT = re.compile(r"(?:causes?|caused|leads? =to|led =to|results? =in|resulted =in|=will (?:cause|"
    r"reduce|prevent|raise|lower|extend|shorten)) ")

_DATA = words(
    "evidence data dataset study studies survey surveys trial trials sample samples design designs analysis "
    "analyses result results finding findings figure figures number numbers record records log logs experiment "
    "experiments paper report review papers reports reviews datasets models tables graphs audits accounts note "
    "notes article articles summary dashboard register files material pilot inspection inquiry investigation "
    "examination autopsy teardown incident case cases observation observations correlation association "
    "comparison questionnaire interviews documents literature research model test tests chart charts plot "
    "graph table cohort cohorts group groups series trace traces audit")
_THESE_DATA = maybe(_THE) + maybe(_W, 2) + listed(_DATA) + " "
_PEOPLE = any_of("humans, people, adults, children, patients, women, men, animals, mice, rats, practice")

# The object ends at a comma, at another verb of grammar and at a new subject.
_OBJECT = maybe("by ") + maybe("more harm than good ") + "(?:" + "|".join((_W, _THE, _OF, any_of(
    "such as, as well as, or by, %sor, it, them, us, him, her, other, others, who, which, anything, something, "
    "both, into, onto, near, against, about, around, along, towards, up, down, out, off, beyond, per"))) + "){0,30}" + maybe(
    _COMMA + "(?:" + any_of(
        "yet, so far, to date, at present, at all, either, or not, overall, in general, on average, here, "
        "as far as we know, to our knowledge") + "|" + any_of(
            "from, based on, on the basis of, in, with") + _THESE_DATA + ")")
_THINGS = "(?:" + _OBJECT % "and|" + ")"  # after a refusal: "leads to longer life and better sleep"
_THING = "(?:" + _OBJECT % "" + ")"  # after "we test whether", because "and finds a clear effect" is the answer


# -- the standard form -----------------------------------------------------------------------------------

# What may stand anywhere in a refusal without changing it.
_BY_THE_WAY = (
    r"(?:so far|thus far|as yet|at present|at the moment|at this (?:point|stage|time)|right now|for now|today|"
    r"to date|at all|for (?:this|that) reason|(?:by|in|of) (?:itself|themselves)|on (?:its|their) own|"
    r"in any (?:way|sense)|of any kind|with (?:any |full |real )?(?:confidence|certainty)|for certain|for sure|"
    r"in general|on this basis|on balance|currently|whatsoever|(?:in|from) (?:[a-z0-9-]+ )?(?:humans|people|"
    r"adults|children|patients|women|men|animals|mice|rats|trials|studies|experiments|data|records|logs)|(?:on|"
    r"from|with|in|by|given|based on|on the basis of) (?:the|this|these|our|such|a|its|their|his|"
    r"her) (?:[a-z-]+ ){0,2}?%s)" % listed(_DATA))
_ASIDES = replacements(
    (r", (?:%s|however|therefore|thus) , " % _BY_THE_WAY, ""),
    (r"^given that ", "since "))
_SHOW = (r"(?:shows?|suggests?|proves?|establish(?:es)?|demonstrates?|indicates?|impl(?:y|ies)|means?|"
    r"tells? (?:us|me|you)|supports?|justif(?:y|ies)|permits?|warrants?|allows?|reveals?|settles?)")
_PROOF = "(?:evidence|proof|data|basis|grounds|information)"
_STANDARD = replacements(
    (r"no one (?!%s )" % listed(_DATA), "nobody "), (r"(?:anyone's|anybody's) guess ", "unknown "),
    (r"(?:%s|even|yet|here) (?!to )" % _BY_THE_WAY, ""),
    # can not
    (r"(?:(?:has|have|had) been |(?:am|is|are|was|were|be) )(?:not able|unable|in no position|"
        r"not in a position) to |(?:have|has) not been able to ", "can not "),
    (r"(?:have|has) yet to ", "can not "), (r"there is no (?:reliable )?way (?:to|of) ", "we can not "),
    (r"(?:have|has) no (?:reliable )?(?:way|means) (?:to|of) ", "can not "),
    (r"there is no (?=(?:saying|telling|knowing) )", "we can not "),
    (r"can not (?:saying|telling|knowing|judging|deciding|determining) ", "can not say "),
    (r"(?:do|does|did) not (?:allow|permit|enable|let) (?:us|one|anyone|me) (?:to )?(?=(?:decide|judge|"
        r"determine|tell|infer|conclude) )", "can not "),
    (r"(?:leave|leaves|left) (?:us|me|them) (?:unable|in no position) to ", "can not "),
    (r"(?:do|does|did) not suffice to ", "can not "),
    (r"(?:has |have |had )?(?:fail|fails|failed) to (?=(?:show|prove|establish|demonstrate|confirm) )", "can not "),
    (r"(%s )(?:do|does|did) not (?:allow|permit|enable|let) (?:us|one|anyone) (?:to )?" % listed(_DATA), r"\1can not "),
    (r"(?<!i )(?<!we )(?<!he )(?<!hey )(?:is|are|was|were) (?:far |much |simply )?too (?:small|short|few|"
        r"little|weak|thin|sparse|patchy|coarse|noisy) to ", "can not "),
    (r"(%s )(?:is|are|was|were) (?:insufficient|not sufficient|not enough|not strong enough) to " % listed(_DATA), r"\1can not "),
    (r"(?:is|are|was|were) not enough to (?=(?:conclude|infer|establish|determine|judge|decide|claim|tell) )",
        "can not "),
    (r"can not (?:just|simply|therefore|thus) (?=(?:conclude|assume|infer) )", "can not "),
    (r"^(can|could|have) not ", r"i \1 not "),
    (r"(?:it is (?:far |still |simply )?|^)too (?:early|soon) to ", "it is wrong-to "),
    (r"^(?:far )?too (?:many|much|few|little) .* for (?:us|me|anyone) to (?=(?:say|tell|judge|know|determine) )",
        "we can not "),
    (r"(?:hard|difficult|impossible|not possible) to (?=(?:say|tell|know|determine|establish|judge|decide|"
        r"infer|conclude) )", "unknown-to "),
    # not
    (r"what (?:still )?remains to be ([a-z]+) is ", r"it is not \1 "),
    (r"by no means ", "not "), (r"neither (show|prove|suggest|support|establish) nor ", r"do not \1 or "),
    (r"(?:is|are|was|were) not to be (?=(?:read|taken|interpreted|understood|treated|seen|regarded) )",
        "should not be "),
    (r"remains? to be ", "is not "),
    (r"nor (can|could|do|does|did) ((?:we|i|it|they|this|(?:the|this|these|our) [a-z-]+)) ", r"\2 \1 not "),
    (r"(?:have|has) never seen (?:any )?", "have seen no "),
    (r"(?:simply|just|really|still|also|therefore|thus|however|honestly) (?=(?:(?:do|does|did|can|could|is|are|"
        r"has|have) )?(?:not|no|lack|lacks) )", ""),
    # no evidence
    (r"(?:not enough|not sufficient|insufficient|not any|not much|too little|only weak|only limited|"
        r"little) (?=(?:(?!of )[a-z-]+ )?%s )" % _PROOF, "no "),
    (r"not a (?:shred|scrap|hint|trace) of (?=%s )" % _PROOF, "no "),
    (r"(?:proof|evidence) is (?:lacking|missing) $", "there is no evidence "),
    (r"(?<=can )neither (?:confirm|prove|show) nor (?:rule out|exclude|refute|disprove) ", "not say "),
    (r"neither (?:confirm|prove|show) nor (?:rule out|exclude|refute|disprove) ", "do not show "),
    (r"(?<=asis |unds )for (?:saying|telling|judging|deciding) $", "to say "),
    (r"no (?:causal )?(?:claim|statement) is made (?=about |on )", "we make no statement "),
    (r"(?:do|does|did) not have (?:an? |any )?(?=(?:answer|idea|clue|information) )", "have no "),
    (r"(?:lack|lacks) (?:the |any |sufficient |enough )?(?=%s )" % _PROOF, "have no "),
    (r"(?:do|does|did) not (?:have|provide|offer|give|find|see) (?:any |enough |sufficient |"
        r"much )?(?=(?:(?!the )[a-z-]+ )?%s )" % _PROOF, "have no "),
    (r"(?:have|has) not (?:found|seen|received|had) (?:any |enough |sufficient )?(?=(?:evidence|proof) )",
        "found no "),
    (r"(?<=evidence )(?:has been (?:published|presented|found|reported)|was found|has emerged|exists) ", ""),
    (r"(?:say|says|tell us|tells us|have|has) nothing (?:to say )?(?=(?:about|on) )", "can not say "),
    (r"no (?:conclusions?|recommendations?|statements?|inferences?) (?:(?:can|could) be (?:drawn|made)|"
        r"is possible) ", "we have no conclusion "),
    # nothing here shows, neither A nor B shows
    (r"nothing (?:(?:that )?we (?:have )?(?:found|seen) |(?:in|from|about) (?:(?!(?:so|more|better|else|as|"
        r"less|than) |[a-z]+ly )[a-z-]+ ){1,5}?)(?=(?:%s|can|should) )" % _SHOW, "nothing "),
    (r"neither (?:[a-z-]+ ){1,5}nor (?:[a-z-]+ ){1,5}?(?=(?:%s|can) )" % _SHOW, "nothing "),
    (r"neither (?:of (?:the|these|them) )?(?:[a-z-]+ ){0,2}?(?=(?:%s|showed|proved|established) )" % _SHOW, "nothing "),
    (r"none of (?:this|them|(?:the|these|those|our|their|its|his|her|my) (?:[a-z-]+ ){0,2}%s) (?=(?:%s|can) )" % (listed(_DATA), _SHOW), "nothing "),
    # wrong to say, not to be read as, stops short of saying
    (r"(?:wrong|a mistake|an error|premature|hasty|rash|reckless|misleading|incorrect|unjustified|unwarranted|"
        r"unsafe|irresponsible|speculation|speculative|too strong|not right|not correct|not justified|"
        r"not fair) to ", "wrong-to "),
    (r"(?:be )?(?:read|taken|interpreted|treated|understood|seen|regarded) (?:as|to mean|to imply|"
        r"to show) (?:saying |showing |meaning |proving )?", "mean "),
    (r"(?:read|treat|interpret|take|see) (?:this|these|it|them|the) (?:[a-z-]+ ){0,3}?(?:as|to mean|to imply|"
        r"to show) (?:saying |showing |meaning |proving )?", "mean "),
    (r"(?:(?:this|that|which) |^)is not to (?:say|suggest|imply|claim) ", "this does not mean "),
    (r"^(?:just |simply )?(?:because|the (?:mere )?fact that|that) .* (?=(?:does|do) not (?:[a-z]+ )?(?:mean|"
        r"imply|prove|show|establish) |(?:is|are) (?:no|not) (?:evidence|proof) )", "this "),
    (r"(?:stop|stops|stopped|fall|falls|fell) short of |(?:refrain|refrains|refrained) from |(?:avoid|avoids|"
        r"avoided) (?=\w+ing )", "avoid "),
    # words that belong together
    (r"(?:find|work|figure) out ", "determine "), (r"(?:found|worked|figured) out ", "determined "),
    (r"(?<=is |ns )(?:still )?an open (?:[a-z]+ )?(?:question|matter|issue) $", "open "),
    (r"(?:a|the) question (?:of |as to )?$", ""))

_LINKS = ("(?:but|and|so(?! far )|yet|because|since|as(?! though | if )|although|though|while|whereas|which is "
    "why|which means that|which means|which)")
_LAST_CLAUSE = re.compile(r"(?P<earlier>.*(?:, |: ))?(?P<link>(?:%s ){1,2})?" % _LINKS)
_AND_DOES_NOT = re.compile(r".* (?:and|but|yet) (?:therefore |thus |so |still )?(?=(?:do|does|did|can|could|"
    r"should|must|is|are|was|has|have) not |(?:(?:find|make|offer|give|provide|draw)s?|made|found|have|has|"
    r"see) no )")
_WITHOUT_SUBJECT = re.compile(
    r"(?:(?:therefore|thus|so) )?(?:do|does|did|can|could|should|must|is|are|was|has|have) not ")
_NOBODY = re.compile(r"\b(?:nobody|nothing|never|none|neither|(?:can|could) not|hardly|rarely|few|who|anyone|"
    r"impossible|hard|difficult|easy) ")
_REPORT = re.compile(
    r"(?:(?:the|its|these|our) (?:authors|researchers|investigators|study|paper|review|report|analysis)|we|i|"
    r"they|note|please note|remember|(?:the|my|our) (?:[a-z]+ ){1,2}(?=is )|this |it |which )(?: ?(?:(?:say|"
    r"note|report|conclude|write|state|find|acknowledge|emphasise|emphasize|caution|warn)s?|stress(?:es)?|said|"
    r"noted|reported|concluded|wrote|stated|stressed|found|warned|cautioned|acknowledged|emphasised|emphasized|"
    r"means|is))? ?that ")
_TURNED = re.compile(r"\b(?:that|whether|if|unless|until|except) ")
# Nobody may be quoted and nothing may be called false: "critics claim: there is no evidence", "the lie is that there is ...".
_QUOTED = re.compile(r"\b(?:who|when|myth|lie|false|wrong|nonsense|absurd|ridiculous|misconception|fiction|"
    r"debunked|misinformation|fake|(?:say|said|claim|argu|pretend|believ|think|thought|insist|maintain|assert|"
    r"alleg)(?:e|es|ed|s|ing|ies|ied)?) ")
_LONG_AGO = re.compile(r"\b(?:1[0-9]{3}s?|20[0-9]{2}|then|time|once|years?|decades?|century|days|ago|before|"
    r"prior|until|earlier|past|previously|formerly|originally|initially|day|launch|start|beginning|outset|"
    r"first) ")
_PAST = words("did was were had could")


def _clause(text: str) -> Optional[str]:
    """The clause that decides, in standard form, or None if an earlier part of the sentence can turn it round."""
    text = replace(unmark(text), _ASIDES)
    report = _REPORT.match(text)
    if report and not _TURNED.search(text[report.end():]) and not _QUOTED.search(re.sub(
        r"\b(?:say|said|says) that $", "", report.group())):
        text = text[report.end():]
    cut = _LAST_CLAUSE.match(text)
    assert cut is not None  # every part of the pattern may be missing
    earlier, link, clause = cut.group("earlier") or "", (cut.group("link") or "").strip(), text[cut.end():]
    if _TURNED.search(earlier) and link.split(" ")[0] in ("", "and") or not link and _QUOTED.search(earlier):
        return None  # "it is false that the data are poor and there is no evidence that"
    if _LONG_AGO.search((earlier if not link else "") + clause) and _PAST & words(clause):
        return None  # "in 1950 there was no evidence that"
    if re.match(r"without .* (?:could|would) ", earlier + clause):
        return None  # "without the camera I could not prove that"
    second = _AND_DOES_NOT.match(clause)
    if second and not _TURNED.search(second.group()) and not _NOBODY.search(second.group()):
        clause = "this " + clause[second.end():]
    elif link.endswith("which") or link in ("and", "but") and _WITHOUT_SUBJECT.match(clause):
        clause = "this " + clause  # the subject stands in front
    return mark(replace(clause, _STANDARD))


# -- the shapes of a refusal --------------------------------------------------------------------------------

_HOW = maybe(any_of(
    "actually, really, necessarily, automatically, directly, clearly, conclusively, definitively, definitely, "
    "decisively, reliably, convincingly, confidently, explicitly, unambiguously, independently, hastily, "
    "strictly, formally, honestly, responsibly, safely, fairly, reasonably, rigorously, properly, validly, "
    "causally, statistically, either, therefore, thus, us, to us"), 2)
_KIND = maybe(any_of(
    "good, solid, sound, strong, clear, direct, real, reliable, convincing, compelling, conclusive, "
    "sufficient, independent, empirical, clinical, experimental, scientific, statistical, causal, credible, "
    "published, peer-reviewed, hard, firm, robust, high-quality, randomised, randomized, adequate, consistent, "
    "current, available, existing, definitive, actual, substantial, factual, rigorous, controlled, long-term")
        + _COMMA, 3)
_IDEA = maybe(any_of("the, a, any, this")) + maybe(any_of("causal, strong, general")) + any_of(
    "claim, idea, view, conclusion, hypothesis, notion, belief, assumption, inference, theory, statement, "
    "finding, proposition, suggestion, assertion, allegation, suspicion")
_SAYS = ("say, claim, conclude, infer, deduce, assume, suggest, show, prove, state, indicate, establish, "
    "demonstrate, confirm, imply, mean")
_SAY = any_of(_SAYS)
_THINK = any_of(_SAYS, "think, believe, suppose")
_SAYING = any_of(
    "saying, stating, claiming, concluding, suggesting, implying, arguing, showing, inferring, assuming, "
    "proving, meaning, believing, thinking, supposing, indicating")
_FOR_IT = "(?:|" + "|".join(("to " + _THINK, "to support " + _IDEA, any_of("for, in support of") + _IDEA,
    maybe("that ") + any_of("suggesting, showing, indicating, proving, suggests, shows, indicates, proves"))) + ")"
_NO_EVIDENCE = "no " + _KIND + "(?:" + any_of(
    "evidence, proof, indication, indications, sign, signs, consensus, agreement, guarantee, data") \
    + _FOR_IT + "|" + any_of(
        "basis, grounds, support, reason") + "(?:to " + _THINK + "|for " + _SAYING + "|for " + _IDEA + "))"

# Who does not show it. Of a label or a manual, "does not say that" is no refusal: what it leaves out can be true.
_REPORTER = "(?:" + any_of("we, i, this, that, these, it, they, those") + "|" + maybe(_THE) + maybe(_W, 3) \
    + "(?:" + listed(_DATA) + "|" + listed(words(
        "authors researchers investigators pattern trend timing link regression overlap difference statistics "
        "estimates")) + ") " + maybe(_OF + maybe(_THE) + some(_W, 3)) + ")"
_DATA_OR_THIS = "(?:this |that |" + maybe(_THE) + maybe(_W, 2) + listed(_DATA | words(
    "authors researchers")) + " )" + maybe("alone ")
_SPEAKER = "(?:" + any_of("we, i, you, one") + "|" + _REPORTER + ")"
_ANYBODY = "(?:" + any_of(
    "we, i, you, one, this, that, these, those, it, they, he, she") + "|" + _THE + some(_W, 4) + maybe(
    _OF + maybe(_THE) + some(_W, 3)) + "|" + some(_W, 4) + maybe(_OF + maybe(_THE) + some(_W, 3)) \
    + "|" + maybe("a |the ") + some(_W, 2) + "between " + some(_W, 3) + "and " + some(_W, 3) + ")"
_ALONE = maybe(any_of("alone, itself, themselves, still, also, therefore, thus"))
_INTRO = maybe(any_of(
    "in, on, from, with, without, for, among, at, by, after, based on, given, despite, because of, under, "
    "according to") + maybe(_THE) + some(_W, 5) + maybe(_OF + maybe(_THE) + some(_W, 3)) + _COMMA)
_CAN = any_of("can, could, should, must, may, might, would")
_DO = any_of("do, does, did")
_PROVE = any_of("prove, establish, demonstrate, imply, mean, confirm, verify, follow from this, follow")
_NO_WAY = any_of("designed, meant, built, intended, set up")

_OPENING = maybe(any_of(
    "unfortunately, sadly, honestly, frankly, overall, thus, therefore, still, however, clearly") + _COMMA) + _INTRO
_REFUSES = _OPENING + "(?:" + "|".join((
    # the study does not prove; the data do not show; we can not say; we do not claim
    _ANYBODY + _ALONE + "(?:" + _DO + "|" + _CAN + ")not " + _HOW + _PROVE + maybe(any_of("or, nor") + _SAY) + _HOW,
    _REPORTER + _ALONE + _DO + "not " + _HOW + any_of(
        "show, suggest, indicate, find") + maybe(any_of("or, nor") + _SAY) + _HOW,
    _DATA_OR_THIS + any_of("do, does") + "not " + _HOW + any_of("tell, say, state") + _HOW,
    _ANYBODY + _ALONE + _CAN + "not " + _HOW + "show " + _HOW, any_of("we, i") + "will not " + any_of("say, claim"),
    _SPEAKER + _ALONE + _CAN + "not " + _HOW + maybe("be ") + maybe(any_of(
        "sure, certain, confident, find, verify, determine") + "|" + _SAY + "|tell " + maybe("you "))
    + maybe(any_of("or, nor") + _SAY) + maybe("from " + maybe(any_of(
        "a single, one, two, a, the, this, these, such")) + some(_W, 3)) + _HOW,
    _SPEAKER + _DO + "not " + any_of("claim, conclude, suggest, argue") + maybe(any_of("or, nor") + _SAY),
    "nobody (?:has " + any_of("shown, proven, proved, established, demonstrated, confirmed, found") + "|" + any_of(
        "can, could") + _SAY + ")",
    any_of("we, i") + "do not " + any_of("think, believe, know, say"), "not " + any_of(
        "sure, certain, convinced"), any_of("we, i") + maybe("still ") + "doubt " + maybe("very much "),
    _SPEAKER + any_of("is, are, am") + "not " + _HOW + "(?:" + _SAYING + "|" + any_of(
        "sure, certain, confident, convinced, persuaded") + ")",
    # we have not shown; nobody has shown; the authors never claimed
    _SPEAKER + any_of("has, have") + "not " + _HOW + any_of(
        "shown, proven, proved, established, demonstrated, confirmed, found, verified, claimed, concluded"),
    _SPEAKER + "(?:never " + any_of(
        "claim, claims, claimed") + "|" + _CAN + "never " + any_of("show, prove, establish, demonstrate") + ")",
    # there is no evidence; we found no evidence; no study has shown
    "there " + any_of("is, are, was, has been") + "(?:" + _NO_EVIDENCE + "|nothing to " + any_of(
        "show, suggest, indicate") + ")",
    _ANYBODY + _ALONE + any_of("found, find, finds, have, has, have found, heard, is, are") + _NO_EVIDENCE,
    _SPEAKER + _ALONE + any_of(
        "have seen, see, saw, offer, offers, give, gives, gave, provide, provides, produced, leave, leaves")
            + maybe("us ") + _NO_EVIDENCE,
    any_of("readers, users, nobody, patients, people") + "should not " + _HOW + any_of(
        "conclude, infer, assume") + maybe("from " + maybe(_THE) + some(_W, 3)),
    _SPEAKER + any_of("make, makes, made, draw, draws, drew") + "no " + any_of(
        "claim, suggestion, conclusion, inference"),
    any_of("we, i") + any_of("know, are aware, am aware") + "of no " + _KIND + any_of(
        "evidence, proof, study, trial"),
    "no " + _KIND + listed(_DATA) + " " + any_of("support, supports, justify, justifies") + _IDEA,
    _ANYBODY + any_of("is, are, was, were") + any_of("not, never") + _NO_WAY + "to " + any_of(
        "show, prove, establish, demonstrate"),
    _NO_EVIDENCE, "no " + _KIND + listed(_DATA) + " " + maybe(any_of("has, have")) + any_of(
        "show, shows, shown, prove, proves, proven, proved, establish, establishes, established, demonstrate, "
        "demonstrates, demonstrated, suggest, suggests, indicate, indicates, found"),
    "nothing " + maybe(any_of("clearly, directly, reliably")) + "(?:" + any_of(
        "show, shows, suggest, suggests, prove, proves, establish, establishes, demonstrate, demonstrates, "
        "indicate, indicates, implies, means, tell us, tells us, can show, can prove, can establish, "
        "should mean") + "|should mean " + any_of("evidence, proof") + "|" + any_of(
            "support, supports, justify, justifies, permit, permits, warrants, allows") + _IDEA + ")",
    _ANYBODY + _ALONE + any_of("is not, are not") + _HOW + _KIND + any_of("evidence, proof"),
    # it has not been shown; it is not clear; it can not be concluded; it would be wrong to say
    "it " + any_of("is not, has not, has never") + _HOW + maybe("been ") + _HOW + any_of(
        "shown, proven, proved, established, demonstrated, confirmed, clear, certain, true, the case, settled")
            + _HOW,
    "it " + any_of("is, remains") + any_of(
        "unproven, doubtful, untrue, false, a myth, unclear, uncertain, far from clear, far from certain"),
    "it " + _CAN + "not " + _HOW + "be " + any_of(
        "concluded, inferred, said, shown, proved, proven, established, assumed, claimed, deduced") + _HOW,
    "(?:it " + any_of(
        "is, would be, may be, seems") + "|" + _ANYBODY + "makes it )(?:wrong-to|unknown-to) " + _THINK + _HOW,
    # the data do not support the claim; this should not be read as evidence; the authors avoid saying
    _ANYBODY + "(?:" + _DO + "|" + _CAN + ")not " + _HOW + any_of(
        "support, justify, back, prove, establish, confirm, warrant, permit, allow") + _IDEA,
    "(?:" + _ANYBODY + _ALONE + maybe(_CAN + "|" + _DO) + "|please |do )" + maybe("do ") + "not " + _HOW +
        "mean (?:|" + _KIND + any_of("evidence, proof, a sign, an indication") + ")",
    any_of("please do, do") + "not " + _SAY, _SPEAKER + "avoid " + _SAYING,
)) + ")"


# -- the shapes of not knowing -------------------------------------------------------------------------------

_ON = maybe(any_of("on, about, over, as to, of, for"))
_KNOW = any_of(
    "know, say, tell, show, determine, establish, settle, decide, answer, resolve, judge, reveal, explain, "
    "identify, assess, confirm, address, agree on, see, settle the question, infer, understand, state, record")
_TESTED_NAMES = (
    "tested, shown, established, determined, settled, measured, studied, examined, investigated, checked, "
    "decided, answered, confirmed, resolved, proven, proved, demonstrated, addressed, known, found")
_TESTED = any_of(_TESTED_NAMES)
_UNKNOWN = any_of(
    "unclear, unknown, uncertain, undecided, unresolved, undetermined, unsettled, untested, unanswered, open, "
    "doubtful, debatable, disputed, inconclusive, mixed")
_NOT_KNOWN = _OPENING + "(?:" + "|".join((
    _ANYBODY + _ALONE + any_of("do, does, can, could, may, might") + "not " + _HOW + _KNOW + maybe(any_of(
        "us, you, me")) + _HOW + _ON,
    _ANYBODY + _ALONE + "did not " + _HOW + any_of(
        "test, examine, study, measure, investigate, determine, establish, show, settle, address, reveal"),
    _ANYBODY + any_of("is, are, was, were") + any_of("not, never") + _NO_WAY + "to " + any_of(
        "test, show, determine, establish, examine, measure, answer"),
    _ANYBODY + "(?:" + any_of("has, have") + any_of("not, never") + "|never )" + _HOW + _TESTED,
    "nothing " + any_of(
        "tells us, tells me, tells you, can tell us, shows, can show, can settle, settles, reveals"), "nobody "
        + "(?:" + any_of("knows, can say, can tell, could say, could tell") + "|has " + _TESTED + ")",
    "it (?:" + any_of("is, remains") + maybe("still ") + "(?:" + _UNKNOWN + "|not " + _HOW + any_of(
        "known, clear, certain, settled, established, decided, shown, determined, tested, investigated, "
        "answered, seen") + ")|has not " + _HOW + "been " + _TESTED
    + "|" + _CAN + "not " + _HOW + "be " + any_of(
        "determined, established, said, decided, settled, known, inferred") + "|"
    + any_of("is, would be") + "(?:wrong-to|unknown-to) " + _KNOW + ")", _ANYBODY + "makes it unknown-to " + _KNOW,
    _ANYBODY + any_of("am, is, are, remain, remains") + maybe("still ") + any_of(
        "unsure, uncertain, undecided, not sure, not certain, silent on, divided on, divided about, divided over"),
    _ANYBODY + _ALONE + any_of("have, has, found, find, give, gives") + "no " + _KIND + any_of(
        "idea, clue, evidence, proof, data, information, answer, opinion, conclusion, view, position, "
        "indication")
    + maybe("either way ") + _ON,
    "(?:" + _ANYBODY + _ALONE + any_of(
        "have, has, offer, offers, give, gives, provide, provides, leave, leaves") + "|there " + any_of(
            "is, are") + ")no " + _KIND + any_of("evidence, data, proof, information, basis") + "to " + _KNOW,
    _ANYBODY + _ALONE + any_of(
        "draw, draws, make, makes, made, express, expresses, offer, offers, give, gives, take, takes, reached")
            + "no " + any_of(
                "conclusion, conclusions, statement, finding, recommendation, opinion, advice, view, position, answer") + _ON,
    "there " + any_of("is, are") + maybe(any_of("still, some, much, an ongoing, still some, still much")) + any_of(
        "no consensus, no agreement, no evidence, no data, debate, disagreement, uncertainty") + maybe("among "
        + _THESE_WORDS) + _ON,
    _ANYBODY + maybe("still ") + any_of("disagree, differ, debate") + _ON,
    _ANYBODY + _ALONE + any_of("leave, leaves, left") + maybe("it ") + any_of(
        "open, undecided, unanswered, unresolved, unclear, unsettled"),
    "no " + _KIND + maybe(_W, 2) + listed(_DATA) + " (?:" + any_of("has, have") + maybe("yet ") + "|)" + any_of(
        _TESTED_NAMES, "looked at, asked, answers, shows, tells us, settles, reveals"),
    "nobody " + maybe(_OF + _THESE_WORDS) + any_of(
        "tested, checked, measured, studied, asked, examined, investigated"),
    maybe(any_of("still, so far")) + "(?:" + _UNKNOWN + "|no idea |not sure |not certain |unknown-to " + any_of(
        "say, tell, know") + ")",
)) + ")"
# "Whether A causes B | is not known"
_BY_THESE = maybe(any_of(
    "by, from, in, with") + "(?!a single |one |numbers |figures )(?:" + _THESE_DATA + "|" + maybe(_W) + _PEOPLE
        + ")" + maybe("alone ")
            + "|" + any_of("from, without") + "(?!a single |one )" + maybe(_THE) + some(_W, 4) + "|here ")
_IS_OPEN = "(?:" + "|".join((
    any_of("is, remains") + maybe(any_of(
        "still, as yet, currently, so far, therefore")) + "(?:" + _UNKNOWN + "|an open question |a mystery "
            + maybe("to " + any_of(
                "us, me, everyone, all of us")) + "|anybody's guess |anyone's guess |not " + maybe("yet ")
    + any_of(
        "known, clear, certain, settled, established, decided, shown, determined, tested, answered, addressed, "
        "resolved, examined") + "|(?:hard|difficult|impossible) to "
    + any_of("say, tell, know, determine, establish, judge, identify, work out") + "|under investigation |"
        + maybe("still ") + "being " + any_of(
            "studied, tested, investigated, examined") + maybe("by " + _THESE_WORDS)
    + "|beyond the scope of " + _THESE_DATA + ")",
    any_of("has, have") + "(?:not " + maybe("yet ") + "been |yet to be )" + _TESTED,
    any_of("can not, could not") + maybe("yet ") + "be " + any_of(
        "determined, established, said, decided, settled, known, answered, identified, inferred, reconstructed"),
    any_of("is, remains") + "(?:" + any_of("something, a question, a matter") + maybe("that ") + _ANYBODY + any_of(
        "can not, could not, did not, do not, does not, was not able to")
    + "|not " + any_of("something, a question") + maybe("that ") + _ANYBODY + any_of("can, could") + ")" + any_of(
        "answer, tell us, settle, determine, decide, reveal, say, resolve, address"),
    "was not " + any_of(
        "tested, measured, examined, studied, addressed, investigated, recorded"), "remains to be " + any_of(
            "seen, shown, tested, established"),
)) + ")" + _BY_THESE + maybe(any_of("yet, so far, to date, at present, for now"))


# -- questions ---------------------------------------------------------------------------------------------------

_DECIDE_NAMES = (
    "test, determine, establish, check, see, examine, investigate, study, assess, clarify, verify, know, "
    "learn, judge")
_DECIDE = any_of(_DECIDE_NAMES)
_TESTS = any_of(
    "test, tests, tested, ask, asks, asked, examine, examines, examined, study, studies, studied, investigate, "
    "investigates, investigated, explore, explores, explored, assess, assesses, assessed, check, checks, "
    "checked, consider, considers, considered, evaluate, evaluates, evaluated, look at, looks at, looked at, "
    "look into, looks into, looked into")
_ASKS = maybe("(?:next|this|last) " + _W + _COMMA) + _INTRO + "(?:" + "|".join((
    _ANYBODY + maybe(any_of("also, then, first, still, therefore")) + _TESTS,
    "(?:" + _ANYBODY + any_of("is, are, am") + maybe("still ") + "|still )" + any_of(
        "testing, investigating, checking, examining, studying, looking into, asking"),
    "(?:" + _ANYBODY + any_of("is, are, am") + maybe("still ") + "|still )trying to " + _DECIDE,
    _ANYBODY + maybe("still ") + any_of(
        "want, wants, would like, need, needs, hope, hopes, plan, plans, try, tries, aim, aims, wanted, tried, "
        "is needed, are needed, is designed, was designed, were designed, is meant, was meant, set out")
            + "to " + _DECIDE,
    any_of("our, the, its, one, a, another, the main, the open, an open, the remaining, the next")
    + any_of("question, aim, goal, purpose, task, step") + maybe(any_of("for, before, in, of") + _THESE_WORDS)
    + any_of("is, was, remains") + maybe("to " + _DECIDE),
    _ANYBODY + any_of("should, could, must, may, will, are going to, is going to") + any_of(_DECIDE_NAMES,
        "show, tell us, reveal, look into, look at"),
    "(?!it |there )" + _ANYBODY + "(?:" + "|".join((_W, _THE, _OF, any_of(
        "has, have, had, is, are, was, were, will"))) + "){1,10}to " + any_of(
            "test, determine, check, see, examine, investigate, assess, consider"),
)) + ")"
_WHICH = "(?:" + any_of("what, who") + "|which (?:" + any_of(
    "one, of them, of these, of those") + "|" + maybe("of ") + maybe(_THE) + some(_W, 4) + "))"
_WHETHER = r"(?P<lead>.*?)(?:(?:" + any_of("whether or not, whether and how, whether") + "|(?P<condition>if ))" \
    + maybe(r"(?:(?!whether |if )[^\s;:()\"]+ ){1,15}" + any_of("and, or") + "whether ") + _CLAIM + (
        "|(?P<which>") + _WHICH + "))"
_THE_QUESTION = re.compile(r"^(?:%s )?(?:the (?:question|issue|debate|matter|investigation|evidence|"
    r"research) (?:of |about |over |on |as to |into )?)?$" % _LINKS)
# In a sentence that ends with a question mark: "does A lead to B?", "is there any evidence that A causes B?"
_WHAT_IT_IS = "(?P<subject_%s>" + any_of(
    "it, this, that, these, they") + r"|(?=[^= ]+ing )" + _W + _NOUN + "|" + _NOUN + ")" \
    + maybe(any_of("really, actually, in fact, ever, already"))
_DIRECT = maybe(r"[^:]*: ") + "(?:" + "|".join(("(?P<free>" + _WHICH + ")", any_of("what is, what was, what are"),
    "is there " + maybe("any ") + "(?:" + any_of(
        "evidence, proof, indication, sign") + "|reason to " + _THINK + ")that " + _SUBJECT,
    any_of("is, was, could") + "it " + maybe("be ") + _NOUN + maybe("or " + _NOUN) + "that ",
    maybe(any_of("how, how can, how could, how would, can, could, do, does, did, has, have, is, are")) + some(
        "(?:" + any_of(
            "anyone, anybody, someone, somebody, you, we, i, it, there, here, else, even, ever") + "|any "
            + maybe("good ") + "|" + _OF + _THE + _W + "|" + _THE + some(_W, 2) + ")", 3)
    + any_of("tell, know, known, clear, say, show, find out, found out, look into, looked into, tested, checked, "
        "shown, study, studies, figures, data, evidence, numbers")
    + maybe(any_of("me, us")) + _ON + any_of("whether, if") + _SUBJECT.replace("subject", "subject_c"),
    maybe(any_of("can, could, do, does, did, has, have")) + any_of("we, you, one, anyone, anybody, somebody, someone")
    + maybe(any_of("actually, really, please")) + any_of(
        "tell, know, say, show, check, tested, checked, shown, worked out")
    + "(?:" + any_of("whether, if") + _SUBJECT.replace("subject", "subject_b") + "|" + _WHICH + ")",
    "(?P<base>" + any_of(
        "do, does, did, can, could, will, would, may, might, should") + ")" + _WHAT_IT_IS % "d" + maybe("be "),
    "(?P<perfect>" + any_of("has, have, had") + "|" + any_of(
        "could, may, might, would") + "(?=.*=have ))" + _WHAT_IT_IS % "e" + maybe(any_of("have, been, have been")),
    "(?P<passive>" + any_of("is, are, was, were") + ")" + _WHAT_IT_IS % "f",
)) + ")"


# -- the claim and the effect as nouns ------------------------------------------------------------------------------

_BECAUSE = r"(?:,? ?(?:because|since|as|given that) (?P<reason>[^,:]*))?"
_THE_IDEA = "(?P<lead>.*?)(?:" + _IDEA + "|" + maybe("the ") + maybe(any_of(
    "current, available, existing, published")) + "evidence )that " + _SUBJECT
_IS_UNPROVEN = "(?:" + any_of("is, remains") + maybe(any_of("still, therefore, thus, currently, so far")) + any_of(
    "unproven, unsupported, untested, unfounded, unconfirmed, not true, false, wrong, incorrect, a myth, "
    "an assumption, a hypothesis, lacking, weak, thin, limited, inconclusive, mixed") + "|" + any_of(
        "is, remains, was") + any_of(
            "not supported, not proven, not proved, not established, not shown, not confirmed, not justified, "
            "not warranted") + _BY_THESE + "(?<!=alone )|" \
    + any_of("has, have") + "not " + maybe("yet ") + "been " + _TESTED + _BY_THESE + ")"
_EFFECT = "(?:by )?(?:" + _NOUN + "|(?:" + _ONE + ", ){0,3}" + _ONE + _COMMA + any_of(
    "and, or") + _ONE + maybe(_OF + _NOUN) + ")" + maybe("alone ")
_IS_NOT_IDENTIFIABLE = "(?:" + "|".join((
    any_of("is, are, remains, :") + maybe(any_of("therefore, thus, still, causally")) + any_of(
        "not identifiable, not identified, unidentifiable, not estimable, unknown, unclear, uncertain, "
        "not known, not established"),
    any_of("was, were") + any_of("not identifiable, not identified, unidentifiable, not estimable"),
    any_of("can not, could not") + maybe(any_of("therefore, thus, yet")) + "be " + maybe("reliably ") + any_of(
        "identified, estimated, determined, known, established, isolated, separated, distinguished, "
        "disentangled, worked out")
    + maybe("from " + any_of("the effect of, that of, those of") + _NOUN),
    any_of("has, have") + "not " + maybe("yet ") + "been " + any_of(
        "studied, established, measured, estimated, identified, tested, determined"),
)) + ")" + _BY_THESE
_NOT_MEASURED = _INTRO + "(?:" + "|".join((
    any_of("we, i") + _DO + "not " + any_of("know, report, measure, estimate"),
    _REPORTER + "(?:" + _CAN + "|" + _DO + ")not " + _HOW + any_of(
        "identify, isolate, estimate, separate, determine, report, reveal, establish, show"),
    _SPEAKER + "can not " + _HOW + any_of(
        "identify, isolate, estimate, separate, determine, establish, know, distinguish") + maybe(
            "the effect of " + _NOUN + "from "),
    _REPORTER + _CAN + "not separate the effect of " + _NOUN + "from ", "nobody knows ",
    "the effect of " + _NOUN + "can not be " + any_of("separated, distinguished, isolated, told apart") + "from ",
    _SPEAKER + any_of("make, makes, made, draw, draws, drew") + "no " + _KIND + any_of(
        "claim, statement, conclusion, inference") + any_of(
            "about, on"), _ANYBODY + any_of("have, has") + "no " + any_of(
                "conclusion, data, evidence") + any_of("about, on"),
    _ANYBODY + any_of("can not, should not") + "mean ")) + ")"


# -- what follows ------------------------------------------------------------------------------------------------------

# Behind a refusal or a question the sentence ends or goes on with a reason. Anything else could take the refusal back: "..., but
# the evidence is strong", "... and find a positive effect".
_REASON = (r"(?:(?:, )?(?:because(?! of )|since(?! [0-9])|given that)|, as(?! (?:well|far|long|much|many|if|"
    r"though) )) (?!.*(?:, |: |but |and it |and this |beyond ))(?!(?!.*(?:not|no|nobody|never|yet) ).*(?:known|"
    r"established|documented|demonstrated|proven|proved|shown|settled|obvious|undisputed) ).*")
_OR_ELSE = "(?:, )?or .*"
# Somebody has looked, so any of these words may bring the answer.
_RESULT = any_of(
    "find, finds, found, see, sees, saw, observe, observes, observed, detect, detects, detected, confirm, "
    "confirms, confirmed, show, shows, showed, shown, prove, proves, proved, establish, establishes, "
    "established, demonstrate, demonstrates, demonstrated, conclude, concludes, concluded, conclusion, answer, "
    "answers, result, results, yes, indeed")
# An answer in few words: "and it does", "the answer is yes", "trials prove it", "now we know".
_VERDICTS = words(
    "yes true false wrong right correct myth lie lied nonsense opposite contrary reverse doubt obvious "
    "undeniable overwhelming otherwise debunked outdated misinformation fact")
_SHORT_ANSWER = "|".join((
    any_of("does, do, did, is, are, was, were, will, would, can, could, has, have, had, should, may, might, must")
    + maybe(any_of("so, indeed, both, exactly that")) + "(?:$|[,:])", any_of(
        "does, did, do") + "so ", listed(_VERDICTS) + " ", "the case ",
    r"(?:show|prov|confirm|establish|demonstrat|verif|measur|reproduc|settl|guarantee|promise)\w* " + any_of(
        "it, so, this, that, as much, otherwise"),
    r"(?:say|said|find|found|know|knew|agree|saw|see)\w* " + any_of("it, so, this, that, as much") + "(?:$|[,:])",
    any_of("certain of it, sure of it, telling you, a certainty, think again"), any_of(
        "now, today") + any_of("we, they, everybody, everyone") + any_of("do, know"),
    any_of("it, this, that") + any_of("has been, is, was") + maybe(any_of("long, already, well")) + any_of(
        "known, settled, proven, proved, shown, established, clear, proof"),
    r"(?:points? (?:to it|that way|there)|speaks? for (?:itself|themselves)) "))
_THAT_IT_DOES = "no " + maybe(_W, 3) + "that " + any_of("it, they, this, these") + any_of(
    "does, do, did, is, are, was, were, has, have")
_NEGATION = words("not no nobody nothing never")
# What can belong to the saying or to the time, not to the cause: "not proven with a single study", "no evidence ... before 1950".
_LIMITS = any_of("by, with, in, from, on, through, after") + any_of(
    "a single, one, only one, just one") + "|at (?:a|the) (?!same time )" + any_of(
        "same, higher, lower, faster, slower, greater, similar, different") + "|" + any_of(
            "on purpose, with intent, with malice, for the first time, in a hurry, for fun, at the time, in time, "
            "in the past, in such, with such, to such, in front, in public, in court, in writing, in passing, "
            "in detail, in full, on the label, on the box, on the packaging, on the leaflet, on a whim, at this scale, "
            "at that scale, at scale, for other, in other, among other, on other, as well as this, as well as any, "
            "in bad faith, in good faith, in error, by mistake, by accident, by design") + (
                "|(?:before|until) (?!$)|to ") + any_of(
                    "scare, frighten, annoy, please, sell, make, get, win, provoke, impress, be, spoil, justify") + (
                        r"|out =?of |ago |(?:in|by|since|from) (?:1[0-9]{3}s?|20[0-9]{2}) |[0-9.]+ ?(?:%|percent) ")
_SAID = "(?:" + any_of("do, does, did, is, are, am, have, has, would") + "not |never )" + _HOW + any_of(
    "say, saying, claim, claiming, claimed, conclude, concluding, concluded, state, argue, arguing, said, "
    "suggesting, think, believe, establish")
_HOW_SAID = any_of("for, on, by, with, from, at, after, because, when, during") + "|to " + any_of(
    "scare, frighten, annoy, please, sell, make, get, win, provoke, impress, be")
# "Mild or severe disease", "a fracture or a sprain": that something was caused is settled then.
_ONE_OR_THE_OTHER = _W + "or " + maybe(any_of(
    "a, an, the")) + _W + _W + "|or (?!by )" + _OF + "|or (?:a |an )?" + _W + "(?:$|" + _OF + ")" \
    + "|or " + any_of("even, perhaps, possibly, maybe, several, many, more, both") + "|or (?:a |an )?[0-9]"


def _answers(text: str) -> bool:
    """True if the text affirms in few words what the sentence before it left open."""
    text = compiled(_THAT_IT_DOES).sub("", text)
    for answer in compiled(r"(?:^|(?<= ))(?:" + _SHORT_ANSWER + ")").finditer(text):
        nearby = set(as_list(text[:answer.start()])[-4:])
        if _VERDICTS & set(as_list(answer.group())) or not _NEGATION & nearby or nearby & words(
            "doubts questions denies disputes"):
            return True
    return False


def _takes_back(following: str) -> bool:
    """True if the next sentence, a short one, affirms what was left open: "But it does.", "There is now."."""
    text = as_list(following)
    return len(text) <= 12 and _answers(following) or 0 < len(text) < 4 and not _NEGATION & set(text)


def _stays_open(sentence: Sentence, thing: str, more: str) -> bool:
    """True if nothing behind the phrase takes the refusal or the question back."""
    if _answers(sentence.after) or _takes_back(sentence.following) or within(_LIMITS, sentence.after):
        return False
    return bool(whole(thing + maybe(more), sentence.after))


# -- the decision ---------------------------------------------------------------------------------------------------------

# Who refuses a small effect may mean a large one: "it would be wrong to say that the bug caused a brief outage".
_A_LITTLE = re.compile(r"(?:=an? )?(?:brief|minor|slight|mild|zero|negligible|small|modest|moderate|trivial|"
    r"marginal|tiny|temporary|minimal|insignificant|limited|=little|=few|=some|=only|=no) ")
_LESS = re.compile(r"=(?:less|fewer|more [^ ]+ =(?:in|among|for|with|when|than|at|if)) ")  # "causes less damage in small doses"
_YOU_SHOULD, _WE_RECOMMEND, _THE_EFFECT = mark("you should "), mark("we recommend "), mark("the effect of ")
_NOT_READ_THIS = "not " + _HOW + any_of("read, treat, interpret, take, see") + any_of(
    "this, these, it, them, the") + maybe(_W, 3)
_NOT_CONCLUDE = "(?:not " + _HOW + maybe(any_of("just, simply")) + "(?:" + any_of(
    "conclude, infer") + "|assume (?!.*will ))" + maybe("from " + _THESE_WORDS + "|from this ") \
    + "|" + _NOT_READ_THIS + any_of(
        "as, to mean") + maybe(_KIND + any_of("evidence, proof, a sign, an indication") + "|" + _SAYING) + ")that .*"
# "There is no evidence tea causes harm": these words may do without "that".
_THATLESS = r"(?:^|(?<= ))" + any_of(
    "mean, means, show, shows, suggest, suggests, prove, proves, claim, claiming, conclude, say, saying, "
    "think, believe, evidence, proof, indication, sign, sure, certain")


def _is_free(found: Optional[Match[str]]) -> bool:
    """True for a match whose subject is a plain one, unlike "not knowing whether stress causes illness | leads to" and
    "people realise alcohol | causes"."""
    return bool(found) and not any(subject and (within(_CAUSE, subject) or _OPENERS & set(as_list(subject)))
                                   for name, subject in found.groupdict().items() if name.startswith("subject"))  # type: ignore[union-attr]


def _refusals(before: str, own_subject: bool) -> Iterator[str]:
    """The texts in front of the phrase that may be a refusal of it, the nearest first. `own_subject`: the phrase brings its
    subject along ("you should")."""
    ends = [that.end() for that in re.finditer(r"(?:^|(?<= ))=that ", before)]
    bare = [verb.end() for verb in compiled(_THATLESS).finditer(before)]
    for end in reversed(ends + bare):
        claim = compiled(_CLAIM).fullmatch(before, end)
        # Without a subject "that" is the subject: "the evidence that led to his arrest".
        if claim and _is_free(claim) and (own_subject or claim.group("subject") or claim.group("first")):
            yield before[:end] if end in bare else before[:end - len("=that ")]


# "The label gives no indication that the drug causes drowsiness" is a complaint, not a refusal.
_LABELS = words(
    "label labels leaflet manual packaging box documentation docs dialog dialogue screen interface website "
    "instructions warning notice brochure insert")


def _refuses(lead: str, phrase: str, after: str) -> bool:
    clause = _clause(lead)
    if clause is None or not whole(_REFUSES, clause) or _LABELS & set(as_list(lead)):
        return False
    if within(any_of("can not say, can not claim, can not argue"), clause) and " =and " in after:
        return False  # "you can not say that smoking causes cancer and keep selling cigarettes"
    if mark("should ") in phrase and within(any_of("think, believe, suppose"), clause):
        return False  # "I do not think that you should mix these drugs" is advice
    return not (within(_SAID, lead) and within(_HOW_SAID, after) and mark(", because") not in after)


def _says_nobody_knows(sentence: str) -> bool:
    clause = _clause(sentence)
    return clause is not None and bool(whole(_NOT_KNOWN + maybe(any_of("that, this, it, the question")), clause))


def _question_is_open(sentence: Sentence) -> bool:
    """We do not know whether; whether ... is not known; we test whether."""
    question = whole(_WHETHER, sentence.before)
    if not question or not _is_free(question):
        return False
    lead, after = question.group("lead"), sentence.after
    clause = _clause(lead)
    if clause is None or after and within(_ONE_OR_THE_OTHER, after) and not within("or not |" + _CAUSE, after):
        return False  # "whether it causes mild or severe disease": that it does is settled
    if whole(_NOT_KNOWN, clause):
        return _stays_open(sentence, _THINGS, _REASON + "|" + _OR_ELSE)
    named = _THE_QUESTION.match(unmark(lead).split(", ")[-1]) and not (question.group("which") and lead.endswith(", "))
    if named and not question.group("condition"):
        ends = whole(_THINGS + "(?:" + _IS_OPEN + _BECAUSE + "|, (?P<remark>" + any_of(
            "we, i, nobody, no one") + ".*))", after)
        remark = ends.group("remark") if ends else None
        if ends and not _takes_back(sentence.following) and not _answers(ends.group("reason") or ""):
            return remark is None or bool(whole(_NOT_KNOWN, _clause(remark) or ""))
    if whole(_ASKS, clause):
        # "We examine whether it causes harm." The answer may stand in any words behind it.
        return not sentence.statistics and not within(_RESULT, after) and _stays_open(sentence, _THING, _REASON) and (
            not sentence.following or _says_nobody_knows(sentence.following))
    return False


_STATE = re.compile(r" (?:[a-z]+[ai]ble|permanent|temporary|serious|common|rare|normal|painful|dangerous|real|"
    r"worse|covered|gone|fixed|repaired|over|different|similar|fatal|lasting) $")


def _asked_directly(sentence: Sentence) -> bool:
    """Does A lead to B? What follows could be the answer, unless it says that nobody knows."""
    direct = whole(_DIRECT, sentence.before)
    if not direct or not _is_free(direct) or not whole(_THINGS + maybe(_COMMA + "or .*"), sentence.after):
        return False
    if sentence.following and not _says_nobody_knows(sentence.following):
        return False
    if sentence.phrase.startswith("effective "):
        return True
    if direct.group("base"):  # "does stress lead to", but not "do smokers know smoking causes"
        return bool(re.match(r"(?:lead =to|result =in|=should|=will) ", sentence.phrase))
    if direct.group("perfect"):
        return bool(re.match(r"(?:led =to|resulted =in|caused) ", sentence.phrase))
    if direct.group("passive"):  # "is it caused by stress", but not "is hair loss caused by stress permanent"
        return sentence.after.startswith("=by ") and not _STATE.search(sentence.after.split(" =or ")[0])
    return True


def _effect_is_open(sentence: Sentence) -> bool:
    clause = _clause(sentence.before)
    unknown = whole(_EFFECT + _IS_NOT_IDENTIFIABLE + _BECAUSE, sentence.after)
    if clause is None or _takes_back(sentence.following):
        return False
    if unknown:
        return not _answers(unknown.group("reason") or "") and bool(whole(maybe("the " + any_of(
            "size, sign, magnitude, extent") + "of "), clause))
    if sentence.question:
        return (not sentence.following or _says_nobody_knows(sentence.following)) and bool(
            whole(_DIRECT, sentence.before) and whole(_EFFECT + ".*", sentence.after))
    return bool(whole(_NOT_MEASURED, clause) and whole(_EFFECT, sentence.after))


def _claimed(sentence: Sentence) -> bool:
    """Whether the phrase of the sentence claims a cause or gives advice."""
    before, phrase, after = sentence.before, sentence.phrase, sentence.after
    if len(as_list(sentence.earlier)) < 7 and within(any_of(
        "false, myth, myths, fiction, lies, wrong, not true, nonsense, debunked, misconception, misconceptions"), sentence.earlier):
        return True  # "Myth 1. There is no evidence that smoking causes cancer."
    if phrase == _THE_EFFECT:
        return not _effect_is_open(sentence)
    if phrase == _YOU_SHOULD:
        if whole(_NOT_READ_THIS + "as causal ", after):
            return False
        if within(_CAUSE + "|you should |we recommend ", after) and whole(_NOT_CONCLUDE, after):
            return False  # the phrase behind "that" is judged by itself
    if _NEEDS_OBJECT.match(phrase) and not whole("(?!" + _OF + ").+", after) or _A_LITTLE.match(after) or (
            phrase in ("causes ", "caused ") and _LESS.match(after)):
        return True  # "the damage smoking causes", "it is wrong to say that it caused a minor outage"
    if sentence.question:
        return not _asked_directly(sentence)
    if phrase == "caused " and after.startswith("=by ") and not whole(".* " + any_of(
        "is, are, was, were, been, be"), before):
        # "Vitamins reverse damage caused by smoking" takes the cause for granted, "no evidence of harm caused by it" does not.
        return not (whole(_INTRO + "(?:there " + any_of("is, was") + "|" + _SPEAKER + any_of(
            "found, find, have, saw, see") + ")no " + _KIND
                + "evidence of " + some(_W, 3), _clause(before) or "") and whole("by " + _NOUN, after))

    idea = whole(_THE_IDEA, before)
    unproven = whole(_THINGS + _IS_UNPROVEN
        + _BECAUSE, after) if idea and _is_free(idea) and idea.group("subject") else None
    if idea and unproven and _clause(idea.group("lead")) == "":
        if not _answers(unproven.group("reason") or "") and not _takes_back(sentence.following):
            return False
    if whole("(?:.*, )?the " + any_of(
        "extent, degree") + "to which " + _SUBJECT, before) and whole(_EFFECT + _IS_NOT_IDENTIFIABLE, after):
        return False
    if _question_is_open(sentence):
        return False
    own_subject = phrase in (_YOU_SHOULD, _WE_RECOMMEND) or phrase.startswith("=if ")
    return not any(_refuses(lead, phrase, after) and _stays_open(sentence, _THINGS, _REASON) for lead in _refusals(before, own_subject))


def asserts(text: str, phrases: Pattern[str]) -> bool:
    """True if at least one of the causal phrases in the text is claimed, not refused or asked about."""
    cleaned = clean(text)
    found = list(phrases.finditer(cleaned))
    if len(found) < max(len(phrases.findall(text)), len(phrases.findall(" ".join(cleaned.split())))):
        return True  # a phrase goes over the end of a line or has a mark of layout inside
    return any(sentence is None or _claimed(sentence) for sentence in (split(cleaned, m.start(), m.end()) for m in found))
