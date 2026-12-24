"""The scanner.

Runs the fourteen rules against one or many already-parsed commitment records. GATE-000
reports every way a record departs from the schema, so a scan needs no separate validation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, Iterable, List, Optional

from .findings import Finding, Severity, Verdict, sort_findings, verdict_from
from .rules import ALL_RULES, Rule

# These two report that a record was not checked, so a run without them could pass one unread.
ALWAYS_ON = ("GATE-000", "GATE-010")


@dataclass(frozen=True)
class ScanResult(object):
    subject: str
    verdict: str
    findings: tuple
    as_of: Optional[date] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject": self.subject,
            "verdict": self.verdict,
            "as_of": self.as_of.isoformat() if self.as_of else None,
            "findings": [f.to_dict() for f in self.findings],
        }


def _subject(record: Dict[str, Any]) -> str:
    return str(record.get("id", "<unknown>"))


def scan_record(record: Dict[str, Any], disabled: Iterable[str] = (),
                as_of: Optional[date] = None) -> ScanResult:
    """Run every enabled rule against one commitment record.

    The record MUST be a JSON object; a non-dict record (bare string, number, null, list)
    is rejected at the entry with a ValueError that names the offending kind. `validate`
    remains the authoritative shape surface; this check keeps `scan` from crashing with
    an uninformative AttributeError far from the field that was wrong.

    `as_of` is the date the record is judged on; None means today. This is the only place
    that reads the clock, so a scan with a date gives the same result on any day.

    The rules in ALWAYS_ON cannot be disabled; the attempt is a ValueError.
    """
    if not isinstance(record, dict):
        raise ValueError(
            "commitment record must be a JSON object; got %s" % type(record).__name__)
    if as_of is None:
        as_of = date.today()
    disabled_set = set(disabled)
    for rule_id in ALWAYS_ON:
        if rule_id in disabled_set:
            raise ValueError("%s cannot be disabled, because it reports what was not checked" % rule_id)
    subject = _subject(record)
    all_findings: List[Finding] = []
    for rule in ALL_RULES:
        if rule.id in disabled_set:
            continue
        all_findings.extend(rule.check(record, subject, as_of=as_of))
    sorted_findings = tuple(sort_findings(all_findings))
    v = verdict_from(sorted_findings)
    return ScanResult(subject=subject, verdict=v, findings=sorted_findings, as_of=as_of)


def scan_records(records: Iterable[Dict[str, Any]], disabled: Iterable[str] = (),
                 as_of: Optional[date] = None) -> List[ScanResult]:
    out: List[ScanResult] = []
    for i, r in enumerate(records):
        try:
            out.append(scan_record(r, disabled, as_of))
        except ValueError as exc:
            raise ValueError("record %d: %s" % (i, exc))
        as_of = out[-1].as_of  # one date for the whole run, even across midnight
    return out


def rollup(results: Iterable[ScanResult]) -> str:
    """Roll a list of ScanResults to one verdict for the whole run."""
    highs, mediums = False, False
    for r in results:
        if r.verdict == Verdict.UNHEALTHY:
            highs = True
        elif r.verdict == Verdict.NEEDS_ATTENTION:
            mediums = True
    if highs:
        return Verdict.UNHEALTHY
    if mediums:
        return Verdict.NEEDS_ATTENTION
    return Verdict.HEALTHY
