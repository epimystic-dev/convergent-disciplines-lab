"""Pair the claims of two versions of a register.

First by the exact claim, so that a list that was sorted or renumbered still pairs; among equal claims those
with the same id come first, then those with the same mark, then the others in the order in which they stand.
What is left pairs by the entry on what counts against the claim together with the result, if there is one, so that a reworded
claim is found although its number changed or it never had one; then by id. These two have to be unique.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Dict, List, Optional, Sequence, Tuple

from .claims import Claim
from .text import norm_text

SPELLED_FROM = 5          # letters: in a shorter word one letter too often makes another word (now, not)
_NUMBERS = frozenset("""three seven eight third fourth fifth sixth seventh eighth ninth tenth eleven eleventh twelve twelfth
    thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety
    hundred thousand million billion trillion""".split())


def _wording(c: Claim) -> str:
    return norm_text(c.text)


def _same_id(c: Claim) -> str:
    return "%s\n%s" % (_id(c), _wording(c)) if c.id else ""


def _same_mark(c: Claim) -> str:
    return "\n".join(norm_text(t) for t in (c.text, c.against, c.passmark))


def _account(c: Claim) -> str:
    against = norm_text(c.against)
    return "%s\n%s" % (against, norm_text(c.result)) if against else ""


def _id(c: Claim) -> str:
    return norm_text(c.id)


def _one_slip(a: str, b: str) -> bool:
    """Are these two longer words that differ by one letter, or by two neighbours that changed places?"""
    if min(len(a), len(b)) < SPELLED_FROM or a[0] != b[0] or not (a.isalpha() and b.isalpha()) or {a, b} <= _NUMBERS:
        return False
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[n + 1:] == b[n + 1:] or a[n:] == b[n + 1:] or a[n + 1:] == b[n:] \
        or (a[n:n + 2] == b[n:n + 2][::-1] and a[n + 2:] == b[n + 2:])


def respelled(was: str, now: str) -> Optional[List[Tuple[str, str]]]:
    """The words that are spelled differently, if the two wordings differ in nothing else; otherwise None.

    A figure, a number word, a short word or a word more or less is never a matter of spelling. Punctuation
    after a word and a hyphen between two words do not count.
    """
    a, b = (re.sub(r"(?<=[^\W0-9_])(?:[,;:.](?= )|-(?=[^\W0-9_]))", " ", norm_text(t)).split() for t in (was, now))
    changed = [(x, y) for x, y in zip(a, b) if x != y]
    return changed if len(a) == len(b) and all(_one_slip(x, y) for x, y in changed) else None


def pair(old: Sequence[Claim], new: Sequence[Claim]) -> Tuple[List[Tuple[Claim, Claim]], List[Claim], List[Claim]]:
    """Returns (pairs, vanished, added)."""
    pairs: List[Tuple[Claim, Claim]] = []
    left_old, left_new = list(old), list(new)
    for key in (_same_id, _same_mark, _wording, _account, _id):
        sides = (old, new) if key is _account else (left_old, left_new) if key is _id else ()
        often = {k for side in sides for k, n in Counter(map(key, side)).items() if n > 1}
        taken_ids = {_id(p[1]) for p in pairs}
        waiting: Dict[str, List[Claim]] = {}
        for c in reversed(left_new):
            waiting.setdefault(key(c), []).append(c)
        rest_old: List[Claim] = []
        taken = set()
        for c in left_old:
            k = key(c)
            same = waiting.get(k) if k and k not in often else None
            if same and key is _account and c.id and same[-1].id and _id(c) not in taken_ids:
                same = None                                         # two ids that both still stand for themselves
            if same:
                partner = same.pop()
                taken.add(id(partner))
                pairs.append((c, partner))
            else:
                rest_old.append(c)
        left_old = rest_old
        left_new = [c for c in left_new if id(c) not in taken]
    pairs.sort(key=lambda p: p[1].line)
    return pairs, left_old, left_new
