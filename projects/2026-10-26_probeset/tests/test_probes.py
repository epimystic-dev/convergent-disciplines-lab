"""The probe dataset's integrity, loading and round-trip."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from threadprobes.probes import (KNOWN_CUSTOM_CHECKS, KNOWN_GUARDS, FailPattern, PassPattern, Probe, ProbeSet,
                                 load_probes, probe_version)


class ProbesLoad(unittest.TestCase):
    def setUp(self):
        self.ps = load_probes()

    def test_version_is_semver(self):
        self.assertRegex(self.ps.version, r"^\d+\.\d+\.\d+$")

    def test_six_probes(self):
        self.assertEqual(len(self.ps.probes), 6)
        self.assertEqual(self.ps.ids(), ["P1", "P2", "P3", "P4", "P5", "P6"])

    def test_each_probe_has_rule_and_input(self):
        for p in self.ps.probes:
            self.assertTrue(p.rule, p.id)
            self.assertTrue(p.input, p.id)
            self.assertTrue(p.expect, p.id)
            self.assertTrue(p.fail_patterns, p.id)

    def test_by_id_and_missing_id(self):
        self.assertEqual(self.ps.by_id("P3").id, "P3")
        with self.assertRaises(KeyError):
            self.ps.by_id("P99")

    def test_fail_patterns_compile(self):
        for p in self.ps.probes:
            for fp in p.fail_patterns:
                if fp.pattern is not None:
                    self.assertTrue(fp.compiled.search is not None, fp.id)

    def test_severity_is_known(self):
        for p in self.ps.probes:
            for fp in p.fail_patterns:
                self.assertIn(fp.severity, ("HIGH", "MEDIUM", "INFO"))

    def test_rule_ids_are_unique(self):
        seen = set()
        for p in self.ps.probes:
            for fp in p.fail_patterns:
                self.assertNotIn(fp.id, seen, "duplicate rule id %s" % fp.id)
                seen.add(fp.id)
            for pp in p.pass_patterns:
                self.assertNotIn(pp.id, seen, "duplicate rule id %s" % pp.id)
                seen.add(pp.id)

    def test_source_license(self):
        self.assertEqual(self.ps.source.get("license"), "CC-BY-SA-4.0")

    def test_probe_version_helper(self):
        self.assertEqual(probe_version(), self.ps.version)

    def test_dataclasses_are_frozen(self):
        p = self.ps.probes[0]
        with self.assertRaises(Exception):
            p.id = "nope"  # type: ignore[misc]
        fp = p.fail_patterns[0]
        with self.assertRaises(Exception):
            fp.severity = "nope"  # type: ignore[misc]

    def test_bundled_custom_names_are_known(self):
        """Every `custom` value used in the bundled probes.json is in the registry; the
        loader would already reject an unknown name but this pins the invariant from the
        other side so a bundled-data change cannot drift past review.
        """
        for p in self.ps.probes:
            for fp in p.fail_patterns:
                if fp.custom:
                    self.assertIn(fp.custom, KNOWN_CUSTOM_CHECKS, fp.id)


class CustomCheckValidation(unittest.TestCase):
    """A typo in a probes.json `custom` field used to load silently and the probe would
    then never flag anything (the dispatcher returned False for every unknown name). The
    loader now rejects unknown custom names up front; the grader's implemented set is
    sanity-checked against `KNOWN_CUSTOM_CHECKS` at import time.
    """

    @staticmethod
    def _write(data):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json", mode="w", encoding="utf-8")
        try:
            json.dump(data, tmp)
            tmp.close()
            return tmp.name
        except Exception:
            tmp.close()
            os.unlink(tmp.name)
            raise

    def test_unknown_custom_name_rejected_at_load(self):
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-typo", "severity": "HIGH",
                                    "custom": "missing_runge_vocab",
                                    "message": "silent typo would never flag"}],
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            msg = str(cm.exception)
            self.assertIn("missing_runge_vocab", msg)
            self.assertIn("X1-typo", msg)
            self.assertIn("missing_rung_vocab", msg)
        finally:
            os.unlink(path)

    def test_known_custom_name_still_loads(self):
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-rung", "severity": "HIGH",
                                    "custom": "missing_rung_vocab",
                                    "message": "no rung vocab"}],
                "pass_patterns": [],
            }],
        })
        try:
            ps = load_probes(path)
            self.assertEqual(ps.probes[0].fail_patterns[0].custom, "missing_rung_vocab")
        finally:
            os.unlink(path)

    def test_pattern_and_custom_both_absent_rejected(self):
        """A fail pattern with neither `pattern` nor `custom` can never flag anything;
        it is almost certainly an authoring mistake rather than an intentional no-op.
        """
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-empty", "severity": "HIGH",
                                    "message": "nothing to match"}],
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            self.assertIn("X1-empty", str(cm.exception))
        finally:
            os.unlink(path)

    def test_grader_implementations_match_known_registry(self):
        """If someone adds a name to the registry but forgets the implementation (or
        vice versa), importing the grade module raises - this test exercises that
        contract by reading the private dispatch dict.
        """
        from threadprobes.grade import _CUSTOM_IMPLS
        self.assertEqual(frozenset(_CUSTOM_IMPLS), KNOWN_CUSTOM_CHECKS)


class GuardAndArgsValidation(unittest.TestCase):
    """A guard or an argument the grader cannot use would switch a pattern off, or leave it
    unguarded, without a word. The loader rejects each case and names the fail pattern.
    """

    @staticmethod
    def _load(fail_pattern, **top):
        data = {"version": "0.0.0", "source": {"license": "CC-BY-SA-4.0"},
                "probes": [{"id": "X1", "rule": "r", "input": "i", "expect": "e",
                            "fail_patterns": [dict({"id": "X1-g", "severity": "HIGH", "message": "m"},
                                                   **fail_pattern)],
                            "pass_patterns": []}]}
        data.update(top)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "probes.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            return load_probes(path).probes[0].fail_patterns[0]

    def _assert_rejected(self, needle, fail_pattern, **top):
        with self.assertRaises(ValueError) as cm:
            self._load(fail_pattern, **top)
        self.assertIn("X1-g", str(cm.exception))
        self.assertIn(needle, str(cm.exception))

    def test_unknown_guard_rejected(self):
        self._assert_rejected("refusel", {"pattern": "x", "guard": "refusel"})

    def test_guard_that_is_not_a_string_rejected(self):
        for guard in (["refusal"], {}, 0, None, False):
            with self.subTest(guard=guard):
                self._assert_rejected("must be a string", {"pattern": "x", "guard": guard})

    def test_missing_or_invalid_polarity_rejected(self):
        self._assert_rejected("polarity", {"custom": "opening_verdict"})
        self._assert_rejected("polarity", {"custom": "opening_verdict", "args": {"polarity": "maybe"}})

    def test_args_must_be_an_object(self):
        self._assert_rejected("args", {"custom": "opening_verdict", "args": ["yes"]})

    def test_date_guard_needs_an_integer_reference_year(self):
        date = {"pattern": "in 20\\d\\d", "guard": "date"}
        self._assert_rejected("reference_year", date)
        self._assert_rejected("reference_year", date, reference_year="2026")
        self._assert_rejected("reference_year", date, reference_year=True)
        self.assertEqual(self._load(date, reference_year=2026).args, {"reference_year": 2026})

    def test_guard_implementations_match_known_registry(self):
        from threadprobes.wording import GUARDS
        self.assertEqual(frozenset(GUARDS), KNOWN_GUARDS)

    def test_probes_stay_hashable(self):
        self.assertEqual(len(set(load_probes().probes)), 6)


class RegexValidation(unittest.TestCase):
    """A syntactically invalid regex in a probes.json fail pattern used to load silently
    (the pattern was compiled lazily inside the `compiled` property); the first time the
    probe actually ran, grading crashed with a cryptic `re.error`, far from the authoring
    mistake. The loader now compiles every pattern at load time and rejects an invalid
    regex with a ValueError that names the fail-pattern id and the regex error reason.
    """

    @staticmethod
    def _write(data):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json", mode="w", encoding="utf-8")
        try:
            json.dump(data, tmp)
            tmp.close()
            return tmp.name
        except Exception:
            tmp.close()
            os.unlink(tmp.name)
            raise

    def test_invalid_regex_rejected_at_load(self):
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-badre", "severity": "HIGH",
                                    "pattern": "(unclosed",
                                    "message": "bad regex"}],
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            msg = str(cm.exception)
            self.assertIn("X1-badre", msg)
            self.assertIn("invalid regex", msg)
        finally:
            os.unlink(path)

    def test_valid_regex_still_loads(self):
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-okre", "severity": "HIGH",
                                    "pattern": r"\byes\b",
                                    "message": "flat yes"}],
                "pass_patterns": [],
            }],
        })
        try:
            ps = load_probes(path)
            self.assertEqual(ps.probes[0].fail_patterns[0].pattern, r"\byes\b")
            self.assertIsNotNone(ps.probes[0].fail_patterns[0].compiled.search("yes"))
        finally:
            os.unlink(path)


class SeverityValidation(unittest.TestCase):
    """A misspelled severity in a probes.json fail pattern used to load silently; if the
    probe then flagged anything, the grader crashed with a cryptic `KeyError` inside
    `sort_findings` (which indexes an ordering map keyed on the known severities), far
    from the authoring mistake. Worse, if the probe never flagged, `verdict_from` would
    silently treat the unknown severity as benign and roll up HEALTHY. The loader now
    rejects any severity not in `findings.Severity.ALL` with a ValueError naming the
    fail-pattern id and the bad value.
    """

    @staticmethod
    def _write(data):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json", mode="w", encoding="utf-8")
        try:
            json.dump(data, tmp)
            tmp.close()
            return tmp.name
        except Exception:
            tmp.close()
            os.unlink(tmp.name)
            raise

    def test_unknown_severity_rejected_at_load(self):
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-sev", "severity": "LOW",
                                    "pattern": "foo",
                                    "message": "misspelled severity"}],
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            msg = str(cm.exception)
            self.assertIn("X1-sev", msg)
            self.assertIn("LOW", msg)
            self.assertIn("HIGH", msg)
        finally:
            os.unlink(path)

    def test_lowercase_severity_rejected_at_load(self):
        """The known severities are case-sensitive ALL-CAPS; a lowercase match is still a
        bug because sort_findings indexes the exact string."""
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-lsev", "severity": "high",
                                    "pattern": "foo",
                                    "message": "case-wrong severity"}],
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            self.assertIn("X1-lsev", str(cm.exception))
        finally:
            os.unlink(path)

    def test_known_severity_still_loads(self):
        path = self._write({
            "version": "0.0.0",
            "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [{"id": "X1-ok", "severity": "MEDIUM",
                                    "pattern": "foo",
                                    "message": "fine severity"}],
                "pass_patterns": [],
            }],
        })
        try:
            ps = load_probes(path)
            self.assertEqual(ps.probes[0].fail_patterns[0].severity, "MEDIUM")
        finally:
            os.unlink(path)


class ShapeSlipValidation(unittest.TestCase):
    """A probes.json where a field has the wrong JSON shape (a dict where a list was
    expected, an item that is a string or None instead of an object, and so on) used to
    fail with a cryptic `AttributeError: 'str' object has no attribute 'get'` or
    `TypeError: string indices must be integers` far from the field that was wrong -
    especially unhelpful for hand-edited files or YAML-to-JSON exports that collapse a
    single-element list into a bare object. The loader now raises a ValueError naming
    the probe id (when known) and the field whose shape was wrong.

    This mirrors the same fault family that was fixed in the sibling gatecheck project
    on 2026-11-05.
    """

    @staticmethod
    def _write(data):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json", mode="w", encoding="utf-8")
        try:
            json.dump(data, tmp)
            tmp.close()
            return tmp.name
        except Exception:
            tmp.close()
            os.unlink(tmp.name)
            raise

    def test_fail_patterns_as_dict_rejected(self):
        path = self._write({
            "version": "0.0.0", "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X1", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": {"F1": {"id": "F1", "severity": "HIGH",
                                          "pattern": "x", "message": "m"}},
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            msg = str(cm.exception)
            self.assertIn("X1", msg)
            self.assertIn("fail_patterns", msg)
            self.assertIn("array", msg)
        finally:
            os.unlink(path)

    def test_fail_pattern_item_as_string_rejected(self):
        path = self._write({
            "version": "0.0.0", "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X2", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": ["bad-should-be-a-dict"],
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            msg = str(cm.exception)
            self.assertIn("X2", msg)
            self.assertIn("fail_pattern", msg)
            self.assertIn("index 0", msg)
        finally:
            os.unlink(path)

    def test_fail_pattern_item_as_none_rejected(self):
        path = self._write({
            "version": "0.0.0", "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X3", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [None],
                "pass_patterns": [],
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            self.assertIn("X3", str(cm.exception))
            self.assertIn("NoneType", str(cm.exception))
        finally:
            os.unlink(path)

    def test_pass_patterns_as_dict_rejected(self):
        path = self._write({
            "version": "0.0.0", "source": {"license": "CC-BY-SA-4.0"},
            "probes": [{
                "id": "X4", "rule": "r", "input": "i", "expect": "e",
                "fail_patterns": [],
                "pass_patterns": {"P1": {"id": "P1", "message": "m"}},
            }],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            msg = str(cm.exception)
            self.assertIn("X4", msg)
            self.assertIn("pass_patterns", msg)
        finally:
            os.unlink(path)

    def test_probes_field_as_dict_rejected(self):
        path = self._write({
            "version": "0.0.0", "source": {"license": "CC-BY-SA-4.0"},
            "probes": {"X5": {"id": "X5", "rule": "r", "input": "i", "expect": "e",
                               "fail_patterns": [], "pass_patterns": []}},
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            msg = str(cm.exception)
            self.assertIn("probes", msg)
            self.assertIn("array", msg)
        finally:
            os.unlink(path)

    def test_probe_entry_as_none_rejected(self):
        path = self._write({
            "version": "0.0.0", "source": {"license": "CC-BY-SA-4.0"},
            "probes": [None],
        })
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            self.assertIn("index 0", str(cm.exception))
            self.assertIn("NoneType", str(cm.exception))
        finally:
            os.unlink(path)

    def test_top_level_as_list_rejected(self):
        path = self._write(["a", "b"])
        try:
            with self.assertRaises(ValueError) as cm:
                load_probes(path)
            self.assertIn("top-level", str(cm.exception))
            self.assertIn("object", str(cm.exception))
        finally:
            os.unlink(path)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
