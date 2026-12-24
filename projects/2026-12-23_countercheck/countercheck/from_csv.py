"""Registers as CSV or TSV."""

from __future__ import annotations

import csv
import io
from typing import List, Optional, Sequence, Tuple

from .columns import Header, exact_role, names_a_day, names_people
from .lexicon import is_status_word, verdict_at_start
from .register import ReadOptions, Register, TableRows, name_list, no_claims, problem
from .text import InputError

HEADER_SEARCH_ROWS = 20
Rows = List[Tuple[int, List[str]]]


def _csv_rows(text: str, delim: str) -> Rows:
    rows: Rows = []
    reader = csv.reader(io.StringIO(text), delimiter=delim, strict=True)
    start = 1
    try:
        for row in reader:
            rows.append((start, row))
            start = reader.line_num + 1
    except csv.Error as exc:
        raise InputError("not valid CSV at line %d: %s" % (reader.line_num, exc))
    return rows


def _filled(row: Sequence[str]) -> int:
    return sum(1 for c in row if c.strip())


def _one_column(rows: Rows) -> bool:
    """Is this a plain list, one claim to a line, and not a table with another separator?"""
    filled = [c for _, row in rows for c in row if c.strip()]
    return all(_filled(row) < 2 for _, row in rows) and len(filled) > 1 and not any(all(other in c for c in filled[1:]) for other in ";\t")


def _find_header(rows: Rows, opts: ReadOptions, one: bool) -> Tuple[int, Optional[Header], int]:
    """(row number or -1, its header, number of the first full row or -1). `one`: the file is a single column."""
    first = -1
    for n, (_, row) in enumerate(rows[:HEADER_SEARCH_ROWS]):
        if _filled(row) < (1 if one else 2):
            continue                                                # a title above the table
        header = Header(row, opts.columns)
        # below the first full row a lone match may be data ('Assumption' in a column 'Type'), and so may a part of a name
        if header.has_claims and (one or first < 0 or header.sure >= 2):
            return n, header, first
        first = n if first < 0 else first
    return -1, None, first


def _of_the_list(row: Sequence[str], columns: int, opts: ReadOptions) -> bool:
    """Does this row above the header look like a claim, and not like a title or 'Owner, Kim, , Date, 2026-12-01'?"""
    names = [c for c in row if c.strip() and not is_status_word(c) and (exact_role(c) or names_people(c) or names_a_day(c))]
    return _filled(row) > 2 and (2 * _filled(row) > columns and not names
                                 or any(verdict_at_start(c, opts.words)[0] for c in row))


def read_csv(text: str, reg: Register, opts: ReadOptions) -> None:
    best: Optional[Tuple[int, Rows, Header]] = None
    trouble, widest = "", 0
    delims = ("\t",) if reg.fmt == "tsv" else (",", ";", "\t")
    for delim in delims:
        try:
            rows = _csv_rows(text, delim)
        except InputError as exc:
            trouble = trouble or str(exc)
            continue
        n, header, first = _find_header(rows, opts, delim == delims[0] and _one_column(rows))
        if header and (best is None or len(header.roles) > len(best[2].roles)):
            best = n, rows, header
        elif first >= 0 and _filled(rows[first][1]) > widest:       # the separator that gives most columns is likely the right one
            labels, widest = rows[first][1], _filled(rows[first][1])
            trouble = "no column of claims found (first full row: %s); %s" % (
                name_list(labels), no_claims(labels, (pair for _, row in rows[first + 1:] for pair in zip(labels, row))))
    if best is None:
        raise InputError(trouble or "no column of claims found; name it with --map claim=COLUMN")
    n, rows, header = best
    for line, row in rows[:n]:
        if _of_the_list(row, _filled(header.labels), opts):
            problem(reg, line, "", "this row stands above the header and looks like a row of the list, so it was not judged",
                    "Move the header to the top, for example after sorting. If the row is a title, leave it with one or two cells.")
    above = sum(1 for _, row in rows[:n] if _filled(row))
    if above:
        reg.passed_over.append("%d row(s) above the header" % above)
    good: Rows = []
    width = len(header.labels)
    for line, row in rows[n + 1:]:
        end = len(row)
        while end > width and not row[end - 1].strip():
            end -= 1
        if row and end != width:
            problem(reg, line, "", "this row has %d cells and the header has %d, so its cells cannot be matched to columns" % (end, width),
                    "Quote cells that contain the separator, and write empty cells out.")
        else:
            good.append((line, row[:end] or [""] * width))
    TableRows(reg, header, opts, good)
