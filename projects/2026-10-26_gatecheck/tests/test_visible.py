"""Text reports show every character of the input outside printable ASCII as <U+XXXX>, line
breaks and tabs included, so a record cannot add lines to its own report."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import unittest

from tests.support import EXAMPLES, bad, load, run_main

VECTORS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vectors", "visible.json")
VECTORS_SHA256 = "b1e6ce1a949487c86ded2068d1ebcd1c164800a06e5eaaef8f6e2cbfe3a08692"
MARKER = "INJECTED"


def variants(node):
    """Copies of a JSON value, each with a line break and the marker added to one text value or key."""
    if isinstance(node, str):
        yield node + "\n" + MARKER + "  healthy"
    elif isinstance(node, (list, dict)):
        for key in range(len(node)) if isinstance(node, list) else list(node):
            for changed in variants(node[key]):
                out = copy.copy(node)
                out[key] = changed
                yield out
            if isinstance(node, dict):
                out = {k: v for k, v in node.items() if k != key}
                out[key + "\n" + MARKER] = node[key]
                yield out


class SharedVectors(unittest.TestCase):
    """The same file is in every project of the family that has this rule."""

    def test_the_file_is_unchanged(self):
        with open(VECTORS, "rb") as fh:
            data = fh.read().replace(b"\r\n", b"\n")  # a checkout may rewrite the line ends
        self.assertEqual(hashlib.sha256(data).hexdigest(), VECTORS_SHA256)

    def test_each_pair(self):
        from gatecheck.text import visible
        with open(VECTORS, encoding="ascii") as fh:
            for text, shown in json.load(fh):
                self.assertEqual(visible(text), shown)


class NoForeignLines(unittest.TestCase):
    def _report(self, data, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rec.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            _, out, err = run_main(args[0], path, *args[1:])
        return out + err

    def test_a_line_break_in_any_text_value(self):
        shown = 0
        for name in sorted(os.listdir(os.path.join(EXAMPLES, "non_conforming"))):
            record = load(os.path.join(EXAMPLES, "non_conforming", name))
            changed = list(variants(record))  # scanned as one array of records
            for args in (("scan", "--include-info", "--as-of", "2026-12-01"), ("validate",)):
                report = self._report(changed, *args)
                foreign = [line for line in report.splitlines() if line.startswith(MARKER)]
                self.assertEqual(foreign, [], (name, args))
                shown += report.count("<U+000A>" + MARKER)
        self.assertGreater(shown, 0, "no report showed the marker")

    def test_look_alike_letters_stay_visible(self):
        record = dict(load(bad("gate_no_trigger")), id="\uff53afe-caf\u00e9")
        report = self._report(record, "scan", "--as-of", "2026-12-01")
        self.assertIn("<U+FF53>afe-caf<U+00E9>  unhealthy", report)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
