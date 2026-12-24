"""countercheck command line.

  scan FILE...   check lists of claims (CSV, Markdown, JSON, JSON Lines)
  rules          list the rules
  show RULE      one rule in full
  words          the column names and status words the tool knows

Results go to stdout, a one-line summary and reading errors to stderr. All output is ASCII.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from datetime import date
from typing import Any, List, NoReturn, Optional, Sequence, TextIO, Tuple

from . import __version__
from .columns import FALLBACK, MEANING, PARTS, ROLES, parse_overrides
from .dates import iso_day
from .findings import UNREAD, exit_code
from .lexicon import MEANINGS, parse_words, status_words
from .register import ReadOptions
from .report import write_json, write_text
from .rules import ALL_RULES, by_id
from .scan import FORMATS, Options, scan_paths
from .text import InputError, norm_label, visible


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.exit(2, "countercheck: %s\n" % visible(message))


class _Once(argparse.Action):
    """An option that takes one value: given twice, one of the two would be ignored without a word."""

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any,
                 option_string: Optional[str] = None) -> None:
        if self.dest in getattr(namespace, "given", ()):
            parser.error("%s is given twice" % option_string)
        namespace.given = getattr(namespace, "given", ()) + (self.dest,)
        setattr(namespace, self.dest, values)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(
        prog="countercheck", allow_abbrev=False,
        description="Does each claim in a list say what would count against it, and did anyone look?")
    p.add_argument("--version", action="version", version="countercheck " + __version__)
    sub = p.add_subparsers(dest="command")

    s = sub.add_parser("scan", allow_abbrev=False, help="check lists of claims (CSV, Markdown, JSON, JSON Lines)")
    s.add_argument("paths", nargs="+", metavar="FILE")
    s.add_argument("--today", action=_Once, metavar="YYYY-MM-DD", help="the day to judge dates against; without it no check is overdue")
    s.add_argument("--before", action=_Once, metavar="OLD", help="an earlier version of the same list, to find changed terms")
    s.add_argument("--dates", action=_Once, choices=("dmy", "mdy"), default="", help="how to read dates such as 03/04/2026")
    s.add_argument("--map", action="append", default=[], metavar="ROLE=COLUMN", help="say what a column holds (repeatable)")
    s.add_argument("--word", action="append", default=[], metavar="WORD=MEANING",
                   help="say what a status word means: %s (repeatable)" % ", ".join(MEANINGS))
    s.add_argument("--where", action="append", default=[], metavar="COLUMN=VALUE",
                   help="only rows with this value (repeatable)")
    s.add_argument("--at", action=_Once, metavar="KEY", help="JSON: the top-level key that holds the list of claims")
    s.add_argument("--format", action=_Once, choices=FORMATS, default="", help="when the file name does not tell")
    s.add_argument("--json", action="store_true", help="emit JSON")
    s.add_argument("--strict", action="store_true", help="show notes (INFO) and let them count")
    s.add_argument("--include-info", action="store_true", help="show notes (INFO)")
    s.add_argument("--disable", action="append", default=[], metavar="RULE", help="switch a rule off (repeatable)")

    r = sub.add_parser("rules", allow_abbrev=False, help="list the rules")
    r.add_argument("--json", action="store_true", help="emit JSON")
    h = sub.add_parser("show", allow_abbrev=False, help="show one rule in full")
    h.add_argument("id")
    sub.add_parser("words", allow_abbrev=False, help="the column names and status words the tool knows")
    return p


def _where(items: Sequence[str]) -> Tuple[Tuple[str, str], ...]:
    out: List[Tuple[str, str]] = []
    for item in items:
        col, eq, value = item.partition("=")
        if not eq or not norm_label(col) or not norm_label(value):
            raise InputError("--where %s: write COLUMN=VALUE" % visible(item))
        out.append((col.strip(), value.strip()))
    return tuple(out)


def _day(text: Optional[str]) -> Optional[date]:
    if text is None:
        return None
    try:
        return iso_day(text)
    except ValueError:
        raise InputError("--today %s: expected a day written YYYY-MM-DD" % visible(text))


def _options(args: argparse.Namespace) -> Options:
    if "" in (args.before, args.at):
        raise InputError("--before and --at need a value")
    if args.before and len(args.paths) != 1:
        raise InputError("--before compares one list with one earlier version")
    reading = ReadOptions(args.dates, parse_overrides(args.map), parse_words(args.word), args.at or "", _where(args.where))
    return Options(_day(args.today), tuple(args.disable), args.format, reading, args.strict)


def _scan(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    try:
        opts = _options(args)
    except InputError as exc:
        err.write("countercheck: %s\n" % visible(str(exc)))
        return 2
    result = scan_paths(args.paths, opts, args.before or "")
    (write_json if args.json else write_text)(result, out, args.include_info or args.strict)
    for f in result.findings:
        if f.rule_id == UNREAD and not f.line:
            err.write("countercheck: %s: %s\n" % (visible(f.path), visible(f.message)))
    err.write("countercheck %s: %s; %d claim(s) in %d file(s), %d finding(s)\n" % (
        __version__, result.verdict, sum(i.claims for i in result.inputs), len(result.inputs), len(result.findings)))
    return exit_code(result.verdict)


def main(argv: Optional[Sequence[str]] = None, stdout: Optional[TextIO] = None,
         stderr: Optional[TextIO] = None) -> int:
    """Run the command. A crash exits with 2, because 1 means "nothing worse than MEDIUM"."""
    out, err = stdout or sys.stdout, stderr or sys.stderr
    try:
        rc = _main(argv, out, err)
        out.flush()
        return rc
    except OSError as exc:                                          # nobody reads the pipe any more, or the disk is full
        with contextlib.suppress(OSError, ValueError, AttributeError):       # or Python tries again at its end and exits with 120
            nowhere = os.open(os.devnull, os.O_WRONLY)
            os.dup2(nowhere, out.fileno())
            os.close(nowhere)
        err.write("countercheck: the report could not be written: %s\n" % visible(exc.strerror or type(exc).__name__))
        return 2
    except Exception as exc:                                        # not SystemExit, not Ctrl+C
        err.write("countercheck: internal error: %s: %s\n" % (type(exc).__name__, visible(str(exc))))
        return 2


def _main(argv: Optional[Sequence[str]], out: TextIO, err: TextIO) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if args.command == "scan":
        return _scan(args, out, err)
    if args.command == "rules":
        if args.json:
            out.write(json.dumps([{"id": r.id, "severity": r.severity, "summary": r.summary,
                                   "description": r.description} for r in ALL_RULES], indent=2) + "\n")
        else:
            for r in ALL_RULES:
                out.write("%-7s %-7s %s\n" % (r.id, r.severity, r.summary))
        return 0
    if args.command == "show":
        try:
            r = by_id(args.id)
        except KeyError:
            err.write("countercheck: no rule %r\n" % visible(args.id))
            return 2
        out.write("%s  %s  %s\n\n%s\n" % (r.id, r.severity, r.summary, r.description))
        return 0
    if args.command == "words":
        out.write("Column names, by what the column holds:\n")
        for role, meaning in MEANING.items():
            names = ROLES[role] + (FALLBACK if role == "claim" else ())
            parts = "; or with a part such as: " + ", ".join(PARTS[role]) if role in PARTS else ""
            out.write("  %s - %s\n    %s%s\n" % (role, meaning, ", ".join(names), parts))
        out.write("Status words, by what they mean:\n")
        for title, words in status_words():
            out.write("  %s\n    %s\n" % (title, words))
        return 0
    _parser().print_help(err)                                       # nothing was checked
    return 2
