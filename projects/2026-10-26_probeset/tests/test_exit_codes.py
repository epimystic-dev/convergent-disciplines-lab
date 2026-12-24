"""A run that did not finish never looks like a pass: a crash and unreadable input exit with 2."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from threadprobes import cli
from tests.support import PKG_DIR, good, run_cli, run_main

# Runs `python -m threadprobes` with a command that fails.
CRASH = """
import runpy, sys
from threadprobes import cli
def boom(*args, **kwargs):
    raise RuntimeError("x\\ny" + chr(233))
cli._main = boom
sys.argv = ["threadprobes", "--version"]
runpy.run_module("threadprobes", run_name="__main__")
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
                         ["threadprobes: internal error: RuntimeError: x\\ny\\xe9"])

    def test_error_inside_a_command(self):
        with mock.patch.object(cli, "grade_response", side_effect=TypeError("bad value")):
            rc, out, err = run_main("grade", "--probe", "P1", "--response", good("P1"))
        self.assertEqual((rc, out, err), (2, "", "threadprobes: internal error: TypeError: bad value\n"))

    def test_exit_code_when_stderr_cannot_be_written(self):
        with mock.patch.object(cli, "grade_response", side_effect=TypeError("bad value")):
            self.assertEqual(cli.main(["grade", "--probe", "P1", "--response", good("P1")], stdout=io.StringIO(), stderr=Unwritable()), 2)

    def test_help_and_ctrl_c_are_not_crashes(self):
        with mock.patch.object(sys, "stdout", io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                cli.main(["--help"])
        self.assertEqual(cm.exception.code, 0)
        with mock.patch.object(cli, "grade_response", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                cli.main(["grade", "--probe", "P1", "--response", good("P1")], stdout=io.StringIO(), stderr=io.StringIO())


class HostileFiles(unittest.TestCase):
    def _run(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "P1.txt")
            with open(path, "wb") as fh:
                fh.write(data)
            for args in (("grade", "--probe", "P1", "--response", path), ("batch", tmp)):
                r = run_cli(*args)
                self.assertNotIn(b"Traceback", r.stderr)
                self.assertNotIn(b"internal error", r.stderr)
                yield r

    def test_a_byte_that_is_not_utf_8(self):
        for r in self._run(b"caf\xe9"):
            self.assertEqual(r.returncode, 2)
            self.assertIn(b"byte 0xe9 at position 3", r.stderr)

    def test_an_answer_of_brackets_is_only_text(self):
        for r in self._run(b"[" * 20000 + b"]" * 20000):
            self.assertIn(b"no flag pattern matched", r.stdout)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
