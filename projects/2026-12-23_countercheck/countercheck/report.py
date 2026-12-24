"""Text and JSON output."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from typing import Any, Dict, List, Set, TextIO, Tuple

from . import __version__
from .findings import Finding, Severity
from .scan import PHRASES, InputReport, ScanResult
from .text import visible


MANY = 5                          # so many findings of one rule are shown one by one, and the rest as a number
TEXTS = 20                        # ... and so many texts for a person to read


def shown(result: ScanResult, include_info: bool) -> List[Finding]:
    return [f for f in result.findings if include_info or f.severity != Severity.INFO]


def _columns(info: InputReport) -> str:
    parts: Dict[str, None] = {}
    for roles in info.columns:
        for role, labels in roles.items():
            more = " and %d more" % (len(labels) - 3) if len(labels) > 3 else ""
            parts["%s = %s%s" % (role, " + ".join(labels[:3]), more)] = None
    return "; ".join(parts)


def _where(info: InputReport, path: str, line: int, claim: str) -> str:
    fmt = info.format if path == info.source or not info.compared else info.compared["format"]
    where = "%s %d" % ("record" if fmt == "json" else "line", line) if line else "whole file"
    return where + (" of %s" % visible(path) if path != info.source else "") + (" (%s)" % visible(claim) if claim else "")


def _settings(s: Dict[str, Any]) -> str:
    parts: List[str] = []
    if s["dates"]:
        parts.append("dates are read %s first (%s)" % ("day" if s["dates"] == "dmy" else "month", s["dates"]))
    parts += ["%s means %s" % (word, meaning) for word, meaning in s["words"].items()]
    if s["rules_off"]:
        parts.append("%s switched off, %d finding(s) left out" % (", ".join(s["rules_off"]), s["left_out"]))
    return "; ".join(parts)


def write_text(result: ScanResult, out: TextIO, include_info: bool) -> None:
    aside = "" if result.strict else PHRASES                       # a note among the texts to read, unless it counts
    items = [f for f in shown(result, include_info) if f.rule_id != aside]
    named = [i.source for i in result.inputs]
    for info in result.inputs:
        out.write("%s: %d claim(s)\n" % (visible(info.source), info.claims))
        if info.columns:
            out.write("  read as: %s\n" % visible(_columns(info)))
        if info.columns_not_used:
            out.write("  not used: %s\n" % visible(", ".join(info.columns_not_used)))
        hinted: Set[Tuple[str, str]] = set()
        here = [f for f in items if f.path == info.source or f.path not in named]
        total = Counter((f.path, f.rule_id, f.severity) for f in here)
        done: Counter[Tuple[str, str, str]] = Counter()
        for f in here:
            key = f.path, f.rule_id, f.severity
            done[key] += 1
            if done[key] > MANY:
                if done[key] == MANY + 1:
                    out.write("  %-6s %s and %d more; --json lists them all\n" % (f.severity, f.rule_id, total[key] - MANY))
                continue
            out.write("  %-6s %s %s: %s\n" % (f.severity, f.rule_id, _where(info, f.path, f.line, f.claim or f.statement), visible(f.message)))
            if f.hint and (f.rule_id, f.hint) not in hinted:
                hinted.add((f.rule_id, f.hint))
                out.write("         hint: %s\n" % visible(f.hint))
        if info.to_read:
            out.write("  for you to read (this changes no verdict):\n")
        for t in info.to_read[:TEXTS]:
            out.write("    %s: %s\n" % (_where(info, t["path"], t["line"], t["claim"]), visible(t["message"])))
        if len(info.to_read) > TEXTS:
            out.write("    and %d more; --json lists them all\n" % (len(info.to_read) - TEXTS))
        states = ["%d %s" % (n, s) for s, n in info.states.items() if n]
        if states:
            out.write("  states: %s\n" % ", ".join(states))
        if info.compared:
            out.write("  compared with %s: %d matched, %d new, %d gone\n" % (
                visible(info.compared["with"]), info.compared["matched"], info.compared["new"], info.compared["gone"]))
        for n in info.notes:
            out.write("  note: %s\n" % visible(n))
        settings = _settings(info.settings)
        if settings:
            out.write("  settings: %s\n" % visible(settings))
        for p in info.passed_over:
            out.write("  passed over: %s\n" % visible(p))
    hidden = len([f for f in result.findings if f.rule_id != aside]) - len(items)
    if hidden:
        out.write("%d note(s) not shown; --include-info shows them\n" % hidden)
    out.write("verdict: %s\n" % result.verdict)


def as_dict(result: ScanResult, include_info: bool) -> Dict[str, Any]:
    items = shown(result, include_info)
    counts = {s: 0 for s in Severity.ALL}
    for f in result.findings:
        counts[f.severity] += 1
    return {"tool": "countercheck", "version": __version__,
            "source": ", ".join(i.source for i in result.inputs),
            "findings": [asdict(f) for f in items],
            "summary": {"verdict": result.verdict, "claims": sum(i.claims for i in result.inputs),
                        "today": result.today.isoformat() if result.today else None,
                        "by_severity": counts, "not_shown": len(result.findings) - len(items),
                        "inputs": [asdict(i) for i in result.inputs]}}


def write_json(result: ScanResult, out: TextIO, include_info: bool) -> None:
    out.write(json.dumps(as_dict(result, include_info), indent=2, ensure_ascii=True) + "\n")
