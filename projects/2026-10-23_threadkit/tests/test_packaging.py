"""The package metadata: the current licence form, both licences, and one version number."""

from __future__ import annotations

import json
import os
import re
import unittest

import threadkit
from tests.support import PKG_DIR


def read(name):
    with open(os.path.join(PKG_DIR, name), encoding="utf-8") as fh:
        return fh.read()


class Metadata(unittest.TestCase):
    def test_licence_form(self):
        text = read("pyproject.toml")
        self.assertIn('requires = ["setuptools>=77.0.3"]', text)
        self.assertIn('license = "Apache-2.0 AND CC-BY-SA-4.0"', text)
        self.assertIn('license-files = ["LICENSE", "LICENSE-DATA.md"]', text)
        self.assertNotIn("License ::", text)
        self.assertEqual(json.loads(read("project.json"))["license"], "Apache-2.0 AND CC-BY-SA-4.0")

    def test_version(self):
        self.assertEqual(re.search(r'^version = "(.+)"$', read("pyproject.toml"), re.M).group(1), threadkit.__version__)

    def test_data_licence_names_every_data_file(self):
        text = read("LICENSE-DATA.md")
        data = os.path.join(PKG_DIR, "threadkit", "data")
        for folder, _, names in os.walk(data):
            for name in names:
                sub = os.path.relpath(folder, data)
                entry = name if sub == "." else "%s/*%s" % (sub, os.path.splitext(name)[1])
                self.assertIn("`%s`" % entry, text)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
