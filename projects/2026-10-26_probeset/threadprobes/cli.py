"""threadprobes command line.

  list                 the authored probes (id, rule, input)
  show ID              one probe in full (rule, input, what is expected, flag patterns)
  grade --probe ID --response FILE   score one response text (or '-' for stdin)
  batch DIR            score a directory of `<probe-id>.txt` files
  probes-version       print the version of the probe data

Results go to stdout, diagnostics to stderr. Terminal text shows every character outside
printable ASCII as `<U+XXXX>`, so it can be written to any console and no value can add a line
to it; `--json` output is ASCII-escaped by the encoder.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional, Sequence, TextIO, Tuple

from . import __version__
from .findings import Finding, Severity, Verdict, exit_code
from .grade import GradeResult, grade_response, rollup
from .probes import ProbeSet, load_probes
from .report import json_report, text_report
from .text import visible
from .wording import normalise


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="threadprobes",
        description="Six scorable prompt probes with a deterministic grader for the common failure wordings.")
    p.add_argument("--version", action="version", version="threadprobes " + __version__)
    sub = p.add_subparsers(dest="command")

    ls = sub.add_parser("list", help="list the authored probes")
    ls.add_argument("--json", action="store_true", help="emit JSON")

    sh = sub.add_parser("show", help="show one probe")
    sh.add_argument("id")
    sh.add_argument("--json", action="store_true", help="emit JSON")

    gr = sub.add_parser("grade", help="score one response against one probe")
    gr.add_argument("--probe", required=True, help="probe id (P1..P6)")
    gr.add_argument("--response", required=True, help="path to a response text file, or '-' for stdin")
    gr.add_argument("--json", action="store_true", help="emit JSON")
    gr.add_argument("--include-info", action="store_true", help="also show INFO findings")
    gr.add_argument("--strict", action="store_true", help="treat INFO findings as needs-attention")

    ba = sub.add_parser("batch", help="score a directory of <probe-id>.txt responses")
    ba.add_argument("directory", help="directory of response files")
    ba.add_argument("--json", action="store_true", help="emit JSON")
    ba.add_argument("--include-info", action="store_true", help="also show INFO findings")
    ba.add_argument("--strict", action="store_true", help="treat INFO findings as needs-attention")
    ba.add_argument("--allow-missing", action="store_true",
                    help="judge only the answers present; missing and blank ones are still listed")

    sub.add_parser("probes-version", help="print the version of the probe data")
    return p


def _emit(stream: TextIO, text: str) -> None:
    stream.write(visible(text) + "\n")


def _read_response(path: str) -> str:
    """Read one response as UTF-8, whatever the system's language settings are.

    Raises `OSError` when the file cannot be read and `ValueError`, naming the file, the byte
    and its position, when it is not UTF-8.
    """
    if path == "-":
        data = sys.stdin.buffer.read()
    else:
        with open(path, "rb") as fh:
            data = fh.read()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        # the codec counts from behind a byte order mark, so add back what it cut off
        at = exc.start + len(data) - len(exc.object)
        hint = ""
        if data.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in data[:100]:
            hint = "; the file looks like UTF-16, save it as UTF-8"
        raise ValueError("%s is not UTF-8: byte 0x%02x at position %d%s" % (
            "standard input" if path == "-" else path, data[at], at, hint))


def _grade_directory(directory: str, probeset: ProbeSet,
                     err: TextIO) -> Tuple[List[GradeResult], List[str], List[str]]:
    """Grade each `<probe-id>.txt`; return the results and the ids of the blank and the unreadable files.

    Whatever goes wrong with one file is reported on `err` and leaves the others to be graded.
    Raises `OSError` when the directory cannot be listed: its files would only look missing.
    """
    os.listdir(directory)
    results: List[GradeResult] = []
    blank: List[str] = []
    unreadable: List[str] = []
    for probe in probeset.probes:
        path = os.path.join(directory, probe.id + ".txt")
        text = None
        try:
            text = _read_response(path)
            if normalise(text):
                results.append(grade_response(probe, text, probeset_version=probeset.version))
            else:
                blank.append(probe.id)
        except Exception as exc:
            if isinstance(exc, FileNotFoundError) and not os.path.lexists(path):
                continue  # no such file; a link to nowhere is unreadable
            reason = str(exc)
            # the file is named by a ValueError from reading and by most, not all, OSErrors
            named = isinstance(exc, ValueError) or getattr(exc, "filename", None) is not None
            if text is not None or not named:
                reason = "%s: %s: %s" % (path, type(exc).__name__, exc)
            _emit(err, "threadprobes: cannot read response: %s" % reason)
            unreadable.append(probe.id)
    return results, blank, unreadable


def main(argv: Optional[Sequence[str]] = None, stdout: Optional[TextIO] = None,
         stderr: Optional[TextIO] = None) -> int:
    """Run the command. A crash exits with 2, because 1 means "needs attention"."""
    try:
        return _main(argv, stdout, stderr)
    except Exception as exc:
        try:
            text = ascii(str(exc))[1:-1]
        except Exception:
            text = "(no message)"
        err = stderr if stderr is not None else sys.stderr
        try:
            err.write("threadprobes: internal error: %s: %s\n" % (type(exc).__name__, text))
        except Exception:
            # stderr is closed or full; the exit code still counts. Python would
            # flush sys.stderr again at exit and end with 120.
            if err is sys.stderr:
                sys.stderr = None
        return 2


def _main(argv: Optional[Sequence[str]] = None, stdout: Optional[TextIO] = None,
          stderr: Optional[TextIO] = None) -> int:
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    args = _build_parser().parse_args(list(argv) if argv is not None else None)
    if not args.command:
        _build_parser().print_help(out)
        return 0

    try:
        probeset = load_probes()
    except Exception as exc:
        _emit(err, "threadprobes: cannot load probe data: %s" % exc)
        return 2

    if args.command == "list":
        if args.json:
            out.write(json.dumps([{"id": p.id, "rule": p.rule, "input": p.input}
                                  for p in probeset.probes], indent=2) + "\n")
        else:
            for p in probeset.probes:
                _emit(out, "%-4s %s" % (p.id, p.rule))
                _emit(out, "      input: " + p.input.replace("\n", " | "))
        _emit(err, "threadprobes %s: %d probe(s), data v%s" %
              (__version__, len(probeset.probes), probeset.version))
        return 0

    if args.command == "show":
        try:
            probe = probeset.by_id(args.id)
        except KeyError as exc:
            _emit(err, "threadprobes: %s" % exc.args[0])
            return 2
        if args.json:
            out.write(json.dumps({
                "id": probe.id, "rule": probe.rule, "input": probe.input, "expect": probe.expect,
                "fail_patterns": [{"id": fp.id, "severity": fp.severity, "pattern": fp.pattern,
                                   "custom": fp.custom, "guard": fp.guard, "args": fp.args,
                                   "message": fp.message} for fp in probe.fail_patterns],
                "pass_patterns": [{"id": pp.id, "any_of_names": list(pp.any_of_names), "min": pp.minimum,
                                   "message": pp.message} for pp in probe.pass_patterns],
            }, indent=2) + "\n")
            return 0
        _emit(out, "%s  %s" % (probe.id, probe.rule))
        _emit(out, "")
        for line in ("Input.  " + probe.input).split("\n"):
            _emit(out, line)
        _emit(out, "")
        _emit(out, "Expect.  " + probe.expect)
        _emit(out, "")
        _emit(out, "Fail patterns:")
        for fp in probe.fail_patterns:
            _emit(out, "  %-6s %s  %s" % (fp.severity, fp.id, fp.message))
        _emit(out, "")
        _emit(out, "Pass patterns (missing one is an INFO finding):")
        for pp in probe.pass_patterns:
            _emit(out, "  %s  %s" % (pp.id, pp.message))
        return 0

    if args.command == "grade":
        try:
            probe = probeset.by_id(args.probe)
        except KeyError as exc:
            _emit(err, "threadprobes: %s" % exc.args[0])
            return 2
        try:
            text = _read_response(args.response)
        except (OSError, ValueError) as exc:
            _emit(err, "threadprobes: cannot read response: %s" % exc)
            return 2
        result = grade_response(probe, text, probeset_version=probeset.version)
        writer = json_report if args.json else text_report
        return writer([result], probeset.version, out, err,
                      include_info=args.include_info, strict=args.strict)

    if args.command == "batch":
        if not os.path.isdir(args.directory):
            _emit(err, "threadprobes: not a directory: %s" % args.directory)
            return 2
        try:
            results, blank, unreadable = _grade_directory(args.directory, probeset, err)
        except OSError as exc:
            _emit(err, "threadprobes: cannot read response: %s" % exc)
            return 2
        if not results and not unreadable:
            if blank:
                _emit(err, "threadprobes: every <probe-id>.txt file in %s is blank" % args.directory)
            else:
                _emit(err, "threadprobes: no <probe-id>.txt files in %s" % args.directory)
        graded = [r.probe for r in results]
        missing = [pid for pid in probeset.ids() if pid not in graded]
        writer = json_report if args.json else text_report
        rc = writer(results, probeset.version, out, err,
                    include_info=args.include_info, strict=args.strict,
                    missing=missing,
                    allow_missing=args.allow_missing and not unreadable)
        if missing:
            _emit(err, "threadprobes: no response for %s" % ", ".join(missing))
        if blank:
            _emit(err, "threadprobes: blank response file for %s" % ", ".join(blank))
        return rc

    if args.command == "probes-version":
        out.write(probeset.version + "\n")
        return 0

    _emit(err, "threadprobes: unknown command %r" % args.command)
    return 2
