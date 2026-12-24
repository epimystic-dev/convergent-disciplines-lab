"""Whatever looks like part of a register is read, or blocks the verdict `healthy`, or is named in the report."""

from __future__ import annotations

import csv
import io
import random
import re
import unittest

from tests.support import CSV, MD, RECORD, Files

ROW = CSV[CSV.index("A1"):]
HEAD = "\n| ID | Claim | Falsifier | Due | Status |\n"
LINE = "|---|---|---|---|---|\n"
LOST = "| A2 | Letters help |  |  | open |\n"

#: a healthy register and something beside it that was not read: never healthy
BLOCKS = {
    "a short line under the header": ("md", MD + HEAD + "|---|---|---|\n" + LOST),
    "no line under the header": ("md", MD + HEAD + LOST),
    "a damaged line under the header": ("md", MD + HEAD + "|---|--x|---|---|---|\n" + LOST),
    "a blank line inside the table": ("md", MD + "\n" + LOST),
    "a row without outer pipes, cut off": ("md", MD + "\nA2 | Letters help |  |  | open\n"),
    "a row behind a heading mark": ("md", MD + "# " + LOST),
    "a row behind a list mark": ("md", MD + "\n- " + LOST),
    "a row without a claim": ("md", MD + "| A2 |  | few reply |  |  |\n"),
    "a header without outer pipes and nothing under it": ("md", "Claim | Falsifier\nLetters help | few reply\n\n" + MD),
    "a short line, no outer pipes": ("md", MD + "\nClaim | Falsifier | Due\n--- | ---\nLetters help | x | y\n"),
    "a loose line under the table": ("md", MD + "Letters help\n"),
    "an HTML table of claims": ("md", MD + "\n<table><tr><th><b>Claim</b></th></tr><tr><td>Letters help</td></tr></table>\n"),
    "text on the line of a heading that announces claims": ("md", MD + "\n## Assumptions: letters help\n"),
    "text below a label that announces claims": ("md", "Assumptions:\nletters help\n\n" + MD),
    "kill criteria without a claim": ("md", MD + "\nKill criteria: few reply\n"),
    "kill criteria of a list item": ("md", MD + "\n- Letters help\n  - Kill criteria: few reply\n"),
    "a list under a heading that mentions claims": ("md", MD + "\n## Assumptions and risks\n\n- rain\n"),
    "a list beside the table of its section": ("md", "## Assumptions\n\n" + MD + "\n- Letters help\n- Calls help\n"),
    "a row that is too short, in Markdown": ("md", MD + "| A2 | Letters help |\n"),
    "an open code fence": ("md", MD + "\n```\n" + HEAD + LINE + LOST),
    "an open comment": ("md", MD + "\n<!--\n" + HEAD + LINE + LOST),
    "a second list": ("json", {"assumptions": [RECORD], "hypotheses": [{"hypotesis": "Letters help"}]}),
    "a list of texts": ("json", {"assumptions": [RECORD], "bets": ["Letters help"]}),
    "claims further down": ("json", {"assumptions": [RECORD], "more": {"part": [{"claim": "Letters help"}]}}),
    "claims inside a record": ("json", [dict(RECORD, parts=[{"claim": "Letters help"}])]),
    "a record without a claim": ("json", [RECORD, {"id": "A2", "falsifier": "x"}]),
    "an empty record": ("json", [RECORD, {}]),
    "a bare text": ("json", [RECORD, "Letters help"]),
    "a record whose claim is a number": ("json", [RECORD, {"claim": 5}]),
    "a row that is too short": ("csv", CSV + "A2,Letters help\n"),
    "a row that is too long": ("csv", CSV + ROW.strip() + ",x\n"),
    "a row without a claim": ("csv", CSV + "A2,,few reply,,\n"),
    "a date that needs an order": ("csv", CSV.replace("2027-01-31", "03/04/2027")),
}

#: read and found not to be part of the register: healthy, and the report says so (a pattern)
NAMED = {
    "another table": ("md", MD + "\n| Term | Meaning |\n|---|---|\n| a | b |\n", "passed over: .*line 5"),
    "another HTML table": ("md", MD + "\n<table><tr><td>x</td></tr></table>\n", "passed over: .*HTML.*line 5"),
    "code": ("md", MD + "\n```\nClaim: b\n```\n", "passed over: .*1 code block"),
    "a comment": ("md", MD + "\n<!--\nClaim: b\n-->\n", "passed over: .*1 comment"),
    "an empty section": ("md", MD + "\n## Assumptions\n\n## Next\n", "passed over: .*'Assumptions' at line 5"),
    "a section that says none": ("md", MD + "\n## Assumptions\n\nNone.\n", "passed over: .*'Assumptions' at line 5"),
    "a list in a later part of a page with such a title": ("md", "# Assumptions\n\n" + MD + "\n## Background\n\n- rain\n",
                                                            "passed over: .*'Background' at line 7"),
    "a stray success mark": ("md", MD + "\nSuccess criteria: x\n", "passed over: .*'Success criteria' at line 5"),
    "other keys": ("json", {"version": "1", "assumptions": [RECORD], "bets": []}, "passed over: .*'assumptions': version, bets"),
    "an unknown key": ("json", [dict(RECORD, owner="Kim")], "not used: owner"),
    "an unknown column": ("csv", CSV.replace("Status", "Status,Owner").replace("open", "open,Kim"), "not used: Owner"),
    "rows above the header": ("csv", "Log\n\n" + CSV, "passed over: 1 row"),
    "a title row": ("csv", CSV + "Phase two,,,,\n", "passed over: 1 row.*line 3"),
    "a repeated header": ("csv", CSV + CSV[:CSV.index("A1")] + "A2,Letters help,few reply,2027-01-31,open\n", "passed over: 1 repeated header"),
}

#: ordinary text that must not block
HARMLESS = {
    "a legend with pipes": MD + "\nStatus: open | closed | dropped | parked\n",
    "a label inside a paragraph": MD + "\nIt marks every\nclaim: settled or not.\n",
    "a title that announces the table, and other sections": "# Assumptions\n\n" + MD + "\n## Background\n\n- rain\n",
    "sentences that speak of claims": MD + "\nOur assumptions are reviewed each month. A hypothesis is a claim.\n",
    "a list of tasks": "# Plan\n\n- call the clinics\n- write the letter\n\n" + MD,
}

TURNS = 200                 # raise it to look harder


class NothingSkipped(Files):
    def test_the_register_alone_is_healthy(self):
        for kind, data in (("md", MD), ("csv", CSV), ("json", [RECORD]), ("json", RECORD), ("json", {"assumptions": [RECORD]})):
            self.assertEqual(self.run_on("x." + kind, data)[0], 0)

    def test_what_was_not_read_blocks_healthy(self):
        for name, (kind, data) in BLOCKS.items():
            with self.subTest(name):
                self.assert_not_read(self.run_on("x." + kind, data), name)

    def test_what_is_passed_over_is_named(self):
        for name, (kind, data, said) in NAMED.items():
            with self.subTest(name):
                rc, out, _ = self.run_on("x." + kind, data)
                self.assertEqual(rc, 0, out)
                self.assertRegex(out, said)

    def test_ordinary_text_does_not_block(self):
        for name, text in HARMLESS.items():
            with self.subTest(name):
                rc, out, _ = self.run_on("x.md", text)
                self.assertEqual(rc, 0, out)

    def test_healthy_means_that_every_row_is_accounted_for(self):
        """Damage healthy registers at random; where the verdict stays healthy, count the rows independently."""
        rnd = random.Random(1)
        rows = "".join("A%d,Claim number %d,sign %d is seen,2027-01-31,open\n" % (n, n, n) for n in range(1, 9))
        table = MD[:MD.index("| A1")] + "".join("| A%d | Claim number %d | sign %d is seen | 2027-01-31 | open |\n" % (n, n, n) for n in range(1, 9))
        healthy = 0
        for turn in range(TURNS):
            kind = rnd.choice(("csv", "md"))
            b = list(CSV[:CSV.index("A1")] + rows if kind == "csv" else table)
            for _ in range(rnd.randint(1, 3)):
                i = rnd.randrange(len(b) + 1)
                if rnd.random() < 0.5:
                    del b[i:i + rnd.randint(1, 60)]
                else:
                    b[i:i] = rnd.choice(("\n", "\n\n", "|", ",", '"', "---", LINE, "# ", "> ", "- ", "```\n", "<!--", "x"))
            text = "".join(b)
            rc, out, err = self.run_on("x." + kind, text, "--disable", "CTR-015")
            self.assertNotIn("internal error", err)
            if rc != 0:
                continue
            healthy += 1
            claims = int(re.search(r": ([0-9]+) claim", out).group(1))
            passed = sum(int(n) for n in re.findall(r"([0-9]+) (?:row|repeated header)", out))
            if kind == "csv":
                want = sum(1 for r in csv.reader(io.StringIO(text)) if "".join(r).strip()) - 1
            else:
                lines = [x for x in text.split("\n") if "|" in x]
                filled = [x for x in lines if re.search("[0-9A-Za-z]", x)]
                want = len(filled) - sum(1 for x in lines if x not in filled and "---" in x)       # each such line has a header above it
            with self.subTest(turn=turn, text=ascii(text)):
                self.assertEqual(claims + passed, want, out)
        self.assertGreater(healthy, TURNS // 20)


class Documents(object):
    """Markdown put together at random from tables and other text. Each claim carries its number."""

    COLUMNS = (("Claim", "Texts help c%05d"), ("Falsifier", "fewer than 5"), ("Due", "2027-01-31"), ("Status", "open"), ("Owner", "-"))

    def __init__(self, seed):
        self.rnd, self.n = random.Random(seed), 0

    def table(self):
        columns = list(self.COLUMNS[:self.rnd.randint(3, 5)])
        self.rnd.shuffle(columns)
        rows = [[c[0] for c in columns], [self.rnd.choice(("---", ":--", "--:", ":-:")) for _ in columns]]
        for _ in range(self.rnd.randint(1, 4)):
            self.n += 1
            rows.append([c[1] % self.n if "%" in c[1] else c[1] for c in columns])
        lead, line = self.rnd.choice(("", "", "> ")), self.rnd.choice(("| %s |\n", "%s\n", "|%s|\n"))
        return "".join(lead + line % " | ".join(r) for r in rows)

    def announced(self):
        return self.rnd.choice(("## Assumptions\n\n", "## 2.1 Our key assumptions\n\nText.\n\n", "**Hypotheses**\n\n", "Assumptions:\n\n",
                                "# Bets\n\n## North\n\n")) + self.table()

    def other(self):
        return self.rnd.choice(("Some text.\n", "## Notes\n\n- one\n- two\n", "| Term | Meaning |\n|---|---|\n| a | b |\n",
                                "```\n| Claim |\n|---|\n| code |\n```\n", "> quoted text\n", "---\n", "Legend: open | closed\n",
                                "<!-- remark -->\n", "## Assumptions\n\nNone.\n"))

    def __call__(self):
        parts = [self.table()] + [self.rnd.choice((self.table, self.announced, self.other, self.other))() for _ in range(self.rnd.randint(0, 4))]
        self.rnd.shuffle(parts)
        return "\n".join(parts)


class EveryClaimComesOut(unittest.TestCase):
    def test_generated_documents(self):
        from countercheck import read
        make = Documents(1)
        for turn in range(400):
            first = make.n + 1
            text = make()
            with self.subTest(turn=turn, text=text):
                reg = read(text, "markdown", "x.md")
                self.assertEqual([p.message for p in reg.problems], [])
                self.assertEqual(sorted(re.findall("c[0-9]{5}", " ".join(c.text for c in reg.claims))), ["c%05d" % k for k in range(first, make.n + 1)])
                self.assertEqual({(c.against, c.by[0].raw) for c in reg.claims}, {("fewer than 5", "2027-01-31")})

    def test_one_unread_form_anywhere_blocks(self):
        """The same documents with one form that is not read put between two parts."""
        from countercheck import read
        from tests.test_read_markdown import UNREAD
        rnd, make = random.Random(2), Documents(2)
        for turn in range(200):
            before, after, name = make(), make(), rnd.choice(sorted(UNREAD))
            text = before + "\n" + UNREAD[name] + "\n## Next\n\n" + after
            with self.subTest(turn=turn, form=name, text=text):
                self.assertNotEqual(read(text, "markdown", "x.md").problems, [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
