"""The register every reader fills: its claims, its columns, and what was not read.

Whatever announces claims is read or becomes a CTR-000 finding, and so does a column without a role that holds a
verdict. What was read and is not part of the register (another table, a code block, a key beside the list) is
named in `passed_over`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from . import lexicon as lx
from .claims import Claim, build
from .columns import DATES, MEANING, Header, exact_role, is_answer, is_aside, map_option, may_hold_claims, mentions_a_claim, names_a_claim, names_a_day, names_people, roles_of
from .findings import UNREAD, Finding, Severity
from .text import InputError, clip, norm_label, norm_text, seen, visible

FEW = 8                           # a column with more values than this does not sort rows into kinds
#: roles of entries that are not read for a verdict; one that stands there is reported
LOOKED_AT = ("", "how", "source", "against", "pass") + DATES


@dataclass
class Sheet:
    """One table, or all records of a JSON file."""
    roles: Dict[str, List[str]] = field(default_factory=dict)      # role -> labels as written
    unused: List[str] = field(default_factory=list)


@dataclass
class Register:
    source: str
    fmt: str
    sheets: List[Sheet] = field(default_factory=list)
    claims: List[Claim] = field(default_factory=list)
    problems: List[Finding] = field(default_factory=list)
    passed_over: List[str] = field(default_factory=list)           # what was read and holds no claims
    labels: Set[str] = field(default_factory=set)                  # every column name seen, normalised
    values: Dict[str, List[str]] = field(default_factory=dict)     # the values of a column without a role, while they are few
    texts: List[str] = field(default_factory=list)                 # every cell and every line outside the tables, for --before
    answers: Set[str] = field(default_factory=set)                 # columns named like a mark that hold only yes and no
    overlooked: Dict[Tuple[str, str], List[Tuple[int, str]]] = field(default_factory=dict)      # (column, its role) -> (line, verdict)

    def settle(self, header: Header, cells: Mapping[int, Sequence[str]], words: Mapping[str, lx.Meaning]) -> None:
        """What only the entries of a column can tell about its role. `cells`: the filled ones, by column."""
        self.answers.update(header.drop_answers(cells))
        readings = {text: lx.read_word(text, words) for i, role in header.roles.items() if role == "status" for text in cells.get(i, ())}
        header.drop_places(cells, lambda text: bool(readings[text].outcome or readings[text].holding))

    def look(self, c: Claim, label: str, text: str, role: str, words: Mapping[str, lx.Meaning], inner: str = "") -> None:
        """Look for a verdict in an entry that is not read as one, and remember the few values of a column without a role.

        `inner` is the name of the value inside a list of objects.
        """
        if not role:
            held = self.values.setdefault(label, [])
            shown = clip(text)
            if len(held) <= FEW and shown and shown not in held:
                held.append(shown)
        # beside a claim, 'Impact: failed: 3 of 10' or a mark that says so is a failure, but 'Confidence: unclear' is no verdict
        aside = role in ("against", "pass") or not role and is_aside(label)
        word = c.gives_away(text, words, loose=not aside, name=inner or label)
        if aside and word and lx.verdict_at_start(text, words)[0] != lx.AGAINST:
            word = ""
        if (role in ("against", "pass") or label in self.answers) and is_answer(text) and not c.gone and c.outcome != lx.AGAINST:
            word = word or clip(text)                                # 'Success criteria?' with 'No' in it
        if word:
            self.overlooked.setdefault((label, role), []).append((c.line, word))

    def elsewhere(self, others: Iterable[Tuple[str, Any]], words: Mapping[str, lx.Meaning]) -> None:
        """Other tables and lists, as (where it stands, a row or JSON value): a verdict about a claim that is named there is not ignored.

        A claim is named by its id, as a value or a key, or by its wording. A plain number counts only where nothing
        else that is numbered seems to stand: another list beside this one starts with 1 too.
        """
        names = {k: c for c in self.claims for k in (norm_label(c.id), norm_text(c.text)) if k and not k.isdigit()}
        numbers = {c.id: c for c in self.claims if c.id.isdigit()}
        seen_at: Set[Tuple[str, int]] = set()

        def named(pairs: Mapping[str, Any]) -> Optional[Claim]:
            texts = [(k, str(v)) for k, v in pairs.items() if isinstance(v, (str, int, float)) and not isinstance(v, bool)]
            own = any(any(map(str.isalpha, v)) and not (roles_of(k)[0] or names_people(k) or names_a_day(k)) for k, v in texts)      # {"id": 1, "risk": "Rain"}
            for k, v in texts:
                c = names.get(norm_label(v)) or names.get(norm_text(v))
                if not c and exact_role(k) in ("id", "claim") and (not own or mentions_a_claim(k)):
                    c = numbers.get(v.strip())
                if c:
                    return c
            return None

        for where, value in others:
            todo: List[Tuple[str, Any, Optional[Claim]]] = [("", value, None)]
            while todo:
                key, x, c = todo.pop()
                if isinstance(x, dict):
                    c = named(x) or c
                    keyed = numbers if x and all(k in numbers for k in x) else {}
                    todo.extend((k, y, names.get(norm_label(k)) or keyed.get(k) or c) for k, y in x.items())
                elif isinstance(x, list):
                    todo.extend((key, y, c) for y in x)
                elif isinstance(x, (str, bool)):
                    text = x if isinstance(x, str) else "yes" if x else "no"
                    listed = names.get(norm_label(text))              # {"failed": ["A1", "A2"]}
                    for about, word in ((c, c and c.gives_away(text, words, name=key + "?" * isinstance(x, bool))),
                                        (listed, listed and listed.gives_away(key, words))):
                        if about and word and (where, id(about)) not in seen_at:
                            seen_at.add((where, id(about)))
                            problem(self, about.line, about.id, "%s, which was not read, holds a verdict such as %r about this claim" % (
                                visible(where), visible(word)), "Write the result into the list of claims.")

    def close(self) -> None:
        """Nothing that could change the answer is left out quietly: a verdict in such a column makes the file unknown."""
        for (label, role), found in self.overlooked.items():
            at = ", ".join(str(n) for n, _ in found[:5]) + (" and %d more" % (len(found) - 5) if len(found) > 5 else "")
            problem(self, found[0][0], "", "%s is %s, but beside %d claim(s) it holds a verdict such as %r (%s %s)" % (
                repr(visible(clip(label, 60))) if label else "a column without a name", "read as " + MEANING[role] if role else "not used",
                len(found), visible(found[0][1]), "record" if self.fmt == "json" else "line", at),
                "If it holds the result, add %s. If it is only a remark, add %s.%s" % (
                    map_option("result", label), map_option("note", label), "" if label in self.answers or any("against" in s.roles for s in self.sheets) else
                    " If it says what would count against the claim, add %s." % map_option("against", label))
                if label else "Give the column a name in the header, such as 'Result' or 'Notes'.")


@dataclass(frozen=True)
class ReadOptions:
    order: str = ""                                                 # "", "dmy" or "mdy"
    columns: Mapping[str, str] = field(default_factory=dict)        # column name -> role
    words: Mapping[str, lx.Meaning] = field(default_factory=dict)
    at: str = ""                                                    # JSON: the key that holds the list
    where: Tuple[Tuple[str, str], ...] = ()                         # (column, value) pairs a row must match

    def __post_init__(self) -> None:
        if self.order not in ("", "dmy", "mdy") or not set(self.columns.values()) <= set(MEANING):
            raise InputError("the order of dates is dmy or mdy, and a column has one of these roles: %s" % ", ".join(MEANING))
        for column, _ in self.where:
            if names_people(column):
                raise InputError("--where does not select by a column that names people (%s): this tool keeps no score of anybody"
                                 % visible(column))


def problem(reg: Register, line: int, claim: str, message: str, hint: str = "") -> None:
    reg.problems.append(Finding(UNREAD, Severity.HIGH, reg.source, line, claim, message, hint))


def name_list(labels: Sequence[str]) -> str:
    shown = [visible(clip(x, 40)) for x in labels if x.strip()]
    return ", ".join(shown[:20]) + (", and %d more" % (len(shown) - 20) if len(shown) > 20 else "")


def kind_option(values: Mapping[str, Sequence[str]]) -> Tuple[str, str]:
    """(column, value) that picks the claims out of a log which also holds risks and issues, or ("", "")."""
    for label, held in values.items():
        kinds = [v for v in held if names_a_claim(v)]
        if label and kinds and len(kinds) < len(held) <= FEW:
            return label, kinds[0]
    return "", ""


def no_claims(labels: Sequence[str], cells: Iterable[Tuple[str, str]]) -> str:
    """What to do about a table without a column of claims; its cells are given as (label, text)."""
    likely = may_hold_claims(labels)
    if not likely:
        return "name it with --map claim=COLUMN"
    values: Dict[str, Dict[str, None]] = {x.strip(): {} for x in labels}
    for label, text in cells:
        held = values.get(label.strip())
        if held is not None and len(held) <= FEW and text.strip():
            held[clip(text)] = None
    return "if it is %r, add %s; if the list also holds other things such as risks, judge only the claims with --where \"%s=%s\"" % (
        (visible(likely[0].strip()), map_option("claim", likely[0]))
        + tuple(visible(x) or y for x, y in zip(kind_option({k: list(v) for k, v in values.items()}), ("COLUMN", "VALUE"))))


def new_sheet(reg: Register, header: Header, others: Sequence[str] = ()) -> Sheet:
    """`others`: what is not used and is no column with a name."""
    if header.unsettled:
        raise InputError(header.unsettled)
    sheet = Sheet(unused=[header.labels[i] for i in header.unused if header.labels[i]] + list(others))
    for i in sorted(header.roles):
        sheet.roles.setdefault(header.roles[i], []).append(header.labels[i])
    reg.sheets.append(sheet)
    reg.labels.update(norm_label(x) for x in header.labels)
    return sheet


class TableRows:
    """Adds the rows of a table to a register and counts the ones that are left out on purpose."""

    def __init__(self, reg: Register, header: Header, opts: ReadOptions, rows: Sequence[Tuple[int, Sequence[str]]]):
        self.reg, self.header, self.opts = reg, header, opts
        cells = {i: [row[i] for _, row in rows if seen(row[i]).strip()] for i, x in enumerate(header.labels) if i in header.roles or not x}
        reg.settle(header, cells, opts.words)
        self.columns = new_sheet(reg, header, ["(column %d without a name)" % (i + 1) for i in header.unused if not header.labels[i] and cells.get(i)]).roles
        self.names = [norm_label(x) for x in header.labels]
        self.left_out = self.repeats = 0
        self.single: List[int] = []                                 # rows such as 'Phase two', or an id and nothing else
        for line, row in rows:
            self._add(line, row)
        self._close()

    def _add(self, line: int, row: Sequence[str]) -> None:
        filled = [i for i, c in enumerate(row) if seen(c).strip()]
        if not filled:
            return
        if [norm_label(c) for c in row] == self.names:
            self.repeats += 1
            return
        for col, value in self.opts.where:
            n = norm_label(col)
            if n in self.names and norm_label(row[self.names.index(n)]) != norm_label(value):
                self.left_out += 1
                return
        roles, labels = self.header.roles, self.header.labels
        self.reg.texts += [cell for i, cell in enumerate(row) if roles.get(i) not in DATES]
        c = build(self.reg.source, line, self.columns, [(roles[i], labels[i], row[i]) for i in sorted(roles)], self.opts.order, self.opts.words)
        if c.text:
            self.reg.claims.append(c)
            for i in filled:
                if roles.get(i, "") in LOOKED_AT:
                    self.reg.look(c, labels[i], row[i], roles.get(i, ""), self.opts.words)
        elif len(filled) == 1 and self._is_title(filled[0], row[filled[0]]):
            self.single.append(line)
        else:
            problem(self.reg, line, c.id, "this row has text in it but no claim", "Fill in the claim or delete the row.")

    def _is_title(self, i: int, cell: str) -> bool:
        """Is the one filled cell of a row a title such as 'Phase two', or an empty mark, and not the rest of the row above?"""
        role = self.header.roles.get(i, "")
        return lx.is_placeholder(cell) or ((i == 0 or role in ("", "id")) and not lx.verdict_at_start(cell, self.opts.words)[0])

    def _close(self) -> None:
        for n, what in ((self.left_out, "row(s) left out by --where"), (self.repeats, "repeated header row(s)")):
            if n:
                self.reg.passed_over.append("%d %s" % (n, what))
        if self.single:
            self.reg.passed_over.append("%d row(s) with one filled cell and no claim (line %s%s)" % (
                len(self.single), ", ".join(str(n) for n in self.single[:5]), ", ..." if len(self.single) > 5 else ""))
