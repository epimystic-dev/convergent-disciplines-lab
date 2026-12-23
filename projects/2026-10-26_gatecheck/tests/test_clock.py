"""The date a record is judged on is an input, not a side effect of the computer's clock."""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

import gatecheck.rules
import gatecheck.scan
from gatecheck.findings import Verdict
from gatecheck.scan import scan_record, scan_records
from tests.support import AS_OF, bad, codes, load, ok, run_main, run_readme_example


class _NoClock(date):
    @classmethod
    def today(cls):
        raise AssertionError("the clock was read although a date was given")


def _clock(day: date):
    return type("_Clock", (date,), {"today": classmethod(lambda cls: day)})


class WithADateTheClockIsNotRead(unittest.TestCase):
    def setUp(self):
        for module in (gatecheck.rules, gatecheck.scan):
            patcher = mock.patch.object(module, "date", _NoClock)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_patch_works(self):
        with self.assertRaises(AssertionError):
            scan_record(load(ok("gate_healthy")))

    def test_conforming_examples(self):
        for name in ("gate_healthy", "target_healthy"):
            r = scan_record(load(ok(name)), as_of=AS_OF)
            self.assertEqual((r.verdict, codes(r.findings)), (Verdict.HEALTHY, []), name)

    def test_readme_example(self):
        self.assertEqual(run_readme_example()["result"].verdict, Verdict.HEALTHY)

    def test_scan_records_passes_the_date_on(self):
        results = scan_records([load(ok("gate_healthy"))] * 2, as_of=AS_OF)
        self.assertEqual([r.as_of for r in results], [AS_OF, AS_OF])


class WithoutADateTodayIsUsed(unittest.TestCase):
    def test_stale_review_still_fires(self):
        r = scan_record(load(bad("stale_review")))
        self.assertIn("GATE-009", codes(r.findings))

    def test_today_is_recorded_in_the_result(self):
        day = date(2027, 10, 2)
        with mock.patch.object(gatecheck.scan, "date", _clock(day)):
            r = scan_record(load(ok("gate_healthy")))
        self.assertEqual(r.as_of, day)
        self.assertEqual(r.to_dict()["as_of"], "2027-10-02")
        self.assertEqual(codes(r.findings), ["GATE-009"])


class AsOfOption(unittest.TestCase):
    def test_a_later_date_makes_the_review_stale(self):
        rc, out, _ = run_main("scan", ok("gate_healthy"), "--as-of", "2027-10-02")
        self.assertEqual(rc, 1)
        self.assertIn("GATE-009", out)
        self.assertIn("2027-10-02", out)

    def test_json_names_the_date(self):
        rc, out, _ = run_main("scan", ok("gate_healthy"), "--as-of", "2026-12-01", "--json")
        payload = json.loads(out)
        self.assertEqual(rc, 0)
        self.assertEqual(payload["as_of"], "2026-12-01")
        self.assertEqual(payload["results"][0]["as_of"], "2026-12-01")

    def test_invalid_date_exits_2(self):
        for text in ("2027-13-01", "tomorrow", ""):
            rc, out, err = run_main("scan", ok("gate_healthy"), "--as-of", text)
            self.assertEqual((rc, out), (2, ""), text)
            self.assertIn("--as-of", err)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
