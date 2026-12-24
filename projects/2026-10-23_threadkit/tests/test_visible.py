"""Values from the input are shown with every character outside printable ASCII escaped."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import unittest

from threadkit.text import visible
from tests.support import deepcopy, load_example, run_main

VECTORS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vectors", "visible.json")
SHA256 = "b1e6ce1a949487c86ded2068d1ebcd1c164800a06e5eaaef8f6e2cbfe3a08692"
MARKER = "FORGED"
RECORDS = (
    ("check", "answer_bad.json"), ("check", "answer_good.json"), ("check", "answer_moral.json"),
    ("assess", "convergence_flattened.json"), ("lint", "dialogue_evasive.json"),
    ("decide", "decision_weak.json"), ("review", "review_weak.json"),
    ("consensus", "consensus_copies.json"), ("audit", "deployment_weak.json"),
)


def text_values(node, path=()):
    """The path of every text value in a record."""
    if isinstance(node, str):
        yield path
    elif isinstance(node, (dict, list)):
        for key, value in (node.items() if isinstance(node, dict) else enumerate(node)):
            yield from text_values(value, path + (key,))


def with_suffix(record, path, suffix):
    record = deepcopy(record)
    node = record
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] += suffix
    return record


class Vectors(unittest.TestCase):
    def test_shared_vectors(self):
        with open(VECTORS, "rb") as fh:
            data = fh.read()
        # A checkout may have changed the line endings; the content must be the family's.
        self.assertEqual(hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest(), SHA256)
        for raw, shown in json.loads(data.decode("ascii")):
            self.assertEqual(visible(raw), shown)


class Reports(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tk_visible_")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.path = os.path.join(self.dir, "r.json")

    def run_on(self, record, *args):
        with open(self.path, "w", encoding="ascii") as fh:
            json.dump(record, fh)
        return run_main(*(args + (self.path,)))

    def assert_no_forged_line(self, *streams):
        for text in streams:
            self.assertEqual([l for l in text.splitlines() if l.startswith(MARKER)], [])
            self.assertTrue(all(ch == "\n" or 32 <= ord(ch) < 127 for ch in text), ascii(text))

    def test_no_value_can_start_a_line_of_the_report(self):
        for command, name in RECORDS:
            record = load_example(name)
            for path in text_values(record):
                with self.subTest(command=command, name=name, path=path):
                    _, out, err = self.run_on(with_suffix(record, path, "\n" + MARKER), command, "--include-info")
                    self.assert_no_forged_line(out, err)
                    self.assertNotIn("\\n", out + err)

    def test_quoted_values_are_escaped_the_same_way(self):
        record = load_example("convergence_flattened.json")
        for route in record["routes"]:
            route["sources"] = ["Sm\u00edth\n2004\u200b"]
        _, out, _ = self.run_on(record, "assess", "--include-info")
        self.assertIn("the same source ('Sm<U+00ED>th<U+000A>2004<U+200B>')", out)
        _, out, err = self.run_on({"x\ty": 1}, "validate", "claim")
        self.assertIn("unexpected field 'x<U+0009>y'", out + err)

    def test_field_names_are_escaped_too(self):
        _, out, err = self.run_on({"x\n" + MARKER: 1}, "check")
        self.assert_no_forged_line(out, err)
        _, out, err = self.run_on({"x\n" + MARKER: 1}, "validate", "claim")
        self.assert_no_forged_line(out, err)

    def test_look_alike_letters_and_accents_are_not_folded_away(self):
        record = load_example("answer_good.json")
        record["claims"][0]["text"] = "\uff53\uff41\uff46\uff45 caf\u00e9\tx"
        rc, out, _ = self.run_on(record, "check", "--ascii")
        self.assertIn("<U+FF53><U+FF41><U+FF46><U+FF45> caf<U+00E9><U+0009>x", out)
        rc, out, _ = self.run_on(record, "check", "--json")
        self.assertIn(record["claims"][0]["text"], json.loads(out)["text"])

    def test_the_labs_own_texts_stay_readable(self):
        _, out, _ = run_main("list", "--strand", "F")
        self.assertIn("Niskama", out)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
