"""The public functions and classes, called the way a program would call them."""

from __future__ import annotations

import dataclasses
import json
import os
import unittest
from datetime import date

from countercheck import (Finding, InputError, Options, ReadOptions, ScanResult, exit_code, read, scan_paths, scan_register,
                          verdict_from)
from tests.support import CSV, MD, RECORD, TODAY, Files, row, scan


class Reading(unittest.TestCase):
    def test_formats(self) -> None:
        for fmt, text in (("csv", CSV), ("tsv", CSV.replace(",", "\t")), ("markdown", MD), ("json", json.dumps([RECORD])),
                          ("jsonl", json.dumps(RECORD))):
            with self.subTest(fmt):
                claims = read(text, fmt, "name").claims
                self.assertEqual([(c.id, c.text, c.against, c.by[0].raw) for c in claims], [("A1", "Texts help", "8 percent are missed", "2027-01-31")])

    def test_errors(self) -> None:
        for fmt, text in (("csv", ""), ("csv", "a,b\n1,2\n"), ("markdown", "text"), ("json", "{"), ("json", "[]"), ("jsonl", "x")):
            with self.subTest(fmt=fmt, text=text), self.assertRaises(InputError) as caught:
                read(text, fmt, "name")
            self.assertNotEqual(str(caught.exception), "")
        self.assertTrue(issubclass(InputError, ValueError))
        with self.assertRaises(ValueError):
            read(CSV, "yaml", "name")

    def test_options_are_frozen(self) -> None:
        for options in (ReadOptions(), Options()):
            field = dataclasses.fields(options)[0].name
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(options, field, None)


class Scanning(Files):
    def test_scan_register(self) -> None:
        found, info = scan_register(read(CSV, "csv", "a.csv"), Options(today=TODAY))
        self.assertEqual((found, info.states["waiting"]), ([], 1))
        found, info = scan_register(read(CSV, "csv", "a.csv"), Options(today=date(2027, 3, 1)))
        self.assertEqual(([f.rule_id for f in found], info.states["overdue"]), (["CTR-004"], 1))
        self.assertIsInstance(found[0], Finding)

    def test_scan_paths(self) -> None:
        good, bad = self.write("a.csv", CSV), self.write("b.csv", "a,b\n1,2\n")
        result = scan_paths([good], Options(today=TODAY))
        self.assertIsInstance(result, ScanResult)
        self.assertEqual((result.verdict, list(result.findings), len(result.inputs), result.today), ("healthy", [], 1, TODAY))
        result = scan_paths([good, bad, os.path.join(self.dir, "gone.csv"), self.dir], Options(today=TODAY))
        self.assertEqual((result.verdict, [f.rule_id for f in result.findings], len(result.inputs)), ("unknown", ["CTR-000"] * 3, 4))

    def test_scan_paths_with_an_earlier_version(self) -> None:
        old = self.write("old.json", [row(status="failed", result="9 percent"), row(id="B", claim="Letters work", against="few reply")])
        new = self.write("new.json", [row(id="B", claim="Letters work", against="few reply")])
        result = scan_paths([new], Options(today=TODAY), before=old)
        self.assertEqual((result.verdict, [f.rule_id for f in result.findings]), ("unhealthy", ["CTR-013"]))

    def test_no_paths_is_not_healthy(self) -> None:
        self.assertNotEqual(scan_paths([], Options(today=TODAY)).verdict, "healthy")

    def test_an_unknown_rule_id_is_never_ignored(self) -> None:
        path = self.write("a.csv", CSV)
        try:
            verdict = scan_paths([path], Options(today=TODAY, disabled=("CTR-099",))).verdict
        except ValueError:
            return
        self.assertNotEqual(verdict, "healthy")


class RollUp(unittest.TestCase):
    def test_verdicts(self) -> None:
        high = scan([row(status="in use", result="failed: 9 percent", due="2026-10-31")])[0]
        medium, info = scan([row(against="")])[0], scan([row(against="Reminder texts do not cut missed appointments")])[0]
        unread = scan([row(), {"id": "x"}])[0]
        self.assertEqual([[f.rule_id for f in x] for x in (high, medium, info, unread)], [["CTR-009"], ["CTR-001"], ["CTR-002"], ["CTR-000"]])
        for found, want in (([], "healthy"), (info, "healthy"), (medium, "needs-attention"), (medium + info, "needs-attention"),
                            (unread, "unknown"), (unread + medium, "unknown"), (high, "unhealthy"), (unread + high + medium, "unhealthy")):
            with self.subTest(want):
                self.assertEqual(verdict_from(found), want)

    def test_exit_codes(self) -> None:
        self.assertEqual([exit_code(v) for v in ("healthy", "needs-attention", "unhealthy", "unknown")], [0, 1, 2, 2])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
