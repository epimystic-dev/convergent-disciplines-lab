"""Every file of the project: plain ASCII, no invisible characters; and the package: no clock, no network, simple patterns."""

from __future__ import annotations

import ast
import json
import os
import re
import sys
import unicodedata
import unittest
from typing import Iterator, List

from tests.support import PKG_DIR

SKIP = {"__pycache__", "build", "dist", ".git"}
NAME = "Deva" + "raj"


def project_files() -> List[str]:
    found = []
    for folder, dirs, files in os.walk(PKG_DIR):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.endswith(".egg-info"))
        found += [os.path.join(folder, f) for f in sorted(files) if not f.endswith(".pyc")]
    return found


def package_files() -> List[str]:
    return [p for p in project_files() if os.path.dirname(p) == os.path.join(PKG_DIR, "countercheck")]


def text_of(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def patterns(tree: ast.AST) -> Iterator[ast.Constant]:
    """The texts given to the functions of `re`, also when they are put together from parts."""
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "re" and node.func.attr != "escape" and node.args):
            for part in ast.walk(node.args[0]):
                if isinstance(part, ast.Constant) and isinstance(part.value, str):
                    yield part


class AllFiles(unittest.TestCase):
    def test_the_files_that_have_to_be_there(self) -> None:
        for name in ("README.md", "DERIVATION.md", "LICENSE", "project.json", "pyproject.toml", ".gitignore"):
            with self.subTest(name):
                self.assertTrue(os.path.isfile(os.path.join(PKG_DIR, name)))

    def test_plain_ascii_and_line_feeds(self) -> None:
        for path in project_files():
            with self.subTest(os.path.relpath(path, PKG_DIR)):
                text = text_of(path)
                self.assertEqual([c for c in text if c != "\n" and (ord(c) > 126 or unicodedata.category(c) in ("Cf", "Co", "Cs", "Cc"))], [])
                self.assertTrue(text == "" or text.endswith("\n"))

    def test_the_name_stands_only_where_it_may(self) -> None:
        self.assertEqual([os.path.basename(p) for p in project_files() if NAME.lower() in text_of(p).lower()], ["DERIVATION.md", "README.md"])


class Package(unittest.TestCase):
    def test_nothing_asks_for_the_time(self) -> None:
        for path in package_files():
            with self.subTest(os.path.basename(path)):
                self.assertNotRegex(text_of(path), r"\b(?:today|now|utcnow|localtime|gmtime|strftime|strptime|fromtimestamp|getmtime|time_ns)\(|\bimport time\b")

    def test_only_the_standard_library_and_no_network(self) -> None:
        allowed = {"countercheck", "__future__"} | set(getattr(sys, "stdlib_module_names", ()))
        self.assertTrue(package_files())
        for path in package_files():
            names = set()
            for node in ast.walk(ast.parse(text_of(path))):
                if isinstance(node, ast.Import):
                    names |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names.add((node.module or "").split(".")[0])
            with self.subTest(os.path.basename(path)):
                if len(allowed) > 2:                                              # known from Python 3.10 on
                    self.assertEqual(names - allowed, set())
                self.assertEqual(names & {"socket", "urllib", "http", "ftplib", "smtplib", "ssl", "subprocess", "asyncio", "locale", "random"}, set())

    def test_patterns(self) -> None:
        """Digits are [0-9] and an end is \\Z, so that no other digit and no line break slips through."""
        for path in package_files():
            for part in patterns(ast.parse(text_of(path))):
                with self.subTest(os.path.basename(path), line=part.lineno):
                    bare = re.sub(r"\[(?:\\.|[^\]\\])*\]", "", part.value)           # without character classes
                    self.assertNotIn("\\d", part.value)
                    self.assertNotRegex(bare, r"(?<!\\)\$")

    def test_the_grammar_of_python_3_9(self) -> None:
        for path in project_files():
            if path.endswith(".py"):
                with self.subTest(os.path.relpath(path, PKG_DIR)):
                    ast.parse(text_of(path), feature_version=(3, 9))


class Metadata(unittest.TestCase):
    def test_project_json(self) -> None:
        d = json.loads(text_of(os.path.join(PKG_DIR, "project.json")))
        self.assertEqual((d["name"], d["slug"], d["kind"], d["language"], d["deps"], d["license"]),
                         ("countercheck", "2026-12-23_countercheck", "linter", "python", [], "Apache-2.0"))
        self.assertEqual(d["test_cmd"], "python -m unittest discover -s tests")

    def test_pyproject(self) -> None:
        import countercheck
        text = text_of(os.path.join(PKG_DIR, "pyproject.toml"))
        for part in ('name = "countercheck"', 'version = "%s"' % countercheck.__version__, 'license = "Apache-2.0"', 'license-files = ["LICENSE"]',
                     'requires-python = ">=3.9"', "dependencies = []", 'countercheck = "countercheck.cli:main"'):
            with self.subTest(part):
                self.assertIn(part, text)
        self.assertRegex(text, r'requires = \["setuptools>=(?:7[7-9]|[89][0-9])')
        self.assertNotIn("License ::", text)

    def test_the_licence(self) -> None:
        text = text_of(os.path.join(PKG_DIR, "LICENSE"))
        self.assertIn("Apache License", text)
        self.assertIn("Version 2.0", text)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
