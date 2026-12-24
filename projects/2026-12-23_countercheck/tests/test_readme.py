"""What the README says is what the program does."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shlex
import unittest

from tests.support import EXAMPLES, PKG_DIR, run_main

COMMAND = "python -m countercheck"
NAME = "Deva" + "raj"                    # split, so that this file does not name anybody


def readme() -> str:
    with open(os.path.join(PKG_DIR, "README.md"), encoding="utf-8") as fh:
        return fh.read()


def blocks(language: str = "") -> list:
    """The fenced code blocks, optionally of one language."""
    found = re.findall(r"(?ms)^```([a-z]*)\n(.*?)^```$", readme())
    return [body for lang, body in found if not language or lang == language]


@contextlib.contextmanager
def folder(path: str):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def shown_commands() -> list:
    """(command line, the lines printed below it) for every command of the tool in a code block."""
    result = []
    for body in blocks():
        current = None
        for line in body.rstrip("\n").split("\n"):
            bare = line[2:] if line.startswith("$ ") else line
            if line.startswith("$ ") or bare.startswith(COMMAND):
                current = [] if bare.startswith(COMMAND) else None
                if current is not None:
                    result.append((bare, current))
            elif current is not None:
                current.append(line)
    return result


class Commands(unittest.TestCase):
    def run_shown(self, line: str):
        """Run a command from the README in the folder where its files are; None if it names files the reader has to bring."""
        words = shlex.split(line, comments=True)[3:]
        if "$(" in line or "|" in words or ">" in words or "..." in line:
            return None
        files = [w for w in words if re.search(r"[.](?:csv|tsv|md|jsonl?|txt)\Z", w)]
        for where in (PKG_DIR, EXAMPLES):
            if all(os.path.exists(os.path.join(where, f)) for f in files):
                with folder(where):
                    return run_main(*words)
        return None

    def test_the_output_shown_is_the_output(self) -> None:
        checked = 0
        for line, shown in shown_commands():
            shown = "\n".join(shown).rstrip("\n")
            got = self.run_shown(line)
            if not shown.strip() or got is None:
                continue
            checked += 1
            at = 0
            for part in re.split(r"(?m)^\s*(?:\.\.\.|\[\.\.\.\])\s*$", shown):          # "..." stands for lines left out
                with self.subTest(command=line, part=part):
                    found = got[1].find(part.strip("\n"), at)
                    self.assertGreaterEqual(found, 0, got[1])
                    at = found + len(part.strip("\n"))
        self.assertGreaterEqual(checked, 1)

    def test_no_shown_command_is_a_usage_error(self) -> None:
        self.assertGreaterEqual(len(shown_commands()), 3)
        for line, _ in shown_commands():
            got = self.run_shown(line)
            if got is None:
                continue
            with self.subTest(line):
                self.assertNotIn("usage:", got[2])
                self.assertNotIn("CTR-000", got[1].replace("CTR-000 ", "", 1) if " rules" in line else got[1])
                said = re.search(r"#.*(?:rc|exit(?: code)?) ([0-9])", line)
                if said:
                    self.assertEqual(got[0], int(said.group(1)))

    def test_the_python_example(self) -> None:
        examples = [b for b in blocks("python") if "from countercheck import" in b]
        self.assertGreaterEqual(len(examples), 1)
        for code in examples:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), folder(EXAMPLES):
                exec(compile(code, "README.md", "exec"), {"__name__": "readme"})
            self.assertNotEqual(out.getvalue(), "")
            for line in out.getvalue().rstrip("\n").split("\n"):
                self.assertIn(line, readme())


class Tables(unittest.TestCase):
    def test_the_rule_table_equals_the_rules(self) -> None:
        from countercheck import ALL_RULES
        rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in readme().split("\n") if re.match(r"\|\s*`?CTR-[0-9]{3}", x)]
        table = {r[0].strip("`"): r for r in rows}
        self.assertEqual(len(rows), len(table), "a rule stands in the table twice")
        self.assertEqual(sorted(set(table) - {"CTR-000"}), [r.id for r in ALL_RULES])
        for r in ALL_RULES:
            with self.subTest(r.id):
                self.assertEqual(table[r.id][1], r.severity)
                self.assertEqual(table[r.id][2].replace("`", ""), r.summary.replace("`", ""))

    def test_the_names_of_columns_are_known(self) -> None:
        from countercheck.columns import ROLES, roles_of
        rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in readme().split("\n") if re.match(r"\|\s*`[a-z]+`\s*\|", x)]
        rows = [r for r in rows if r[0].strip("`") in ROLES]
        self.assertEqual(sorted({r[0].strip("`") for r in rows}), sorted(ROLES))
        for r in rows:
            for name in r[-1].replace("`", "").split(","):
                with self.subTest(role=r[0], name=name):
                    self.assertEqual(roles_of(name)[0], [r[0].strip("`")])


class Statements(unittest.TestCase):
    def test_the_limits_are_stated(self) -> None:
        for heading in ("Known false positives and limits", "What it is not for", "Where the rules come from"):
            with self.subTest(heading):
                self.assertRegex(readme(), "(?m)^## " + heading)
        self.assertIn("healthy", readme().split("\n## ")[2] if readme().count("\n## ") > 1 else "")

    def test_one_name_once(self) -> None:
        self.assertEqual(readme().count(NAME), 1)
        section = readme().split("## Where the rules come from")[1].split("\n## ")[0]
        self.assertIn(NAME, section)
        self.assertIn("DERIVATION.md", section)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
