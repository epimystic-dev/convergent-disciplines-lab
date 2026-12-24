"""The fourteen rules.

A `Rule` is a predicate over one commitment record that raises zero or more `Finding`s. The
rule ids are stable (GATE-000..GATE-013); the message of each rule names the field it
checked and why the discipline asks for it, so an outside reader can audit the rule set
without reading the code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional

from .findings import Finding, Severity
from .schema import Validator, load_schema


_STALE_REVIEW_DAYS = 365

# YYYY-MM-DD, optionally followed by "T" or a space and an ISO time.
_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})"
                   r"(?:[T ][0-9]{2}(?::?[0-9]{2}){0,2}(?:[.,][0-9]+)?"
                   r" ?(?:Z|[+-][0-9]{2}(?::?[0-9]{2})?)?)?")


@dataclass(frozen=True)
class Rule(object):
    """One rule. `check(record, subject, *, as_of=None)` returns its findings.

    `as_of` is the date the record is judged on. A rule never reads the clock: called without
    a date, GATE-009 compares the record's dates only with each other. `scan_record` always
    passes one.
    """

    id: str
    severity: str
    applies_to: str  # 'gate', 'target', or 'any'
    summary: str
    description: str
    check: Callable[..., List[Finding]]


def _subject(record: Dict[str, Any]) -> str:
    return str(record.get("id", "<unknown>"))


def _as_dict(value: Any) -> Dict[str, Any]:
    """Coerce a nested field to a dict so the rules never crash on wrong shape; GATE-000 reports shape errors."""
    return value if isinstance(value, dict) else {}


def _missing(value: Any) -> bool:
    """True for an absent or empty value; a string of nothing but spaces is empty."""
    return not value or (isinstance(value, str) and not value.strip())


def _clauses(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every escape clause, in place. One that is not an object declares nothing, so it reads as {}."""
    value = record.get("escape_clauses")
    return [_as_dict(item) for item in value] if isinstance(value, list) else []


def _same_name(a: Any, b: Any) -> bool:
    return str(a).strip().casefold() == str(b).strip().casefold()


def read_date(value: Any) -> Optional[date]:
    """The date in `YYYY-MM-DD`, with or without a time after it; None if it cannot be read.

    Built from the three numbers, because what `date.fromisoformat` accepts depends on the
    Python version.
    """
    match = _DATE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


@lru_cache(maxsize=1)
def _validator() -> Validator:
    return Validator(load_schema())


def _rule_000(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    # A required text of only spaces is empty, so minLength has to see it that way.
    view = {k: "" if isinstance(v, str) and _missing(v) else v for k, v in record.items()}
    # Two errors belong to the rule that already reports them.
    if view.get("kind") is not None:
        view["kind"] = "gate"  # GATE-010
    view.setdefault("committed_at", "")  # GATE-005
    return [Finding("GATE-000", Severity.HIGH, subject,
                    "the record does not match the commitment schema at %s: %s." % (path, message))
            for path, message in _validator().errors(view)]


def _rule_001(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    if record.get("kind") == "gate" and _missing(record.get("trigger")):
        return [Finding("GATE-001", Severity.HIGH, subject,
                        "a gate without a trigger is a hope: declare the condition the commitment binds under.")]
    return []


def _rule_002(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    if record.get("kind") != "gate":
        return []
    if _missing(record.get("enforcer")):
        return [Finding("GATE-002", Severity.HIGH, subject,
                        "a gate without an enforcer is a wish: name who or what checks and enforces it.")]
    enf = _as_dict(record.get("enforcer"))
    if _missing(enf.get("named")) and enf.get("kind") != "self-attested":
        return [Finding("GATE-002", Severity.HIGH, subject,
                        "the enforcer is not named; without enforcer.named a reader cannot tell who checks and enforces the gate.")]
    return []


def _rule_003(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    enf = _as_dict(record.get("enforcer"))
    if record.get("kind") == "gate" and enf.get("kind") == "self-attested":
        return [Finding("GATE-003", Severity.MEDIUM, subject,
                        "the enforcer is self-attested; an independent reviewer, a regulator or a contractual enforcer is stronger.")]
    return []


def _rule_004(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    out = []
    for i, clause in enumerate(_clauses(record)):
        if clause.get("competitor_contingent"):
            if _missing(clause.get("named_competitor")) or _missing(clause.get("trigger_metric")):
                out.append(Finding("GATE-004", Severity.MEDIUM, subject,
                                   "escape_clauses[%d] is competitor-contingent but does not name the competitor and the trigger metric; "
                                   "a competitor-contingent clause without a named signal is unverifiable." % i))
    return out


def _rule_005(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    out = []
    if _missing(record.get("committed_at")):
        out.append(Finding("GATE-005", Severity.MEDIUM, subject,
                           "no committed_at date; a commitment with no date cannot be aged, cited or compared across versions."))
    if _missing(record.get("last_reviewed_at")):
        out.append(Finding("GATE-005", Severity.MEDIUM, subject,
                           "no last_reviewed_at date; a commitment that has never been reviewed cannot be shown current."))
    return out


def _rule_006(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    if record.get("kind") == "gate" and _missing(record.get("dependencies")):
        return [Finding("GATE-006", Severity.INFO, subject,
                        "no dependencies declared; a gate whose binding depends on other facts (model-capability thresholds, "
                        "legal regimes, operational partners) should name those dependencies for an auditor.")]
    return []


def _rule_007(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    clauses = _clauses(record)
    trig = _as_dict(record.get("trigger"))
    if record.get("kind") == "target":
        field, bound = "target_metric", record.get("target_metric")
    else:
        field, bound = "trigger.metric", trig.get("metric")
    if _missing(bound):
        if clauses and record.get("kind") == "gate":
            return [Finding("GATE-007", Severity.HIGH, subject,
                            "the gate has %d escape clause(s) but no trigger.metric; no clause can be shown to be narrower than a "
                            "trigger nobody has named." % len(clauses))]
        return []  # a target without a target_metric is GATE-008
    subs = trig.get("sub_metrics")
    allowed = [bound] + (subs if isinstance(subs, list) else [])
    out = []
    for i, clause in enumerate(clauses):
        value = clause.get("scope")
        if _missing(value) and not clause.get("competitor_contingent"):
            value = clause.get("trigger_metric")
        if _missing(value):
            out.append(Finding("GATE-007", Severity.HIGH, subject,
                               "escape_clauses[%d] has no scope; without one it can be read as nullifying the whole commitment "
                               "(%s is '%s')." % (i, field, bound)))
        elif not any(_same_name(value, name) for name in allowed):
            out.append(Finding("GATE-007", Severity.HIGH, subject,
                               "escape_clauses[%d] is scoped to '%s' but %s is '%s' and trigger.sub_metrics does not list it; the clause "
                               "can be read as expanding the exemption beyond what was stated." % (i, value, field, bound)))
    return out


def _rule_008(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    if record.get("kind") != "target":
        return []
    out = []
    if _missing(record.get("target_metric")):
        out.append(Finding("GATE-008", Severity.HIGH, subject,
                           "a target without a target_metric: name the measurable the organisation commits to."))
    if _missing(record.get("target_deadline")):
        out.append(Finding("GATE-008", Severity.HIGH, subject,
                           "a target without a target_deadline: without a date, a target cannot be shown met or missed."))
    return out


def _rule_009(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    committed = read_date(record.get("committed_at"))
    reviewed = read_date(record.get("last_reviewed_at"))
    out = []
    if as_of and reviewed and (as_of - reviewed).days > _STALE_REVIEW_DAYS:
        out.append(Finding("GATE-009", Severity.MEDIUM, subject,
                           "last_reviewed_at is more than %d days before %s; a commitment that has not been reviewed in over a year is "
                           "treated as stale unless the organisation re-publishes it." % (_STALE_REVIEW_DAYS, as_of.isoformat())))
    if committed and reviewed and reviewed < committed:
        out.append(Finding("GATE-009", Severity.MEDIUM, subject,
                           "last_reviewed_at is before committed_at: the dates do not describe a plausible timeline."))
    for name, value in (("committed_at", committed), ("last_reviewed_at", reviewed)):
        if as_of and value and value > as_of:
            out.append(Finding("GATE-009", Severity.MEDIUM, subject,
                               "%s is after %s, the date of this scan; it cannot record something that has already happened."
                               % (name, as_of.isoformat())))
    return out


def _rule_010(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    kind = record.get("kind")
    if kind in (None, "gate", "target"):
        return []
    return [Finding("GATE-010", Severity.HIGH, subject,
                    "unknown kind '%s'; a commitment must be a 'gate' (promise not to do X) or a 'target' (promise to do X)." % kind)]


def _rule_011(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    if record.get("kind") != "gate":
        return []
    raw = record.get("trigger")
    if _missing(raw):
        return []
    trig = _as_dict(raw)
    if not _missing(trig.get("metric")):
        return []
    if trig.get("measurable") is False and not _missing(trig.get("measurement_window")):
        return [Finding("GATE-011", Severity.INFO, subject,
                        "the trigger is declared not measurable and has no metric; it is revisited on the stated measurement_window, "
                        "but an auditor cannot check it.")]
    return [Finding("GATE-011", Severity.MEDIUM, subject,
                    "the trigger names no metric; a prose-only trigger cannot be checked by an auditor.")]


def _rule_012(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    if record.get("externally_verifiable") is True:
        enf = _as_dict(record.get("enforcer"))
        if _missing(enf.get("external_check")):
            return [Finding("GATE-012", Severity.MEDIUM, subject,
                            "externally_verifiable is true but the enforcer has no external_check; name the external audit, API, log or report "
                            "that an outside reader can consult.")]
    return []


def _rule_013(record: Dict[str, Any], subject: str, *, as_of: Optional[date] = None) -> List[Finding]:
    out = []
    for name in ("committed_at", "last_reviewed_at", "target_deadline"):
        value = record.get(name)
        if isinstance(value, str) and not _missing(value) and read_date(value) is None:
            out.append(Finding("GATE-013", Severity.MEDIUM, subject,
                               "%s is '%s', which is not a readable date; write it as YYYY-MM-DD so it can be checked." % (name, value)))
    return out


ALL_RULES: List[Rule] = [
    Rule("GATE-000", Severity.HIGH, "any",
         "a record must match the commitment schema",
         "A field that is absent or has the wrong shape cannot be checked, so the record is never healthy. The "
         "rule fires once per schema error, with its path. A wrong kind is left to GATE-010 and an absent "
         "committed_at to GATE-005.",
         _rule_000),
    Rule("GATE-001", Severity.HIGH, "gate",
         "a gate must declare a trigger",
         "A gate (a promise not to do X) must state the condition under which it binds. Without a trigger "
         "the commitment is a hope and cannot be audited.",
         _rule_001),
    Rule("GATE-002", Severity.HIGH, "gate",
         "a gate must declare an enforcer",
         "A gate must name who or what checks and enforces it: an independent reviewer, a regulator or a "
         "contractual counterparty, in enforcer.named. A self-attested gate needs no name, because the "
         "organisation is its enforcer; GATE-003 reports that weakness.",
         _rule_002),
    Rule("GATE-003", Severity.MEDIUM, "gate",
         "a self-attested enforcer is a weak enforcer",
         "A gate whose enforcer is the organisation itself is weaker than one whose enforcer is an independent "
         "party; the finding flags the structure, not the organisation.",
         _rule_003),
    Rule("GATE-004", Severity.MEDIUM, "any",
         "a competitor-contingent clause must name the competitor and the metric",
         "An escape clause that nullifies the gate conditional on a competitor's behaviour must name the "
         "competitor and the measurable signal; without them the clause is unverifiable.",
         _rule_004),
    Rule("GATE-005", Severity.MEDIUM, "any",
         "a commitment must have a committed_at and a last_reviewed_at date",
         "Dates are what let a commitment be aged, cited and compared across versions. The rule fires once "
         "per missing date.",
         _rule_005),
    Rule("GATE-006", Severity.INFO, "gate",
         "a gate without declared dependencies is incomplete",
         "A gate whose binding depends on other facts (capability thresholds, legal regimes, operational "
         "partners) should name those dependencies so an auditor can watch them.",
         _rule_006),
    Rule("GATE-007", Severity.HIGH, "any",
         "an escape clause must be scoped to what the commitment is about",
         "An escape clause must name, in scope, the metric the commitment is bound to (trigger.metric for a "
         "gate, target_metric for a target) or one listed in trigger.sub_metrics. Without a scope, or with "
         "another one, it can be read as expanding the exemption beyond what the audience was told. If scope "
         "is blank, trigger_metric is used instead, except on a competitor-contingent clause, where it names "
         "the competitor's signal. A gate with escape clauses but no trigger.metric is reported once.",
         _rule_007),
    Rule("GATE-008", Severity.HIGH, "target",
         "a target must declare a metric and a deadline",
         "A target (a promise to do X) is empty without a measurable and a date; the rule fires once per "
         "missing field.",
         _rule_008),
    Rule("GATE-009", Severity.MEDIUM, "any",
         "dates that are stale, out of order or in the future",
         "A commitment that has not been reviewed in over a year on the date of the scan is treated as stale; "
         "a review date before the commitment date, or either date after the date of the scan, indicates a "
         "timeline inconsistency.",
         _rule_009),
    Rule("GATE-010", Severity.HIGH, "any",
         "unknown kind",
         "A commitment must be a 'gate' or a 'target'; any other kind is a schema violation that an auditor "
         "cannot interpret.",
         _rule_010),
    Rule("GATE-011", Severity.MEDIUM, "gate",
         "a gate's trigger must be measurable",
         "A trigger that names no metric cannot be checked by an auditor, even if it is marked measurable. "
         "The finding is INFO instead of MEDIUM when the trigger is declared measurable=false and gives a "
         "measurement_window.",
         _rule_011),
    Rule("GATE-012", Severity.MEDIUM, "any",
         "externally_verifiable requires an external_check",
         "A commitment that claims to be externally verifiable must name the external audit, API, log or "
         "report an outside reader can consult.",
         _rule_012),
    Rule("GATE-013", Severity.MEDIUM, "any",
         "a date must be readable",
         "committed_at, last_reviewed_at and target_deadline must be written as YYYY-MM-DD, optionally "
         "followed by a time. A date that cannot be read cannot be compared, so GATE-009 would pass over it. "
         "The rule fires once per unreadable date.",
         _rule_013),
]


def by_id(rule_id: str) -> Rule:
    for r in ALL_RULES:
        if r.id == rule_id:
            return r
    raise KeyError("no rule with id %r" % rule_id)
