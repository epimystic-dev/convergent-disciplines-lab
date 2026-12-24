"""The rules. Each one is decided by the register alone; none judges whether a claim is true or what a text means.

A rule returns hits. When the whole table lacks a column, its hits carry the sentence that says so, and
`scan` reports them once for the table. `to_read` lists the texts and changes that only a person can judge.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import lexicon as lx
from .claims import Claim, origins, place
from .columns import MEANING
from .compare import respelled
from .dates import AMBIGUOUS, UNREADABLE, When
from .findings import Severity
from .text import clip, norm_label, norm_text, visible

WRITE_A_DATE = "Write YYYY-MM-DD, a month (2026-09) or a quarter (2026-Q3)."


@dataclass(frozen=True)
class Hit:
    claim: Optional[Claim]
    message: str
    hint: str = ""
    once: str = ""         # said once instead when several claims of a table have it; '%d' is their number
    once_hint: str = ""
    role: str = ""         # what a column that the table seems to lack would hold
    severity: str = ""     # if it is not that of the rule


@dataclass(frozen=True)
class Context:
    today: Optional[date] = None
    pairs: Tuple[Tuple[Claim, Claim], ...] = ()   # (earlier, new)
    vanished: Tuple[Tuple[Claim, str], ...] = ()  # (claim of the earlier version with no partner, new text that mentions it)


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    summary: str
    description: str
    check: Callable[[List[Claim], Context], List[Hit]]


def _lacking(c: Claim, roles: Tuple[str, ...], message: str) -> str:
    """The message, if the claim's table has no column for any of these roles."""
    return "" if any(r in c.columns for r in roles) else message


def _q(text: str, limit: int = 70) -> str:
    return '"%s"' % visible(clip(text, limit))


def _day(w: Optional[When]) -> str:
    return visible(clip(w.raw, 24)) if w is not None else ""


def _open_to_test(c: Claim) -> bool:
    """Still held or undecided, and not labelled as something no result could settle."""
    return not c.untestable and not c.gone and c.outcome != lx.AGAINST


def _each(judge: Callable[[Claim, Context], Optional[Hit]]) -> Callable[[List[Claim], Context], List[Hit]]:
    """A rule that looks at one claim at a time."""
    return lambda claims, ctx: [h for h in (judge(c, ctx) for c in claims) if h]


# --- before the check -----------------------------------------------------------------------------
@_each
def _no_counter(c: Claim, ctx: Context) -> Optional[Hit]:
    given = [t for t in (c.against, c.passmark) if not lx.is_placeholder(t)]
    if not _open_to_test(c) or any(not lx.says_nothing(t) for t in given):
        return None
    if given:
        return Hit(c, "%s names nothing anyone could look for" % _q(given[0]), "Say what you would see if the claim were wrong.")
    once = _lacking(c, ("against", "pass"), "no column says what would count against a claim (%d claims)")
    if once and "how" in c.columns:
        once += "; %r says how a claim is checked, not which result would count against it" % visible(c.columns["how"][0])
    if not lx.is_placeholder(c.how):
        return Hit(c, "says how it will be checked (%s) but not which result would count against it" % _q(c.how, 50),
                   "Add the result that would make you change or drop the claim.", once, role="against")
    return Hit(c, "nothing says what would count against this claim",
               "Add the result that would make you change or drop it, or mark it untestable.", once, role="against")


@_each
def _only_negated(c: Claim, ctx: Context) -> Optional[Hit]:
    if not _open_to_test(c) or lx.is_placeholder(c.against) or not lx.is_placeholder(c.passmark) or lx.says_nothing(c.against) \
            or not lx.adds_nothing(c.against, c.text):
        return None
    return Hit(c, "%s only repeats the claim with a 'not' in it" % _q(c.against),
               "Fine for a plain event that happens or does not. Otherwise say what you would see instead.")


def _undated(c: Claim) -> bool:
    """Nothing has come back and there is no date at all. A source alone does not say that anybody looked."""
    return _open_to_test(c) and not c.came_back and not c.by and not c.next


@_each
def _no_date(c: Claim, ctx: Context) -> Optional[Hit]:
    given = {w.problem: w for r, w in reversed(c.dates) if r in ("by", "next")}
    if not _undated(c) or AMBIGUOUS in given:             # the latter is reported once for the whole input, see scan
        return None
    if UNREADABLE in given:
        return Hit(c, "%s is not a date, so nobody can tell when the check is late" % _q(given[UNREADABLE].raw, 40), WRITE_A_DATE)
    if c.last_check(ctx.today) is not None:
        return Hit(c, "last checked on %s with nothing decided, and no date says when the next check is due" % _day(c.last_check(ctx.today)),
                   "Give a date for the next check, or write down what came back.")
    return Hit(c, "no check is on record and no date says when one is due", "Give a date by which somebody checks, even a distant one.",
               _lacking(c, ("by", "next"), "no column gives a date to check by (%d claims with no check on record)"), role="by")


# --- the check --------------------------------------------------------------------------------------
def _overdue(claims: List[Claim], ctx: Context) -> List[Hit]:
    out = []
    waiting = 0
    for c in claims:
        w = c.overdue_since(ctx.today)
        waiting += ctx.today is None and not c.gone and not c.untestable and bool(c.due(None))
        if ctx.today and w and w.hi:
            seen = c.last_check(ctx.today)
            found = "the last one on record is of %s" % _day(seen) if seen else \
                "the result on record has no date" if c.came_back else \
                "what is on record is marked as unfinished" if c.to_quote else "none is on record"
            out.append(Hit(c, "a check was due by %s, %d day(s) ago, and %s" % (_day(w), (ctx.today - w.hi).days, found),
                           "Check and write down what came back, or give a new date and say why."
                           + (" If the claim was given up, make %r its status." % ("rejected" if c.outcome == lx.AGAINST else "dropped") if c.answered else "")))
    if waiting:
        out.append(Hit(None, "%d claim(s) have a date to be checked by; without --today nobody can tell which are overdue" % waiting,
                       "Run again with --today YYYY-MM-DD."))
    return out


@_each
def _not_joined(c: Claim, ctx: Context) -> Optional[Hit]:
    if c.untestable or not c.came_back:
        return None
    if c.clash and not (c.clash_good and c.outcome == lx.AGAINST):       # that case is CTR-009
        return Hit(c, "the entries disagree: %s" % visible(c.clash), "Correct the one that is wrong.")
    if c.outcome in (lx.FOR, lx.AGAINST) and not c.result and not c.sources:
        return Hit(c, "marked %s, but nothing says what came back" % _q(c.verdict_word, 30),
                   "Add the result in a few words, or where it can be found.",
                   _lacking(c, ("result", "source"), "no column says what came back (%d claims carry a verdict)"), role="result")
    if c.outcome in (lx.UNSAID, lx.NONE) and not c.to_quote:             # else it is shown for a person to read
        return Hit(c, "%s is on record, but not whether it counts for or against the claim" % _q(c.said.get("result") or c.result or c.verdict_word, 50),
                   "Start the entry with 'confirmed:', 'failed:' or 'unclear:', or make that word the status.",
                   _lacking(c, ("status",), "no column says which way a result counts (%d results)"), role="status")
    return None


@_each
def _stand_in(c: Claim, ctx: Context) -> Optional[Hit]:
    judged = c.outcome == lx.FOR and not c.untestable
    got = lx.stand_in(" ; ".join([c.result] + [s.ref for s in c.sources])) if judged else None
    if not got:
        return None
    return Hit(c, "the result on record is %s (%s), which may be no check of the claim" % (got[0], _q(got[1], 40)),
               "Say who checked, what they looked at and what they saw.")


@_each
def _one_origin(c: Claim, ctx: Context) -> Optional[Hit]:
    roots = origins(c.sources)
    if len(c.sources) < 2 or len(roots) > 1:
        return None
    return Hit(c, "%d sources are listed and all go back to one (%s)" % (len(c.sources), _q(roots[0], 50)),
               "Count it as one source, or add one that looked for itself.")


@_each
def _after_the_fact(c: Claim, ctx: Context) -> Optional[Hit]:
    seen = c.last_check(ctx.today)
    first = min(c.written, key=lambda w: w.lo, default=None)
    if not c.came_back or not seen or not first or first.lo <= seen.hi:
        return None
    return Hit(c, "written down on %s, after its check of %s" % (_day(first), _day(seen)),
               "If the claim is older than its entry, say where it was first written.")


# --- after the check --------------------------------------------------------------------------------
@_each
def _still_held(c: Claim, ctx: Context) -> Optional[Hit]:
    if c.outcome != lx.AGAINST or c.untestable:
        return None
    if c.answered:
        return None                                            # a person has to read it, see to_read
    if c.clash_good:
        return Hit(c, "the result came out against this claim and the claim is also marked as good: %s" % visible(c.clash),
                   "Correct the entry that is wrong, or say in a note how both can be right.")
    if c.holding != lx.HELD:
        return None
    return Hit(c, "the result came out against this claim and the claim is still held; no reason is given%s"
               % ("" if c.checks_again(ctx.today) else " and no later check is planned"),
               "Drop or change the claim, or say why this result does not settle it and when it is checked again.")


@_each
def _no_response(c: Claim, ctx: Context) -> Optional[Hit]:
    if c.untestable or c.outcome not in (lx.AGAINST, lx.UNCLEAR) or c.clash or c.holding or c.answered or c.checks_again(ctx.today):
        return None
    return Hit(c, "the check %s, and nothing says what was done about it" % ("came out against this claim" if c.outcome == lx.AGAINST else "came back unclear"),
               "Say whether the claim was dropped, changed or kept, and why.",
               _lacking(c, ("response", "note"), "no column says what was done after a check (%d claims failed or came back unclear)"),
               role="response")


@_each
def _label_and_verdict(c: Claim, ctx: Context) -> Optional[Hit]:
    if not c.untestable or c.outcome not in (lx.FOR, lx.AGAINST):
        return None
    return Hit(c, "labelled untestable and also marked %s" % _q(c.verdict_word, 30),
               "Take the verdict away, or write the part that was tested as a claim of its own.")


# --- two versions ------------------------------------------------------------------------------------
#: what the terms are called, the attribute of a claim, the role of the column
_TERMS = (("claim", "text", "claim"), ("entry on what counts against it", "against", "against"),
          ("pass mark", "passmark", "pass"))


#: a word or figure, or a sign that stands for one, without the punctuation around it
_PIECE = re.compile(r"[<>]=?|[+-]?[0-9]+(?:[.,:/-][0-9]+)*|[^\W_]+|[^\w\s\x00-\x7f]")


def _texts(c: Claim) -> "Counter[str]":
    """The words and figures beside a claim, each entry once. A verdict word in a result is left out: alone it is no new result."""
    said = Counter(p for p in _PIECE.findall(norm_text(c.result)) if p not in lx.VERDICT_PARTS)
    for text in {norm_text(c.decision), norm_text(c.note)}:
        if text != norm_text(c.result):                        # a note can be taken for the result, see claims.build
            said.update(_PIECE.findall(text))
    return said


def fresh(old: Claim, new: Claim) -> bool:
    """Is there new text beside the claim: a word or figure under decision, note or result that none of them had before?"""
    return bool(_texts(new) - _texts(old))


def _looked_again(old: Claim, new: Claim, today: Optional[date]) -> List[str]:
    """What shows that somebody looked again after a failure, without a word about it: a later day of the check, or another source.

    A failed check that was taken out of the list of checks is not made up for by a later one.
    """
    if not set(old.history.shown) <= set(new.history.shown):
        return []
    was, now = old.last_check(today), new.last_check(today)
    known = {place(s.ref) for s in old.sources}
    other = [s.ref for s in new.sources if place(s.ref) not in known]
    return ([_was("last check", _day(was), _day(now))] if now and (not was or now.lo > was.hi) else []) \
        + ([_was("source", "; ".join(s.ref for s in old.sources), "; ".join(other))] if other else [])       # type: ignore[operator]


def _changed(old: Claim, new: Claim) -> List[Tuple[str, str, str, str]]:
    """(what it is called, role, was, is) for each of the terms that differ in more than a typing error."""
    return [(name, role, getattr(old, attr), getattr(new, attr)) for name, attr, role in _TERMS
            if respelled(getattr(old, attr), getattr(new, attr)) is None]


def _said_so(old: Claim, new: Claim) -> bool:
    """Does the status say, and did not say before, that the claim was reworded?"""
    return new.holding == lx.CHANGED != old.holding


def _was(name: str, was: str, now: str) -> str:
    return "the %s was %s and is now %s" % (name, _q(was, 60) if was else "blank", _q(now, 60) if now else "blank")


def _moved_terms(claims: List[Claim], ctx: Context) -> List[Hit]:
    out = []
    for old, new in ctx.pairs:
        moved = _changed(old, new)
        if not (new.came_back or new.interim) or not moved or fresh(old, new) or _said_so(old, new):
            continue
        name, role, _, _ = moved[0]
        once = "" if len(moved) > 1 else \
            _lacking(new, (role,), "the new version has no column for the %s, and %%d claim(s) with a result "
                     "had one in the earlier version" % name) or \
            _lacking(old, (role,), "the earlier version has no column for the %s, and %%d claim(s) with a result "
                     "have one now; no new note says so" % name)
        out.append(Hit(new, "a result stands beside changed terms: %s, and no new note says so" % "; ".join(_was(n, a, b) for n, _, a, b in moved),
            "Restore the first wording, or add a note such as 'changed on DATE because ...'.", once,
            "If only the name of the column changed, use the same name in both files. Otherwise restore "
            "it, or add a note to each claim such as 'changed on DATE: there was no mark before'."))
    return out


_NUMBERED_BY = "# no nr number id row claim hypothesis assumption prediction forecast belief bet".split()


#: 'H1 2027' in a text is half a year and not the hypothesis H1
_PERIOD = re.compile(r"\b(?:[hq][1-4][ /-]?[0-9]{4}|[0-9]{4}[ /-]?[hq][1-4])\b")


_TOKEN = re.compile(r"[^\W_]+|#")


def _tokens(text: str) -> List[str]:
    return _TOKEN.findall(norm_text(text))


def _id_key(tokens: Sequence[str]) -> str:
    """One spelling for an id in one piece: 'A-1' and 'A1' are the same, '1-2' and '12' are not."""
    return re.sub(r"(?<=[^\W0-9_])-(?=[0-9])|(?<=[0-9])-(?=[^\W0-9_])", "", "-".join(tokens))


def mentions(gone: Sequence[Claim], texts: Sequence[str]) -> List[str]:
    """For each claim the first of these texts that names its id or its wording, or "".

    An id without a letter, or of one letter only, needs a word such as 'no.' before it.
    """
    ids: Dict[str, List[int]] = {}                             # an id in one piece -> numbers of claims
    phrases: Dict[str, List[int]] = {}                         # an id of several words, or with a word before it
    wordings: Dict[str, List[int]] = {}
    lengths: Dict[str, Dict[int, None]] = {}                   # the last four words of a wording -> how long the wordings are
    for no, c in enumerate(gone):
        number, wording = _tokens(c.id), _tokens(c.text)
        if needs_a_word(c.id):
            for w in _NUMBERED_BY if number else ():
                phrases.setdefault(" ".join([w] + number), []).append(no)
        elif len(c.id.split()) > 1:
            phrases.setdefault(" ".join(number), []).append(no)
        else:
            ids.setdefault(_id_key(number), []).append(no)
        if wording:
            wordings.setdefault(" ".join(wording), []).append(no)
            lengths.setdefault(" ".join(wording[-4:]), {})[len(wording)] = None
    sizes = sorted({len(p.split()) for p in phrases})
    out = [""] * len(gone)

    def found(where: Dict[str, List[int]], key: str, text: str) -> None:
        for no in where.pop(key, ()):                          # the first text will do
            out[no] = out[no] or text

    for text in texts if gone else ():
        flat = norm_text(text)
        toks = _tokens(text)
        for chunk in _PERIOD.sub(" ", flat).split() if ids else ():
            parts = _TOKEN.findall(chunk)
            for i in range(len(parts)):
                for n in range(i + 1, min(i + 4, len(parts)) + 1):
                    found(ids, _id_key(parts[i:n]), text)
        for i in range(len(toks)):
            for n in sizes:
                if i + n <= len(toks):
                    found(phrases, " ".join(toks[i:i + n]), text)
            for tail in {" ".join(toks[max(0, i - k):i + 1]) for k in range(4)} & lengths.keys():
                for size in lengths[tail]:
                    if size <= i + 1:
                        found(wordings, " ".join(toks[i + 1 - size:i + 1]), text)
    return out


def needs_a_word(number: str) -> bool:
    """Is this id, without a word such as 'no.' before it, just any number or letter?"""
    return len(number) < 2 or not any(map(str.isalpha, number))


def _on_record(c: Claim) -> str:
    """What an entry of the earlier version had beyond the claim and its plan, for a message."""
    said = c.said.get("status") or c.said.get("result") or c.decision or c.note
    return "; the earlier one had %s for it" % _q(said, 40) if said else ""


def _turned(old: Claim, new: Claim, today: Optional[date]) -> bool:
    """Is a recorded failure gone from an entry that is still there, although the claim was not given up and nobody looked again?"""
    return old.outcome == lx.AGAINST != new.outcome and not new.holding in (lx.GONE, lx.CHANGED) and not fresh(old, new) \
        and not _looked_again(old, new, today)


def _lost_failure(claims: List[Claim], ctx: Context) -> List[Hit]:
    out = []
    for c, mention in ctx.vanished:
        if not mention:
            failed = c.outcome == lx.AGAINST
            out.append(Hit(c, "the earlier version records that this claim failed; it is gone from the new one" if failed else
                           "this entry is gone from the new version%s" % _on_record(c),
                           "Keep the row%s and mark it dropped%s." % (" with its verdict" if failed else "",
                               ", or name its id in a note that says what became of it, such as '%s dropped in May'"
                               % (("no. " if needs_a_word(c.id) else "") + visible(clip(c.id, 20))) if c.id else ""), severity="" if failed else Severity.MEDIUM))
    for old, new in ctx.pairs:
        if _turned(old, new, ctx.today):
            said = new.verdict_word or new.said.get("status")
            out.append(Hit(new, "the earlier version records that this claim failed; the new one says %s, with no "
                           "new result and no new note" % (_q(said, 30) if said else "nothing"),
                           "Keep the failed result and add the new one beside it, or say in a note what became of it."))
    return out


def _put_off(old: Claim, new: Claim, today: Optional[date]) -> Optional[Tuple[When, When]]:
    """The first open date of both versions, if it was moved to a later day and nobody checked."""
    a, b = old.last_check(today), new.last_check(today)
    if old.came_back or new.came_back or new.gone or (b and (not a or b.lo > a.hi)):
        return None
    was, now = (min(c.due(today), key=lambda w: w.hi, default=None) for c in (old, new))
    return (was, now) if was and now and now.hi > was.hi else None


def _moved_date(claims: List[Claim], ctx: Context) -> List[Hit]:
    out = []
    unknown = 0
    for old, new in ctx.pairs:
        moved = _put_off(old, new, ctx.today)
        if not moved or fresh(old, new):
            continue
        if ctx.today is None:
            unknown += 1
        elif moved[0].hi < ctx.today:
            out.append(Hit(new, "a check was due by %s, none is on record, and the date was moved to %s without a note"
                           % (_day(moved[0]), _day(moved[1])), "Say why it was put off."))
    if unknown:
        out.append(Hit(None, "%d date(s) were moved; without --today nobody can tell which had already passed" % unknown,
                       "Run again with --today YYYY-MM-DD."))
    return out


# --- for a person to read ------------------------------------------------------------------------------
def _quoted(c: Claim, old: Optional[Claim] = None) -> str:
    """The decision and the note, or what of them is not in the earlier version."""
    return " and ".join("%s %s" % (name, _q(now, 90)) for name, now, was in (
        ("decision", c.decision, old.decision if old else ""), ("note", c.note, old.note if old else "")) if now and norm_text(now) != norm_text(was))


def to_read(claims: List[Claim], ctx: Context) -> List[Tuple[Claim, str]]:
    """Texts that answer a failed check, and changes since the earlier version that no finding covers."""
    out: List[Tuple[Claim, str]] = []
    news = {id(new): _quoted(new, old) for old, new in ctx.pairs if fresh(old, new)}
    for c in claims:
        if c.history.shown:
            out.append((c, "the checks: " + "; ".join(visible(clip(h, 80)) for h in c.history.shown)))
        if c.outcome in (lx.AGAINST, lx.UNCLEAR) and c.answered and not c.untestable and news.get(id(c)) != _quoted(c):       # else it stands among the changes
            what = _q(c.said.get("result") or c.said.get("status") or c.verdict_word, 60)
            out.append((c, "%s (%s); %s" % (
                "the check came out against this claim" if c.outcome == lx.AGAINST else "the check came back unclear", visible(c.clash) or what, _quoted(c))))
        elif c.to_quote:
            status, result = (c.said.get(role, "") for role in ("status", "result"))
            out.append((c, " beside the result ".join(["marked %s" % _q(status, 30 if result else 90)] * bool(status) + [_q(result, 90)] * bool(result))
                        if status else "the result is not finished: %s" % _q(result, 90)))
    for old, new in ctx.pairs:
        text = fresh(old, new)
        told = any(c.came_back or c.to_quote for c in (old, new))
        parts = [_was(n, a, b) for n, _, a, b in _changed(old, new)] if told and (text or _said_so(old, new) or not (new.came_back or new.interim)) else []
        if new.came_back:
            parts += ["only the spelling of the %s differs: %s" % (name, "; ".join("%s is now %s" % (_q(a, 30), _q(b, 30)) for a, b in slips))
                      for name, attr, _ in _TERMS for slips in [respelled(getattr(old, attr), getattr(new, attr))] if slips]
        if old.outcome == lx.AGAINST != new.outcome and not text:
            parts += _looked_again(old, new, ctx.today)
        if not _turned(old, new, ctx.today):
            parts += [_was(role, old.said.get(role, ""), new.said.get(role, "")) for role in ("status", "result")
                      if norm_text(old.said.get(role, "")) != norm_text(new.said.get(role, ""))]
        lost = [visible(clip(h, 80)) for h in old.history.shown if h not in new.history.shown]
        parts += ["the list of checks no longer has %s" % "; ".join(lost)] if lost else []
        moved = _put_off(old, new, ctx.today)
        if moved and text and ctx.today and moved[0].hi < ctx.today:
            parts.append("the date of the check was %s and is now %s" % (_day(moved[0]), _day(moved[1])))
        if parts:
            out.append((new, "; ".join(parts + ["new: " + _quoted(new, old)] * bool(_quoted(new, old)))))
    out += [(c, "gone from the new version, which mentions it: %s" % _q(mention, 90)) for c, mention in ctx.vanished if mention]
    return out


# --- the entries themselves ----------------------------------------------------------------------------
def _not_understood(claims: List[Claim], ctx: Context) -> List[Hit]:
    out: List[Hit] = []
    ids: Dict[Tuple[int, str], Claim] = {}
    for c in claims:
        for role, when in c.dates:
            if when.problem == UNREADABLE and not (role in ("by", "next") and (c.gone or c.untestable or _undated(c))) \
                    and not (role == "by" and c.came_back):
                out.append(Hit(c, "%r cannot be read as a date (%s)" % (visible(clip(when.raw, 30)), MEANING[role]),
                               WRITE_A_DATE))
        for w in c.checked:
            if ctx.today is not None and w.lo > ctx.today:
                out.append(Hit(c, "the check is dated %s, which is after --today" % _day(w),
                               "A planned check belongs in a column such as 'due date'."))
        k = (id(c.columns), norm_text(c.id))                    # two tables of a page may both be numbered from 1
        if c.id and k in ids:
            out.append(Hit(c, "this id is also used at line %d, so a reworded claim cannot be followed from one version to the next"
                           % ids[k].line, "Give each claim its own id."))
        ids.setdefault(k, c)
    strange: Dict[str, List[Claim]] = {}
    for c in claims:
        for word in c.unknown_words:
            strange.setdefault(" ".join(word.split()), []).append(c)
    for word, where in strange.items():
        if norm_label(word) in ("yes", "no", "y", "n", "true", "false"):
            out.append(Hit(where[0], "%r can mean here that the claim held or that it failed (%d claim(s)), so it counts as neither" % (visible(word), len(where)),
                           "Say which: --word %s=confirmed or --word %s=failed. Or let the name of the column ask one thing, such as "
                           "'Kill criteria hit?' or 'Success criteria met?'." % (visible(word), visible(word))))
            continue
        out.append(Hit(where[0], "%r is not a word this tool knows (%d claim(s)), so it counts neither as a verdict nor as dropped" % (
            visible(clip(word, 40)), len(where)), "Use a word from 'countercheck words', or say what it means with --word WORD=MEANING. "
                                    "If the column holds something else, add --map \"note=COLUMN\"."))
    return out


_M, _H, _I = Severity.MEDIUM, Severity.HIGH, Severity.INFO
ALL_RULES: List[Rule] = [Rule(*r) for r in (
    ("CTR-001", _M, "nothing says what would count against the claim",
     "A claim that is held or undecided needs an entry that says which result would count against it, or a pass mark: missing it counts "
     "against the claim. 'None' or 'if we are wrong' names nothing to look for, and a method alone does not say which result would matter.",
     _no_counter),
    ("CTR-002", _I, "the entry only says the claim would be false",
     "The entry on what counts against the claim has no word of its own apart from a 'not'. For a plain event that happens or does not, that "
     "is enough, so this is only a note. Not reported when the claim has a figure in it.", _only_negated),
    ("CTR-003", _M, "no check is on record and no date says when one is due",
     "A claim nobody has checked needs a date, a month or a quarter by which somebody will. 'Eventually' never becomes late.", _no_date),
    ("CTR-004", _M, "a check is overdue",
     "The register's own date has passed by --today and the check it asks for is not on record. A due date is met by any result or check, early "
     "or late; the date of the next check only by a check on or after it. The tool has no idea of its own how old a check may be.", _overdue),
    ("CTR-005", _M, "the verdict and the result are not joined",
     "The claim is marked confirmed or failed and nothing says what came back (a remark will do where there is no column for results), or "
     "something came back and neither its first word nor the status says which way it counts, or the entries disagree. A result beside a status "
     "that says open or dropped is shown for a person to read instead. Figures are not compared: "
     "'1.8 percent' beside 'fewer than 5 percent' is reported until the entry says which way it came out.", _not_joined),
    ("CTR-006", _I, "the result on record may be no check of the claim",
     "The claim is marked confirmed and the result has a phrase for silence (nobody complained), approval, payment or popularity, or the team's "
     "own reasoning, and no word such as asked, measured or tested. Only a note for a person to read: for a claim about sales or approval it can be "
     "the right evidence. English wording only.", _stand_in),
    ("CTR-007", _M, "several sources, one origin",
     "All sources listed for a claim are the same one, or are recorded as based on the same one.", _one_origin),
    ("CTR-008", _M, "the claim was written down after its check",
     "The register dates the claim later than the check that is meant to test it.", _after_the_fact),
    ("CTR-009", _H, "the result came out against the claim and the claim is still held",
     "The status says that the claim is in use, or one column says failed while another says confirmed, and both the decision and the note are "
     "blank. Holding on can be reasonable; then the entry should say why. Any text there is quoted for a person to read and never judged.", _still_held),
    ("CTR-010", _M, "a failed or unclear check with no response",
     "The decision and the note are blank after a check that failed or came back unclear, the status does not say that the claim was given up, and "
     "no further check is planned. Any text there is quoted for a person to read and never judged.", _no_response),
    ("CTR-011", _M, "labelled untestable, but given a verdict",
     "A claim that no result could settle should not carry a verdict as if one had.", _label_and_verdict),
    ("CTR-012", _H, "a result stands beside changed terms (needs --before)",
     "The claim or the entry on what counts against it reads differently in the earlier version, a result is on record, and no decision, note or "
     "result of that row has any new text, nor does the status newly say that the claim was revised. Else the change is shown for a person to read. "
     "A verdict word alone is no new result. One letter in a longer word is taken as a "
     "corrected typing error and shown there too; a figure or a number word never is.", _moved_terms),
    ("CTR-013", _H, "a recorded failure is gone (needs --before)",
     "The earlier version says the claim failed. The new one no longer has the claim, or no longer says so and has no new text under decision, "
     "note or result, no later check and no new source. MEDIUM when an entry is gone that had not failed. Any new text in the file that mentions the id or the wording of an entry "
     "that is gone clears both, and is shown for a person to read.", _lost_failure),
    ("CTR-014", _M, "a due date passed and was moved without a check (needs --before)",
     "The earlier version's date had passed by --today, no check is on record, and the new version has a later date and no new text beside it.", _moved_date),
    ("CTR-015", _M, "an entry the tool does not understand",
     "A status word that is not in the list, the date of a check that cannot be read or lies after --today, or an id used twice. The claim is "
     "still judged, but such a word counts neither as a verdict nor as dropped.", _not_understood),
)]


def by_id(rule_id: str) -> Rule:
    for r in ALL_RULES:
        if r.id == rule_id:
            return r
    raise KeyError(rule_id)
