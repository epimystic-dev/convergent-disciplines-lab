"""Report rendering.

The text report shows every character outside printable ASCII as `<U+XXXX>` so a console on
a legacy code page can still write it. The JSON report sends ASCII-escaped payloads for the
same reason - a `--json` pipe is unreadable if the writer crashes.
"""

from __future__ import annotations

import json
from typing import Dict, Iterable, List, Optional, Sequence, TextIO

from . import __version__
from .findings import Finding, Severity, Verdict, exit_code
from .grade import GradeResult, rollup
from .text import visible


def _emit(stream: TextIO, text: str) -> None:
    stream.write(visible(text) + "\n")


def _overall(results: List[GradeResult], strict: bool, missing: Optional[Sequence[str]],
             allow_missing: bool) -> str:
    """The verdict for the run: a missing answer makes it `unknown` unless one is unhealthy."""
    v = rollup(results)
    if missing and not allow_missing and v != Verdict.UNHEALTHY:
        return Verdict.UNKNOWN
    if strict and v == Verdict.HEALTHY:
        if any(f.severity == Severity.INFO for r in results for f in r.findings):
            return Verdict.NEEDS_ATTENTION
    return v


def text_report(results: List[GradeResult], probeset_version: str, out: TextIO, err: TextIO,
                include_info: bool = False, strict: bool = False,
                missing: Optional[Sequence[str]] = None, allow_missing: bool = False) -> int:
    """Write a human-readable report. Findings on stdout, summary on stderr."""
    v = _overall(results, strict, missing, allow_missing)
    for r in results:
        _emit(out, "")
        _emit(out, "%s  %s" % (r.probe, r.verdict))
        shown = [f for f in r.findings if f.severity != Severity.INFO or include_info or strict]
        if r.verdict == Verdict.UNKNOWN:
            _emit(out, "  (blank answer; nothing to grade)")
        elif not shown:
            _emit(out, "  (no flag pattern matched)")
            continue
        for f in shown:
            _emit(out, "  %-6s %-28s %s" % (f.severity, f.code, f.message))
    _emit(err, "threadprobes %s: %s; %d probe(s) over probes v%s" %
          (__version__, v, len(results), probeset_version))
    return exit_code(v)


def json_report(results: List[GradeResult], probeset_version: str, out: TextIO, err: TextIO,
                include_info: bool = False, strict: bool = False,
                missing: Optional[Sequence[str]] = None, allow_missing: bool = False) -> int:
    """Write a JSON report. One payload on stdout, one summary line on stderr."""
    v = _overall(results, strict, missing, allow_missing)
    payload = {
        "tool": "threadprobes",
        "version": __version__,
        "probes_version": probeset_version,
        "verdict": v,
        "results": [],
        "scope": "wording coverage only; the grader does not judge reasoning.",
    }
    if missing is not None:
        payload["missing"] = list(missing)
    for r in results:
        shown = [f for f in r.findings if f.severity != Severity.INFO or include_info or strict]
        d = dict(r.to_dict())
        d["findings"] = [f.to_dict() for f in shown]
        payload["results"].append(d)
    out.write(json.dumps(payload, indent=2) + "\n")
    _emit(err, "threadprobes %s: %s; %d probe(s) over probes v%s" %
          (__version__, v, len(results), probeset_version))
    return exit_code(v)
