"""One claim as the register records it, and the state that record puts it in."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple

from . import lexicon as lx
from .columns import BASIS, DATES, PREDICTIONS, REVIEWS, asks_for_a_verdict, is_answer, yes_means
from .dates import When, read_date
from .text import clip, norm_label, norm_text, seen, split_items, split_lead

#: every claim is in exactly one of these states, see `state`
STATES = ("labelled untestable", "came out against", "dropped", "came out for", "confirmed on paper only",
          "came back unclear", "came back without a verdict", "overdue", "waiting", "open")

#: 'We will know we are right when fewer than 5 percent call': the mark stands in the claim itself
_WE_WILL_KNOW = re.compile(r"\bwe(?: will|['\u2019]ll) know\b[^.;\n]{0,60}?\b(?:when|if)\b(.+)", re.I | re.S)
_BASED_ON = re.compile(r"\A(.*?) ?\((?:based on|citing|quoting|repeats|derived from) ([^()]+)\)\Z", re.I)


@dataclass(frozen=True)
class Source:
    ref: str
    based_on: str = ""


@dataclass(frozen=True)
class History:
    """The dated checks of a JSON record: all of them as text, those after the last result that have only remarks, and those
    that say something but nobody can tell when."""
    shown: Tuple[str, ...] = ()
    remarks: Tuple[Tuple[When, str], ...] = ()
    unplaced: Tuple[str, ...] = ()


@dataclass
class Claim:
    source: str                       # the input it came from
    line: int                         # line in the file; for JSON, the number of the record
    columns: Mapping[str, List[str]] = field(default_factory=dict)      # role -> labels of the table it stands in
    text: str = ""
    id: str = ""
    against: str = ""
    passmark: str = ""
    how: str = ""
    dates: List[Tuple[str, When]] = field(default_factory=list)    # every date given, readable or not
    by: List[When] = field(default_factory=list)                   # the readable ones, like the next three
    next: List[When] = field(default_factory=list)
    written: List[When] = field(default_factory=list)
    checked: List[When] = field(default_factory=list)
    reviews: List[When] = field(default_factory=list)              # those of `by` from a column such as 'Review date'
    outcome: str = lx.NONE            # for / against / unclear / unsaid / none
    holding: str = ""                 # held / changed / gone / "" (not said)
    untestable: bool = False
    result: str = ""                  # what came back, without the verdict word
    decision: str = ""                # these two are never read, only quoted and compared
    note: str = ""
    sources: List[Source] = field(default_factory=list)
    verdict_word: str = ""            # the words that gave the outcome, as written
    said: Dict[str, str] = field(default_factory=dict)             # status and result as written
    unknown_words: List[str] = field(default_factory=list)
    clash: str = ""                   # two columns that contradict each other
    clash_good: bool = False          # ... and one of them says the claim is confirmed
    basis: bool = False               # what stands under 'Evidence' has no verdict: perhaps only the reason for the claim
    judged: bool = False              # the status itself is a verdict
    aside: bool = False               # the result has more to say than its first word, and no finding asks for it, see `to_quote`
    unfinished: bool = False          # the status says that the check is not finished
    history: History = History()

    @property
    def beside(self) -> FrozenSet[str]:
        return beside(self.columns)

    @property
    def interim(self) -> bool:
        """Something came back while the status says that the check is still open: '6 of 20 so far'."""
        return self.unfinished and self.outcome == lx.NONE and bool(self.result) and not self.basis

    @property
    def came_back(self) -> bool:
        return self.outcome != lx.NONE or (bool(self.result) and not self.basis and not self.interim)

    @property
    def to_quote(self) -> bool:
        """Does a person have to read the result, because it is not joined to a verdict and no finding says so?"""
        return self.aside or self.interim or (self.gone and bool(self.result) and not self.basis and self.outcome in (lx.NONE, lx.UNSAID))

    @property
    def gone(self) -> bool:
        return self.holding == lx.GONE

    @property
    def answered(self) -> bool:
        return bool(self.decision or self.note)

    def gives_away(self, text: str, words: Mapping[str, lx.Meaning], loose: bool = True, name: str = "") -> str:
        """The verdict word at the start of an entry that is not read as one, if it could change what is said about this claim.

        `name` is that of the entry; under the name of a verdict ('passed') a plain 'no' is one too.
        """
        outcome, word = lx.verdict_at_start(text, words, loose)
        if not outcome and asks_for_a_verdict(name):
            kind = yes_means(name, self.beside)
            r = lx.read_word(text, words, kind)
            if r.outcome in lx.FIRM:
                outcome, word = r.outcome, "%s: %s" % (name, r.word)
            elif kind == "unasked" and lx.is_yes_or_no(split_lead(text)[0], kind):      # it may be a failure
                outcome, word = lx.AGAINST, "%s: %s" % (name, split_lead(text)[0])
        return word if not self.gone and self.outcome not in (lx.AGAINST, outcome) else ""

    def at(self, today: Optional[date]) -> "Claim":
        """The claim as of a day. A dated remark in the list of checks is a check if its day has come, and else a plan."""
        if not self.history.remarks:
            return self
        done: List[Tuple[When, str]] = []
        ahead: List[When] = []
        for when, said in self.history.remarks:
            if today is None or when.lo <= today:                                                    # type: ignore[operator]
                done.append((when, said))
            else:
                ahead.append(when)
        c = replace(self, checked=self.checked + [w for w, _ in done], next=self.next + ahead)
        if done and not self.judged:
            text = max(done, key=lambda r: r[0].hi)[1]                                               # type: ignore[arg-type, return-value]
            c.unfinished = self.unfinished and not self.came_back and not lx.tells_of_failure(text, {})
            c.outcome, c.verdict_word, c.result, c.clash, c.basis, c.aside = lx.NONE, "", text, "", False, False
            c.said = dict(self.said, result=text)
        return c

    def last_check(self, today: Optional[date]) -> Optional[When]:
        """The latest check on record; one that is dated after today has not happened."""
        done = [w for w in self.checked if today is None or w.lo <= today]
        return max(done, key=lambda w: w.hi) if done else None

    def due(self, today: Optional[date]) -> List[When]:
        """The dates that still ask for a check.

        A due date is met by a result or by a check, early or late, that was not made before the claim was written. The
        date of the next check is met by a check on that day or after it.
        """
        last = self.last_check(today)
        first = min((w.lo for w in self.written), default=None)     # type: ignore[type-var]  # these dates could be read
        met = self.came_back or (last is not None and (first is None or last.hi >= first))
        return ([] if met else self.by) + [w for w in self.next if last is None or last.hi < w.lo]

    def checks_again(self, today: Optional[date]) -> bool:
        """After a result: is another check planned? One that is late counts too, because CTR-004 reports it."""
        return bool(self.due(today)) or any(today is None or w.hi >= today for w in self.reviews) \
            or self.outcome == lx.UNCLEAR and any(today is None or w.lo > today for w in self.by)

    def overdue_since(self, today: Optional[date]) -> Optional[When]:
        """The first date that passed without a check, or None."""
        if today is None or self.gone or self.untestable:
            return None
        return min((w for w in self.due(today) if w.hi < today), key=lambda w: w.hi, default=None)

    def state(self, today: Optional[date]) -> str:
        if self.untestable:
            return "labelled untestable"
        if self.outcome == lx.AGAINST:
            return "came out against"
        if self.gone:
            return "dropped"
        if self.outcome == lx.FOR:
            return "came out for" if (self.result or self.sources) else "confirmed on paper only"
        if self.outcome == lx.UNCLEAR:
            return "came back unclear"
        if self.came_back:
            return "came back without a verdict"
        return "overdue" if self.overdue_since(today) else "waiting" if self.due(today) else "open"


def place(ref: str) -> str:
    """One spelling for a source; an address without its scheme, 'www.' and the part after '#'."""
    k = norm_text(ref)
    if " " not in k and re.match(r"https?://|www\.", k):          # 'Interview #1' is no address
        k = k.split("#", 1)[0]
    return re.sub(r"\A(?:https?://)?(?:www\.)?", "", k).rstrip("/ ")


def origins(sources: Sequence[Source]) -> List[str]:
    """The distinct origins behind a list of sources. Sources that quote each other in a circle count as one."""
    parent = {place(s.ref): place(s.based_on) for s in sources if s.based_on}
    root: Dict[str, str] = {}
    for s in sources:
        k = place(s.ref)
        trail: Dict[str, None] = {}
        while k in parent and k not in root and k not in trail:
            trail[k] = None
            k = parent[k]
        end = min(list(trail)[list(trail).index(k):]) if k in trail else root.get(k, k)
        root.update(dict.fromkeys([*trail, k], end))
    return sorted({root[place(s.ref)] for s in sources})


def beside(columns: Mapping[str, List[str]]) -> FrozenSet[str]:
    """What the other columns say about a name such as 'Hit?', see columns.yes_means()."""
    forecast = norm_label("".join(columns.get("claim", [])[:1])) in PREDICTIONS
    return frozenset([r for r in ("against", "pass") if r in columns] + ["forecast"] * forecast)


_PLAIN = {lx.FOR: "confirmed", lx.AGAINST: "failed", lx.UNCLEAR: "unclear"}


def build(source: str, line: int, columns: Mapping[str, List[str]], cells: Sequence[Tuple[str, str, str]], order: str,
          extra_words: Mapping[str, lx.Meaning], sources: Sequence[Source] = (), history: History = History()) -> Claim:
    """Make a claim from (role, label, text) triples. Blank cells are ignored."""
    c = Claim(source=source, line=line, columns=columns, history=history)
    texts: Dict[str, List[str]] = {}
    readings: List[Tuple[str, str, lx.Reading]] = []
    around, spared = beside(columns), ""
    for role, label, raw in cells:
        value = (raw if role in ("claim", "id", "status") else seen(raw)).strip()
        if role == "claim":
            c.text = "" if lx.is_placeholder(value) else " ".join(value.split())
        elif role == "id":
            c.id = c.id or " ".join(value.split())
        elif role in ("against", "pass", "how"):
            if value and (role == "how" or not is_answer(value)):
                texts.setdefault(role, []).append(value)      # placeholders are kept: the rules quote them
        elif lx.is_placeholder(value) and not (role == "status" and (lx.is_status_word(value) or norm_label(value) in extra_words)):
            continue
        elif role in DATES:
            when = read_date(value, order)
            c.dates.append((role, when))
            if when.ok:
                getattr(c, role).append(when)
                if norm_label(label) in REVIEWS:
                    c.reviews.append(when)
        elif role == "testable":
            n = norm_label(value)
            if n in ("no", "false", "n") or n in lx.UNTESTABLE:
                c.untestable = True
            elif n not in ("yes", "true", "y"):
                c.unknown_words.append(value)
        elif role in ("status", "result"):
            c.said[role] = "; ".join(filter(None, (c.said.get(role), value)))
            kind = yes_means(label, around)
            if role == "result" and not lx.is_yes_or_no(split_lead(value)[0], kind):       # but 'Kill criteria result: yes'
                kind = role
            r = lx.read_word(value, extra_words, kind)
            readings.append((role, label, r))
            if kind in ("yes-is-failed", "no-is-failed") and r.outcome == lx.NONE and lx.is_yes_or_no(r.word, kind):
                spared = "%s %s" % (label.strip(), r.word)
            c.unfinished = c.unfinished or (role == "status" and lx.is_open(r.word, extra_words))
            if role == "status" and (r.unsure or not (r.outcome or r.holding)):
                c.unknown_words.append(r.unsure or value)
            elif r.outcome not in ("", lx.NONE, "untestable"):
                c.verdict_word = c.verdict_word or r.word
            if role == "result" and "forecast" in around and norm_label(value) in lx.YES_NO:
                texts.setdefault("result", []).append(value)  # 'Yes' is all that can come back
            elif r.rest and (role == "result" or r.outcome or r.holding):
                # 'Shipped: 4 percent more' is a result, 'In use: since the spring' as a status is a note, and so is 'pending: 6 of 20'
                noted = r.outcome == lx.NONE and not (role == "result" and (r.holding or lx.tells_of_failure(r.rest, extra_words)))
                texts.setdefault("note" if noted else "result", []).append(r.rest)
                c.aside = c.aside or (noted and role == "result")
        else:
            texts.setdefault(role, []).append(value)
    c.against, c.passmark, c.how, c.result, c.decision, c.note = (
        "; ".join(texts.get(r, [])) for r in ("against", "pass", "how", "result", "response", "note"))
    m = _WE_WILL_KNOW.search(c.text)
    if m and lx.is_placeholder(c.passmark):
        c.passmark = m.group(1).strip()
    c.sources = list(sources)
    for item in split_items("\n".join(texts.get("source", []))):
        m = _BASED_ON.match(" ".join(item.split()))
        c.sources.append(Source(m.group(1), m.group(2)) if m and m.group(1) else Source(item))
    _settle(c, readings)
    c.unfinished = c.unfinished and not c.holding and not lx.tells_of_failure(c.result, extra_words)
    if spared and c.outcome in (lx.NONE, lx.UNSAID) and c.result and not (c.clash or c.basis or c.unfinished or c.gone):
        c.outcome, c.verdict_word = lx.FOR, spared             # 'Kill criteria hit? No' beside '71 of 100 booked'
    if c.outcome in _PLAIN and not c.result and "result" not in columns and "source" not in columns:
        c.result = c.note                                      # the register has no other place for what came back
    if c.outcome == lx.AGAINST and not c.holding and norm_label(c.result) in lx.YES_NO:
        c.holding = lx.GONE                                    # a prediction that did not come true is over
    return c


def _settle(c: Claim, readings: Sequence[Tuple[str, str, lx.Reading]]) -> None:
    """Combine what the status and result columns say. The strictest reading wins, but where a result cell has more in
    it than one plain entry, a status that is a verdict decides. A cell with different verdicts gives none."""
    firm: Dict[str, str] = {}                                  # outcome -> the first column that says so
    unsaid = any(r.outcome == lx.UNSAID for _, _, r in readings)
    for role, label, r in sorted(readings, key=lambda x: x[0] != "status"):
        if r.outcome not in _PLAIN:
            continue
        if role == "result" and c.judged and (r.loose or r.several):
            c.aside = c.aside or r.outcome not in firm or r.mixed
        elif r.mixed:
            unsaid = True
            if role == "status":                               # 'confirmed; failed in June'
                c.clash = '%s says "%s"' % (label, clip(c.said["status"], 60))
        else:
            firm.setdefault(r.outcome, label)
            c.judged = c.judged or role == "status"
    if firm:
        c.outcome = next(k for k in lx.FIRM if k in firm)
        if len(firm) > 1:
            c.clash = " and ".join("%s reads as %s" % (label, _PLAIN[k]) for k, label in firm.items())
            c.clash_good = lx.FOR in firm
    elif unsaid:
        c.outcome = lx.UNSAID
    c.untestable = c.untestable or any(r.outcome == "untestable" for _, _, r in readings)
    found = [norm_label(label) for role, label, _ in readings if role == "result"]
    c.basis = c.outcome == lx.NONE and bool(found) and set(found) <= set(BASIS)
    for want in ("status", "result"):
        said = [r.holding for role, _, r in readings if role == want and r.holding]
        if said:
            c.holding = said[-1]
            break
