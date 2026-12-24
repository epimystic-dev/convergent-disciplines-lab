"""Each module's docstring lists exactly the finding codes the module reports, with their severities."""

from __future__ import annotations

import ast
import os
import re
import unittest

from tests.support import PKG_DIR

PACKAGE = os.path.join(PKG_DIR, "threadkit")
LISTED = re.compile(r"^  ([A-Z]+-\d{3}) +((?:HIGH|MEDIUM|INFO)(?: or (?:HIGH|MEDIUM|INFO))*)  +\S", re.M)
MENTIONED = re.compile(r"^ *([A-Z]+-\d{3})\b", re.M)


def _constants(node, function):
    """The values an expression can take: a constant, a choice of two, or a name assigned in the function."""
    if isinstance(node, ast.Constant):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _constants(node.body, function) | _constants(node.orelse, function)
    if isinstance(node, ast.Name):
        found = set()
        for n in ast.walk(function):
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == node.id for t in n.targets):
                found |= _constants(n.value, function)
        if found:
            return found
    raise AssertionError("line %d: cannot read a code or severity" % node.lineno)


def reported(tree):
    out = {}
    for function in ast.walk(tree):
        if isinstance(function, ast.FunctionDef):
            for call in ast.walk(function):
                if isinstance(call, ast.Call) and getattr(call.func, "id", getattr(call.func, "attr", "")) == "Finding":
                    for code in _constants(call.args[0], function):
                        out.setdefault(code, set()).update(_constants(call.args[1], function))
    return out


class DocstringsListTheCodes(unittest.TestCase):
    def test_docstrings_and_code_agree(self):
        prefixes = set()
        for name in sorted(os.listdir(PACKAGE)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(PACKAGE, name), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            doc = ast.get_docstring(tree) or ""
            listed = {code: set(severities.split(" or ")) for code, severities in LISTED.findall(doc)}
            with self.subTest(name):
                self.assertEqual(listed, reported(tree))
                self.assertEqual(sorted(MENTIONED.findall(doc)), sorted(listed), "a code is listed twice or not in the form used")
            prefixes.update(code.split("-")[0] for code in listed)
        with open(os.path.join(PKG_DIR, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        self.assertEqual({p for p in prefixes if "`%s-`" % p not in readme}, {"THR"})  # THR has a table of its own


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
