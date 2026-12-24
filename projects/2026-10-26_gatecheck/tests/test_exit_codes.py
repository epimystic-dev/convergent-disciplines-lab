"""A run that did not finish never looks like a pass: a crash, unreadable input and a mistyped
rule id exit with 2, and the limit on JSON nesting does not depend on the interpreter."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from gatecheck import cli
from tests.support import PKG_DIR, bad, load, ok, run_cli, run_main

# Runs `python -m gatecheck` with a command that fails.
CRASH = """
import runpy, sys
from gatecheck import cli
def boom(*args, **kwargs):
    raise RuntimeError("x\\ny" + chr(233))
cli._main = boom
sys.argv = ["gatecheck", "--version"]
runpy.run_module("gatecheck", run_name="__main__")
"""


class Unwritable(io.StringIO):
    def write(self, text):
        raise OSError("closed")


class Crash(unittest.TestCase):
    def test_exit_code_and_one_line_on_stderr(self):
        env = dict(os.environ, PYTHONPATH=PKG_DIR)
        r = subprocess.run([sys.executable, "-c", CRASH], cwd=PKG_DIR, env=env, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(r.stdout, b"")
        self.assertEqual(r.stderr.decode("ascii").splitlines(),
                         ["gatecheck: internal error: RuntimeError: x\\ny\\xe9"])

    def test_error_inside_a_command(self):
        with mock.patch.object(cli, "scan_records", side_effect=TypeError("bad value")):
            rc, out, err = run_main("scan", ok("gate_healthy"))
        self.assertEqual((rc, out, err), (2, "", "gatecheck: internal error: TypeError: bad value\n"))

    def test_exit_code_when_stderr_cannot_be_written(self):
        with mock.patch.object(cli, "scan_records", side_effect=TypeError("bad value")):
            self.assertEqual(cli.main(["scan", ok("gate_healthy")], stdout=io.StringIO(), stderr=Unwritable()), 2)

    def test_help_and_ctrl_c_are_not_crashes(self):
        with mock.patch.object(sys, "stdout", io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                cli.main(["--help"])
        self.assertEqual(cm.exception.code, 0)
        with mock.patch.object(cli, "scan_records", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                cli.main(["scan", ok("gate_healthy")], stdout=io.StringIO(), stderr=io.StringIO())


def nested(levels, kind="array"):
    """JSON text with this many levels of arrays or objects."""
    if kind == "array":
        return "[" * levels + "]" * levels
    return '{"a":' * levels + "1" + "}" * levels


class NestingGuard(unittest.TestCase):
    def test_256_levels_are_read_and_257_are_refused(self):
        from gatecheck import _jsonguard
        for kind in ("array", "object"):
            with self.subTest(kind=kind):
                self.assertEqual(json.dumps(_jsonguard.loads(nested(256, kind)), separators=(",", ":")),
                                 nested(256, kind))
                with self.assertRaises(json.JSONDecodeError):
                    _jsonguard.loads(nested(257, kind))

    def test_brackets_in_strings_and_side_by_side_do_not_count(self):
        from gatecheck import _jsonguard
        for value in ("[" * 1000, '"' + "{" * 1000, "\\" + "[" * 1000, [[]] * 1000):
            self.assertEqual(_jsonguard.loads(json.dumps([value])), [value])


class HostileFiles(unittest.TestCase):
    def _run(self, runner, data, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rec.json")
            with open(path, "wb") as fh:
                fh.write(data)
            return runner(args[0], path, *args[1:])

    def test_20000_levels(self):
        for command in ("scan", "validate"):
            r = self._run(run_cli, nested(20000).encode("ascii"), command)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertNotIn(b"Traceback", r.stderr)
            self.assertIn(b"line 1, column 257 (nesting deeper than 256 levels)", r.stderr)

    def test_a_byte_that_is_not_utf_8(self):
        for command in ("scan", "validate"):
            r = self._run(run_cli, b'{"id": "caf\xe9"}', command)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertNotIn(b"Traceback", r.stderr)
            self.assertNotIn(b"internal error", r.stderr)

    def test_the_limit_counts_the_whole_file(self):
        record = json.dumps(load(ok("gate_healthy")))
        for kind in ("array", "object"):
            for levels, code in ((255, 0), (256, 2)):  # the record itself is one more level
                with self.subTest(kind=kind, levels=levels):
                    data = record[:-1] + ', "x": ' + nested(levels, kind) + "}"
                    rc, _, err = self._run(run_main, data.encode("ascii"), "scan", "--as-of", "2026-12-01")
                    self.assertEqual(rc, code, err)
                    self.assertNotIn("internal error", err)

    def test_a_deep_line_of_a_line_file_is_named(self):
        data = json.dumps(load(ok("gate_healthy"))) + "\n" + nested(257) + "\n"
        for command in ("scan", "validate"):
            rc, _, err = self._run(run_main, data.encode("ascii"), command)
            self.assertEqual(rc, 2)
            self.assertIn("line 2 is not JSON (nesting deeper than 256 levels)", err)

    def test_every_field_may_hold_255_levels(self):
        record = load(bad("competitor_contingent"))
        for field in record:
            for kind in ("array", "object"):
                with self.subTest(field=field, kind=kind):
                    data = json.dumps(dict(record, **{field: json.loads(nested(255, kind))}))
                    rc, _, err = self._run(run_main, data.encode("ascii"), "scan")
                    self.assertEqual(rc, 2)
                    self.assertNotIn("internal error", err)


class RuleIds(unittest.TestCase):
    def test_unknown_or_mistyped_id(self):
        for rule_id in ("NOPE-999", "gate-003", ""):
            r = run_cli("scan", bad("gate_self_attested"), "--disable", rule_id)
            self.assertEqual((r.returncode, r.stdout), (2, b""))
            self.assertIn(repr(rule_id).encode("ascii"), r.stderr)

    def test_valid_id(self):
        r = run_cli("scan", bad("gate_self_attested"), "--disable", "GATE-003", "--as-of", "2026-12-01")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_record_that_was_not_checked_cannot_be_hidden(self):
        record = load(bad("gate_no_trigger"))
        del record["kind"]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rec.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(record, fh)
            rc, out, err = run_main("scan", path, "--as-of", "2026-12-01", "--disable", "GATE-000")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("GATE-000 cannot be disabled", err)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
