"""The example files give what the design says about them."""

from __future__ import annotations

import os
import shutil
import unittest
from collections import Counter

from tests.support import AT, EXAMPLES, Files, run_main


def found(out: str) -> Counter:
    return Counter(x.split()[1] for x in out.split("\n") if x.split()[1:2] and x.split()[1].startswith("CTR-"))


class Examples(Files):
    def scan(self, name: str, *args: str):
        return run_main("scan", os.path.join(EXAMPLES, name), *AT, *args)

    def test_bookings(self) -> None:
        rc, out, _ = self.scan("bookings.csv")
        self.assertEqual((rc, found(out)), (2, Counter({"CTR-001": 2, "CTR-003": 1, "CTR-004": 1, "CTR-009": 1})), out)
        self.assertIn("silence", out.split("for you to read")[1])
        self.assertIn("states: 1 labelled untestable, 1 came out against, 2 came out for, 1 overdue, 1 waiting, 1 open", out)

    def test_bookings_against_july(self) -> None:
        rc, out, _ = self.scan("bookings.csv", "--before", os.path.join(EXAMPLES, "bookings-july.csv"))
        self.assertEqual((rc, found(out)["CTR-012"], found(out)["CTR-013"], sum(found(out).values())), (2, 1, 2, 8), out)
        self.assertIn("7 matched, 0 new, 1 gone", out)
        lines = [x for x in out.split("\n") if "CTR-012" in x or "CTR-013" in x]
        self.assertTrue(any("fewer than 50 of 100" in x and "fewer than 30 of 100" in x and "line 2" in x for x in lines), lines)
        self.assertTrue(any("line 9" in x and "bookings-july.csv" in x and "A8" in x for x in lines), lines)

    def test_the_repaired_register_is_healthy_and_records_failures(self) -> None:
        for args in ((), ("--before", os.path.join(EXAMPLES, "bookings-july.csv"))):
            rc, out, _ = self.scan("bookings-repaired.csv", *args)
            self.assertEqual((rc, found(out)), (0, Counter()), out)
            self.assertIn("3 came out against", out)

    def test_json_lines(self) -> None:
        rc, out, _ = self.scan("claims.jsonl")
        self.assertEqual((rc, found(out)), (1, Counter({"CTR-007": 1, "CTR-011": 1})), out)

    def test_markdown(self) -> None:
        rc, out, _ = self.scan("hypotheses.md")
        self.assertEqual((rc, found(out)["CTR-000"]), (1, 0), out)

    def test_every_example_is_used_here(self) -> None:
        self.assertEqual(sorted(os.listdir(EXAMPLES)), ["bookings-july.csv", "bookings-repaired.csv", "bookings.csv", "claims.jsonl", "hypotheses.md"])

    def test_the_input_is_never_changed(self) -> None:
        copy = os.path.join(self.dir, "bookings.csv")
        shutil.copyfile(os.path.join(EXAMPLES, "bookings.csv"), copy)
        with open(copy, "rb") as fh:
            before = fh.read()
        run_main("scan", copy, *AT)
        with open(copy, "rb") as fh:
            self.assertEqual(fh.read(), before)
        self.assertEqual(os.listdir(self.dir), ["bookings.csv"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
