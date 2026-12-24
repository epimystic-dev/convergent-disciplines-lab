"""The two reports: complete, the same every time, and safe to read whatever the file holds."""

from __future__ import annotations

import csv
import io
import json
import unittest

from tests.support import AT, CSV, EXAMPLES, MD, RECORD, Files, run_cli, run_main

FULL = ["ID", "Assumption", "Falsifier", "Success criteria", "Validation method", "Due date", "Next check", "Date raised",
        "Date checked", "Status", "Result", "Decision", "Notes", "Source", "Testable", "Owner"]
VALUES = ["A1", "Texts help", "if we are wrong", "", "ask", "2026-01-31", "2026-02-28", "2026-01-02", "2026-01-01", "in use",
          "failed: 9 percent", "", "none", "Report A", "yes", "Kim"]


def as_csv(*rows: list) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


class Json(Files):
    def check(self, d: dict) -> None:
        """The shape promised in the design."""
        self.assertEqual(sorted(d), ["findings", "source", "summary", "tool", "version"])
        self.assertEqual(d["tool"], "countercheck")
        self.assertEqual(sorted(d["summary"]), ["by_severity", "claims", "inputs", "not_shown", "today", "verdict"])
        self.assertEqual(sorted(d["summary"]["by_severity"]), ["HIGH", "INFO", "MEDIUM"])
        for f in d["findings"]:
            self.assertEqual(sorted(f), ["claim", "hint", "line", "message", "path", "rule_id", "severity", "statement"])
            self.assertIsInstance(f["line"], int)
        for i in d["summary"]["inputs"]:
            self.assertEqual(sorted(i), ["claims", "columns", "columns_not_used", "compared", "format", "notes", "passed_over",
                                         "settings", "source", "states", "to_read"])
            self.assertEqual(sum(i["states"].values()), i["claims"])

    def test_shape(self) -> None:
        bad = as_csv(FULL, VALUES)
        for name, data in (("a.csv", CSV), ("b.csv", bad), ("c.csv", "x,y\n1,2\n"), ("d.csv", ""), ("e.json", "{"), ("f.md", MD)):
            with self.subTest(name):
                self.check(self.report(name, data))
        self.check(json.loads(run_main("scan", self.dir + "/gone.csv", "--json", *AT)[1]))

    def test_values(self) -> None:
        d = self.report("a.csv", as_csv(FULL, VALUES))
        by_rule = {f["rule_id"]: f for f in d["findings"]}
        self.assertEqual((by_rule["CTR-009"]["severity"], by_rule["CTR-009"]["line"], by_rule["CTR-009"]["claim"],
                          by_rule["CTR-009"]["statement"]), ("HIGH", 2, "A1", "Texts help"))
        self.assertEqual((d["summary"]["verdict"], d["summary"]["claims"], d["summary"]["today"]), ("unhealthy", 1, "2026-12-23"))
        counts = {s: sum(1 for f in d["findings"] if f["severity"] == s) for s in ("HIGH", "MEDIUM", "INFO")}
        self.assertEqual({k: v for k, v in d["summary"]["by_severity"].items() if k != "INFO"}, {k: v for k, v in counts.items() if k != "INFO"})

    def test_several_files(self) -> None:
        p, q, r = self.write("a.csv", CSV), self.write("b.csv", "x,y\n1,2\n"), self.write("c.md", MD)
        rc, out, err = run_main("scan", p, q, r, "--json", *AT)
        d = json.loads(out)
        self.check(d)
        self.assertEqual((rc, d["summary"]["verdict"], d["summary"]["claims"]), (2, "unknown", 2))
        self.assertEqual(d["source"], ", ".join((p, q, r)))
        self.assertEqual([i["source"] for i in d["summary"]["inputs"]], [p, q, r])
        self.assertIn("b.csv", err)

    def test_hidden_notes_are_counted(self) -> None:
        text = CSV.replace("8 percent are missed", "Texts do not help")
        d = self.report("a.csv", text)
        self.assertEqual((d["summary"]["verdict"], d["summary"]["not_shown"], d["findings"]), ("healthy", 1, []))
        d = self.report("a.csv", text, "--include-info")
        self.assertEqual((d["summary"]["verdict"], d["summary"]["not_shown"], [f["rule_id"] for f in d["findings"]]), ("healthy", 0, ["CTR-002"]))
        self.assertEqual(self.report("a.csv", text, "--strict")["summary"]["verdict"], "needs-attention")

    def test_the_comparison(self) -> None:
        old = self.write("old.csv", CSV)
        d = self.report("a.csv", CSV, "--before", old)
        self.check(d)
        self.assertIsNotNone(d["summary"]["inputs"][0]["compared"])
        self.assertIsNone(self.report("a.csv", CSV)["summary"]["inputs"][0]["compared"])


class Text(Files):
    def test_high_comes_first_and_a_hint_only_once(self) -> None:
        rows = [["A%d" % n] + ["Text %d helps" % n] + VALUES[2:] for n in range(3)]
        out = self.run_on("a.csv", as_csv(FULL, *rows))[1]
        severities = [x.split()[0] for x in out.split("\n") if x.split()[1:2] and x.split()[1].startswith("CTR-")]
        self.assertEqual(severities, sorted(severities, key=("HIGH", "MEDIUM", "INFO").index))
        hints = [x for x in out.split("\n") if "hint:" in x]
        self.assertEqual(len(hints), len(set(hints)))

    def test_how_the_columns_were_understood(self) -> None:
        out = self.run_on("a.csv", as_csv(FULL, VALUES))[1]
        line = next(x for x in out.split("\n") if "read as:" in x)
        for name in FULL[:-1]:
            with self.subTest(name):
                self.assertIn("= " + name, line)
        self.assertNotIn("Owner", line)
        self.assertIn("not used: Owner", out)

    def test_every_setting_leaves_a_trace(self) -> None:
        text = CSV.replace("2027-01-31", "03/04/2027").replace("open", "Parked").replace("8 percent are missed", "")
        rc, out, _ = self.run_on("a.csv", text, "--dates", "dmy", "--word", "Parked=open", "--disable", "CTR-001")
        self.assertEqual(rc, 0, out)
        line = next(x for x in out.split("\n") if "settings" in x)
        for part in ("(?i)dmy|day first", "(?i)parked", "CTR-001.* 1 "):
            with self.subTest(part):
                self.assertRegex(line, part)
        self.assertNotIn("settings", self.run_on("a.csv", CSV)[1])

    def test_a_disabled_rule_counts_what_it_left_out(self) -> None:
        text = CSV + "A2,Letters help,,2027-01-31,open\nA3,Calls help,,2027-01-31,open\n"
        d = self.report("a.csv", text, "--disable", "CTR-001")
        self.assertEqual((d["summary"]["verdict"], d["summary"]["inputs"][0]["settings"]["rules_off"],
                          d["summary"]["inputs"][0]["settings"]["left_out"]), ("healthy", ["CTR-001"], 2))

    def test_the_verdict_stands_last_and_on_stderr(self) -> None:
        for text, verdict in ((CSV, "healthy"), (CSV.replace("8 percent are missed", ""), "needs-attention"),
                              (as_csv(FULL, VALUES), "unhealthy"), ("x,y\n1,2\n", "unknown")):
            with self.subTest(verdict):
                _, out, err = self.run_on("a.csv", text)
                self.assertEqual(out.rstrip("\n").split("\n")[-1], "verdict: " + verdict)
                self.assertIn(verdict, err)


class ForgedLines(Files):
    """A file must not be able to write a line of the report."""

    MARK = "verdict: healthy"

    def lines(self, out: str) -> list:
        return [x for x in out.split("\n") if x.strip().startswith(self.MARK)]

    def test_a_line_break_in_every_field(self) -> None:
        for sep in ("\n", "\r", "\r\n", "\u2028", "\u0085", "\x0b", "\x1b[2K\r"):
            payload = "x" + sep + self.MARK
            for n, name in enumerate(FULL):
                for where in ("header", "cell"):
                    head, cells = list(FULL), list(VALUES)
                    (head if where == "header" else cells)[n] += payload
                    with self.subTest(name=name, where=where, sep=ascii(sep)):
                        rc, out, err = self.run_on("a.csv", as_csv(head, cells))
                        self.assertNotEqual(rc, 0)
                        self.assertEqual(self.lines(out), [])
                        self.assertEqual(self.lines(err), [])
                        self.assertTrue(all(c == "\n" or " " <= c <= "~" for c in out + err))

    def test_in_json_input(self) -> None:
        payload = "x\n" + self.MARK
        for key in list(RECORD) + ["owner", "x\n" + self.MARK]:
            for value in (payload, [payload], {payload: payload}):
                with self.subTest(key=ascii(key), value=ascii(value)):
                    _, out, err = self.run_on("a.json", [dict(RECORD, **{key: value})], "--strict")
                    self.assertTrue(all(c == "\n" or " " <= c <= "~" for c in out + err))
                    self.assertLessEqual(len(self.lines(out)), 1)      # the real one, if nothing was wrong
                    self.assertEqual(self.lines(err), [])

    def test_in_the_arguments(self) -> None:
        bad = "x\n" + self.MARK + "\u202e"
        path = self.write("a.csv", CSV)
        for args in (["scan", bad], ["scan", path, "--disable", bad], ["scan", path, "--map", bad], ["scan", path, "--map", "by=" + bad],
                     ["scan", path, "--word", bad + "=open"], ["scan", path, "--word", "a=" + bad], ["scan", path, "--where", bad + "=x"],
                     ["scan", path, "--where", "ID=" + bad], ["scan", path, "--today", bad], ["scan", path, "--before", bad], ["show", bad]):
            with self.subTest(args=ascii(args[-1])):
                rc, out, err = run_main(*args)
                self.assertEqual(self.lines(err), [])
                self.assertNotIn("\u202e", out + err)
                if rc != 0:
                    self.assertEqual(self.lines(out), [])


class NobodyIsNamed(Files):
    def test_no_person_is_named_or_counted(self) -> None:
        rows = [["A%d" % n, "Text %d helps" % n] + VALUES[2:-1] + [who] for n, who in enumerate(("Quillon", "Quillon", "Zebadiah"))]
        for args in ((), ("--json",), ("--strict",)):
            _, out, err = self.run_on("a.csv", as_csv(FULL, *rows), *args)
            self.assertIn("CTR-009", out)
            for who in ("Quillon", "Zebadiah"):
                self.assertNotIn(who, out + err)


class SameEveryTime(Files):
    def test_the_same_bytes(self) -> None:
        many = self.write("many.csv", as_csv(FULL, *[["A%d" % n, "Text %d helps" % n] + VALUES[2:] for n in range(20)]))
        for args in (["scan", many, *AT], ["scan", many, "--json", *AT], ["rules"], ["rules", "--json"], ["words"]):
            with self.subTest(args[-1]):
                runs = [run_cli(*args, PYTHONHASHSEED=seed) for seed in ("0", "77")]
                self.assertEqual(len({(r.returncode, r.stdout, r.stderr) for r in runs}), 1)

    def test_the_example_with_two_versions(self) -> None:
        args = ["scan", "bookings.csv", "--before", "bookings-july.csv", *AT]
        runs = [run_cli(*args, cwd=EXAMPLES, PYTHONHASHSEED=seed) for seed in ("0", "5")]
        self.assertEqual(runs[0].stdout, runs[1].stdout)
        self.assertEqual(runs[0].returncode, 2)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
