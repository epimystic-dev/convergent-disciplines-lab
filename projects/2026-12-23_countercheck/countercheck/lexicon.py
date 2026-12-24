"""The closed word lists the rules rest on. English only.

A word has a meaning in two places only: in a status column, and at the beginning of a result or of an entry in it. It says two
separate things: how the look came out (`for`, `against`, `unclear`, `unsaid`, `none`) and whether the claim is still
held (`held`, `changed`, `gone`, or not said). Everything else in a list is text for a person: it is quoted and never
read for its sense. A status word that is not here is reported, and counts neither as a verdict nor as dropped.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from typing import Dict, FrozenSet, List, Mapping, Optional, Tuple

from .dates import MONTHS
from .text import InputError, norm_label, seen, split_lead, stems, visible

Meaning = Tuple[str, str]         # (how the look came out, whether the claim is still held)

FOR, AGAINST, UNCLEAR, UNSAID, NONE = "for", "against", "unclear", "unsaid", "none"
FIRM = (AGAINST, UNCLEAR, FOR)    # the strictest first
HELD, CHANGED, GONE = "held", "changed", "gone"

#: (meaning, title, words)
_STATUS: List[Tuple[Meaning, str, str]] = [
    ((FOR, ""), "came out for the claim",
     "confirmed, validated, valid, verified, supported, proven, proved, true, correct, right, passed, pass, met, succeeded, success, successful, "
     "won, yes, achieved, reached, hit, satisfied, fulfilled, held up, held true, holds, holds true, still true, still valid, came true, resolved yes"),
    ((AGAINST, ""), "came out against the claim",
     "failed, fail, fails, false, wrong, incorrect, untrue, refuted, falsified, disproved, disproven, not supported, unsupported, not met, "
     "not reached, not achieved, not hit, not satisfied, not fulfilled, not passed, missed, lost, no, did not hold, does not hold, resolved no, "
     "failure, miss"),
    ((AGAINST, GONE), "came out against the claim, which is no longer held", "rejected, invalid, invalidated, no longer true, no longer valid"),
    ((UNCLEAR, ""), "came back unclear; also 'partly' or 'partially' before a word that says how it came out",
     "inconclusive, unclear, mixed, mixed results, ambiguous, partial, partially, partly, partly supported, partially supported, weak support, "
     "undecided, no clear result, neutral, flat"),
    ((UNSAID, ""), "finished, but not which way", "done, complete, completed, finished, closed, resolved, reviewed, checked, tested, concluded, answered"),
    ((NONE, ""), "nothing back yet",
     "open, new, pending, planned, not started, to do, todo, tbd, in progress, running, ongoing, validating, in validation, testing, in testing, "
     "under test, untested, not tested, not checked, unchecked, unverified, not verified, not validated, not confirmed, unconfirmed, "
     "not falsified, not yet, not yet tested, waiting, proposed, draft, on hold, paused, deferred, scheduled, monitoring, backlog, queued, "
     "to test, to be tested, to validate, to be validated, under review, in review, in analysis, started, blocked, doing, in test, wip, "
     "work in progress, researching, exploring, next up, on track, off track, at risk, behind schedule, ahead of schedule, delayed, postponed"),
    ((NONE, HELD), "still held",
     "active, assumed, assumption, current, in use, live, accepted, adopted, approved, agreed, in force, standing, held, still held, keep, kept, "
     "continue, continued, retained, retain, ship, shipped, scale, scaled"),
    ((NONE, GONE), "no longer held",
     "dropped, drop, withdrawn, withdraw, retired, retire, abandoned, abandon, killed, kill, stop, cancelled, canceled, superseded, replaced, "
     "removed, obsolete, archived, not pursued, pivot, pivoted, won t do, wont do"),
    ((UNSAID, GONE), "ended or given up, but not which way", "stopped"),
    ((NONE, CHANGED), "reworded: an answer to a failed check, and otherwise judged like any other claim",
     "changed, revised, revise, narrowed, narrow, iterate, iterated, reworded"),
]
#: status words that say the claim is not of a kind that a result could settle
UNTESTABLE = ("untestable", "not testable", "cannot be tested", "by definition", "definition",
              "axiom", "value judgement", "value judgment", "matter of values", "conceptual")

#: what `--word WORD=MEANING` accepts
MEANINGS: Dict[str, Meaning] = {
    "open": (NONE, ""), "held": (NONE, HELD), "confirmed": (FOR, ""), "failed": (AGAINST, ""),
    "unclear": (UNCLEAR, ""), "done": (UNSAID, ""), "dropped": (NONE, GONE)}

_WORDS: Dict[str, Meaning] = {w: k for k, _, ws in _STATUS for w in ws.split(", ")}
#: words for how a look came out, by outcome; columns.yes_means() knows the name of a yes/no column by them
VERDICTS: Dict[str, FrozenSet[str]] = {o: frozenset(w for w, m in _WORDS.items() if m[0] == o) for o in (FOR, AGAINST)}
#: every word such a phrase is made of: alone it says nothing new about what came back
VERDICT_PARTS = frozenset(t for w, m in _WORDS.items() if m[0] in FIRM for t in w.split())
#: in a result cell "held" reports how the look came out; in a status cell it says "still held"
_IN_RESULT: Dict[str, Meaning] = {
    "held": (FOR, ""), "holds": (FOR, ""), "not confirmed": (AGAINST, ""), "not validated": (AGAINST, ""),
    "not verified": (AGAINST, "")}
#: "Validated? No" means nobody has done it yet, not that the claim failed; "Refuted? Yes" means that it did
_NO_IS_NOTHING: Dict[str, Meaning] = {"no": (NONE, ""), "false": (NONE, "")}
_YES_IS_FAILED: Dict[str, Meaning] = {**_NO_IS_NOTHING}
for _w in "met reached hit triggered observed seen exceeded crossed breached satisfied confirmed".split():
    _YES_IS_FAILED.update({_w: (AGAINST, ""), "not " + _w: (NONE, "")})      # "Kill criteria status: met"
_YES_IS_FAILED.update(yes=(AGAINST, ""), true=(AGAINST, ""))
_IN_COLUMN: Dict[str, Dict[str, Meaning]] = {
    "result": _IN_RESULT, "status": {}, "yes-is-good": {}, "no-verdict-in-no": _NO_IS_NOTHING, "yes-is-failed": _YES_IS_FAILED,
    "no-is-failed": {"yes": (NONE, ""), "true": (NONE, "")}, "yes-is-held": {"yes": (NONE, HELD), "true": (NONE, HELD)}}
for _kind, _table in _IN_COLUMN.items():
    if _kind not in ("result", "status"):                            # 'Validated (Y/N)'
        _table.update(y=_table.get("yes", _WORDS["yes"]), n=_table.get("no", _WORDS["no"]))
#: a column that was named with --map and does not say what 'yes' means there: these words are then no verdict
_UNASKED = ("yes", "no", "true", "false")
_IN_COLUMN["unasked"] = dict.fromkeys(_UNASKED, ("", ""))
#: 'failed in 3 of 5', 'failed Nov 2026', 'failed twice'; anything else behind the word may be the thing that failed
_AFTER = frozenset("by in on at with after since as during via until again once twice".split()).union(MONTHS)
#: a later entry of a status that begins with one of these words is never passed over: 'in use - failed pilot'
_PLAIN_FAILURE = frozenset("failed refuted falsified disproved disproven rejected invalidated".split())
#: everyday words that are a verdict only in a column for verdicts; elsewhere they are about something else ('In scope: yes')
_EVERYDAY = frozenset("yes no true false right correct valid met won lost pass passed success mixed flat neutral partial partially partly "
                      "achieved reached hit satisfied fulfilled holds failure miss".split())
#: the words that are taken for a verdict wherever they stand
TELLING: Dict[str, Meaning] = {w: m for w, m in _WORDS.items() if m[0] in FIRM and w not in _EVERYDAY}
for _w in list(VERDICTS[FOR] | VERDICTS[AGAINST]):                   # 'Partially confirmed', 'Partly met'
    for _part in ("partly ", "partially "):
        _WORDS.setdefault(_part + _w, (UNCLEAR, ""))
        if _w in TELLING:
            TELLING.setdefault(_part + _w, (UNCLEAR, ""))
_TABLES: Dict[str, Dict[str, Meaning]] = {
    kind: {w: m for w, m in {**_WORDS, **({w: ("untestable", "") for w in UNTESTABLE} if kind != "result" else {}), **own}.items() if m != ("", "")}
    for kind, own in _IN_COLUMN.items()}
_NUMBER_SIGN = re.compile(r"\s*no\. ?(?:of\b|[0-9])", re.I)        # 'No. of broken parts: 2'
#: the whole answer to a plain prediction
YES_NO = frozenset(("yes", "no", "true", "false", "came true", "resolved yes", "resolved no"))
#: what stands between two entries of one result cell
_ENTRIES = re.compile(r"([;\n]|[.,] |<br ?/?>)")


@dataclass(frozen=True)
class Reading:
    outcome: str = ""     # for / against / unclear / unsaid / none / untestable, or "" when no word was known
    holding: str = ""     # held / changed / gone / ""
    rest: str = ""        # the free text after the word
    word: str = ""        # the word as written
    loose: bool = False   # the word runs on into a sentence: 'Failed in 3 of 5 clinics'
    several: bool = False # more than one entry follows the word: 'failed: 41 of 100 (Aug); 78 of 100 (Nov)'
    mixed: bool = False   # the entries of the cell begin with different verdicts
    unsure: str = ""      # a later entry of a status that may be a failure: 'failed pilot'


def verdict_at_start(text: str, extra: Mapping[str, Meaning], loose: bool = True) -> Tuple[str, str]:
    """(outcome, word) of the verdict at the start of an entry that nobody asked for one; ("", "") without one.

    `loose`: a word that runs on into a figure or 'in', 'by', 'after' ... counts too; 'Failed launch' names a thing.
    """
    r = read_word(text, extra, "result")
    word = norm_label(r.word)
    return (r.outcome, word) if r.outcome in FIRM and (loose or not r.loose) and (word in TELLING or word in extra) else ("", "")


def _runs_on(text: str, table: Mapping[str, Meaning], extra: Mapping[str, Meaning], telling: bool) -> int:
    """How many words at the start of a text are a known word that runs on into a figure or 'in', 'by', 'after' ...; 0 for none."""
    toks = norm_label(text[:200]).split()
    for n in range(min(3, len(toks) - 1), 0, -1):
        head = " ".join(toks[:n])
        if head in table and (not telling or head in TELLING or head in extra) and (toks[n] in _AFTER or toks[n][0].isdigit()):
            return n
    return 0


def read_word(cell: str, extra: Mapping[str, Meaning], kind: str = "status") -> Reading:
    """Read the word at the start of a cell; the rest of the cell is kept as text.

    `kind` is "result", "status" or one of the ways to read yes and no in columns.yes_means(). The word is the whole
    cell or stands before a separator ('Failed: 9 percent'). One that runs on ('Confirmed by survey') is marked as `loose`.
    """
    text = cell.strip()
    status = kind != "result"
    if text.endswith("?") or (status and any(unicodedata.category(ch) == "Cf" for ch in text)):
        return Reading(rest=text)                    # 'Confirmed?' is no verdict, nor is a word with an invisible character
    table: Mapping[str, Meaning] = {**_TABLES[kind], **extra} if extra else _TABLES[kind]
    lead, tail = split_lead(text)
    for said, rest in ((text, ""), (lead, tail)):
        if norm_label(said) in table and not _NUMBER_SIGN.match(text):
            return _and_later(Reading(*table[norm_label(said)], rest, said), rest, table, extra, status)
    n = _runs_on(text, table, extra, not status)
    if not n:
        return Reading(rest=text)
    head = " ".join(norm_label(text[:200]).split()[:n])
    return _and_later(Reading(*table[head], text, " ".join(text.split()[:n]), True), tail, table, extra, status)


def _and_later(r: Reading, tail: str, table: Mapping[str, Meaning], extra: Mapping[str, Meaning], status: bool) -> Reading:
    """The reading of a cell whose first word is `r`, with what the entries behind that word begin with.

    After a word that is no verdict, a verdict decides: 'Closed - confirmed', 'in progress (Aug); failed: 41 of 100 (Nov)'.
    A claim that was given up stays so. 'Yes' or 'passed' counts only directly after a word such as 'closed'. A word that
    runs on into a sentence counts only against the claim, and in a result with a verdict not after a comma: 'confirmed: 71
    came, failed on 2'.
    """
    parts = _ENTRIES.split(tail)
    entries = [(e, status or n == 0 or parts[2 * n - 1] != ", " or r.outcome not in FIRM) for n, e in enumerate(parts[::2]) if e.strip()]
    unsure = ""
    found: List[Tuple[Meaning, str, str, bool]] = []                # (meaning, word, the rest of its entry, does it run on?)
    for n, (entry, may_run_on) in enumerate(entries):
        word, more = split_lead(entry)
        k = norm_label(word)
        meaning = table.get(k, ("", ""))
        if meaning[0] in FIRM and (k in TELLING or k in extra or (n == 0 and r.outcome == UNSAID)):
            found.append((meaning, word, more, False))
            continue
        run = _runs_on(entry, table, extra, True) if may_run_on else 0
        k = " ".join(norm_label(entry[:200]).split()[:run])
        if k and k != "missed" and table[k][0] in (AGAINST, UNCLEAR):          # 'in use; missed 2 meetings' is no verdict
            found.append((table[k], k, entry.strip(), True))
        elif status and not _PLAIN_FAILURE.isdisjoint(norm_label(entry[:200]).split()[:1]):
            unsure = unsure or entry.strip()
    several, said = len(entries) > 1, {m[0] for m, _, _, _ in found}
    if r.outcome in FIRM:
        return replace(r, several=several, mixed=bool(said - {r.outcome}) and not (status and r.outcome == AGAINST))
    if not found or r.outcome not in (NONE, UNSAID) or (r.outcome == NONE and r.holding == GONE):
        return replace(r, several=several, unsure="" if r.holding == GONE or r.outcome not in (NONE, UNSAID) else unsure)
    meaning, word, more, runs_on = next(f for want in FIRM for f in found if f[0][0] == want)
    first = split_lead(entries[0][0])[0] == word
    rest = "; ".join(filter(None, [more] + [e.strip() for e, _ in entries[1:]])) if first else tail
    return Reading(meaning[0], r.holding or meaning[1], rest, word, r.loose or runs_on, several, len(said) > 1)


#: words that only say what it was that failed: 'Test failed', 'The pilot has failed'
_THE_TEST = frozenset("the this our a first second test check trial pilot experiment claim hypothesis assumption bet it has was is".split())


def tells_of_failure(text: str, extra: Mapping[str, Meaning]) -> bool:
    """Does any part of this text consist of a verdict against the claim: '2 of 100 (failed)', 'In May: failed'?"""
    return any(verdict_at_start(" ".join(w for w in part.split() if w.lower() not in _THE_TEST), extra, loose=False)[0] == AGAINST
               for part in re.split(r"[;:,.()\n]| - ", text))


def is_open(word: str, extra: Mapping[str, Meaning]) -> bool:
    """Does this status word say that the check is not finished: 'open', 'in progress'?"""
    return extra.get(norm_label(word), _WORDS.get(norm_label(word))) == (NONE, "")


def is_yes_or_no(word: str, kind: str) -> bool:
    """Is this one of the words that mean something else in a column of this kind, see columns.yes_means()?"""
    return kind not in ("status", "result") and norm_label(word) in _IN_COLUMN[kind]


def meaning_name(meaning: Meaning) -> str:
    """The name under which --word knows a meaning."""
    return next((n for n, m in MEANINGS.items() if m == meaning), " ".join(meaning).strip())


def parse_words(items: List[str]) -> Dict[str, Meaning]:
    """['Parked=open'] -> {'parked': ('none', '')}"""
    out: Dict[str, Meaning] = {}
    for item in items:
        word, eq, meaning = item.rpartition("=")
        if not eq or meaning.strip() not in MEANINGS or not norm_label(word):
            raise InputError("--word %s: write WORD=MEANING with one of these meanings: %s"
                             % (visible(item), ", ".join(MEANINGS)))
        if out.get(norm_label(word), MEANINGS[meaning.strip()]) != MEANINGS[meaning.strip()]:
            raise InputError("--word gives %r two meanings" % visible(word.strip()))
        out[norm_label(word)] = MEANINGS[meaning.strip()]
    return out


def status_words() -> List[Tuple[str, str]]:
    """The status words with a plain title for each group, for `countercheck words`."""
    return [(title, ws) for _, title, ws in _STATUS] + [("not a claim that a result could settle", ", ".join(UNTESTABLE))]


PLACEHOLDERS: FrozenSet[str] = frozenset((
    ", n a, na, none, nil, null, nothing, tbd, tbc, tba, todo, to do, to be decided, to be defined, to be confirmed, to be determined, pending, "
    "unknown, not set, not defined, not known, not yet, not yet defined, not yet assigned, not applicable, not assigned, missing, blank, empty, "
    "none yet, no result yet, no results yet, no data yet, not available, not yet available, awaiting result, awaiting results, awaiting data"
).split(", "))
#: marks people put in an empty cell; any other symbol (a tick, a coloured dot) means something
_BLANK_MARKS = " \t\n-.?/_*\u2010\u2011\u2012\u2013\u2014\u2015\u2026\u00b7\u2022"


def is_placeholder(cell: str) -> bool:
    n = norm_label(cell)
    return n in PLACEHOLDERS if n else not seen(cell).strip(_BLANK_MARKS)


def is_status_word(cell: str) -> bool:
    return norm_label(cell) in _WORDS or norm_label(cell) in UNTESTABLE


#: words that can only say "the claim is false", never what one would see
_EMPTY_WORDS = stems(
    "if it its this that these those the a an of to and or as so then when our my your their we i you they "
    "claim claims hypothesis assumption prediction forecast bet belief idea theory statement thesis "
    "is are was were be been being am do does did will would shall should can could may might must has have had "
    "not no never nor cannot isn aren wasn weren doesn don didn won wouldn can couldn shouldn hasn haven t s re "
    "false wrong untrue incorrect invalid invalidated disproved disproven refuted falsified mistaken "
    "true right correct valid hold holds held fail fails failed failing failure work works worked working "
    "turn turns turned out prove proves proved proven show shows showed shown find found "
    "yes opposite contrary otherwise reverse happen happens happened occur occurs occurred case "
    "evidence data result results against contradict contradicts contradicted contradicting contradictory "
    "support supports supported something anything someone somebody anyone anybody us for know reject rejected")


def says_nothing(cell: str) -> bool:
    """True when every word only repeats that the claim would be false ('if we are wrong')."""
    return stems(cell) <= _EMPTY_WORDS


def adds_nothing(cell: str, claim: str) -> bool:
    """True when the cell is the claim with a 'not' in it: no word of its own, and no figure
    in the claim that would make the negation precise."""
    own = stems(cell) - _EMPTY_WORDS
    if not own or re.search(r"[0-9]", claim):
        return False
    return own <= stems(claim)


# --- phrases often offered as a result that are no check of the claim; only ever a note for a person to read ---
STAND_INS: Dict[str, str] = {
    "silence": "no complaints, zero complaints, nobody complained, nobody has complained, no one complained, no objections, nobody objected, no concerns, "
               "no pushback, no news, no issues reported, no problems reported, nothing reported, nothing heard, heard nothing, silence from",
    "approval": "signed off, sign off, approved by, endorsed by, accepted by, everyone agreed, everyone agrees, everybody agreed, team agrees, "
                "team agreed, team likes, board agreed, management agreed, team opinion, team consensus, generally accepted, widely accepted",
    "payment or popularity": "downloads, followers, customers paid, users paid, customers bought, people bought, sells well, sold well, "
                             "bestseller, best seller, best selling, widely used, went viral, won funding, secured funding, won an award, funded by",
    "your own reasoning": "consistent with our, in line with our, fits our, matches our, makes sense, common sense, stands to reason, self evident, "
                          "obvious, obviously, by definition, gut feeling, we believe, we think, follows from our, own judgement, own judgment"}
_PHRASES = re.compile(r"\b(?:%s)\b" % "|".join("(%s)" % words.replace(", ", "|") for words in STAND_INS.values()))
_LOOKED = re.compile(r"\b(?:asked|surveyed|interviewed|measured|counted|tested|timed)\b")


def stand_in(result: str) -> Optional[Tuple[str, str]]:
    """(kind, the words seen), or None. Beside a word for having asked or measured the phrase is only part of the account."""
    said = norm_label(result)
    m = _PHRASES.search(said)
    return (list(STAND_INS)[(m.lastindex or 1) - 1], m.group(0)) if m and not _LOOKED.search(said) else None
