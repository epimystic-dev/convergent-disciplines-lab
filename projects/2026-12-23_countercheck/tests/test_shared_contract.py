"""The lab's shared contract, exercised through the real `python -m countercheck` entry point."""

from __future__ import annotations

import unittest

import countercheck
from tests.support import AT, CSV, Files, run_cli

DIRTY = CSV.replace("8 percent are missed", "if we are wrong")


class SharedContract(Files):
    def test_help(self) -> None:
        for args in (["--help"], ["scan", "--help"]):
            r = run_cli(*args)
            self.assertEqual(r.returncode, 0)
            self.assertIn(b"countercheck", r.stdout)

    def test_version(self) -> None:
        r = run_cli("--version")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.decode().strip(), "countercheck " + countercheck.__version__)
        self.assertRegex(countercheck.__version__, r"\A[0-9]+[.][0-9]+[.][0-9]+\Z")

    def test_unknown_flag(self) -> None:
        self.assertEqual(run_cli("--no-such-flag").returncode, 2)
        self.assertEqual(run_cli("scan", "--no-such-flag").returncode, 2)

    def test_clean_input(self) -> None:
        r = run_cli("scan", self.write("a.csv", CSV), *AT)
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))

    def test_dirty_input(self) -> None:
        r = run_cli("scan", self.write("a.csv", DIRTY), *AT)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"CTR-001", r.stdout)

    def test_findings_on_stdout_summary_on_stderr(self) -> None:
        for extra in ([], ["--json"]):
            r = run_cli("scan", self.write("a.csv", DIRTY), *AT, *extra)
            self.assertIn(b"CTR-001", r.stdout)
            self.assertNotIn(b"CTR-001", r.stderr)
            self.assertIn(b"needs-attention", r.stderr)

    def test_the_linter_options(self) -> None:
        for option in (["--json"], ["--strict"], ["--include-info"], ["--disable", "CTR-002"]):
            with self.subTest(option):
                self.assertEqual(run_cli("scan", self.write("a.csv", CSV), *AT, *option).returncode, 0)

    def test_the_package_surface(self) -> None:
        for name in ("__version__", "Severity", "Verdict", "Finding", "ScanResult", "ALL_RULES", "Rule", "verdict_from", "exit_code",
                     "read", "ReadOptions", "scan_register", "scan_paths", "Options", "InputError"):
            with self.subTest(name):
                self.assertTrue(hasattr(countercheck, name))
                self.assertIn(name, countercheck.__all__)
        self.assertEqual([countercheck.Severity.HIGH, countercheck.Severity.MEDIUM, countercheck.Severity.INFO], ["HIGH", "MEDIUM", "INFO"])
        v = countercheck.Verdict
        self.assertEqual([v.HEALTHY, v.NEEDS_ATTENTION, v.UNHEALTHY, v.UNKNOWN], ["healthy", "needs-attention", "unhealthy", "unknown"])


class LegacyConsole(Files):
    """A cp1252 console cannot encode every character; the report must still be written in full."""

    def test_commands(self) -> None:
        for args in (["rules"], ["show", "CTR-012"], ["words"]):
            r = run_cli(*args, PYTHONIOENCODING="cp1252")
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_claim_with_other_characters(self) -> None:
        for text in ("Texte \u00fcber \u0421\u200b\x1b[31m", "\u4e2d\u6587 \U0001f600"):
            path = self.write("a.csv", CSV.replace("Texts help", text).replace("8 percent are missed", ""))
            for extra in ([], ["--json"]):
                r = run_cli("scan", path, *AT, *extra, PYTHONIOENCODING="cp1252")
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertTrue(all(b < 128 and b != 27 for b in r.stdout + r.stderr))
            self.assertIn(b"CTR-001", r.stdout)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
