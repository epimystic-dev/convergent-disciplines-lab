"""Two records of a sibling project of this lab can be read as they are. Skipped where that folder is missing."""

from __future__ import annotations

import os
import unittest

from tests.support import AT, PKG_DIR, run_main

FOLDER = os.path.join(os.path.dirname(PKG_DIR), "2026-10-23_threadkit", "examples")


@unittest.skipUnless(os.path.isdir(FOLDER), "the sibling project is not here")
class FamilyRecords(unittest.TestCase):
    def test_a_claimed_convergence(self) -> None:
        """The shape is the claim and its falsifier is read; no check is on record and none has a date."""
        rc, out, _ = run_main("scan", os.path.join(FOLDER, "convergence_after_critic.json"), *AT)
        self.assertEqual(rc, 1, out)
        self.assertIn("claim = shape", out)
        self.assertIn("against = falsifier", out)
        self.assertEqual((out.count("CTR-003"), out.count("CTR-001"), out.count("CTR-000")), (1, 0, 0), out)

    def test_an_answer_with_three_claims(self) -> None:
        """One of the three names defeaters; the other two say nothing that would count against them."""
        rc, out, _ = run_main("scan", os.path.join(FOLDER, "answer_good.json"), *AT)
        self.assertEqual(rc, 1, out)
        self.assertIn("3 claim(s)", out)
        self.assertEqual((out.count("CTR-001"), out.count("CTR-000")), (2, 0), out)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
