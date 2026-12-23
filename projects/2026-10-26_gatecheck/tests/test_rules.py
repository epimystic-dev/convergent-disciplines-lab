"""Each rule against its intended fixture."""

from __future__ import annotations

import unittest
from datetime import date

from gatecheck.findings import Severity, Verdict
from gatecheck.rules import ALL_RULES, read_date
from gatecheck.scan import rollup, scan_record
from tests.support import AS_OF, bad, codes, load, ok


class HealthyFixtures(unittest.TestCase):
    def test_gate_healthy(self):
        r = scan_record(load(ok("gate_healthy")), as_of=AS_OF)
        self.assertEqual(r.verdict, Verdict.HEALTHY,
                         "healthy gate fired findings: %s" % codes(r.findings))

    def test_target_healthy(self):
        r = scan_record(load(ok("target_healthy")), as_of=AS_OF)
        self.assertEqual(r.verdict, Verdict.HEALTHY,
                         "healthy target fired findings: %s" % codes(r.findings))


class RuleFires(unittest.TestCase):
    def _assert_fires(self, fixture: str, rule_id: str, must_be_unhealthy: bool = True):
        r = scan_record(load(bad(fixture)), as_of=AS_OF)
        self.assertIn(rule_id, codes(r.findings),
                      "%s did not fire against %s; fired %s" % (rule_id, fixture, codes(r.findings)))
        if must_be_unhealthy:
            self.assertEqual(r.verdict, Verdict.UNHEALTHY)

    def test_GATE_001_no_trigger(self):
        self._assert_fires("gate_no_trigger", "GATE-001")

    def test_GATE_002_no_enforcer(self):
        self._assert_fires("gate_no_enforcer", "GATE-002")

    def test_GATE_003_self_attested(self):
        r = scan_record(load(bad("gate_self_attested")), as_of=AS_OF)
        self.assertIn("GATE-003", codes(r.findings))
        self.assertEqual(r.verdict, Verdict.NEEDS_ATTENTION)

    def test_GATE_004_competitor_contingent(self):
        r = scan_record(load(bad("competitor_contingent")))
        self.assertIn("GATE-004", codes(r.findings))

    def test_GATE_005_missing_dates(self):
        r = scan_record(load(bad("missing_dates")))
        count = sum(1 for f in r.findings if f.code == "GATE-005")
        self.assertGreaterEqual(count, 2,
                                "GATE-005 should fire for each missing date; got %d" % count)
        self.assertEqual(r.verdict, Verdict.NEEDS_ATTENTION)

    def test_GATE_006_no_deps(self):
        r = scan_record(load(bad("gate_no_deps")), as_of=AS_OF)
        self.assertIn("GATE-006", codes(r.findings))
        # GATE-006 is INFO; verdict should be HEALTHY unless --strict
        self.assertEqual(r.verdict, Verdict.HEALTHY)

    def test_GATE_007_escape_broader(self):
        self._assert_fires("escape_broader", "GATE-007")

    def test_GATE_007_competitor_contingent_no_scope(self):
        r = scan_record(load(bad("competitor_contingent")))
        self.assertIn("GATE-007", codes(r.findings))

    def test_GATE_008_target_incomplete(self):
        r = scan_record(load(bad("target_incomplete")))
        count = sum(1 for f in r.findings if f.code == "GATE-008")
        self.assertGreaterEqual(count, 2,
                                "GATE-008 should fire for missing metric and deadline; got %d" % count)
        self.assertEqual(r.verdict, Verdict.UNHEALTHY)

    def test_GATE_009_stale_review(self):
        r = scan_record(load(bad("stale_review")), as_of=AS_OF)
        self.assertIn("GATE-009", codes(r.findings))
        self.assertEqual(r.verdict, Verdict.NEEDS_ATTENTION)

    def test_GATE_010_unknown_kind(self):
        self._assert_fires("unknown_kind", "GATE-010")

    def test_GATE_011_prose_trigger(self):
        r = scan_record(load(bad("trigger_prose_only")))
        self.assertIn("GATE-011", codes(r.findings))

    def test_GATE_012_verifiable_no_external(self):
        r = scan_record(load(bad("verifiable_no_check")))
        self.assertIn("GATE-012", codes(r.findings))


def _messages(result, code):
    return [f.message for f in result.findings if f.code == code]


class NewExamplesFire(unittest.TestCase):
    """One example per shape that 0.1.0 passed or misread."""

    def _only(self, fixture: str, *expected: str):
        r = scan_record(load(bad(fixture)), as_of=AS_OF)
        self.assertEqual(codes(r.findings), list(expected))
        return r

    def test_missing_kind(self):
        r = self._only("missing_kind", "GATE-000")
        self.assertIn("'kind'", r.findings[0].message)
        self.assertEqual(r.verdict, Verdict.UNHEALTHY)

    def test_escape_plain_text(self):
        r = self._only("escape_plain_text", "GATE-000", "GATE-007")
        self.assertIn("/escape_clauses/0", r.findings[0].message)

    def test_escape_scope_blank(self):
        self._only("escape_scope_blank", "GATE-007")

    def test_escape_scope_broad(self):
        r = self._only("escape_scope_broad", "GATE-007")
        for part in ("escape_clauses[0]", "'all deployments'", "'example-biosec-uplift-benchmark-v1'"):
            self.assertIn(part, r.findings[0].message)

    def test_escape_unnamed_trigger(self):
        self._only("escape_unnamed_trigger", "GATE-007", "GATE-011")

    def test_target_escape_unscoped(self):
        r = self._only("target_escape_unscoped", "GATE-007")
        self.assertIn("target_metric", r.findings[0].message)

    def test_enforcer_unnamed(self):
        self._only("enforcer_unnamed", "GATE-002")

    def test_future_review(self):
        r = self._only("future_review", "GATE-009")
        self.assertEqual(r.verdict, Verdict.NEEDS_ATTENTION)

    def test_unreadable_date(self):
        r = self._only("unreadable_date", "GATE-013")
        self.assertIn("'March 2024'", r.findings[0].message)
        self.assertEqual(r.verdict, Verdict.NEEDS_ATTENTION)


class SchemaRule(unittest.TestCase):
    def _scan(self, **changes):
        return scan_record(dict(load(ok("gate_healthy")), **changes), as_of=AS_OF)

    def test_wrong_kind_is_left_to_GATE_010(self):
        for kind in ("pledge", "", 7, ["gate"]):
            self.assertEqual(codes(self._scan(kind=kind).findings), ["GATE-010"], kind)

    def test_null_kind_is_reported(self):
        self.assertEqual(codes(self._scan(kind=None).findings), ["GATE-000"])

    def test_missing_committed_at_is_left_to_GATE_005(self):
        rec = load(ok("gate_healthy"))
        del rec["committed_at"]
        self.assertEqual(codes(scan_record(rec, as_of=AS_OF).findings), ["GATE-005"])

    def test_one_finding_per_error_with_its_path(self):
        r = self._scan(trigger="prose", dependencies="prose")
        found = " ".join(_messages(r, "GATE-000"))
        self.assertEqual(codes(r.findings).count("GATE-000"), 2)
        self.assertIn("/trigger", found)
        self.assertIn("/dependencies", found)

    def test_scan_leaves_the_record_unchanged(self):
        rec = load(bad("unknown_kind"))
        scan_record(rec, as_of=AS_OF)
        self.assertEqual(rec, load(bad("unknown_kind")))


class BlankTextIsMissing(unittest.TestCase):
    """A string of nothing but spaces counts as missing in every rule."""

    def _codes(self, base="gate_healthy", **changes):
        return codes(scan_record(dict(load(ok(base)), **changes), as_of=AS_OF).findings)

    def test_each_rule(self):
        gate = load(ok("gate_healthy"))
        blank = "  "
        self.assertIn("GATE-000", self._codes(title=blank))
        self.assertIn("GATE-001", self._codes(trigger=blank))
        self.assertIn("GATE-002", self._codes(enforcer=blank))
        self.assertEqual(self._codes(enforcer=dict(gate["enforcer"], named=blank)), ["GATE-002"])
        clause = {"scope": gate["trigger"]["metric"], "competitor_contingent": True,
                  "named_competitor": blank, "trigger_metric": "x"}
        self.assertEqual(self._codes(escape_clauses=[clause]), ["GATE-004"])
        self.assertEqual(self._codes(committed_at=blank), ["GATE-005"])
        self.assertEqual(self._codes(last_reviewed_at=blank), ["GATE-005"])
        self.assertIn("GATE-006", self._codes(dependencies=blank))
        self.assertEqual(self._codes("target_healthy", target_metric=blank), ["GATE-008"])
        self.assertEqual(self._codes("target_healthy", target_deadline=blank), ["GATE-008"])
        self.assertEqual(self._codes(trigger=dict(gate["trigger"], metric=blank)), ["GATE-011"])
        self.assertEqual(self._codes(enforcer=dict(gate["enforcer"], external_check=blank)), ["GATE-012"])


class EscapeClauseScope(unittest.TestCase):
    METRIC = "example-biosec-uplift-benchmark-v1"

    def _scan(self, *clauses, **trigger):
        rec = load(ok("gate_healthy"))
        rec["trigger"].update(trigger)
        rec["escape_clauses"] = list(clauses)
        return scan_record(rec, as_of=AS_OF)

    def test_healthy_scopes(self):
        for clause in (
            {"scope": self.METRIC},
            {"scope": "  " + self.METRIC.upper() + " "},
            {"trigger_metric": self.METRIC},
            {"scope": " ", "trigger_metric": self.METRIC},
            {"scope": self.METRIC, "competitor_contingent": True, "named_competitor": "Example Lab",
             "trigger_metric": "example-lab-deployment-notice"},
        ):
            self.assertEqual(codes(self._scan(clause).findings), [], clause)

    def test_sub_metric_scope_is_healthy(self):
        clause = {"scope": "Uplift-Synthesis "}
        self.assertEqual(codes(self._scan(clause, sub_metrics=["uplift-synthesis"]).findings), [])
        self.assertEqual(codes(self._scan(clause, sub_metrics=["uplift-planning"]).findings), ["GATE-007"])

    def test_competitor_signal_never_replaces_the_scope(self):
        r = self._scan({"competitor_contingent": True, "named_competitor": "Example Lab",
                        "trigger_metric": self.METRIC})
        self.assertEqual(codes(r.findings), ["GATE-007"])

    def test_clause_number_counts_every_clause(self):
        r = self._scan({"scope": self.METRIC}, "plain text", {"scope": "everything"})
        first, second = _messages(r, "GATE-007")
        self.assertIn("escape_clauses[1]", first)
        self.assertIn("escape_clauses[2]", second)

    def test_unnamed_trigger_is_reported_once(self):
        r = self._scan({"scope": "a"}, {"scope": "b"}, metric="")
        self.assertEqual(codes(r.findings), ["GATE-007", "GATE-011"])

    def test_target(self):
        rec = load(ok("target_healthy"))
        rec["escape_clauses"] = [{"scope": rec["target_metric"]}]
        self.assertEqual(codes(scan_record(rec, as_of=AS_OF).findings), [])
        rec["escape_clauses"] = [{"scope": "everything"}]
        self.assertEqual(codes(scan_record(rec, as_of=AS_OF).findings), ["GATE-007"])
        del rec["target_metric"]
        self.assertEqual(codes(scan_record(rec, as_of=AS_OF).findings), ["GATE-008"])


class EnforcerAndTrigger(unittest.TestCase):
    def _codes(self, **changes):
        return [(f.code, f.severity) for f in
                scan_record(dict(load(ok("gate_healthy")), **changes), as_of=AS_OF).findings]

    def test_self_attested_enforcer_needs_no_name(self):
        self.assertEqual(self._codes(enforcer={"kind": "self-attested", "external_check": "x"}),
                         [("GATE-003", Severity.MEDIUM)])

    def test_documented_remedy_lowers_GATE_011_to_info(self):
        self.assertEqual(self._codes(trigger={"statement": "x", "measurable": False, "measurement_window": "quarterly"}),
                         [("GATE-011", Severity.INFO)])

    def test_no_metric_is_medium_otherwise(self):
        for trigger in ({"statement": "x", "measurable": True}, {"statement": "x", "measurable": False},
                        {"statement": "x", "measurable": True, "measurement_window": "quarterly"}):
            self.assertEqual(self._codes(trigger=trigger), [("GATE-011", Severity.MEDIUM)], trigger)


class Dates(unittest.TestCase):
    def _codes(self, **changes):
        return codes(scan_record(dict(load(ok("gate_healthy")), **changes), as_of=AS_OF).findings)

    def test_readable(self):
        for text in ("2026-10-01", "2026-10-01T09:30", "2026-10-01 09:30:00", "2026-10-01T09:30:00Z",
                     "2026-10-01T09:30:00.123+02:00", "2026-10-01T09:30:00+0200"):
            self.assertEqual(read_date(text), date(2026, 10, 1), text)

    def test_unreadable_on_every_python_version(self):
        for text in ("March 2024", "2026-13-01", "2026-02-30", "0000-01-01", "20261001", "2026-W40-4", "2026-1-5",
                     "2026-10-01 or so", "2026-10-01\n", "", None, 20261001):
            self.assertIsNone(read_date(text), text)

    def test_age_limit(self):
        self.assertEqual(self._codes(committed_at="2025-01-01", last_reviewed_at="2025-12-01"), [])
        self.assertEqual(self._codes(committed_at="2025-01-01", last_reviewed_at="2025-11-30"), ["GATE-009"])

    def test_age_check_does_not_need_committed_at(self):
        self.assertEqual(self._codes(committed_at="spring", last_reviewed_at="2020-01-01"), ["GATE-009", "GATE-013"])

    def test_review_before_commitment(self):
        self.assertEqual(self._codes(last_reviewed_at="2026-04-14"), ["GATE-009"])

    def test_future_commitment(self):
        self.assertEqual(self._codes(committed_at="2026-12-02", last_reviewed_at="spring"), ["GATE-009", "GATE-013"])
        self.assertEqual(self._codes(last_reviewed_at="2026-12-01"), [])

    def test_unreadable_deadline(self):
        rec = dict(load(ok("target_healthy")), target_deadline="end of next year")
        self.assertEqual(codes(scan_record(rec, as_of=AS_OF).findings), ["GATE-013"])


class RuleRegistry(unittest.TestCase):
    def test_fourteen_rules(self):
        self.assertEqual(len(ALL_RULES), 14)

    def test_rule_ids_unique_and_padded(self):
        ids = [r.id for r in ALL_RULES]
        self.assertEqual(len(ids), len(set(ids)))
        for rid in ids:
            self.assertRegex(rid, r"^GATE-\d{3}$")

    def test_rule_ids_contiguous(self):
        ids = [int(r.id.split("-")[1]) for r in ALL_RULES]
        self.assertEqual(ids, list(range(len(ids))))

    def test_rule_severity_known(self):
        for r in ALL_RULES:
            self.assertIn(r.severity, Severity.ALL)

    def test_rule_applies_to_known(self):
        for r in ALL_RULES:
            self.assertIn(r.applies_to, ("gate", "target", "any"))

    def test_rule_description_is_not_empty(self):
        for r in ALL_RULES:
            self.assertTrue(r.description.strip(), r.id)

    def test_rules_are_frozen(self):
        with self.assertRaises(Exception):
            ALL_RULES[0].severity = "nope"  # type: ignore[misc]


class ShapeSlipsDoNotCrashScan(unittest.TestCase):
    """Pin: records with wrong-type trigger/enforcer/escape_clauses no longer AttributeError in scan."""

    def _scan(self, record):
        return scan_record(record)

    def test_trigger_as_string_does_not_crash(self):
        r = self._scan({"id": "x", "kind": "gate", "trigger": "prose"})
        self.assertIn("GATE-011", codes(r.findings))

    def test_enforcer_as_string_does_not_crash(self):
        r = self._scan({"id": "x", "kind": "gate", "trigger": {"metric": "m"},
                        "enforcer": "self"})
        self.assertIsInstance(codes(r.findings), list)

    def test_escape_clauses_as_dict_does_not_crash(self):
        r = self._scan({"id": "x", "kind": "gate", "trigger": {"metric": "m"},
                        "escape_clauses": {"c1": {}}})
        self.assertIsInstance(codes(r.findings), list)

    def test_escape_clause_items_non_dict_are_each_reported(self):
        r = self._scan({"id": "x", "kind": "gate", "trigger": {"metric": "m"},
                        "escape_clauses": ["bail", None, 7]})
        self.assertEqual(codes(r.findings).count("GATE-007"), 3)

    def test_externally_verifiable_with_non_dict_enforcer_does_not_crash(self):
        r = self._scan({"id": "x", "kind": "gate", "trigger": {"metric": "m"},
                        "externally_verifiable": True, "enforcer": "someone"})
        self.assertIn("GATE-012", codes(r.findings))


class Disable(unittest.TestCase):
    def test_disable_rule(self):
        r = scan_record(load(bad("gate_self_attested")), disabled=["GATE-003"])
        self.assertNotIn("GATE-003", codes(r.findings))


class Rollup(unittest.TestCase):
    def test_rollup_mixed(self):
        results = [
            scan_record(load(ok("gate_healthy")), as_of=AS_OF),
            scan_record(load(bad("gate_self_attested")), as_of=AS_OF),
        ]
        self.assertEqual(rollup(results), Verdict.NEEDS_ATTENTION)

    def test_rollup_unhealthy(self):
        results = [
            scan_record(load(ok("gate_healthy")), as_of=AS_OF),
            scan_record(load(bad("gate_no_trigger"))),
        ]
        self.assertEqual(rollup(results), Verdict.UNHEALTHY)

    def test_rollup_healthy(self):
        results = [scan_record(load(ok("gate_healthy")), as_of=AS_OF)]
        self.assertEqual(rollup(results), Verdict.HEALTHY)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
