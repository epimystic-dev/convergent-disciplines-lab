"""DERIVATION.md: few quotations, each with its place, and nothing quoted anywhere else."""

from __future__ import annotations

import os
import re
import unittest

from tests.support import ALL_IDS, PKG_DIR
from tests.test_source_files import project_files


def text_of(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def quotations() -> list:
    """(quotation, layer, section) for every '> "..."' with its line '> -- LAYER, section'."""
    result, quote = [], []
    for line in text_of(os.path.join(PKG_DIR, "DERIVATION.md")).split("\n"):
        place = re.match(r"> -- ([A-Z]+[0-9]+), (?:section )?(\S.*)\Z", line)
        if place:
            result.append((" ".join(quote).strip('"'), place.group(1), place.group(2)))
            quote = []
        elif line.startswith('> "') or (quote and line.startswith("> ")):
            quote.append(line[2:].strip())
        elif quote:
            raise AssertionError("a quotation without a place: %r" % " ".join(quote))
    return result


class Derivation(unittest.TestCase):
    def test_few_and_short(self) -> None:
        found = quotations()
        self.assertTrue(1 <= len(found) <= 12, len(found))
        for quote, layer, _ in found:
            with self.subTest(layer):
                self.assertTrue(10 < len(quote) < 300, quote)

    def test_nothing_is_quoted_anywhere_else(self) -> None:
        others = {p: re.sub(r"\s+", " ", text_of(p)) for p in project_files() if not p.endswith("DERIVATION.md")}
        for quote, layer, _ in quotations():
            for path, text in others.items():
                with self.subTest(layer=layer, path=path):
                    self.assertNotIn(quote, text)

    def test_every_rule_has_its_origin(self) -> None:
        text = text_of(os.path.join(PKG_DIR, "DERIVATION.md"))
        for rule in ALL_IDS:
            with self.subTest(rule):
                self.assertIn(rule, text)

    def test_the_licence_of_the_quotations_and_no_count_of_laws(self) -> None:
        text = text_of(os.path.join(PKG_DIR, "DERIVATION.md"))
        self.assertIn("CC BY-NC-ND 4.0", text)
        self.assertNotRegex(text, r"[0-9]+ (?:of the [0-9]+ )?(?:Money )?laws")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
