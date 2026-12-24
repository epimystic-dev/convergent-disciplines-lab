"""Finding, Severity and Verdict: the surface every linter in this lab shares."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List


class Severity:
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    INFO = "INFO"
    ALL = ("HIGH", "MEDIUM", "INFO")


class Verdict:
    HEALTHY = "healthy"
    NEEDS_ATTENTION = "needs-attention"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


UNREAD = "CTR-000"
_ORDER = {s: i for i, s in enumerate(Severity.ALL)}


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    path: str          # the file it is about, as the user named it
    line: int          # 0 when it is about the whole file; for JSON, the number of the record
    claim: str         # the claim's id, or "" when it has none
    message: str
    hint: str = ""
    statement: str = ""     # the claim itself, shortened


def sort_findings(findings: Iterable[Finding]) -> List[Finding]:
    return sorted(findings, key=lambda f: (f.path, _ORDER[f.severity], f.line, f.rule_id, f.message))


def verdict_from(findings: Iterable[Finding], strict: bool = False) -> str:
    items = list(findings)
    severities = {f.severity for f in items if f.rule_id != UNREAD}
    if Severity.HIGH in severities:
        return Verdict.UNHEALTHY
    if any(f.rule_id == UNREAD for f in items):
        return Verdict.UNKNOWN
    return Verdict.NEEDS_ATTENTION if Severity.MEDIUM in severities or (strict and items) else Verdict.HEALTHY


def exit_code(v: str) -> int:
    return {Verdict.HEALTHY: 0, Verdict.NEEDS_ATTENTION: 1}.get(v, 2)
