"""The README's library example and the guide's sample declaration are run, so they cannot drift from the code."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import unittest

from tests.support import LAB_ROOT, PKG_DIR
from threadkit.audit import audit

FENCE = "`" * 3
GUIDE = os.path.join(LAB_ROOT, "docs", "IMPLEMENTING.md")


class ReadmeExample(unittest.TestCase):
    def test_library_example_runs(self):
        with open(os.path.join(PKG_DIR, "README.md"), encoding="utf-8") as fh:
            text = fh.read()
        blocks = re.findall(FENCE + "python\n(.*?)" + FENCE, text, re.S)
        self.assertTrue(blocks, "README has no python example")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(compile(blocks[0], "README.md", "exec"), {})
        lines = out.getvalue().splitlines()
        self.assertEqual(lines, ["58 strong", "unhealthy ['REG-001']", "partial"])

    @unittest.skipUnless(os.path.isfile(GUIDE), "not inside the lab repository")
    def test_the_sample_declaration_of_the_guide_passes_the_audit(self):
        with open(GUIDE, encoding="utf-8") as fh:
            blocks = re.findall(FENCE + "json\n(.*?)" + FENCE, fh.read(), re.S)
        samples = [json.loads(b) for b in blocks if '"adopted"' in b]
        self.assertEqual(len(samples), 1)
        self.assertEqual([f.code for f in audit(samples[0]) if f.severity != "INFO"], [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
