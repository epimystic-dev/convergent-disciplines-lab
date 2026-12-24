"""Registers in Markdown. Only tables are read.

A heading, label or stray table line that announces claims outside a table, and a list in such a section even
beside a table, is never skipped in silence: it becomes CTR-000. Ordinary text is left alone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Sequence, Set, Tuple

from .columns import NUMBERED_DASH, Header, announces_claims, exact_role, mentions_claims, numbered_claim
from .lexicon import is_placeholder
from .register import ReadOptions, Register, TableRows, name_list, no_claims, problem
from .text import InputError, clip, norm_label, visible

_DASHES = re.compile(r":?-+:?\Z")
_SECTION_NO = re.compile(r"\A[0-9]{1,3}(?:\.[0-9]{1,3}){0,5}[.)]? +")
_UNDERLINE = re.compile(r" {0,3}(={3,}|-{3,})\s*\Z")
_HTML_TABLE = re.compile(r"<table\b.*?(?:</table|\Z)", re.I | re.S)

HINT = "Put claims in a table with a column such as 'Claim', or in a CSV file. If these are none, move them out of that section."
ROW_HINT = "Under its header a table needs a line such as |---|---| with as many cells, and no blank line between its rows."


# --- line by line: quotations, code, comments, the parts of a line and the cells of a table row ---
_FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})")                        # at any depth: code may stand inside a list item
_QUOTE = re.compile(r"(?: {0,3}> ?)+")
_LEAD = re.compile(r"\s*(?:(#{1,6}) |([-*+]|[0-9]{1,3}[.)]) (?:\[[ xX]\] )?|)(.*)\Z", re.S)
_ALL_BOLD = re.compile(r"(?:\*\*|__)[^*_:]+(?:\*\*|__)\Z")
_LINK = re.compile(r"\[([^\]\[]*)\]\(([^()\s]*)\)")

BOLD, LABEL = 7, 8                # levels below those of the six headings: a line all in bold, and any other line


def open_text(text: str, reg: Register) -> Tuple[List[str], List[int]]:
    """The lines without quote markers, with code and comments blanked out, and how deep in quotations each one is."""
    lines: List[str] = []
    depth: List[int] = []
    fence, comment, blocks, comments = "", False, 0, 0
    for raw in text.split("\n"):
        q = _QUOTE.match(raw)
        line = raw[q.end():] if q else raw
        depth.append(q.group(0).count(">") if q else 0)
        m = _FENCE.match(line)
        if m and not fence and "`" in m.group(1) and "`" in line[m.end():]:
            m = None                                                # '```make plan``` builds it' is code within a line
        hidden = bool(fence or comment or m)
        if fence:
            if m and m.group(1).startswith(fence) and not line[m.end():].strip():
                fence = ""
        elif comment or line.lstrip().startswith("<!--"):
            comments += not comment
            comment, hidden = "-->" not in line, True               # as in CommonMark: up to the line with the end mark
        elif m:
            fence, blocks = m.group(1), blocks + 1
        lines.append("" if hidden else line)
    if fence or comment:
        problem(reg, len(lines), "", "a %s is opened and never closed, so the text after it was not read"
                % ("code fence" if fence else "comment"), "Close it.")
    if blocks or comments:
        reg.passed_over.append("%d code block(s) and %d comment(s)" % (blocks, comments))
    return lines, depth


def lead(line: str) -> Tuple[int, bool, str]:
    """(level, is it a list item, the text): '## Bets' -> (2, False, 'Bets')."""
    marks, item, body = _LEAD.match(line).groups()                  # type: ignore[union-attr]  # it matches every line
    body = body.strip()
    return len(marks) if marks else BOLD if _ALL_BOLD.match(body) else LABEL, bool(item), body


def cells(line: str) -> List[str]:
    s = line.strip()
    parts = re.split(r"(?<!\\)\|", s[1:] if s.startswith("|") else s)
    if len(parts) > 1 and not parts[-1].strip():
        parts = parts[:-1]
    return [p.replace("\\|", "|").strip() for p in parts]


def plain(cell: str) -> str:
    """Drop emphasis, code marks and link targets; keep the words."""
    s = _LINK.sub(lambda m: m.group(1) or m.group(2), cell)
    s = re.sub(r"<br ?/?>", "\n", s)
    return re.sub(r"\*\*|__|`", "", s).strip().strip("*_").strip()


def label_of(body: str) -> Tuple[str, str]:
    """'**Claim:** x' -> ('Claim', 'x'), 'H1 - x' -> ('H1', 'x'), 'x' -> ('', 'x')."""
    dashed = NUMBERED_DASH.match(plain(body[:400]))
    if dashed:
        return dashed.group(1), plain(body)[dashed.start(2):]
    head, colon, rest = body.partition(":")
    if colon and len(head) <= 60 and not rest.startswith("//"):
        return plain(head), plain(rest)
    return "", plain(body)


@dataclass
class _Section:
    level: int
    line: int
    name: str
    kind: str                     # "many" announces claims, "one" names a single claim, "maybe" only mentions claims
    text: bool = False            # does it hold anything but a table of claims?
    table: bool = False           # does a table of claims stand in it?
    listed: bool = False          # does a list, or a table without a column of claims, stand directly in it?


class _Outside:
    """What stands outside the tables of claims: does it announce claims, or is it a row cut off from its table?"""

    def __init__(self, reg: Register, opts: ReadOptions):
        self.reg = reg
        self.mapped = {norm_label(col): role for col, role in opts.columns.items()}
        self.open: List[_Section] = []                              # the headings and the label we are under
        self.unread: List[Tuple[int, str, str]] = []                # (line, message, number of the claim or "")
        self.stray: Set[int] = set()                                # table lines without a table
        self.piped: List[Tuple[int, int]] = []                      # text with pipes in it: (line, number of cells)
        self.others: List[Tuple[str, Dict[str, str]]] = []          # the rows of tables that hold no claims
        self.advice = ""                                            # what to do about the first of them
        self.widths: Set[int] = set()                               # how many columns the tables of claims have
        self.below = False                                          # nothing but blank lines since such a table?
        self.fresh = True                                           # may a label begin here in lower case?

    def role(self, label: str) -> str:
        return self.mapped.get(norm_label(label)) or exact_role(label)

    def kind(self, name: str) -> str:
        if announces_claims(name):
            return "many"
        if self.role(name) in ("claim", "against") or numbered_claim(name):
            return "one"
        return "maybe" if mentions_claims(name) else ""

    def close(self, level: int) -> None:
        """End every section that is not above this level."""
        while self.open and self.open[-1].level >= level:
            s = self.open.pop()
            name = visible(clip(s.name, 60))
            if s.kind == "many" and not s.table and not s.text:
                self.reg.passed_over.append("the section %r at line %d is empty" % (name, s.line))
            elif s.kind in ("many", "one") and not s.table \
                    or s.listed and (s.kind or any(k.kind == "many" and k.level > 1 for k in self.open)):
                self.unread.append((s.line, "what stands under %r outside a table of claims was not read" % name, numbered_claim(s.name)))
            elif s.listed and any(k.kind for k in self.open):       # the title of the page, and a section about something else
                self.reg.passed_over.append("the list under %r at line %d was not read as claims" % (name, s.line))

    def table(self, width: int) -> None:
        """A table was read; `width` is 0 when it has no column of claims."""
        for s in self.open:
            s.table, s.text = s.table or width > 0, True
        if not width and self.open and self.open[-1].kind == "maybe":
            self.open[-1].listed = True
        self.close(LABEL)
        self.below = width > 0
        self.widths.add(width)

    def cut_off(self, no: int, body: str, labelled: bool) -> bool:
        """Is this a line of a table, found where no table is? 'Status: open | closed' is a legend and no row."""
        below, self.below = self.below, False
        if body.startswith("|") or ("|" in body and (("---" in body and not body.strip(" \t|:-")) or (below and not labelled)
                                                     or "claim" in [self.role(plain(c)) for c in cells(body)])):
            self.stray.add(no)
            self.below = True
        elif body.count("|") > 1 and not labelled:
            self.piped.append((no, len(cells(body))))
        return self.below

    def feed(self, no: int, line: str) -> None:
        self.reg.texts.append(line)
        level, item, body = lead(line)
        name, text = label_of(body)
        fresh, self.fresh = self.fresh, level < LABEL
        stray = self.cut_off(no, body, bool(name))
        if level < LABEL:
            name, text = _SECTION_NO.sub("", name or text, count=1), text if name else ""
            self.close(level)
        for s in self.open:
            s.text = s.text or not is_placeholder(body)
        if item and self.open:
            self.open[-1].listed = True
        self.close(LABEL)                                           # only what follows a label directly belongs to it
        if stray:
            return
        kind = self.kind(name)
        if line[:1].islower() and not fresh:                        # a word and a colon in the middle of a paragraph
            if self.role(name) == "claim":
                self.reg.passed_over.append("%r at line %d stands inside a paragraph and was taken as text"
                                            % (visible(clip(line, 40)), no))
        elif level < LABEL or kind in ("many", "one") or (kind and not item and not text):
            self.open.append(_Section(level, no, name, kind, not is_placeholder(text)))
            if text and (kind == "one" or level == LABEL):          # the claim stands on this very line
                self.close(level)
        elif self.role(name) == "pass":
            self.reg.passed_over.append("%r at line %d" % (visible(name), no))

    def finish(self) -> List[Tuple[int, str, str]]:
        """(line, message, hint) for everything that was not read."""
        self.close(0)
        ids = {norm_label(c.id) for c in self.reg.claims if c.id}
        out = [(no, message, HINT) for no, message, number in self.unread if not number or norm_label(number) not in ids]
        self.reg.passed_over += ["the text on %s at line %d; its row in the table was read" % (visible(number), no)
                                 for no, _, number in self.unread if number and norm_label(number) in ids]
        lost = self.stray.union(n for n, width in self.piped if width in self.widths)
        return out + [(n, "from here on lines look like a table and are not part of one, so they were not read", ROW_HINT)
                      for n in sorted(lost) if n - 1 not in lost]


def read_markdown(text: str, reg: Register, opts: ReadOptions) -> None:
    lines, depth = open_text(text, reg)
    outside = _Outside(reg, opts)
    i = 0
    while i < len(lines):
        line, after = lines[i], lines[i + 1] if i + 1 < len(lines) else ""
        if not line.strip():
            outside.fresh = True
        elif "|" in line and all(_DASHES.match(c) for c in cells(after)) and len(cells(line)) == len(cells(after)):
            i = _table(lines, depth, i, outside, opts)
            continue
        elif _UNDERLINE.match(after) and not lead(line)[1]:
            outside.feed(i + 1, ("# " if "=" in after else "## ") + line.strip())
            i += 1
        else:
            outside.feed(i + 1, line)
        i += 1
    unread = outside.finish()
    joined, no, seen_to = "\n".join(lines), 1, 0
    for m in _HTML_TABLE.finditer(joined):
        no, seen_to = no + joined.count("\n", seen_to, m.start()), m.start()
        if "claim" in [outside.role(plain(x)) for x in re.split(r"<[^<>]*>", m.group(0))]:
            unread.append((no, "an HTML table has a column of claims and was not read", HINT))
        else:
            reg.passed_over.append("the HTML table at line %d" % no)
    if not reg.sheets and not reg.problems:
        found = ["%s (line %d)" % (message, n) for n, message, _ in unread] or reg.passed_over
        raise InputError("no claims found: no table with a column of claims; %s%s"
                         % (outside.advice or "name the column with --map claim=COLUMN", ". Seen: " + "; ".join(found[:3]) if found else ""), HINT)
    for n, message, hint in unread:
        problem(reg, n, "", message, hint)
    reg.elsewhere(outside.others, opts.words)


def _table(lines: Sequence[str], depth: Sequence[int], i: int, outside: _Outside, opts: ReadOptions) -> int:
    """Read the table whose header is line i (counted from 0); returns the index after it."""
    reg = outside.reg
    labels = [plain(c) for c in cells(lines[i])]
    header = Header(labels, opts.columns)
    j = i + 2
    while j < len(lines) and lines[j].strip() and depth[j] == depth[i] \
            and lead(lines[j])[0] >= BOLD and ("|" in lines[j] or not lead(lines[j])[1]):
        j += 1
    if not header.has_claims:
        reg.labels.update(norm_label(x) for x in labels)
        rows = [[plain(c) for c in cells(lines[n])] for n in range(i + 2, j)]
        names = [x + " " * n for n, x in enumerate(labels)]         # two columns may have the same name
        blank = [" " * (n + 1) for n in range(len(labels))]         # the first line may be a row of its own: | A1 | failed |
        outside.others += [("the table at line %d" % (i + 1), dict(zip(keys, row))) for keys, row in [(blank, labels)] + [(names, r) for r in rows]]
        reg.texts += [" | ".join(row) for row in rows]
        outside.advice = outside.advice or no_claims(labels, (pair for row in rows for pair in zip(labels, row)))
        reg.passed_over.append("the table at line %d has no column with a known name for the claims (columns: %s)" % (i + 1, name_list(labels)))
        outside.table(0)
        return j
    outside.table(len(labels))
    good: List[Tuple[int, List[str]]] = []
    for n in range(i + 2, j):
        row = [plain(c) for c in cells(lines[n])]
        if "|" not in lines[n] or len(row) != len(labels):
            problem(reg, n + 1, "", "this line does not fit the table: it has %d cell(s) and the header has %d"
                    % (len(row), len(labels)), "Write empty cells out and a pipe inside a cell as \\|, and leave a blank line after a table.")
        else:
            good.append((n + 1, row))
    TableRows(reg, header, opts, good)
    return j
