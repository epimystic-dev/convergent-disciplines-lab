"""The README's library example must execute, and its rule table must match the rules."""

from __future__ import annotations

import re
import unittest
from datetime import date

from gatecheck import ALL_RULES, scan_record
from gatecheck.findings import Verdict
from tests.support import read_readme, run_readme_example


class ReadmeExample(unittest.TestCase):
    def test_library_example(self):
        record = {
            "id": "ex-pause-under-threshold",
            "title": "No deployment above a measurable threshold",
            "kind": "gate",
            "committed_at": "2026-04-15",
            "last_reviewed_at": "2026-10-01",
            "trigger": {"metric": "bio-uplift-benchmark-v1", "threshold": 0.08, "measurable": True},
            "enforcer": {"kind": "independent-reviewer", "named": "External Review Panel"},
            "dependencies": [{"kind": "benchmark", "statement": "the benchmark remains valid"}],
        }
        result = scan_record(record, as_of=date(2026, 12, 1))
        self.assertEqual(result.verdict, Verdict.HEALTHY)
        self.assertEqual(result.findings, ())

    def test_printed_example_runs_as_printed(self):
        result = run_readme_example()["result"]
        self.assertEqual(result.verdict, Verdict.HEALTHY)
        self.assertEqual(result.findings, ())


class ReadmeRuleTable(unittest.TestCase):
    def test_every_rule_is_listed_with_its_severity_and_kind(self):
        rows = re.findall(r"^\| `(GATE-\d{3})` \| ([A-Z]+)(?: or INFO)? \| (\w+) \|", read_readme(), re.M)
        self.assertEqual(rows, [(r.id, r.severity, r.applies_to) for r in ALL_RULES])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
