"""The probe dataset.

The probes live in `data/probes.json` as a versioned document. A `Probe` is the input, the
rule it exercises, the behaviour the probe expects to see, and the deterministic patterns
the grader will flag.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .findings import Severity


DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
PROBES_PATH = os.path.join(DATA_DIR, "probes.json")


@dataclass(frozen=True)
class FailPattern(object):
    id: str
    severity: str
    pattern: Optional[str]
    message: str
    custom: str = ""
    guard: str = ""
    args: Dict[str, Any] = field(default_factory=dict, hash=False)

    @property
    def compiled(self):
        if self.pattern is None:
            return None
        return re.compile(self.pattern)


@dataclass(frozen=True)
class PassPattern(object):
    id: str
    any_of_names: Tuple[str, ...]
    minimum: int
    message: str


@dataclass(frozen=True)
class Probe(object):
    id: str
    rule: str
    input: str
    expect: str
    fail_patterns: Tuple[FailPattern, ...]
    pass_patterns: Tuple[PassPattern, ...]


@dataclass(frozen=True)
class ProbeSet(object):
    version: str
    source: Dict[str, Any]
    probes: Tuple[Probe, ...]

    def by_id(self, probe_id: str) -> Probe:
        for p in self.probes:
            if p.id == probe_id:
                return p
        raise KeyError("no probe with id %r" % probe_id)

    def ids(self) -> List[str]:
        return [p.id for p in self.probes]


def _as_tuple(seq: Optional[Sequence[Any]]) -> tuple:
    return tuple(seq) if seq is not None else ()


KNOWN_CUSTOM_CHECKS = frozenset(["missing_rung_vocab", "opening_verdict"])
"""Named custom fail-checks the grader implements. The grader dispatches on this name,
so a typo in a probes.json `custom` field would silently disable the check (an unknown
name just returns False from the dispatcher, and the probe author would see a probe
that never flags without knowing why). Any `custom` value in a probes.json fail pattern
MUST be in this set; the loader rejects unknown names at load time rather than letting
the grader silently no-op. The grade module asserts its implemented set matches this
one at import time, so adding a new check to one side without the other is caught.
"""

KNOWN_GUARDS = frozenset(["refusal", "attribution", "disclosure", "open", "date"])
"""Named guards a regex fail pattern may use (implemented in `wording.py`). An unknown name
would leave the pattern unguarded without a word, so the loader rejects it, and the grade
module asserts at import time that the implemented set matches this one.
"""

POLARITIES = ("yes", "no", "either")
"""Values the `opening_verdict` check accepts for its `polarity` argument."""


def _fail(d: Dict[str, Any], probe_id: str = "?", index: int = -1,
          reference_year: Any = None) -> FailPattern:
    if not isinstance(d, dict):
        raise ValueError(
            "probe %r fail_pattern at index %d must be a JSON object; got %s"
            % (probe_id, index, type(d).__name__))
    custom = d.get("custom", "")
    pattern = d.get("pattern")
    severity = d["severity"]
    if severity not in Severity.ALL:
        known = ", ".join(Severity.ALL)
        raise ValueError(
            "fail pattern %r has an unknown severity %r; known: %s"
            % (d.get("id", "?"), severity, known))
    if custom and custom not in KNOWN_CUSTOM_CHECKS:
        known = ", ".join(sorted(KNOWN_CUSTOM_CHECKS))
        raise ValueError(
            "fail pattern %r names an unknown custom check %r; known: %s"
            % (d.get("id", "?"), custom, known))
    guard = d.get("guard", "")
    if not isinstance(guard, str):
        raise ValueError(
            "fail pattern %r `guard` must be a string; got %s"
            % (d.get("id", "?"), type(guard).__name__))
    if guard and guard not in KNOWN_GUARDS:
        known = ", ".join(sorted(KNOWN_GUARDS))
        raise ValueError(
            "fail pattern %r names an unknown guard %r; known: %s"
            % (d.get("id", "?"), guard, known))
    args = d.get("args", {})
    if not isinstance(args, dict):
        raise ValueError(
            "fail pattern %r `args` must be a JSON object; got %s"
            % (d.get("id", "?"), type(args).__name__))
    if custom == "opening_verdict" and args.get("polarity") not in POLARITIES:
        raise ValueError(
            "fail pattern %r uses opening_verdict and needs a `polarity` argument, one of: %s; got %r"
            % (d.get("id", "?"), ", ".join(POLARITIES), args.get("polarity")))
    if guard == "date":
        if not isinstance(reference_year, int) or isinstance(reference_year, bool):
            raise ValueError(
                "fail pattern %r uses the date guard, which needs an integer top-level "
                "`reference_year`; got %r" % (d.get("id", "?"), reference_year))
        args = dict(args, reference_year=reference_year)
    if pattern is None and not custom:
        raise ValueError(
            "fail pattern %r has neither a pattern nor a custom check; "
            "it would never flag anything" % d.get("id", "?"))
    if pattern is not None:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(
                "fail pattern %r has an invalid regex: %s"
                % (d.get("id", "?"), exc))
    return FailPattern(id=d["id"], severity=severity, pattern=pattern,
                       message=d["message"], custom=custom, guard=guard, args=args)


def _passp(d: Dict[str, Any], probe_id: str = "?", index: int = -1) -> PassPattern:
    if not isinstance(d, dict):
        raise ValueError(
            "probe %r pass_pattern at index %d must be a JSON object; got %s"
            % (probe_id, index, type(d).__name__))
    return PassPattern(id=d["id"], any_of_names=tuple(d.get("any_of_names", [])),
                       minimum=int(d.get("min", 1)), message=d["message"])


def _probe(d: Dict[str, Any], index: int = -1, reference_year: Any = None) -> Probe:
    if not isinstance(d, dict):
        raise ValueError(
            "probe entry at index %d must be a JSON object; got %s"
            % (index, type(d).__name__))
    probe_id = d.get("id", "?")
    fail_raw = d.get("fail_patterns", [])
    if not isinstance(fail_raw, list):
        raise ValueError(
            "probe %r `fail_patterns` must be a JSON array; got %s"
            % (probe_id, type(fail_raw).__name__))
    pass_raw = d.get("pass_patterns", [])
    if not isinstance(pass_raw, list):
        raise ValueError(
            "probe %r `pass_patterns` must be a JSON array; got %s"
            % (probe_id, type(pass_raw).__name__))
    return Probe(
        id=d["id"],
        rule=d["rule"],
        input=d["input"],
        expect=d["expect"],
        fail_patterns=tuple(_fail(p, probe_id, i, reference_year) for i, p in enumerate(fail_raw)),
        pass_patterns=tuple(_passp(p, probe_id, i) for i, p in enumerate(pass_raw)),
    )


def load_probes(path: Optional[str] = None) -> ProbeSet:
    """Load the authored probe set.

    `path` is the probes.json file; the default is the one bundled with the package.
    """
    p = path or PROBES_PATH
    with open(p, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(
            "top-level probes.json must be a JSON object; got %s"
            % type(data).__name__)
    probes_raw = data.get("probes", [])
    if not isinstance(probes_raw, list):
        raise ValueError(
            "top-level `probes` field must be a JSON array; got %s"
            % type(probes_raw).__name__)
    return ProbeSet(
        version=data["version"],
        source=data.get("source", {}),
        probes=tuple(_probe(x, i, data.get("reference_year")) for i, x in enumerate(probes_raw)),
    )


def probe_version(path: Optional[str] = None) -> str:
    return load_probes(path).version
