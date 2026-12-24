"""Text cut into sentences in a plain spelling, and patterns for such sentences.

`clean` removes the marks of layout (Markdown, tables, reference numbers), `split` finds the
sentence around a phrase, and `plain` spells it in one way: lower case, "does not" for "doesn't",
one space behind each word and each comma, and "=" in front of each word of grammar:

    The study doesn't show that coffee, on its own, leads to longer life.
    =the study =does =not show =that coffee , =on =its =own , leads =to longer life

The mark keeps patterns short: a word without it is a noun, a verb, an adjective or a number.
Patterns are written without the marks; `whole` and `within` add them.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import FrozenSet, List, Match, NamedTuple, Optional, Pattern, Tuple

REACH = 400  # characters read on each side of a phrase; a sentence that is longer is no plain one


def words(text: str) -> FrozenSet[str]:
    return frozenset(text.split())


# -- plain spelling ------------------------------------------------------------------------------

GRAMMAR = words(
    "i me my we us our ours you your yours he him his she her hers it its they them their theirs one ones this that "
    "these those here there who whom whose which what where when why how whether if unless until till myself yourself "
    "himself herself itself ourselves themselves something anything everything nothing somebody anybody everybody nobody "
    "someone anyone everyone none am is are was were be been being do does did done have has had having can could will "
    "would shall should may might must ought need and or nor but yet so for because since as although though while whilst "
    "whereas than lest once no not never neither only just merely simply solely alone even still already ever again also "
    "too very quite rather almost hardly barely scarcely seldom rarely always often else other others otherwise instead "
    "except besides apart aside without all every each both either any some many much most more less least few fewer "
    "little several enough such same own the a an of in on at by to from with into onto over under above below against "
    "among amongst amid between beyond during before after behind near off out through throughout toward towards up down "
    "upon via per within along across around about despite like unlike however therefore thus hence indeed perhaps maybe "
    "nevertheless nonetheless moreover furthermore meanwhile plus minus versus vs albeit given granted provided "
    "regardless notwithstanding thereby whereby yes let outside inside overnight elsewhere now then tho cuz")
_NOT_ADVERBS = ("family|early|elderly|daily|nightly|weekly|monthly|quarterly|yearly|supply|assembly|anomaly|july|italy|apply|rely|"
                "reply|multiply|fly|ally|comply|friendly|costly|deadly|lonely|silly|ugly|rally|belly|jelly|butterfly|timely|orderly")
_IS_GRAMMAR = re.compile(r"(?<![\w'\\<=-])(?:%s|(?!(?:%s)(?![\w'-]))[a-z-]+ly)(?![\w'-])"
                         % ("|".join(sorted(GRAMMAR)), _NOT_ADVERBS))

_LAYOUT = tuple((re.compile(pattern, re.M), plain) for pattern, plain in (
    (r"\r\n?|[\v\f\x85\u2028\u2029]", "\n"), (r"[\u2018\u2019\u02bc]", "'"), (r"[\u201c\u201d\u00ab\u00bb]", '"'),
    (r"\u2026", "..."), (r"\||(?<=\S)\t+(?=\S)", "\n"),  # the cells of a table
    (r"^[ \t]*\*[ \t]+", "\n"),  # an item of a list, before the other asterisks go
    (r"~~[^~\n]{1,300}~~", ""),  # struck out
    (r"</?(?:p|li|ul|ol|br|hr|div|tr|td|th|table|h[1-6]|blockquote)\b[^<>]{0,80}>", "\n\n"), (r"</?[a-z][^<>]{0,80}>", " "),
    (r"\[\^?\d+(?:[,\s\u2013-]+\d+)*\]|\^\d+\^|[\u00b9\u00b2\u00b3\u2070-\u2079\u2020\u2021]", ""),  # reference marks
    (r"(?<=[a-z]\.)\d{1,3}(?:[,\u2013-]\d{1,3})*(?=\s)", ""),
    (r"\*+|`+|(?<![^\W_])_+|_+(?![^\W_])", ""),
    (r"^[ \t]*(?:>[ \t]*)+", ""), (r"^[ \t]*(?:#+|[-+\u2022\u2023\u25aa\u2013]|\d{1,3}[.)])[ \t]+", "\n"),  # headings and lists
    (r"[ \t\xa0\u2000-\u200a\u202f]+", " "), (r"^ ", ""),
    # full stops that end no sentence
    (r"\b(et al|e\.g|i\.e|vs|cf|approx|ca|resp|incl|excl)\.(?= [a-z0-9(])", r"\1"), (r"\b(Dr|Mr|Mrs|Ms|Prof)\.(?= )", r"\1"),
    (r"\b(Fig|Figs|Eq|Vol)\.(?= ?\d)", r"\1"), (r"\bNo\.(?= ?\d)", "number"), (r"\b((?:[A-Za-z]\.){1,5}[A-Za-z])\.(?= [a-z])", r"\1")))
# A sentence ends at a full stop and the like, also if a capital letter follows at once, at a semicolon and at a line
# break, unless the line is long and the next one goes on in lower case.
_STOP = re.compile(r"[.!?]+[\"')\]]*(?=\s|$)|[.!?]+[\"')\]]*(?=[A-Z][a-z])|\.{2,}|;|"
                   r"\n(?=[ \t]*(?:[^a-z \t(]|$))|(?<![^\n]{58})\n")
# "drug A", "that A causes B": a letter that is a name and no article.
_NAME = re.compile(r"(?<=[\w,] )([A-HJ-Z])(?=[\s,.;:?!)]|$)|"
                   r"^([A-Z])(?= (?:and|or|causes?|caused|leads?|led|results?|resulted|will)\b)")
_SPELLING = tuple((re.compile(pattern), plain) for pattern, plain in (
    (r"\s*\u2014\s*|\s+[\u2013-]+\s+", " : "), (r"([:,])(?=\s|$)|([()\"\[\]{}])", r" \1\2 "),
    (r"\bcan(?:not|'t)\b", "can not"), (r"\bwon't\b", "will not"), (r"n't\b", " not"), (r"\bi'm\b", "i am"),
    (r"\b(it|that|there|what|who|he|she|here|how|where)'s\b", r"\1 is"), (r"\b(we|they|you)'re\b", r"\1 are"),
    (r"\b(i|we|they|you)'ve\b", r"\1 have"), (r"\b(\w+)'ll\b", r"\1 will"),
    (r"\b(i|we|they|you|he|she|it)'d\b", r"\1 would"), (r"\blet's\b", "let us")))
# Statistics, sources and abbreviations in brackets go. Any other bracket stays, because it may hold an answer: "(it did,
# by 12%)", "(12% lift)", "(bleeding in one patient)".
_BRACKET = re.compile(
    r"\((?:(?i:(?:p|n|r|t|f|d|beta|ci|or|rr|hr|sd|se|95% ?ci|95% confidence interval|(?:hazard|odds|risk|rate) ratio)\b(?=[^()]*\d)[^()a-z]*"
    r"(?:[a-z]{1,3}\b[^()a-z]*){0,4}|see [^()]{1,40}|(?:table|figure|fig|section|appendix)\.? ?[0-9][^()]{0,10})|"
    r"(?:[A-Z][\w'-]+,? ?(?:(?:et al|and|&)\.? ?)?){0,4}(?:19|20)\d\d[a-z]?|(?!(?:YES|NO|NOT|TRUE|FALSE|WRONG|SIC|MYTH|FAKE|LIE|LIES|DONE|FIXED)\))[A-Z][A-Z0-9]{1,4}(?:-[A-Z0-9]{1,4})?)\)")

def mark(text: str) -> str:
    """Put "=" in front of each word of grammar and each adverb in -ly, in a sentence or in a pattern."""
    return _IS_GRAMMAR.sub(r"=\g<0>", text)


def unmark(text: str) -> str:
    return text.replace("=", "")


def plain(text: str) -> str:
    text = _BRACKET.sub("", text).lower()
    for pattern, spelling in _SPELLING:
        text = pattern.sub(spelling, text)
    return mark("".join(word + " " for word in text.split()))


# -- sentences -----------------------------------------------------------------------------------

class Sentence(NamedTuple):
    """One phrase of a text and the sentence around it, in plain spelling."""
    earlier: str  # the sentence before
    before: str
    phrase: str
    after: str
    following: str  # the next sentence
    question: bool  # a question mark ends it
    statistics: bool  # there are statistics in brackets behind the phrase


def clean(text: str) -> str:
    for pattern, spelling in _LAYOUT:
        text = pattern.sub(spelling, text)
    return _NAME.sub(lambda name: (name.group(1) or name.group(2)) + "_", text)


def split(text: str, start: int, end: int) -> Optional[Sentence]:
    """The sentence around text[start:end], or None if it is too long."""
    left = text[max(0, start - REACH):start]
    stops = list(_STOP.finditer(left))
    stop = _STOP.search(text, end, end + REACH)
    if not stops and start > REACH or not stop and len(text) > end + REACH:
        return None
    earlier = left[stops[-2].end() if len(stops) > 1 else 0:stops[-1].start()] if stops else ""
    following = _STOP.split(text[stop.end():stop.end() + REACH].lstrip(" .!?\n"), 1)[0] if stop else ""
    after = text[end:stop.start() if stop else len(text)]
    return Sentence(plain(earlier), plain(left[stops[-1].end():] if stops else left), plain(text[start:end]), plain(after),
                    plain(following), bool(stop) and "?" in stop.group(), bool(re.search(r"\([^()]*(?:[=<>%]|\d\.\d)[^()]*\)", after)))


# -- patterns ------------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def compiled(pattern: str) -> Pattern[str]:
    return re.compile(mark(pattern))


def whole(pattern: str, text: str) -> Optional[Match[str]]:
    return compiled(pattern).fullmatch(text)


def within(pattern: str, text: str) -> Optional[Match[str]]:
    """The first place where the pattern begins with a word."""
    return compiled(r"(?:^|(?<= ))(?:" + pattern + ")").search(text)


def any_of(*names: str) -> str:
    """One of the comma-separated words or phrases, with the space behind it."""
    return "(?:%s) " % "|".join(name.strip() for name in ", ".join(names).split(","))


def maybe(pattern: str, most: int = 1) -> str:
    return "(?:%s){0,%d}" % (pattern, most)


def some(pattern: str, most: int) -> str:
    return "(?:%s){1,%d}" % (pattern, most)


def replacements(*pairs: Tuple[str, str]) -> Tuple[Tuple[Pattern[str], str], ...]:
    """Patterns for unmarked text that begin with a word, each with the text to put in its place."""
    return tuple((re.compile(r"(?:^|(?<= ))(?:" + pattern + ")"), new) for pattern, new in pairs)


def replace(text: str, pairs: Tuple[Tuple[Pattern[str], str], ...]) -> str:
    for pattern, new in pairs:
        text = pattern.sub(new, text)
    return text


def is_grammar(word: str) -> bool:
    return bool(_IS_GRAMMAR.fullmatch(word))


def listed(names: FrozenSet[str]) -> str:
    return "(?:%s)" % "|".join(sorted(names))


def as_list(text: str) -> List[str]:
    return unmark(text).split()
