"""JSON and JSON Lines: shapes, strictness, and values of the wrong type."""

from __future__ import annotations

import json
import unittest
from typing import Any

from countercheck import InputError, ReadOptions, read
from tests.support import RECORD, Files

C = {"claim": "x", "against": "few"}


def reg(data: Any, fmt: str = "json", **kw: Any) -> Any:
    return read(data if isinstance(data, str) else json.dumps(data), fmt, "x.json", ReadOptions(**kw))


class ReadJson(Files):
    def refused(self, data: Any, part: str, fmt: str = "json", **kw: Any) -> None:
        with self.subTest(ascii(data)[:80]), self.assertRaises(InputError) as caught:
            reg(data, fmt, **kw)
        self.assertIn(part, str(caught.exception))

    def test_shapes(self) -> None:
        for data in (C, [C], {"title": "t", "assumptions": [C]}, {"claims": [C], "routes": [{"id": 1}]}):
            with self.subTest(ascii(data)):
                self.assertEqual([c.text for c in reg(data).claims], ["x"])

    def test_one_list_has_to_be_chosen(self) -> None:
        self.refused({"a": [C], "b": [C]}, "choose one with --at KEY")
        self.assertEqual(len(reg({"a": [C], "b": [C, C]}, at="b").claims), 2)
        self.refused({"a": [C]}, "no list under that key", at="z")

    def test_no_register(self) -> None:
        for text, part in (("null", "got null"), ("42", "got a number"), ('"x"', "got text"), ("[]", "the list is empty"),
                           ("{}", "keys: none"), ("true", "got true or false")):
            self.refused(text, part)

    def test_strict_reading(self) -> None:
        self.refused('{"claim":"a","claim":"b"}', "appears twice")
        self.refused('[{"claim":"a","x":{"y":1,"y":2}}]', "appears twice")
        self.refused('[{"claim":"a","x":NaN}]', "NaN")
        self.refused('[{"claim":"a","x":Infinity}]', "Infinity")
        self.refused('[{"claim":"a","x":-Infinity}]', "-Infinity")
        self.refused('[{"claim":"a","x":1e999}]', "out of range")
        self.refused('{"claim":"a",}', "not valid JSON at line 1")
        self.refused('{"claim":"a"} {"claim":"b"}', "not valid JSON at line 1")
        self.refused('{"claim":"a","b.c":1,"b":{"c":2}}', "both called 'b.c'")

    def test_nesting(self) -> None:
        def nested(depth: int) -> str:
            return '{"claim":"x","against":"y","z":' + "[" * depth + "]" * depth + "}"
        self.assertEqual(len(reg(nested(255)).claims), 1)
        for depth in (256, 5000, 200000):
            self.refused(nested(depth), "more than 256 levels")
        self.assertEqual(len(reg({"claim": "[" * 300 + '"' + "{" * 300, "against": "y"}).claims), 1)       # brackets in a text do not count
        for depth, ok in ((7, True), (9, False)):
            inner = record = dict(C)
            for _ in range(depth):
                inner["n"] = {}
                inner = inner["n"]
            if ok:
                self.assertEqual(len(reg(record).claims), 1)
            else:
                self.refused(record, "nested too deeply")

    def test_wrong_types(self) -> None:
        """One bad record is one problem; the good record beside it is still read."""
        for role, bad in (("claim", 5), ("claim", ["a"]), ("claim", True), ("claim", {"writer": "a"}), ("against", [1]), ("due", True),
                          ("sources", [{"x": 1}]), ("notes", False), ("id", True), ("result", [{"x": 1}]), ("result", True)):
            with self.subTest(role=role, bad=ascii(bad)):
                r = reg([dict(C, **{role: bad}), C])
                self.assertEqual((len(r.claims), len(r.problems)), (1, 1))

    def test_records_of_the_wrong_type(self) -> None:
        r = reg([C, 3, None, [1], "a"])
        self.assertEqual((len(r.claims), [p.message for p in r.problems]), (1, [
            "this record is a number, not an object", "this record is null, not an object",
            "this record is a list, not an object", "this record is text, not an object"]))
        self.assertEqual([p.line for p in r.problems], [2, 3, 4, 5])

    def test_accepted_values(self) -> None:
        c = reg(dict(C, id=7, status=True, against=["few", "none"], sources=["s", {"ref": "t", "based_on": "s"}],
                     forecast={"window": {"to": "2027-01-01"}})).claims[0]
        self.assertEqual((c.id, c.outcome, c.against, len(c.sources), c.by[0].raw), ("7", "for", "few; none", 2, "2027-01-01"))

    def test_a_number_is_what_a_table_would_have(self) -> None:
        c = reg(dict(C, against=3, result=5.1, id=1.5, due=20270101)).claims[0]
        self.assertEqual((c.against, c.result, c.id, c.dates[0][1].problem), ("3", "5.1", "1.5", "unreadable"))

    def test_null_is_a_blank_cell(self) -> None:
        rc, out, _ = self.run_on("a.json", [dict(RECORD, falsifier=None)])
        self.assertTrue(rc in (1, 2), out)             # reported as missing or as not read, never healthy

    def test_keys_of_every_way_to_name_a_source(self) -> None:
        for key in ("ref", "url", "title", "name", "source"):
            with self.subTest(key):
                self.assertEqual(len(reg(dict(C, sources=[{key: "a"}, {key: "b"}])).claims[0].sources), 2)
        for key in ("based_on", "derived_from", "cites"):
            with self.subTest(key):
                record = dict(RECORD, status="confirmed", result="6 percent", sources=[{"ref": "A"}, {"ref": "B", key: "A"}])
                self.assertIn("CTR-007", self.run_on("a.json", record)[1])

    def test_lines(self) -> None:
        text = '{"claim":"a\u2028b","against":"y"}\n\n{"claim":"c","against":"y"}\n'
        self.assertEqual([(c.line, c.text) for c in reg(text, "jsonl").claims], [(1, "a b"), (3, "c")])
        self.refused('{"claim":"a"}\n{oops}\n', "line 2", "jsonl")
        self.refused('{"claim":"a"}\n{"claim":"b","claim":"c"}\n', "line 2", "jsonl")
        for bad in ("5", "null", '"a"', "[]", "{}"):
            with self.subTest(bad):
                self.assert_not_read(self.run_on("a.jsonl", json.dumps(RECORD) + "\n" + bad + "\n"))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
