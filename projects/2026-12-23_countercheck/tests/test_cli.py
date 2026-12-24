"""The command: exit codes, options, usage errors, and input that must never come out as healthy."""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from tests.support import ALL_IDS, AT, CSV, MD, RECORD, SEVERITIES, Files, run_main

NOTE = CSV.replace("8 percent are missed", "Texts do not help")              # CTR-002, a note
GAP = CSV.replace("8 percent are missed", "")                               # CTR-001
WRONG = "ID,Claim,Falsifier,Status,Result,Decision\nA1,Texts help,8 percent,in use,failed: 9 percent,\n"      # CTR-009


class Verdicts(Files):
    def test_exit_codes(self) -> None:
        for text, args, rc, verdict in ((CSV, (), 0, "healthy"), (NOTE, (), 0, "healthy"), (NOTE, ("--include-info",), 0, "healthy"),
                                        (NOTE, ("--strict",), 1, "needs-attention"), (GAP, (), 1, "needs-attention"),
                                        (GAP, ("--strict",), 1, "needs-attention"), (WRONG, (), 2, "unhealthy"),
                                        (CSV + "A2,x\n", (), 2, "unknown"), (WRONG + "A2,x\n", (), 2, "unhealthy")):
            with self.subTest(verdict=verdict, args=args):
                got, out, _ = self.run_on("a.csv", text, *args)
                self.assertEqual((got, "verdict: " + verdict in out), (rc, True), out)

    def test_hidden_notes_are_mentioned(self) -> None:
        self.assertIn("1 note(s) not shown", self.run_on("a.csv", NOTE)[1])
        self.assertIn("CTR-002", self.run_on("a.csv", NOTE, "--include-info")[1])

    def test_the_worst_file_decides(self) -> None:
        good, gap, bad = self.write("a.csv", CSV), self.write("b.csv", GAP), self.write("c.csv", WRONG)
        self.assertEqual(run_main("scan", good, gap, *AT)[0], 1)
        self.assertEqual(run_main("scan", bad, good, gap, *AT)[0], 2)
        self.assertEqual(run_main("scan", good, os.path.join(self.dir, "gone.csv"), *AT)[0], 2)

    def test_without_today(self) -> None:
        rc, out, _ = run_main("scan", self.write("a.csv", CSV))
        self.assertEqual((rc, "CTR-004" in out, "--today" in out), (1, True, True), out)
        self.assertEqual(run_main("scan", self.write("a.csv", "Claim,Status\nEveryone matters,value judgement\n"))[0], 0)

    def test_no_result_depends_on_the_day_of_the_run(self) -> None:
        """The same file is healthy on one given day and late on another, whatever the clock says."""
        for day, rc in (("1999-01-01", 0), ("2027-01-31", 0), ("2027-02-01", 1), ("9999-12-31", 1)):
            with self.subTest(day):
                self.assertEqual(self.run_on("a.csv", CSV, "--today", day)[0], rc)


class Options(Files):
    def test_disable(self) -> None:
        self.assertEqual(self.run_on("a.csv", GAP, "--disable", "CTR-001")[0], 0)
        self.assertEqual(self.run_on("a.csv", GAP, "--disable", "CTR-003")[0], 1)
        self.assertEqual(self.run_on("a.csv", GAP.replace("open", "Parked"), "--disable", "CTR-001", "--disable", "CTR-015")[0], 0)

    def test_nothing_is_healthy_when_no_rule_was_active(self) -> None:
        args = [x for i in ALL_IDS for x in ("--disable", i)]
        for data in (CSV, WRONG):
            rc, out, err = self.run_on("a.csv", data, *args)
            self.assertEqual(rc, 2, out)
            self.assertNotIn("verdict: healthy", out)
            self.assertNotEqual(err, "")

    def test_a_disabled_rule_does_not_hide_input_that_was_not_read(self) -> None:
        args = [x for i in ALL_IDS[1:] for x in ("--disable", i)]
        self.assert_not_read(self.run_on("a.csv", CSV + "A2,x\n", *args))

    def test_word(self) -> None:
        for meaning, rc in (("open", 0), ("held", 0), ("dropped", 0), ("confirmed", 1), ("failed", 1), ("unclear", 0), ("done", 1)):      # an unclear answer with a later date is no fault
            with self.subTest(meaning):
                self.assertEqual(self.run_on("a.csv", CSV.replace("open", "Parked"), "--word", "Parked=" + meaning)[0], rc)

    def test_format(self) -> None:
        for name, data, fmt in (("a.dat", CSV, "csv"), ("b.dat", CSV.replace(",", "\t"), "tsv"), ("c.dat", MD, "markdown"),
                                ("d.dat", json.dumps([RECORD]), "json"), ("e.dat", json.dumps(RECORD) + "\n", "jsonl")):
            with self.subTest(fmt):
                self.assertEqual(self.run_on(name, data)[0], 2)               # no known ending
                self.assertEqual(self.run_on(name, data, "--format", fmt)[0], 0)
        self.assertEqual(self.run_on("a.csv", CSV, "--format", "json")[0], 2)

    def test_at(self) -> None:
        data = {"a": [RECORD], "b": [dict(RECORD, falsifier="")]}
        self.assertEqual([self.run_on("a.json", data, *x)[0] for x in ((), ("--at", "a"), ("--at", "b"), ("--at", "c"))], [2, 0, 1, 2])

    def test_where(self) -> None:
        text = "Type,Description,Status,Due date\nRisk,It rains,open,2027-01-01\nAssumption,Texts help,open,2027-01-31\n"
        out = self.run_on("a.csv", text, "--where", "Type=assumption")[1]
        self.assertIn("1 claim(s)", out)
        self.assertIn("1 row(s) left out", out)

    def test_where_twice_means_both(self) -> None:
        text = "Type,Site," + CSV.replace("\nA1", "\nAssumption,North,A1") + "Assumption,South,A2,x,y,2027-01-31,open\nRisk,North,A3,x,y,2027-01-31,open\n"
        rc, out, _ = self.run_on("a.csv", text, "--where", "Type=Assumption", "--where", "Site=North")
        self.assertEqual(rc, 0, out)
        self.assertIn("1 claim(s)", out)


class UsageErrors(Files):
    def test_each_ends_with_2_and_names_the_culprit(self) -> None:
        path = self.write("a.csv", CSV)
        for args, culprit in (
            (["--disable", "CTR-099"], "CTR-099"), (["--disable", "CTR-000"], "CTR-000"), (["--disable", "ctr-001"], "ctr-001"),
            (["--disable", ""], "''"), (["--disable", "CTR-001,CTR-002"], "CTR-001,CTR-002"), (["--disable", "CTR-001 "], "CTR-001"),
            (["--today", "23/12/2026"], "23/12/2026"), (["--today", "2026-13-01"], "2026-13-01"), (["--today", "tomorrow"], "tomorrow"),
            (["--today", ""], "today"), (["--dates", "ymd"], "ymd"), (["--format", "yaml"], "yaml"), (["--map", "owner=ID"], "--map"), (["--map", "claim fallback=ID"], "--map"),
            (["--map", "by=Nope"], "Nope"), (["--word", "x=y"], "--word"), (["--word", "x"], "word"), (["--word", "=open"], "word"),
            (["--where", "Status"], "where"), (["--where", "Nope=1"], "Nope"), (["--where", "Status=nope"], "where"),
            (["--at", "list"], "--at"), (["--nope"], "--nope"), (["--before"], "--before"),
        ):
            with self.subTest(args):
                rc, out, err = run_main("scan", path, *(args if "--today" in args else args + list(AT)))
                self.assertEqual(rc, 2, out)
                self.assertIn(culprit, err)
                self.assertNotIn("Traceback", err)
                self.assertNotIn("verdict: healthy", out)

    def test_before_takes_one_file(self) -> None:
        path = self.write("a.csv", CSV)
        self.assertEqual(run_main("scan", path, path, "--before", path, *AT)[0], 2)
        self.assertEqual(run_main("scan", path, "--before", path, *AT)[0], 0)

    def test_commands(self) -> None:
        for args in (["scan"], ["show"], ["show", "CTR-999"], ["show", "ctr-001"], ["nope"]):
            with self.subTest(args):
                rc, _, err = run_main(*args)
                self.assertEqual(rc, 2)
                self.assertNotEqual(err, "")


class OtherCommands(unittest.TestCase):
    def test_rules(self) -> None:
        rc, out, _ = run_main("rules")
        self.assertEqual(rc, 0)
        for i in ALL_IDS:
            self.assertEqual(out.count(i), 1)
        rc, out, _ = run_main("rules", "--json")
        rules = json.loads(out)
        rules = rules if isinstance(rules, list) else rules["rules"]
        self.assertEqual([(r["id"], r["severity"]) for r in rules], [(i, SEVERITIES.get(i, "MEDIUM")) for i in ALL_IDS])

    def test_show(self) -> None:
        for i in ALL_IDS:
            rc, out, _ = run_main("show", i)
            self.assertEqual((rc, i in out, SEVERITIES.get(i, "MEDIUM") in out), (0, True, True))

    def test_words(self) -> None:
        rc, out, _ = run_main("words")
        self.assertEqual(rc, 0)
        for word in ("kill criteria", "assumption", "deadline", "confirmed", "inconclusive", "untestable"):
            self.assertIn(word, out)


class NeverHealthy(Files):
    def test_input_that_cannot_be_read(self) -> None:
        cases = {
            "empty.csv": "", "blank.csv": " \n \n", "header.csv": "Claim,Falsifier\n", "other.csv": "a,b\n1,2\n", "bytes.csv": b"\xff\xfe\xff",
            "quote.csv": 'Claim,Falsifier\n"a,b\n', "empty.json": "", "open.json": "[", "word.json": "nan", "nan.json": '[{"claim": "a", "x": NaN}]',
            "twice.json": '{"claim": "a", "claim": "b"}', "deep.json": "[" * 100000, "deep2.json": '{"a":' * 100000, "none.json": "[]", "null.json": "null",
            "deepok.json": "[" * 300 + "]" * 300, "empty.jsonl": "\n\n", "bad.jsonl": json.dumps(RECORD) + "\nnot json\n", "empty.md": "",
            "prose.md": "# Plan\n\nText.\n", "bad.md": b"| Claim |\n|---|\n| \xe9 |\n", "file.xlsx": b"PK\x03\x04", "file.yaml": "claim: a\n", "noending": CSV,
        }
        for name, data in cases.items():
            with self.subTest(name):
                self.assert_not_read(self.run_on(name, data), name)
                rc, out, err = self.run_on(name, data, "--json")
                d = json.loads(out)
                self.assertEqual((rc, d["summary"]["verdict"]), (2, "unknown"))
                self.assertEqual({f["rule_id"] for f in d["findings"]}, {"CTR-000"})
                self.assertNotEqual(err, "")

    def test_paths(self) -> None:
        for path in (self.dir, os.path.join(self.dir, "gone.csv"), os.path.join(self.dir, "no", "such.md"), "", "a\0b.csv"):
            with self.subTest(ascii(path)):
                rc, out, err = run_main("scan", path, *AT)
                self.assertEqual(rc, 2)
                self.assertNotIn("Traceback", err)
                self.assertNotEqual(err, "")
                self.assertNotIn("healthy", out.replace("unhealthy", ""))

    def test_an_internal_error(self) -> None:
        """A crash is never 0 and never 1, prints one line and no traceback."""
        csv_path, json_path = self.write("a.csv", CSV), self.write("a.json", [RECORD])
        reached = set()
        for path, target in ((csv_path, "csv.reader"), (json_path, "json.loads"), (json_path, "json.JSONDecoder.decode")):
            for error in (RuntimeError("boom"), KeyError("boom"), RecursionError("boom"), MemoryError()):
                with self.subTest(target=target, error=repr(error)), mock.patch(target, side_effect=error) as patched:
                    rc, out, err = run_main("scan", path, *AT)
                    if not patched.called:
                        continue                      # this reader goes another way
                    reached.add(path)
                    self.assertEqual(rc, 2, out)
                    self.assertNotEqual(err, "")
                    self.assertNotIn("Traceback", err)
                    self.assertNotIn("verdict: healthy", out)
        self.assertEqual(reached, {csv_path, json_path})

    def test_an_error_inside_a_rule(self) -> None:
        """A rule that crashes must not be passed over."""
        path = self.write("a.csv", CSV)
        with mock.patch("countercheck.scan.scan_register", side_effect=ValueError("boom")) as patched:
            rc, out, err = run_main("scan", path, *AT)
        self.assertTrue(patched.called)
        self.assertEqual((rc, "Traceback" in err, "verdict: healthy" in out), (2, False, False))
        self.assertIn("internal error", err)


class LongInput(Files):
    def test_long_cells_take_time_in_proportion(self) -> None:
        """Patterns that can match in many ways would need hours for these."""
        size = 200000
        for name, cell in (("spaces", "a" + " " * size + "b"), ("words", "not " * (size // 4)), ("dashes", "-" * size + "x"),
                           ("digits", "1" * size), ("stars", "*" * size + "a"), ("brackets", "[" * size), ("dots", "a." * (size // 2))):
            with self.subTest(name):
                record = dict(RECORD, claim="c " + cell, falsifier=cell + " 5", due=cell, result=cell, notes=cell, source=cell, status=cell)
                rc, _, err = self.run_on("a.json", [record])
                self.assertIn(rc, (1, 2))
                self.assertNotIn("internal error", err)
                line = "| " + "c " + cell.replace("|", "") + " | x |\n"
                self.run_on("a.md", "| Claim | Falsifier |\n|" + "-" * size + "|---|\n" + line)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
