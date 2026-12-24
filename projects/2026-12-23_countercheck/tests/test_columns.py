"""Column names and their roles; the option that sets a role by hand."""

from __future__ import annotations

import unittest

from countercheck.columns import MEANING, PARTS, ROLES, roles_of
from countercheck.text import norm_label
from tests.support import CSV, Files

#: from the table of the design, not from the code
NAMES = {
    "claim": ("claim", "assumption", "hypothesis", "prediction", "forecast", "bet", "belief", "we believe that"),
    "against": ("falsifier", "kill criteria", "what would change our mind", "wrong if", "failure criteria", "defeaters"),
    "pass": ("success criteria", "resolution criteria", "acceptance criteria", "expected result", "we are right if"),
    "how": ("validation method", "test", "experiment", "metric"),
    "by": ("due date", "deadline", "end", "end date", "review date", "resolution date"),
    "next": ("next review date", "revisit on", "next check"),
    "written": ("date raised", "date added", "created", "logged"),
    "checked": ("date checked", "last reviewed", "validated on", "date closed"),
    "status": ("status", "state", "current state", "verdict", "validated"),
    "result": ("result", "outcome", "evidence", "data", "findings", "resolution", "closure notes"),
    "response": ("decision", "actions", "next steps", "implication", "lessons learned"),
    "note": ("notes", "comments", "what changed", "revision note"),
    "source": ("source", "evidence link", "references", "url"),
    "testable": ("testable", "falsifiable"),
    "id": ("id", "key", "no", "#", "assumption id"),
}


class Columns(Files):
    def roles(self, header: str, *args: str) -> dict:
        d = self.report("a.csv", header + "\n" + ",".join("abcdefg"[:header.count(",") + 1]) + "\n", *args)
        return d["summary"]["inputs"][0]["columns"][0]

    def test_the_roles_are_those_of_the_design(self) -> None:
        self.assertEqual((sorted(MEANING), sorted(set(ROLES) | set(PARTS))), (sorted(NAMES), sorted(NAMES)))

    def test_every_name_of_the_design(self) -> None:
        for role, names in NAMES.items():
            for name in names:
                with self.subTest(role=role, name=name):
                    if role == "claim":
                        self.assertEqual(self.roles(name + ",Kill criteria")["claim"], [name])
                    else:
                        self.assertEqual(self.roles("Claim," + name), {"claim": ["Claim"], role: [name]})

    def test_spelling_of_a_name(self) -> None:
        for name in ("Kill criteria?", "kill_criteria", "KillCriteria", " KILL  CRITERIA ", "kill-criteria:"):
            with self.subTest(name):
                self.assertEqual(list(self.roles("Claim," + name)), ["claim", "against"])

    def test_no_name_has_two_roles(self) -> None:
        names = [n for known in (ROLES, PARTS) for role in known for n in known[role]]
        self.assertEqual(sorted(names), sorted(set(names)))
        for name in names:
            with self.subTest(name):
                self.assertEqual(norm_label(name) if name != "#" else "#", name)

    def test_who_is_never_a_role(self) -> None:
        for name in ("Owner", "Assigned to", "Raised by", "Author", "Responsible"):
            with self.subTest(name):
                d = self.report("a.csv", CSV.replace("Status", "Status," + name).replace("open", "open,Kim"))
                self.assertEqual(d["summary"]["inputs"][0]["columns_not_used"], [name])

    def test_state_is_read_as_the_status(self) -> None:
        out = self.run_on("a.csv", "ID,We believe that,Wrong if,Next review,State,Outcome,Decision\nA1,Texts help,few reply,2027-03-01,Invalidated,41 of 100,\n")[1]
        self.assertIn("status = State", out)
        self.assertIn("1 came out against", out)

    def test_map(self) -> None:
        self.assertEqual(self.roles("What,Falsifier", "--map", "claim=What"), {"claim": ["What"], "against": ["Falsifier"]})
        self.assertEqual(self.roles("Claim,Sign", "--map", "against=Sign")["against"], ["Sign"])
        self.assertEqual(self.roles("Claim,Bet", "--map", "claim=Bet")["claim"], ["Bet"])
        self.assertEqual(self.roles("Claim,Due,Day", "--map", "by=Day", "--map", "note=Due"), {"claim": ["Claim"], "by": ["Day"], "note": ["Due"]})
        self.assertEqual(self.roles("Claim,Notes,Weight", "--map", "note=Weight")["note"], ["Notes", "Weight"])      # nothing is lost by it

    def test_map_errors(self) -> None:
        for args, culprit in ((["--map", "owner=ID"], "--map"), (["--map", "by=Nope"], "Nope"), (["--map", "claim"], "claim"),
                              (["--map", "=ID"], "map"), (["--map", "by="], "map"), (["--map", "by=Due", "--map", "by=due"], "twice"),
                              (["--map", "by=ID", "--map", "note=ID"], "ID")):
            with self.subTest(args):
                rc, out, err = self.run_on("a.csv", CSV, *args)
                self.assertEqual(rc, 2, out)
                self.assertIn(culprit, err)
                self.assertNotIn("Traceback", err)

    def test_two_claim_columns(self) -> None:
        rc, out, err = self.run_on("a.csv", "Claim,Hypothesis,Falsifier\na,b,c\n")
        self.assert_not_read((rc, out, err))
        self.assertIn('--map "claim=Hypothesis"', out + err)


#: names that are recognised by a part, with the role; "" for a name that is about something else, and two roles where they compete
BY_PARTS = {
    "Test result": "result", "Latest result": "result", "Final outcome": "result", "Outcome of test": "result", "Result (short)": "result",
    "Last check result": "result", "Key findings so far": "result", "Current status": "status", "Assumption status": "status",
    "Hypothesis supported?": "status", "Success criteria met?": "status", "Final decision": "response", "Meeting notes": "note",
    "Business assumption": "claim", "Riskiest assumption": "claim", "What are the kill criteria": "against", "How we will know we are wrong": "against",
    "Desired outcome": "pass", "Expected test result": "pass", "Check due": "by", "Due (month)": "by", "Next review of the board": "next",
    "Decision date": "", "Result owner": "", "Decision maker": "", "Assumption type": "", "Related assumption": "", "Decision criteria": "",
    "Results due": "", "Action owner": "", "Evidence against": "", "Weight": "", "Result / decision": "result response", "Status and comments": "status note",
    "No. of users": "", "Comments on the test": "note", "Falsified?": "status", "Kill criteria met?": "status",
    "result.date": "checked", "result.summary": "result", "result.verdict": "status", "fields.status.name": "status", "latest_check.result": "result",
    "latest_check.date": "checked", "decision.reason": "response", "decision.by": "", "decision.date": "", "owner.status": "", "result.id": "",
    "status.icon": "", "forecast.window.to": "by", "claim.text": "claim", "claim.status": "status", "claim.writer": "",
}


class NamesByTheirParts(Columns):
    def test_the_role(self) -> None:
        for name, want in BY_PARTS.items():
            with self.subTest(name):
                self.assertEqual(sorted(roles_of(name)[0]), sorted(want.split()))

    def test_a_long_text_is_no_name(self) -> None:
        self.assertEqual(roles_of("a." * 100000)[0], [])
        self.assertEqual(self.report("a.json", [{"claim": "x", "a." * 100000: "failed"}])["summary"]["verdict"], "unknown")

    def test_two_roles_or_two_columns_have_to_be_settled(self) -> None:
        for head, options in (("Claim,Result / decision", ['--map "result=Result / decision"', '--map "response=Result / decision"']),
                              ("Claim,Test result,Latest result", ['--map "result=Test result"', '--map "result=Latest result"']),
                              ("Claim,Status,Test status", ['--map "status=Status"', '--map "status=Test status"'])):
            text = head + "\n" + ",".join("x" for _ in head.split(",")) + "\n"
            with self.subTest(head):
                rc, out, err = self.run_on("a.csv", text)
                self.assert_not_read((rc, out, err))
                for option in options:
                    self.assertIn(option, out)
                args = [x for o in (options if len(head.split(",")) == 3 else options[:1]) for x in ("--map", o[7:-1])]
                self.assertNotIn("CTR-000", self.run_on("a.csv", text, *args)[1])

    def test_columns_that_say_the_same_in_two_ways_are_joined(self) -> None:
        self.assertEqual(self.roles("Claim,Result,Evidence,Result notes")["result"], ["Result", "Evidence", "Result notes"])
        self.assertEqual(self.roles("Claim,Status,Supported?")["status"], ["Status", "Supported?"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
