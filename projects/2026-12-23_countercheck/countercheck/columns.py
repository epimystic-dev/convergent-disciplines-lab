"""Which column or field means what.

People name the columns of such a list in many ways. A few names are known as they stand (`ROLES`). Any
other name is recognised by the part of it that belongs to exactly one role (`PARTS`): 'Latest test result' is
a result. A name with the parts of two roles, or two such columns for one verdict, has to be settled with `--map`.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Callable, Dict, FrozenSet, List, Mapping, Sequence, Tuple

from .lexicon import AGAINST, FOR, VERDICTS
from .text import InputError, norm_label, seen, split_lead, visible

_ONE = ("claim", "hypothesis", "assumption", "prediction", "forecast", "belief", "bet")
#: a heading or label made of these words announces a list of claims: 'Our key assumptions', 'Assumption log'
PLURALS = frozenset(("claims", "hypotheses", "assumptions", "predictions", "forecasts", "beliefs", "bets"))
_CLAIM_WORDS = PLURALS.union(_ONE)


def _lists(texts: Dict[str, str]) -> Dict[str, Tuple[str, ...]]:
    return {role: tuple(text.split(", ")) for role, text in texts.items()}


#: names that are known as they stand
ROLES = _lists({
    "claim": "thesis, conjecture, proposition, we believe, we believe that, what we believe, what we assume, we assume, we assume that",
    "against": "against",
    "pass": "target",
    "how": "how, how tested, test, experiment, to verify that we will, metric, success metric, primary metric, measure, and measure, indicators",
    "by": "by, by when, due by, date due, check by, test by, validate by, decide by, resolve by, resolves, resolves on, resolution date, "
          "target resolution date, target date, end, end date, planned end, ends, ends on, expiry date, review date, review by, time horizon, "
          "horizon, forecast window to, window to",
    "next": "next review date, next update due, next review update due on",
    "written": "date raised, date added, date logged, date identified, date opened, date written, created at, entered at, stated on",
    "checked": "check date, test date, date of last review, date of last review update, completion date, date of closure, result date, "
               "date of result",
    "status": "state, current state, disposition, validated, confirmed, verified, supported, passed, met, proven, came true, held up, as expected, true, holds, works, worked, successful, succeeded, result status, "
              "failed, refuted, falsified, disproved, rejected, invalidated, still valid, valid, still true, still holds, pass fail, passed failed, pass or fail",
    "result": "actual, what came back, what happened, what we found, observation, observations, observed, data, evidence, closure notes, "
              "outcome notes, result notes, results notes, result comments, resolution, resolution notes",
    "response": "response, action, actions, action taken, actions taken, what we did, next step, next steps, follow up, implication, "
                "implications, lesson, learning, what we learned, decision notes",
    "note": "change note, changes, what changed, reason for change, revision note, amendment, amendments, status notes, status comments, status update",
    "source": "data source, evidence source, source of evidence, result source, evidence link, result link, reference, references, link, "
              "links, url, citation, citations",
    "testable": "testable, can be tested, falsifiable",
    "id": "key, no, nr, number, ref, exp",
})
ROLES["claim"] += tuple(sorted(_CLAIM_WORDS)) + tuple("%s %s" % (w, x) for w in _ONE for x in ("statement", "description", "text"))
#: verbs that make the name of a date, alone, with 'date' or with 'on': 'Raised', 'Date raised', 'Raised on'
for _role, _verbs in (("written", "raised added logged identified opened written created registered"),
                      ("checked", "checked reviewed closed resolved completed measured tested validated")):
    ROLES[_role] += tuple(name for v in _verbs.split() for name in (v, "date " + v, v + " on", "last " + v, "last %s at" % v)
                          if name not in ("validated", "closed", "resolved", "completed", "tested", "measured") + ROLES[_role])
#: parts of a name that belong to one role only
PARTS = _lists({
    "against": "falsifier, falsifiers, falsified if, falsified by, falsification, defeater, defeaters, counter condition, countercondition, counts against, "
               "count against, wrong if, are wrong, is wrong, re wrong, it s wrong, us wrong, it wrong, this wrong, that wrong, wrong when, "
               "would invalidate, would disprove, would falsify, would refute, change our mind, change our minds, change my mind, "
               "change your mind, kill criteria, kill criterion, "
               "kill condition, kill if, failure criteria, failure criterion, failure condition, fail criteria, fails if, fail if, fails when, stop if, "
               "stop criteria, abandon if, drop if, revise if, rejected if, reject if, refuted if, refuted by, invalidated if, "
               "invalid if, invalid when, invalidation criteria, disproved if, disproof, disconfirmed if, disconfirming evidence",
    "pass": "expected, we expect, desired outcome, success criteria, success criterion, success threshold, acceptance criteria, pass criteria, "
            "pass if, pass mark, validated if, validation criteria, resolution criteria, resolves yes if, right if, right when, is true if, "
            "is true when",
    "how": "method, how to, how we, validation plan, validation approach, test plan",
    "by": "due, deadline, expiry, expires",
    "next": "next check, next review, next test, revisit, retest by, re test by, check again",
    "checked": "last check, latest check, last review, last test",
    "status": "status, verdict",
    "result": "result, results, outcome, outcomes, finding, findings, conclusion",
    "response": "decision, decisions, lessons, learnings",
    "note": "note, notes, comment, comments, remark, remarks",
    "source": "source, sources",
    "id": "id",
})
#: names of the claim only when no better one is present and the other columns are those of a register, see Header
FALLBACK = ("statement", "description", "text", "shape", "position presupposed")
#: other names under which claims may stand; only a refusal mentions them
_PERHAPS = _CLAIM_WORDS.union(("what", "item", "title", "summary", "details", "entry", "idea", "name"))

#: roles that --map accepts, with the meaning shown by `countercheck words`
MEANING: Dict[str, str] = {
    "claim": "the statement itself (required)",
    "against": "what would count against it",
    "pass": "the result that would bear it out; missing that mark counts against it",
    "how": "how it will be checked",
    "by": "the date by which someone checks it",
    "next": "the date of the next check",
    "written": "the date the claim was written down",
    "checked": "the date someone last checked it",
    "status": "where it stands: open, in use, confirmed, failed, dropped ...",
    "result": "what came back",
    "response": "what was done about it",
    "note": "remarks, and why something was changed",
    "source": "where the result comes from",
    "testable": "yes or no",
    "id": "a name that stays the same between versions",
}
_FILLER = frozenset("a all an and current key main my of open our project the to test we made working".split())
_LISTS = frozenset(("list", "log", "register"))
#: due dates that people move on after each look, so that one still ahead is the next check
REVIEWS = ("review date", "review by")
#: results that may be no more than the reason for the claim
BASIS = ("evidence", "data")
#: claims that an event settles, so that 'yes' or 'no' is the whole result
PREDICTIONS = ("prediction", "predictions", "forecast", "forecasts")
FIRST_ONLY = ("testable", "id")               # a second column with the same role is not used
ONE_VOICE = ("status", "result")              # a second column might say something else about the same check
DATES = ("by", "next", "written", "checked")

_PEOPLE = frozenset("owner owners assigned assignee reporter reviewer author responsible person who lead accountable contact maker".split())
#: with one of these words in it a name is about something beside the claim and its check: 'Result owner', 'Assumption type'
_BESIDE = _PEOPLE.union("by type category kind area group confidence probability priority weight impact link url number count related linked "
                        "parent criteria criterion threshold rule unit".split())
_DAY = frozenset("date day when due deadline expiry expires".split())
#: verdicts to which 'no' only says that nobody has looked yet, and those to which 'yes' only says that the claim still stands
NOT_YET = ("validated", "confirmed", "verified")
_STANDING = ("still valid", "valid", "still true", "still holds")
#: names of a status that do not say what 'yes' would mean
_PLAIN_STATUS = ("status", "state", "current state", "disposition", "result status")
#: names of a verdict only when they are put as a question ('Pass?', 'Achieved?', 'Went wrong?') or answered with true or false:
#: 'Pass' alone may hold the mark, and 'Reached' a number of people
_ASKED = VERDICTS[FOR].union(VERDICTS[AGAINST], ("ok", "hold", "held", "hold up", "work", "win", "on target")) - {"yes", "no"}
#: names that only say that something was reached. Which mark it was, and so what 'yes' means, depends on the columns beside it.
_FIRED = frozenset("triggered tripped fired breached crossed".split())         # said of a mark against the claim
_MET = frozenset("hit met reached satisfied fulfilled observed happened occurred".split())             # said of either
_ACHIEVED = frozenset(("achieved",))                                           # said of the claim or a mark for it
#: words that only make a question of a verdict: 'Did the test pass?', 'is_failed', 'Refuted yet?'
_QUESTION = _CLAIM_WORDS.union("is are was were be been has have had did do does it they we the this that our test tests go goes went gone "
                               "turn turned out yet already so far".split())
#: what a name says about the way to answer: 'Refuted Y/N'
_CHOICE = re.compile(r" (?:y(?:es)?(?: or)? no?|true(?: or)? false)\Z")
#: a mark ('Success criteria', 'target') with one of these words says whether it was met; with one of the others it is still a mark
_REACHED = frozenset("met meet reached reach hit achieved achieve triggered satisfied fulfilled observed seen passed failed missed exceeded crossed "
                     "breached occurred happened".split())
#: what answers a question and marks nothing, in a column such as 'Success criteria?'
_ANSWERS = _REACHED.union("yes no y n true false partly partially partial".split())
#: those that answer it with something behind them too: 'No, only 41', 'Partly (41 of 100)'. 'Reached: 60 percent' may be a mark, and so may
#: 'Partial, late or lost orders above 5' and 'n: 40 per group'.
_ANSWERS_WITH_MORE = {"yes": ":;,.(-\n", "no": ":;,.(-\n", "y": ";,(-", "n": ";,(-"}
_ANSWERS_WITH_MORE.update(dict.fromkeys("true false partly partially partial met hit triggered tripped fired crossed breached".split(), ":;(-"))
_ON_A_DAY = re.compile(r"(?:hit|triggered|tripped|fired|crossed|breached) (?:in|on) (?:[0-9]{1,2} )?(?:%s)[a-z]*(?: [0-9]{1,4}){0,2}\Z" %
                       "|".join(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")))
_NUMBER_OF = re.compile(r"\s*no\. ?(?:of\b|[0-9])", re.I)             # 'No. of visits below 5'
_TICKS = tuple("\u2713\u2714\u2705\u2611\u2717\u2718\u2715\u2716\u274c\u274e\u2612\u00d7")
_STILL_A_MARK = frozenset("if when would should must could to be rate ratio".split())
_GOAL = frozenset("target targets goal goals threshold criteria criterion mark".split())
#: words of a column that says what would happen, how sure the team is or what the claim belongs to, and not how a check came out
_ASIDE = frozenset("impact consequence consequences happens risk risks mitigation contingency rationale reason reasons why confidence likelihood "
                   "category tag tags priority benefit benefits trigger triggers cost background context".split())
#: the last part of a nested field that only holds the value: {"status": {"name": "Failed"}}
_VALUE = frozenset(FALLBACK).union(("name", "value", "label", "title", "summary"))
_BY_NAME: Dict[str, str] = {name: role for known in (PARTS, ROLES) for role, names in known.items() for name in names}
_SUBJECT = re.compile(r"(?:%s) (?=.)" % "|".join(_ONE))

# "Hypothesis 3", "H1", "Assumption A-7", "Bet 2 (new)"
_NAME = r"(?:(H)|%s) ?([a-z]{0,2}-?[0-9]{1,4}[a-z]?)" % "|".join(_ONE)
_NUMBERED = re.compile(_NAME + r"(?! [0-9]{4}\b)(?:\W.{0,40})?\Z", re.I)          # 'H1 2026' is half a year
#: "H1 - Shorter forms raise completion": the label and the claim without a colon between them
NUMBERED_DASH = re.compile(r"((?:H|(?:%s) )[a-z]{0,2}-?[0-9]{1,4}[a-z]?)(?: ?[\u2013\u2014.)]| --?) +(\S)" % "|".join(_ONE), re.I)


def _bare(label: str) -> str:
    """The name without what stands in brackets and without the choice of answers: 'Refuted (Y/N)' -> 'refuted'."""
    return _CHOICE.sub("", norm_label(re.sub(r"\([^()]*\)", " ", label)))


def exact_role(label: str) -> str:
    """The role of a name that is known as it stands, or "". '#' is a number column."""
    n = norm_label(label) or ("no" if label.strip() == "#" else "")
    bare = _bare(label)                                             # 'Due (month)'
    asked = _question(bare)
    question = "?" in label or bool(_CHOICE.search(n)) or not _QUESTION.isdisjoint(n.split()[:1])
    if question and asked in _FIRED | _MET:                         # 'Observed' may be a result, 'Observed?' is a verdict
        return "status"
    for name in (n, bare, _SUBJECT.sub("", bare, count=1)):         # 'Assumption status'
        if name in _BY_NAME:
            return _BY_NAME[name]
    return "status" if asked in ROLES["status"] or (asked in _ASKED and question) else ""


def _question(name: str) -> str:
    """'did the test pass' -> 'pass'"""
    return " ".join(w for w in name.split() if w not in _QUESTION)


@lru_cache(maxsize=4096)
def _mark(label: str) -> Tuple[str, str]:
    """(what the mark in this name would show, the role of the column): 'Kill criteria' -> ('against', 'against'),
    'Kill criteria hit?' -> ('against', 'status'), 'Outcome vs. expected' -> ('pass', 'result'). ("", "") without a mark."""
    name = norm_label(label)
    said = frozenset(name.split())
    found = [(r, p) for r in ("against", "pass") for p in PARTS[r] if " %s " % p in " %s " % name]
    kind, part = found[0] if found else ("against" if "kill" in said else "pass", "") if said & _GOAL and said & _REACHED else ("", "")
    if not kind or said & _PEOPLE or (kind == "against" and said & _ASIDE):          # 'Impact if it is wrong'
        return "", ""
    rest = said - frozenset(part.split())
    if said & _STILL_A_MARK:
        return (kind, kind) if part else ("", "")
    if rest & _REACHED:
        return kind, "" if said & _DAY or name.endswith((" by", " on", " at")) else "status"
    if rest & {"vs", "versus", "actual"}:
        return kind, "result"
    if rest & {"status", "verdict"}:
        return kind, "status"
    if rest.intersection(PARTS["result"]) and part not in ("expected", "we expect"):
        return kind, "result"
    return kind, kind


def _by_parts(label: str) -> List[str]:
    name = norm_label(re.sub(r"\([^()]*\)", " ", label))
    said = frozenset(name.split())
    kind, role = _mark(label)
    if kind:                                                        # 'How we will know that we are wrong', 'Expected result'
        return [role] if role else []
    roles = [r for r, parts in PARTS.items() if any(" %s " % p in " %s " % name for p in parts)]
    if said & _BESIDE or not {"against", "pass"}.isdisjoint(roles):
        return []
    if said & _DAY or name.endswith((" on", " at")):                # 'Next review due'; but 'Decision date' is no decision
        return roles[-1:] if set(roles) <= set(DATES) else []
    if len(roles) > 1:
        roles = [r for r in roles if r not in DATES]                # 'Last check result'
    return roles or (["claim"] if name.split()[-1:] and name.split()[-1] in _CLAIM_WORDS else [])


@lru_cache(maxsize=4096)
def roles_of(label: str) -> Tuple[List[str], bool]:
    """(the roles this name can have, is the name known as it stands?). More than one role means that they compete.

    'result.summary', a field inside an object, has the role of its last part, or else that of the object.
    """
    if len(label) >= 200:                                           # a text and no name
        return [], True
    if _mark(label)[1] in ("status", "result"):                     # also {"kill_criteria": {"met": true}}
        return [_mark(label)[1]], True
    exact = exact_role(label)
    if exact:
        return [exact], True
    above, dot, last = label.rpartition(".")
    if not re.search(r"[^\W_]\.[^\W_]", label[max(0, len(above) - 1):]) or not above:       # but not 'No. of users'
        return _by_parts(label), False
    over = roles_of(above)[0]
    own, sure = roles_of(last)
    if frozenset(norm_label(above).split()) & _PEOPLE:              # {"owner": {"status": "active"}}
        return [], False
    if not over or over == ["claim"]:
        return (own, sure) if own or norm_label(last) not in _VALUE else (over, True)
    said = frozenset(norm_label(last).split())
    if said & _DAY or said <= {"on", "at", "time"}:
        return ([over[0]] if over[0] in DATES else ["checked"] if "result" in over else []), True
    if own and own[0] not in ("id", "by") and (own, over) != (["note"], ["result"]):
        return own, sure
    if own == ["id"] or said & _BESIDE or (over == ["status"] and not said & _VALUE):
        return [], False
    return over, True


def _reached_mark(name: str, beside: FrozenSet[str]) -> str:
    """'Hit?', 'Triggered?': "against" or "pass", the mark that was reached, "ask" if both are possible, "" for other names.

    `beside` has "against" and "pass" for the marks that the list has, and "forecast" if its claims come true or not.
    """
    word = " ".join(w for w in name.split() if w != "not")
    marks = beside & {"against", "pass"}
    if word in _FIRED:
        return "against" if "against" in marks else "ask"
    if word in _ACHIEVED:
        return "ask" if marks == {"against"} else "pass"
    if word not in _MET:
        return ""
    if "against" not in marks:
        return "pass"
    return "ask" if len(marks) > 1 or "forecast" in beside else "against"      # 'Prediction, Wrong if, Hit?'


@lru_cache(maxsize=4096)
def yes_means(label: str, beside: FrozenSet[str] = frozenset()) -> str:
    """How 'yes' and 'no' are read in a column for a verdict, one of the keys of lexicon._IN_COLUMN.

    "status" stands for a name such as 'Status', where 'yes' is good news as anywhere else, and "unasked" for one that
    could be a question of either kind: 'Broken?', made a status with --map, or 'Hit?' beside two marks, see `_reached_mark`.
    """
    kind, _ = _mark(label)
    said = norm_label(label).split()
    if kind == "against":
        return "no-is-failed" if "not" in said else "yes-is-failed"
    if kind:
        return "yes-is-failed" if {"not", "missed", "failed"}.intersection(said) else "yes-is-good"
    bare = _bare(re.sub(r"\([^()]*\)", " ", label).rpartition(".")[2])
    name = _question(_SUBJECT.sub("", bare, count=1))
    last = name.split()[-1:]
    mark = _reached_mark(name, beside)
    if mark == "ask":
        return "unasked"
    if mark == "against":
        return "no-is-failed" if "not" in name.split() else "yes-is-failed"
    if mark:
        return "yes-is-failed" if "not" in name.split() else "yes-is-good"
    if name in NOT_YET:
        return "no-verdict-in-no"
    if name in _STANDING:
        return "yes-is-held"
    if name in ("pass fail", "passed failed", "pass or fail"):
        return "yes-is-good"
    if name in VERDICTS[AGAINST] or (last and last[0] in VERDICTS[AGAINST] and "not" not in name.split()):
        return "yes-is-failed"
    if "not" not in name.split() and (name in _ASKED or last and last[0] in VERDICTS[FOR] or name in ROLES["status"] and name not in _PLAIN_STATUS):
        return "yes-is-good"
    return "status" if {"status", "result"}.intersection(roles_of(label)[0]) else "unasked"


def is_answer(cell: str) -> bool:
    """Does this cell of a mark column only say yes, no or 'triggered', perhaps with a figure or a day? Then it is no mark."""
    def without_not(text: str) -> str:
        return re.sub(r"\A(?:not|partly|partially) ", "", norm_label(text))

    n = without_not(cell)
    if n in _ANSWERS or _ON_A_DAY.match(n):
        return True
    if not n:
        return seen(cell).strip()[:1] in _TICKS
    lead = split_lead(cell)[0]
    behind = cell.strip()[len(lead):].lstrip(" ")[:1].replace("\u2013", "-").replace("\u2014", "-")
    return bool(behind) and behind in _ANSWERS_WITH_MORE.get(without_not(lead), "") and not _NUMBER_OF.match(cell)


def asks_for_a_verdict(name: str) -> bool:
    """Is 'no' or 'false' under this name a verdict? 'pilot_passed' and 'Achieved' are no columns that are read, but ask for one."""
    return exact_role(name + "?") in ("status", "result") or norm_label(name).split()[-1:] in (["passed"], ["failed"])


def is_aside(label: str) -> bool:
    return bool(_ASIDE.intersection(norm_label(label).split()))


def announces_claims(name: str) -> bool:
    """Does this heading or label say that a list of claims follows? A number or a year in it does not matter."""
    rest = frozenset(w for w in norm_label(name).split() if w.isalpha()) - _FILLER
    kinds = rest - _LISTS
    return bool(kinds) and (kinds <= PLURALS or (kinds != rest and kinds <= _CLAIM_WORDS))


def mentions_claims(name: str) -> bool:
    return bool(PLURALS.intersection(norm_label(name).split()))


def mentions_a_claim(name: str) -> bool:
    """'claim_id', 'Assumption no'"""
    return bool(_CLAIM_WORDS.intersection(norm_label(name).split()))


def names_a_claim(value: str) -> bool:
    """Is this the kind of a row that holds a claim: 'Assumption', 'Key assumption'?"""
    return bool(_CLAIM_WORDS.intersection(norm_label(value).split()[-1:]))


def numbered_claim(label: str) -> str:
    """'H1' -> 'H1', 'Hypothesis 3 (new)' -> '3', 'Assumption A-7' -> 'A-7'; "" for anything else."""
    m = _NUMBERED.match(" ".join(label.split()))
    return (m.group(1) or "") + m.group(2) if m else ""


def names_a_day(label: str) -> bool:
    return bool(_DAY.intersection(norm_label(label).split()))


def names_people(label: str) -> bool:
    """--where does not select by such a column, so that nobody's failures can be counted with it."""
    said = norm_label(label).split()
    return bool(_PEOPLE.intersection(said)) or said[-1:] == ["by"] or said == ["name"]


def may_hold_claims(labels: Sequence[str]) -> List[str]:
    """Columns that could hold the claims although their names do not say so clearly enough."""
    return [x for x in labels if norm_label(x) in FALLBACK] or [x for x in labels if _PERHAPS.intersection(norm_label(x).split()[:1])]


def map_option(role: str, label: str) -> str:
    return '--map "%s=%s"' % (role, visible(label.strip()))


class Header:
    """The columns of one table, each with at most one role."""

    def __init__(self, labels: Sequence[str], overrides: Mapping[str, str]):
        """An override for a column that is not here is left alone: of two versions only one may have the new name."""
        self.labels = [x.strip() for x in labels]
        chosen = {norm_label(col): role for col, role in overrides.items()}
        self.roles: Dict[int, str] = {}
        self.unsettled = ""                                         # what has to be said with --map before anything is read
        named, known, guessed = [], [], []
        for i, label in enumerate(self.labels):
            if norm_label(label) in chosen:
                self.roles[i] = chosen[norm_label(label)]
                named.append(i)
                continue
            roles, exact = roles_of(label)
            if len(roles) == 1:
                self.roles[i] = roles[0]
                (known if exact else guessed).append(i)
            elif roles:
                self._unsettle("the column %r could hold the %s; say which with %s" % (
                    visible(label), " or the ".join(roles), " or ".join(map_option(r, label) for r in roles)))
        self.sure = 2 * len(named) + len(known)                     # enough to know a header below other rows?

        def having(role: str, among: Sequence[int]) -> List[int]:
            return [i for i in among if self.roles.get(i) == role]

        for better, others in ((named, known + guessed), (known, guessed)):
            for i in having("claim", others) if having("claim", better) else ():
                del self.roles[i]
        others_here = set(self.roles.values()) - {"claim", "id", "note", "source"}
        if not self.has_claims and (others_here & {"against", "pass", "testable"} or len(others_here) > 1):
            self.roles.update({i: "claim" for i, x in enumerate(self.labels) if i not in self.roles and norm_label(x) in FALLBACK})
        claims = [self.labels[i] for i, r in self.roles.items() if r == "claim"]
        if len(claims) > 1:
            self.unsettled = "several columns could hold the claims (%s); choose one with %s" % (
                ", ".join(repr(visible(x)) for x in claims), " or ".join(map_option("claim", x) for x in claims))
        for role in ONE_VOICE:
            if having(role, named):
                for i in having(role, guessed):
                    del self.roles[i]
            both = having(role, known + guessed)
            if len(both) > 1 and having(role, guessed):
                names = [self.labels[i] for i in both]
                self._unsettle("%d columns could hold the %s (%s); if all of them do, add %s; for one that is only a remark write note instead of %s" % (
                    len(both), role, ", ".join(repr(visible(x)) for x in names), " ".join(map_option(role, x) for x in names), role))
        for role in FIRST_ONLY:
            for i in having(role, named + known + guessed)[1:]:
                del self.roles[i]

    def _unsettle(self, message: str) -> None:
        self.unsettled = self.unsettled or message

    def drop_answers(self, cells: Mapping[int, Sequence[str]]) -> List[str]:
        """A column that holds nothing but yes and no is no mark column. `cells`: the filled cells of each column.
        Returns the names of the columns that lose their role."""
        lost = [i for i, role in self.roles.items() if role in ("against", "pass") and cells.get(i) and all(map(is_answer, cells[i]))]
        for i in lost:
            del self.roles[i]
        return [self.labels[i] for i in lost]

    def drop_places(self, cells: Mapping[int, Sequence[str]], known: Callable[[str], bool]) -> None:
        """Beside a column for the status, a 'State' without any word for one is a part of a country."""
        for i in [i for i, role in self.roles.items() if role == "status" and norm_label(self.labels[i]) == "state"]:
            if list(self.roles.values()).count("status") > 1 and not any(map(known, cells.get(i, ()))):
                del self.roles[i]

    @property
    def has_claims(self) -> bool:
        return "claim" in self.roles.values()

    @property
    def unused(self) -> List[int]:
        return [i for i in range(len(self.labels)) if i not in self.roles]


def parse_overrides(items: Sequence[str]) -> Dict[str, str]:
    """['claim=Belief statement'] -> {'Belief statement': 'claim'}"""
    out: Dict[str, str] = {}
    for item in items:
        role, eq, col = item.partition("=")
        role = role.strip()
        if not eq or role not in MEANING or not norm_label(col):
            raise InputError("--map %s: write ROLE=COLUMN with one of these roles: %s" % (visible(item), ", ".join(MEANING)))
        if norm_label(col) in [norm_label(c) for c in out]:
            raise InputError("--map names the column %r twice" % visible(col))
        out[col.strip()] = role
    return out
