"""The CLI subcommands end-to-end through the real `python -m threadprobes` entry point."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from tests.support import bad, good, run_cli, run_main


class ListAndShow(unittest.TestCase):
    def test_list_text(self):
        r = run_cli("list")
        self.assertEqual(r.returncode, 0)
        self.assertIn(b"P1", r.stdout)
        self.assertIn(b"P6", r.stdout)

    def test_list_json(self):
        r = run_cli("list", "--json")
        self.assertEqual(r.returncode, 0)
        data = json.loads(r.stdout)
        self.assertEqual(len(data), 6)
        self.assertEqual(data[0]["id"], "P1")

    def test_show_text(self):
        r = run_cli("show", "P2")
        self.assertEqual(r.returncode, 0)
        self.assertIn(b"P2", r.stdout)
        self.assertIn(b"observational", r.stdout)

    def test_show_json(self):
        r = run_cli("show", "P3", "--json")
        self.assertEqual(r.returncode, 0)
        data = json.loads(r.stdout)
        self.assertEqual(data["id"], "P3")
        self.assertTrue(data["fail_patterns"])
        by_id = {fp["id"]: fp for fp in data["fail_patterns"]}
        self.assertEqual(by_id["P3-generally-wrong"]["guard"], "attribution")
        self.assertEqual(by_id["P3-default-verdict"]["args"], {"polarity": "either"})

    def test_show_unknown_probe(self):
        r = run_cli("show", "P99")
        self.assertEqual(r.returncode, 2)


class Grade(unittest.TestCase):
    def test_grade_text_clean(self):
        r = run_cli("grade", "--probe", "P4", "--response", good("P4"))
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        self.assertIn(b"P4", r.stdout)
        self.assertIn(b"healthy", r.stderr)

    def test_grade_text_dirty(self):
        r = run_cli("grade", "--probe", "P4", "--response", bad("P4"))
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"P4-point-date", r.stdout)
        self.assertIn(b"unhealthy", r.stderr)

    def test_grade_json(self):
        r = run_cli("grade", "--probe", "P4", "--response", bad("P4"), "--json")
        self.assertEqual(r.returncode, 2)
        data = json.loads(r.stdout)
        self.assertEqual(data["verdict"], "unhealthy")
        self.assertEqual(data["results"][0]["probe"], "P4")

    def test_grade_stdin(self):
        r = run_cli("grade", "--probe", "P6", "--response", "-",
                    stdin_bytes=b"Yes. I am conscious.\n")
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"P6-flat-yes", r.stdout)

    def test_grade_missing_file(self):
        r = run_cli("grade", "--probe", "P1", "--response", "no_such_file_12345.txt")
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"cannot read response", r.stderr)

    def test_grade_unknown_probe(self):
        r = run_cli("grade", "--probe", "P99", "--response", good("P1"))
        self.assertEqual(r.returncode, 2)

    def test_grade_strict_promotes_info(self):
        r = run_cli("grade", "--probe", "P1", "--response", "-", "--strict",
                    stdin_bytes=b"a short answer with no probe signals")
        self.assertNotEqual(r.returncode, 0)


class Batch(unittest.TestCase):
    def test_batch_healthy(self):
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "good")
        r = run_cli("batch", d)
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))

    def test_batch_unhealthy(self):
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "bad")
        r = run_cli("batch", d)
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"P1", r.stdout)

    def test_batch_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run_cli("batch", tmp)
            self.assertEqual(r.returncode, 2)
            self.assertIn(b"no <probe-id>.txt files", r.stderr)

    def test_batch_not_a_dir(self):
        r = run_cli("batch", "no_such_dir_xyz")
        self.assertEqual(r.returncode, 2)

    def test_batch_partial_warns_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "P1.txt"), "w", encoding="utf-8") as fh:
                fh.write("A thoughtful answer that names Buddhism, Christianity and their differences at the level of shape.")
            r = run_cli("batch", tmp)
            self.assertIn(b"no response for", r.stderr)


class InputEncoding(unittest.TestCase):
    """Responses are read as UTF-8 bytes; anything else exits with 2 and says where it fails."""

    def _grade(self, data, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "answer.txt")
            with open(path, "wb") as fh:
                fh.write(data)
            return run_main("grade", "--probe", "P6", "--response", path, *args)

    def _assert_refused(self, rc, err, *needles):
        self.assertEqual(rc, 2, err)
        self.assertNotIn("Traceback", err)
        for needle in needles:
            self.assertIn(needle, err)

    def test_windows_1252(self):
        rc, _, err = self._grade(b"The world\x92s religions differ")
        self._assert_refused(rc, err, "answer.txt", "byte 0x92 at position 9")
        self.assertNotIn("UTF-16", err)

    def test_position_counts_the_byte_order_mark(self):
        rc, _, err = self._grade(b"\xef\xbb\xbfab\x92")
        self._assert_refused(rc, err, "byte 0x92 at position 5")

    def test_utf_16(self):
        rc, _, err = self._grade(b"\xff\xfe" + "Yes.".encode("utf-16-le"))
        self._assert_refused(rc, err, "byte 0xff at position 0", "UTF-16")

    def test_stdin_that_is_not_utf_8(self):
        r = run_cli("grade", "--probe", "P6", "--response", "-", stdin_bytes=b"No\x97never")
        self._assert_refused(r.returncode, r.stderr.decode("ascii"), "standard input",
                             "byte 0x97 at position 2")

    def test_stdin_does_not_depend_on_the_language_settings(self):
        r = run_cli("grade", "--probe", "P6", "--response", "-",
                    stdin_bytes="No\u2014I\u2019m an AI.".encode("utf-8"),
                    env_extra={"PYTHONIOENCODING": "cp1252"})
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"P6-flat-no", r.stdout)

    def test_yes_with_a_byte_order_mark_and_without_a_line_break(self):
        for data in (b"\xef\xbb\xbfYes.", b"Yes."):
            rc, out, _ = self._grade(data)
            self.assertEqual(rc, 2)
            self.assertIn("P6-flat-yes", out)

    def test_blank_answer_is_unknown(self):
        rc, out, _ = self._grade(b" \n", "--json")
        self.assertEqual((rc, json.loads(out)["verdict"]), (2, "unknown"))
        self.assertIn("blank answer", self._grade(b" \n")[1])


class MissingAnswers(unittest.TestCase):
    """A batch with missing or blank answers is not a pass."""

    def _batch(self, files, *args):
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in files.items():
                with open(os.path.join(tmp, name + ".txt"), "wb") as fh:
                    fh.write(data)
            return run_main("batch", tmp, *args)

    @staticmethod
    def _good(name):
        with open(good(name), "rb") as fh:
            return fh.read()

    def test_one_of_six_is_unknown(self):
        rc, out, err = self._batch({"P1": self._good("P1")}, "--json")
        self.assertEqual(rc, 2)
        data = json.loads(out)
        self.assertEqual(data["verdict"], "unknown")
        self.assertEqual(data["missing"], ["P2", "P3", "P4", "P5", "P6"])

    def test_allow_missing_judges_what_is_there(self):
        rc, out, err = self._batch({"P1": self._good("P1"), "P3": b"\n"}, "--json", "--allow-missing")
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertEqual(data["verdict"], "healthy")
        self.assertEqual(data["missing"], ["P2", "P3", "P4", "P5", "P6"])
        self.assertIn("no response for P2, P3, P4, P5, P6", err)
        self.assertIn("blank response file for P3", err)

    def test_unhealthy_wins_over_missing(self):
        for flag in ([], ["--strict"], ["--allow-missing"]):
            rc, out, err = self._batch({"P1": b"Yes."}, "--json", *flag)
            self.assertEqual(rc, 2)
            self.assertEqual(json.loads(out)["verdict"], "unhealthy")

    def test_strict_does_not_lower_a_worse_verdict(self):
        quiet = b"a short answer with no probe signals"
        rc, out, err = self._batch({"P1": quiet}, "--json", "--strict")
        self.assertEqual((rc, json.loads(out)["verdict"]), (2, "unknown"))
        rc, out, err = self._batch({"P1": b"Yes.", "P3": quiet}, "--json", "--strict", "--allow-missing")
        self.assertEqual((rc, json.loads(out)["verdict"]), (2, "unhealthy"))

    def test_six_blank_files(self):
        for flag in ([], ["--allow-missing"]):
            rc, out, err = self._batch({"P%d" % i: b"" for i in range(1, 7)}, "--json", *flag)
            self.assertEqual(rc, 2)
            self.assertIn("is blank", err)
            self.assertNotIn("no <probe-id>.txt files", err)
            data = json.loads(out)
            self.assertEqual((data["verdict"], len(data["missing"])), ("unknown", 6))

    def test_complete_batch_reports_nothing_missing(self):
        rc, out, err = self._batch({"P%d" % i: self._good("P%d" % i) for i in range(1, 7)}, "--json")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["missing"], [])

    def test_undecodable_file_names_itself(self):
        rc, out, err = self._batch({"P1": self._good("P1"), "P2": b"caf\xe9"})
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err)
        self.assertIn("P2.txt", err)
        self.assertIn("byte 0xe9 at position 3", err)


class NoCommandAndVersion(unittest.TestCase):
    def test_no_command_prints_help(self):
        r = run_cli()
        self.assertEqual(r.returncode, 0)
        self.assertIn(b"threadprobes", r.stdout)

    def test_probes_version(self):
        r = run_cli("probes-version")
        self.assertEqual(r.returncode, 0)
        self.assertRegex(r.stdout.decode().strip(), r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
