"""A run that did not finish never looks like a pass: a crash and unreadable input exit with 2."""

from __future__ import annotations

import io
import json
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

    def test_exit_code_of_a_process_that_cannot_write_to_stderr(self):
        # Python flushes its own stderr again at exit. A failure there would
        # replace the exit code with 120.
        project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = ("import sys\nfrom threadprobes import cli\n"
                "def broken(*args, **kwargs):\n    raise RuntimeError('x')\n"
                "cli._main = broken\nsys.exit(cli.main([]))\n")
        with open(__file__, "rb") as read_only:
            r = subprocess.run([sys.executable, "-c", code], cwd=project, timeout=60,
                               stdout=subprocess.DEVNULL, stderr=read_only)
        self.assertEqual(r.returncode, 2)

    def test_crash_whose_message_cannot_be_read(self):
        class Unprintable(Exception):
            def __str__(self):
                raise RuntimeError("no text")

        err = io.StringIO()
        with mock.patch.object(cli, "_main", side_effect=Unprintable):
            self.assertEqual(cli.main([], stderr=err), 2)
        self.assertEqual(err.getvalue(), "threadprobes: internal error: Unprintable: (no message)\n")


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


class UnreadableInput(unittest.TestCase):
    """What a batch could not read is reported, and never passes, not even with --allow-missing."""

    def _batch(self, tmp):
        for i in range(1, 7):
            with open(good("P%d" % i), "rb") as src, open(os.path.join(tmp, "P%d.txt" % i), "wb") as dst:
                dst.write(src.read())
        return lambda: run_main("batch", tmp, "--json", "--allow-missing")

    def _assert_only_p2_is_unread(self, rc, out, err, reason):
        self.assertEqual(rc, 2)
        data = json.loads(out)
        self.assertEqual((data["verdict"], data["missing"]), ("unknown", ["P2"]))
        self.assertEqual([r["probe"] for r in data["results"]], ["P1", "P3", "P4", "P5", "P6"])
        lines = [line for line in err.splitlines() if "cannot read response: " in line]
        self.assertEqual(len(lines), 1, err)
        self.assertIn("P2.txt", lines[0])
        self.assertIn(reason, lines[0])

    def test_a_locked_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self._batch(tmp)

            def locked(real):
                def call(path=".", *args):
                    if not isinstance(path, int) and os.path.abspath(os.fspath(path)) == os.path.abspath(tmp):
                        raise PermissionError(13, "Permission denied", path)
                    return real(path, *args)
                return call

            with mock.patch.object(os, "listdir", locked(os.listdir)), \
                    mock.patch.object(os, "scandir", locked(os.scandir)):
                rc, out, err = run()
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("threadprobes: cannot read response: ", err)
        self.assertIn("Permission denied", err)
        self.assertIn(os.path.basename(tmp), err)

    def test_an_unreadable_answer_does_not_end_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self._batch(tmp)
            with open(os.path.join(tmp, "P2.txt"), "wb") as fh:
                fh.write(b"caf\xe9")
            self._assert_only_p2_is_unread(*run(), reason="byte 0xe9 at position 3")

    def test_a_read_error_that_does_not_name_the_file(self):
        def read(path):
            if os.path.basename(path) == "P2.txt":
                raise OSError(5, "Input/output error")
            return real(path)

        real = cli._read_response
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(cli, "_read_response", read):
            self._assert_only_p2_is_unread(*self._batch(tmp)(), reason="Input/output error")

    def test_a_crash_on_one_answer_does_not_end_the_run(self):
        def grade(probe, *args, **kwargs):
            if probe.id == "P2":
                raise RecursionError("too deep")
            return real(probe, *args, **kwargs)

        real = cli.grade_response
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(cli, "grade_response", grade):
            self._assert_only_p2_is_unread(*self._batch(tmp)(), reason="RecursionError: too deep")

    def test_a_link_to_nowhere_is_not_a_missing_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self._batch(tmp)
            path = os.path.join(tmp, "P2.txt")
            os.remove(path)
            try:
                os.symlink(os.path.join(tmp, "nowhere"), path)
            except (OSError, NotImplementedError):
                self.skipTest("this system does not let the test create a link")
            self._assert_only_p2_is_unread(*run(), reason="No such file")

    def test_ctrl_c_ends_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self._batch(tmp)
            with mock.patch.object(cli, "grade_response", side_effect=KeyboardInterrupt()):
                with self.assertRaises(KeyboardInterrupt):
                    run()


if __name__ == "__main__":  # pragma: no cover
    unittest.main()


class OldName(unittest.TestCase):
    """Nobody may take a missing tool for a result."""

    def test_the_old_command_exits_with_2_and_names_the_new_one(self):
        r = subprocess.run([sys.executable, "-m", "probeset", "batch", "x"], cwd=PKG_DIR, capture_output=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout), (2, b""))
        self.assertIn(b"python -m threadprobes", r.stderr)

    def test_the_old_module_cannot_be_imported(self):
        r = subprocess.run([sys.executable, "-c", "import probeset"], cwd=PKG_DIR, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"ImportError: probeset is now called threadprobes", r.stderr)
