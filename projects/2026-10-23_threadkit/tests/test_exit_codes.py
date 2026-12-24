"""A run that did not finish must not look like a pass or a mild warning: it exits with 2."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from threadkit import _jsonguard, cli
from threadkit.adapter import adapt
from tests.support import PKG_DIR, example, run_cli, run_main

READERS = (["check"], ["assess"], ["lint"], ["review"], ["decide"], ["consensus"], ["audit"], ["validate", "answer"])


class Unwritable(io.StringIO):
    def write(self, text):
        raise OSError("no space left")


class Crash(unittest.TestCase):
    def test_crash_exits_2_with_one_line(self):
        code = ("import sys, threadkit.cli as c\n"
                "def boom(*args, **kwargs):\n"
                "    raise RuntimeError('x\\ny \\u00e9')\n"
                "c._main = boom\n"
                "sys.exit(c.main(['list']))\n")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60, cwd=PKG_DIR,
                           env=dict(os.environ, PYTHONPATH=PKG_DIR))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")
        self.assertEqual(r.stderr.splitlines(), [b"threadkit: internal error: RuntimeError: x\\ny \\xe9"])

    def test_exit_code_when_stderr_cannot_be_written(self):
        closed = io.StringIO()
        closed.close()
        for name, stream in (("none", None), ("closed", closed), ("unwritable", Unwritable())):
            with self.subTest(stderr=name), mock.patch.object(sys, "stderr", stream), \
                    mock.patch.object(cli, "_main", side_effect=RuntimeError("x")):
                self.assertEqual(cli.main(["list"], stdout=io.StringIO()), 2)

    def test_help_still_exits_0(self):
        self.assertEqual(run_cli("--help").returncode, 0)

    def test_exit_code_of_a_process_that_cannot_write_to_stderr(self):
        # Python flushes its own stderr again at exit. A failure there would
        # replace the exit code with 120.
        project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = ("import sys\nfrom threadkit import cli\n"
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
        self.assertEqual(err.getvalue(), "threadkit: internal error: Unprintable: (no message)\n")


class HostileFiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tk_exit_")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def assert_refused(self, rc, out, err, words):
        self.assertEqual(rc, 2)
        self.assertEqual(out, "")
        self.assertIn(words, err)
        self.assertNotIn("Traceback", err)
        self.assertNotIn("internal error", err)

    def test_command_line_refuses_deep_nesting_and_bad_bytes(self):
        for data, words in ((b"[" * 20000 + b"]" * 20000, "nesting deeper than 256 levels"),
                            (b'{"system": "caf\xe9"}', "decode byte 0xe9")):
            r = run_cli("audit", self.write("x.json", data))
            self.assert_refused(r.returncode, r.stdout.decode("ascii"), r.stderr.decode("ascii"), words)

    def test_every_command_that_reads_a_file(self):
        deep = self.write("deep.json", b'{"a": ' * 20000 + b"1" + b"}" * 20000)
        latin = self.write("latin.json", b'{"id": "caf\xe9"}')
        for args in READERS:
            for path, words in ((deep, "nesting deeper than 256 levels"), (latin, "decode byte 0xe9")):
                with self.subTest(args=args, path=os.path.basename(path)):
                    self.assert_refused(*run_main(*(args + [path])), words)

    def test_deep_field_inside_the_limit_is_judged_not_crashed(self):
        with open(example("answer_good.json"), encoding="utf-8") as fh:
            record = json.load(fh)
        record["extra"] = json.loads("[" * 200 + "]" * 200)
        rc, out, err = run_main("check", self.write("a.json", json.dumps(record).encode("ascii")))
        self.assertEqual(rc, 2)
        self.assertIn("GOV-000", out)
        self.assertNotIn("internal error", err)

    def test_adapter_reports_deep_nesting_as_a_parse_error(self):
        record, repairs, error = adapt('{"a": ' * 20000 + "1" + "}" * 20000)
        self.assertIsNone(record)
        self.assertIn("nesting deeper than 256 levels", error)


class Limit(unittest.TestCase):
    def test_256_levels_are_read_and_257_refused(self):
        for opening, closing in (("[", "]"), ('{"a":', "}")):
            fits = opening * 255 + "[]" + closing * 255
            _jsonguard.loads(fits)
            with self.assertRaises(json.JSONDecodeError):
                _jsonguard.loads(opening + fits + closing)

    def test_brackets_in_strings_do_not_count(self):
        self.assertEqual(_jsonguard.loads('["%s\\"%s"]' % ("[" * 300, "{" * 300)), ["[" * 300 + '"' + "{" * 300])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
