"""Dates as people write them, read as an interval of days.

'2026-09' is any day of that month, so it is late only when the month is over; a range is late after its last
day. '14/02/2026' can only be the 14th of February; '03/04/2026' could be two days, and is not read unless the
caller gives the order. The same holds for every date in figures with a year of two digits.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

_LONG = ("january", "february", "march", "april", "may", "june", "july", "august", "september",
         "october", "november", "december")
MONTHS = dict([(m[:3], i + 1) for i, m in enumerate(_LONG)] + [(m, i + 1) for i, m in enumerate(_LONG)] + [("sept", 9)])

_TAIL = r"(?=\Z|[\s,;:(])"
_YEAR = r"([0-9]{4}|[0-9]{2})"
_WEEKDAY = re.compile(r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?,? +", re.I)
_PART = re.compile(r"(?:by )?(?:the )?(?:(?:end|middle|beginning|start) of |(?:end|mid|early|late)[ -])?", re.I)      # of a month or a year
_SHORT = re.compile(r"[0-9]{1,2}([/.])[0-9]{1,2}\1[0-9]{2}" + _TAIL)
_TO = re.compile(r" ?(?:-{1,2}>?|[\u2013\u2014\u2192]|to\b|until\b|till\b|through\b) ?", re.I)

UNREADABLE = "unreadable"
AMBIGUOUS = "ambiguous"

Days = Tuple[date, date]


@dataclass(frozen=True)
class When:
    raw: str
    lo: Optional[date] = None
    hi: Optional[date] = None
    problem: str = ""
    order: str = ""           # 'dmy' or 'mdy' when the text itself shows which of the two it is

    @property
    def ok(self) -> bool:
        return self.lo is not None and self.hi is not None


def _day(year: str, month: int, day: str) -> Days:
    d = date(int(year) + (2000 if len(year) == 2 else 0), month, int(day))
    return d, d


def _span(year: str, first: int, last: int) -> Days:
    """From the first day of one month to the last day of another."""
    y = int(year) + (2000 if len(year) == 2 else 0)
    end = date(y, 12, 31) if last == 12 else date(y, last + 1, 1) - timedelta(days=1)
    return date(y, first, 1), end


def _figures(m: "re.Match[str]", order: str) -> Days:
    a, b, y = m.groups()
    return _day(y, int(b), a) if order == "dmy" else _day(y, int(a), b)


#: how a date can be written, and the days it stands for; ValueError for a day or month that does not exist
_FORMS: List[Tuple["re.Pattern[str]", Callable[["re.Match[str]", str], Days]]] = [
    (re.compile(form + _TAIL, re.I), days) for form, days in (
        (r"([0-9]{4})-([0-9]{2})-([0-9]{2})T[0-9:.+Z-]*", lambda m, o: _day(m[1], int(m[2]), m[3])),
        (r"([0-9]{4})[/.-]([0-9]{1,2})[/.-]([0-9]{1,2})", lambda m, o: _day(m[1], int(m[2]), m[3])),
        (r"([0-9]{4})[/.-]([0-9]{1,2})", lambda m, o: _span(m[1], int(m[2]), int(m[2]))),
        (r"([0-9]{1,2})[/.-]([0-9]{4})", lambda m, o: _span(m[2], int(m[1]), int(m[1]))),
        (r"([0-9]{4})[ -]?Q([1-4])", lambda m, o: _span(m[1], 3 * int(m[2]) - 2, 3 * int(m[2]))),
        (r"Q([1-4])[ /-]?([0-9]{4})", lambda m, o: _span(m[2], 3 * int(m[1]) - 2, 3 * int(m[1]))),
        (r"([0-9]{4})[ -]?H([12])", lambda m, o: _span(m[1], 6 * int(m[2]) - 5, 6 * int(m[2]))),
        (r"H([12])[ /-]?([0-9]{4})", lambda m, o: _span(m[2], 6 * int(m[1]) - 5, 6 * int(m[1]))),
        (r"([0-9]{1,2})(?:st|nd|rd|th)?[ /-]([a-z]{3,9})\.?,?[ /-]" + _YEAR, lambda m, o: _day(m[3], MONTHS[m[2].lower()], m[1])),
        (r"([a-z]{3,9})\.? ([0-9]{1,2})(?:st|nd|rd|th)?,? ([0-9]{4})", lambda m, o: _day(m[3], MONTHS[m[1].lower()], m[2])),
        (r"([a-z]{3,9})(?:\.?,?[ -]([0-9]{4})|-([0-9]{2}))",             # 'Jan 27' is a day, 'Jan-27' a month
         lambda m, o: _span(m[2] or m[3], MONTHS[m[1].lower()], MONTHS[m[1].lower()])),
        (r"([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4})", _figures),
        (r"([0-9]{1,2})[/.]([0-9]{1,2})[/.]([0-9]{2})", _figures),
        (r"([0-9]{4})(?=\Z| ?\(| ?(?:-|[\u2013\u2014\u2192]|to\b))", lambda m, o: _span(m[1], 1, 12)))]      # but not '5000 visitors'


def _first(s: str, order: str) -> Optional[Tuple[date, date, str]]:
    """The date at the start of a text and what stands after it, or None. ValueError for a day that does not exist."""
    w = _WEEKDAY.match(s)
    s = s[w.end():] if w else s
    s = s[_PART.match(s).end():]                                          # type: ignore[union-attr]  # it may match nothing
    for form, days in _FORMS:
        m = form.match(s)
        if m:
            try:
                lo, hi = days(m, order)
            except KeyError:                                              # that word is no month
                continue
            return lo, hi, s[m.end():]
    return None


def _interval(s: str, order: str) -> Optional[Days]:
    got = _first(s, order)
    if got is None:
        return None
    lo, hi, rest = got
    to = _TO.match(rest)
    until = _first(rest[to.end():], order) if to else None
    return lo, until[1] if until and until[1] >= hi else hi


def read_date(raw: str, order: str = "") -> When:
    """Read the date, or the range of dates, at the start of a cell. `order` is 'dmy', 'mdy' or ''."""
    s = " ".join(raw.split()).rstrip(".")
    if not order and _SHORT.match(s):
        return When(raw, problem=AMBIGUOUS)
    found: Dict[str, Days] = {}
    for o in (order,) if order else ("dmy", "mdy"):
        try:
            days = _interval(s, o)
        except ValueError:
            days = None
        if days is not None:
            found[o] = days
    if not found:
        return When(raw, problem=UNREADABLE)
    if len(set(found.values())) > 1:
        return When(raw, problem=AMBIGUOUS)
    o, (lo, hi) = next(iter(found.items()))
    return When(raw, lo, hi, order=o if not order and len(found) == 1 else "")


def iso_day(text: str) -> date:
    """A full ISO date and nothing else; ValueError otherwise."""
    if not re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", text):
        raise ValueError("expected a date written YYYY-MM-DD")
    return date(int(text[:4]), int(text[5:7]), int(text[8:10]))
