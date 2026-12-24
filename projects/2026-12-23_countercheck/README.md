# countercheck

**Your list of assumptions, hypotheses or bets: does each one say what would prove it wrong, did anyone look, and did the answer change anything?** countercheck reads the list you already keep, as CSV, a Markdown table or JSON, and reports where the record itself has a gap or contradicts itself.

**It looks at what is recorded and leaves the reading to a person.** How a check came out it takes from two places only: the status, and a verdict word at the start of a result or of an entry in it (`failed: 41 of 100`, `confirmed`). A decision or a note is there or it is missing; what it says is never judged, and the report quotes it under `for you to read`.

> Part of [convergent-disciplines-lab](https://github.com/epimystic-dev/convergent-disciplines-lab).

Try it from this folder. Nothing needs to be installed:

```
python -m countercheck scan examples/hypotheses.md --today 2026-12-23
```

The file holds two small tables of a team that plans a search page. This is the whole report. In a terminal a one-line summary on stderr comes with it:

```
$ python -m countercheck scan examples/hypotheses.md --today 2026-12-23
examples/hypotheses.md: 5 claim(s)
  read as: id = ID; claim = Hypothesis; against = Kill criteria; how = Validation method; by = Review date; result = Result; response = Decision; claim = Assumption
  MEDIUM CTR-001 line 10 (H2): says how it will be checked ("ask in the autumn survey") but not which result would count against it
         hint: Add the result that would make you change or drop the claim.
  MEDIUM CTR-004 line 10 (H2): a check was due by 2026-11-30, 23 day(s) ago, and none is on record
         hint: Check and write down what came back, or give a new date and say why.
  MEDIUM CTR-001 line 18 (The index is rebuilt every night): nothing says what would count against this claim
         hint: Add the result that would make you change or drop it, or mark it untestable.
  MEDIUM CTR-003 line 18 (The index is rebuilt every night): no check is on record and no date says when one is due
         hint: Give a date by which somebody checks, even a distant one.
  for you to read (this changes no verdict):
    line 9 (H1): the check came out against this claim ("Failed: median 46 seconds, 44 before"); decision "Dropped. We keep the long texts."
  states: 1 came out against, 1 came out for, 1 overdue, 1 waiting, 1 open
  passed over: the table at line 22 has no column with a known name for the claims (columns: Term, Meaning)
verdict: needs-attention
```

`healthy` would mean that the record is complete in form and that no check is overdue, as far as the rules that are switched on can tell. It never means that a claim is true.

## The problem

It is easy to write assumptions down and never look again, or to look and keep the claim anyway. Three cases:

- In July the plan says: fewer than 50 of 100 patients booking online would change our mind. 41 book online, and the row is marked failed. In December the plan says "fewer than 30", and the row is marked confirmed.
- "Staff find the new screen easier: confirmed, no complaints so far." Nobody asked them.
- An assumption failed in August. In September its row is gone.

## Compare with an earlier version

With `--before OLD` the tool also reads an earlier version of the same list. `examples/bookings.csv` is an invented list of a clinic group in December, `examples/bookings-july.csv` the same list in July. The findings that need both versions, and the last part of the report:

```
$ python -m countercheck scan examples/bookings.csv --before examples/bookings-july.csv --today 2026-12-23
examples/bookings.csv: 7 claim(s)
  ...
  HIGH   CTR-013 line 9 of examples/bookings-july.csv (A8): the earlier version records that this claim failed; it is gone from the new one
         hint: Keep the row with its verdict and mark it dropped, or name its id in a note that says what became of it, such as 'A8 dropped in May'.
  HIGH   CTR-012 line 2 (A1): a result stands beside changed terms: the entry on what counts against it was "fewer than 50 of 100 invited patients book online" and is now "fewer than 30 of 100 invited patients book online", and no new note says so
         hint: Restore the first wording, or add a note such as 'changed on DATE because ...'.
  HIGH   CTR-013 line 2 (A1): the earlier version records that this claim failed; the new one says "confirmed", with no new result and no new note
         hint: Keep the failed result and add the new one beside it, or say in a note what became of it.
  ...
  for you to read (this changes no verdict):
    line 3 (A2): the status was "open" and is now "in use"; the result was blank and is now "failed: 8.4 percent missed; 8.1 before the texts"
    line 4 (A3): the status was "open" and is now "confirmed"; the result was blank and is now "no complaints so far"; new: decision "keep"
    line 4 (A3): the result on record is silence ("no complaints"), which may be no check of the claim
  states: 1 labelled untestable, 1 came out against, 2 came out for, 1 overdue, 1 waiting, 1 open
  compared with examples/bookings-july.csv: 7 matched, 0 new, 1 gone
verdict: unhealthy
```

A1 and A8 raise an alarm because nothing in the new file accounts for the change. Any new text under decision, note or result of A1 would move the change to `for you to read`, with the old and the new wording side by side, whatever the text says. A new result does the same, and for CTR-013 so does the date of a later check or a source that was not there before. A verdict word alone is no new result. For A8 any new text in the file that mentions its id or its wording will do. Every other change of a status or a result is listed there too, so that none goes by without a trace.

`examples/bookings-repaired.csv` is the same list put right. It is healthy, although it now records three failed claims: a failed claim is never a finding.

If the list lives in version control, `git show v1:plans/bookings.csv > bookings-july.csv` gets the earlier version.

## Your own list

Python 3.9 or later, standard library only, no network access. `python -m pip install -e .` in this folder makes the command available everywhere.

1. Save the spreadsheet as CSV. All you need is a column with the claims. What else is missing is reported.
2. Run `scan` with `--today`. The tool never asks the computer for the date. Without `--today` it says that it cannot tell what is overdue.
3. Look at the line `read as` at the top of the report. It shows which column was taken for what. A column under `not used` that matters can be named with `--map`.
4. Start a result with the verdict: `failed: 41 of 100`, `confirmed: 14 of 15 on time`, `unclear: ...`. Or make that word the status.
5. Give a claim that was given up the status `dropped` or `rejected`. "Dropped in May" under Decision is text, and the tool does not read it.

| Option | What it is for |
|---|---|
| `--today 2026-12-23` | the day to judge dates against |
| `--before OLD` | compare one list with an earlier version of it |
| `--dates dmy` or `--dates mdy` | how to read `03/04/2026`; it is never guessed |
| `--map "against=Stop signal"` | say what a column holds; `note=COLUMN` makes it a remark |
| `--word "Parked=open"` | say what a status word of your own means: open, held, confirmed, failed, unclear, done or dropped |
| `--where "Type=Assumption"` | judge only the rows with this value, for example in a list that also holds risks and issues; not by a column that names people |
| `--at KEY` | JSON: the key that holds the list |
| `--format csv` | when the file name does not tell: csv, tsv, markdown, json or jsonl |
| `--disable CTR-003` | switch a rule off; the report says so and counts what was left out |
| `--include-info`, `--strict`, `--json` | show the notes; show them and let them count; one JSON document on stdout |

An unknown column, role, meaning, key or rule in these options is an error. A word given with `--word` need not occur in the file; the line `settings` repeats it. In a scheduled job:

```
python -m countercheck scan docs/assumptions.csv --today "$(date +%F)"
```

Other commands: `rules` lists the rules, `show CTR-009` explains one, `words` prints every column name and status word the tool knows.

## What it reads

One claim per row or record. These are the kinds of column, with some of the names that are recognised:

| Kind | Holds | Some recognised names |
|---|---|---|
| `claim` | the statement (required) | claim, assumption, hypothesis, prediction, forecast, bet, belief |
| `against` | what would count against it | kill criteria, falsifier, wrong if, failure criteria, what would change our mind |
| `pass` | the result that would bear it out; missing it counts against the claim | success criteria, acceptance criteria, resolution criteria, expected result |
| `how` | how it will be checked | validation method, test, experiment, metric |
| `by` | the date to check by | due date, deadline, end date, review date |
| `next` | the date of the next check | next review date, next check, revisit on |
| `written` | when the claim was written down | date raised, date added, created |
| `checked` | when it was last checked | date checked, last reviewed, date closed |
| `status` | where it stands | status, verdict, current state, validated |
| `result` | what came back | result, outcome, evidence, findings |
| `response` | what was done about it | decision, action, next steps, lessons learned |
| `note` | remarks, and why something was changed | notes, comments, what changed |
| `source` | where the result comes from | source, references, evidence link, url |
| `testable` | yes or no | testable, falsifiable |
| `id` | a name that stays the same between versions | id, key, no, assumption id |

**Other names** are recognised by the part that belongs to one kind: "Latest test result" is a result, "Riskiest assumption" the claim. "Kill criteria" holds the mark, while "Kill criteria hit?" says how the check came out, and there "yes" means that the claim failed. So it does under "Refuted?", "Disproven (Y/N)" or "Went wrong?"; under "Achieved?" or "On target?" it means the opposite. Some names only say that something was reached: "Hit?", "Met?", "Observed?". There the mark in the list decides: "yes" counts against the claim beside kill criteria or the like, and for it beside success criteria. If the list has both, or holds forecasts, which can come true themselves, the tool asks (`CTR-015`). "Triggered?" always speaks of the mark against the claim. A "no" to one of these questions, beside a result, says that the claim held. Under a name that was given with `--map` and is none of these, a bare yes or no is not taken for a verdict. A column "State" beside "Status" is used only if it holds a status word. When a name has parts of two kinds ("Result / decision"), or two columns could hold the one status or result ("Test result" and "Latest result"), the answer is `unknown`, and the message gives the `--map` options that settle it.

**Nothing that could change the answer is ignored quietly.** When a column or field that is not read for a verdict begins with a word such as failed, refuted or confirmed ("failed in 3 of 5", not "failed launch"), beside a claim that nobody gave up, the answer is `unknown`. Everyday words such as yes, no or passed count there only if the name asks for a verdict, as "pilot passed" does. In columns such as "Impact if wrong", "Mitigation" or "Confidence" only a failure before a separator counts. The same is done for a verdict in another table or list that names a claim by its id or its wording. A yes, no or "triggered" in a column such as "Success criteria?", alone or as in "No (41 of 100)", is no mark and may say how the check came out, so it has the same effect. The message gives the `--map` options that settle it. Every other column is listed under `not used`, also one that has entries and no name.

**CSV and TSV.** Comma, semicolon or tab. Title rows above the header are passed over and named in the report. A row there that looks like a claim makes the answer `unknown`, and so does a row with nothing but a verdict in it.

**Markdown.** Only tables are read, as many as the file has, and every row needs as many cells as the header. The answer is `unknown` when a heading or a label announces claims, such as "Our assumptions", and no table holds them, and when a list stands in such a section or under a heading that mentions claims, such as "Riskiest assumptions". Put such claims in a table or a CSV file.

**JSON and JSON Lines.** A list of records, or an object with one such list. An object inside a record gives fields with dotted names, so `{"result": {"date": ..., "summary": ...}}` is read as `result.date` and `result.summary`. A list of objects that each carry a date and a verdict or result is the history of the checks. The report lists every one of them, and the latest one that is no mere plan ("pending") counts. If it has no verdict word, it is a result without one; a remark beside a bare verdict (`{"date": ..., "status": "confirmed", "comment": "2 percent late"}`) is what came back. A check that says something but has no date that can be read makes the answer `unknown`. If no check of the list has a date and none has a field for a result, the list may only describe tests, and its entries stand under `for you to read`. True or false under a name such as `success` or `test_passed` is a verdict. A source can say what it rests on, as in `examples/claims.jsonl`: `{"ref": "Council summary", "based_on": "Lab report 114"}`. In a table, write `Council summary (based on Lab report 114)`.

**Dates.** `2026-09-30`, `30-Sep-26`, a month (`2026-09`, `September 2026`), a quarter (`2026-Q3`), half a year (`H2 2026`) or a year. A month is late only when it is over, a range such as `2026-10-01 - 2027-01-31` after its last day. `03/04/2026`, and any date in figures with a year of two digits, needs `--dates`. **A due date** ("due", "deadline", "end date", "review date") is met by any check on record, early or late: a result, or the date of a check that was not made before the claim was written. **The date of the next check** ("next check", "next review") is a separate column. It is overdue when it has passed and no check is dated on or after it, unless the status says that the claim was given up.

**Status words.** Among many others: confirmed, passed, failed, rejected, inconclusive, open, in progress, in use, dropped, closed. A claim that no result could settle, such as a value or a definition, can carry the status `untestable`, `value judgement` or `by definition`; it is then not asked for a test. A word the tool does not know is reported, and counts neither as a verdict nor as dropped. A verdict behind a word that is none counts as well: "in use - failed" has failed. "In use - failed pilot" may be about something else and is reported. "Partly" or "partially" before a verdict makes it unclear.

**Results** are read when the verdict word is the whole entry or stands before a separator: "failed: 2 of 10", "failed, 2 of 10". One that runs on into a sentence ("Failed in 2 of 5000 payments") counts only if the status is no verdict. The same holds for a cell with several entries, such as "failed: 41 of 100 (Aug); confirmed: 78 of 100 (Nov)": the tool does not work out which is the latest, so the status decides, and the report shows the cell. Without such a status, entries with different verdicts are CTR-005; so is a status such as "confirmed; failed in June". An entry for "nothing back yet" does not hide a later one: "in progress (Aug); failed: 41 of 100 (Nov)" has failed. "pending: 41 of 100" is still open, and is shown under `for you to read`. Everything else, "2 of 10 (failed)" too, is a result without a verdict. What stands under `evidence` or `data` without one is taken as the reason for the claim, not as a result.

**Decisions and notes.** Any text answers a failed or unclear check, "ship anyway" as well as "dropped". The report quotes it, and you judge it. A blank cell or a mark such as `-`, `n/a`, `none` or `tbc` is no answer. The text behind a word such as "in use" counts as a note in the status ("in use: the hall was closed") and as the result in a result ("shipped: 4 percent more").

**Encoding.** UTF-8, or UTF-16 with its byte-order mark, up to 5 MiB. Anything else is refused. What was seen and does not belong to the list, such as another table, is named under `passed over`.

## The rules

HIGH is kept for a record that contradicts itself or differs from its own past. A gap is MEDIUM. What may well be fine is a note (INFO), hidden unless you ask for it.

| Rule | Severity | Reported when | Also asked for by |
|---|---|---|---|
| `CTR-001` | MEDIUM | nothing says what would count against the claim | PHIA, ICD 203 |
| `CTR-002` | INFO | the entry only says the claim would be false | PHIA |
| `CTR-003` | MEDIUM | no check is on record and no date says when one is due | PHIA |
| `CTR-004` | MEDIUM | a check is overdue | |
| `CTR-005` | MEDIUM | the verdict and the result are not joined | |
| `CTR-006` | INFO | the result on record may be no check of the claim | |
| `CTR-007` | MEDIUM | several sources, one origin | |
| `CTR-008` | MEDIUM | the claim was written down after its check | |
| `CTR-009` | HIGH | the result came out against the claim and the claim is still held | PHIA, ICD 203 |
| `CTR-010` | MEDIUM | a failed or unclear check with no response | PHIA |
| `CTR-011` | MEDIUM | labelled untestable, but given a verdict | |
| `CTR-012` | HIGH | a result stands beside changed terms (needs --before) | PHIA, ICD 203, CONSORT |
| `CTR-013` | HIGH | a recorded failure is gone (needs --before) | |
| `CTR-014` | MEDIUM | a due date passed and was moved without a check (needs --before) | |
| `CTR-015` | MEDIUM | an entry the tool does not understand | |

The line `states` counts each claim once: labelled untestable, came out against, came out for, came back unclear, dropped (without a failed check), confirmed on paper only (nothing says what came back), came back without a verdict, overdue, waiting (the date to check by is still ahead) or open (no result, and no date asks for a check).

A sixteenth id, CTR-000 (HIGH), stands for something that was not read. It cannot be switched off.

- **CTR-005** is reported for a figure without a verdict word unless the status is a verdict itself, says that the check is still open, or gives the claim up. In the last two cases the figure stands under `for you to read`, and the claim stays waiting, overdue or dropped. Figures are not compared: "1.8 percent" beside "fewer than 5 percent" is reported until the entry says which way it came out.
- **CTR-006** is a note. It knows some phrases that are often offered as a result: silence ("no complaints"), approval ("signed off"), payment or popularity ("10,000 downloads"), and your own reasoning ("consistent with our strategy"). It stands under `for you to read`; with `--strict` it is a finding and counts.
- **CTR-009** and **CTR-010** are cleared by any text under decision or note, and by a status that gives the claim up. CTR-010 is also cleared by the date of a next check, or a review date that is still ahead.
- **CTR-012, CTR-013 and CTR-014** are cleared by new text, see above, and CTR-012 also by a status that newly says "revised" or "narrowed". CTR-013 is MEDIUM for an entry that is gone and had not failed.

The last column names public standards that ask for the same thing in their own field: the [Common Analytical Standards](https://www.gov.uk/government/publications/phia-common-analytical-standards/phia-common-analytical-standards) of the UK Professional Head of Intelligence Assessment (PHIA), the US [Intelligence Community Directive 203](https://archive.dni.gov/files/documents/ICD/ICD-203.pdf), and [CONSORT 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC11995452/), item 10. They are not about this tool.

## Exit codes and JSON

| Exit code | Verdict | Meaning |
|---|---|---|
| 0 | `healthy` | nothing to report |
| 1 | `needs-attention` | MEDIUM findings only; with `--strict` also notes |
| 2 | `unhealthy` | at least one HIGH finding |
| 2 | `unknown` | something could not be read, so nobody can say; also used for a file without claims |
| 2 | none | a wrong option, no command, a report that could not be written, or an internal error |

Findings go to stdout, a one-line summary and reading errors to stderr. Of many findings of one rule the text report shows the first five and the number of the rest; `--json` lists them all, in one document for any number of files. Each finding has `rule_id`, `severity`, `path`, `line`, `claim`, `statement`, `message` and `hint`. `summary` holds the `verdict`, the counts, and for each file how its columns were understood and, in `to_read`, what a person should read. All output is ASCII; any other character appears as `<U+XXXX>`, or as a JSON escape.

## Library

```python
from datetime import date
from countercheck import Options, read, scan_register

text = """| Claim | Falsifier | Due | Status |
|---|---|---|---|
| Reminder texts cut missed visits | 8 percent or more are missed | 2026-10-31 | open |
"""
found, info = scan_register(read(text, "markdown", "notes.md"), Options(today=date(2026, 12, 23)))
print([f.rule_id for f in found], info.states["overdue"])
```

It prints `['CTR-004'] 1`. `read` raises `InputError`, a `ValueError` with a message for the user, when a text cannot be read or holds no claims. `scan_paths(paths, Options(...), before="")` reads files and does not raise for bad input. `scan_register` changes nothing in the register, so one can be judged for several days. It raises `InputError` when the options leave no rule that could report anything.

## Known false positives and limits

**False alarms you will meet**

- **A small correction** in a claim that already has a result (CTR-012, HIGH). One wrong letter in a word of five letters or more is taken as a typing error and only shown. Any other edit counts as changed terms, also "<50" for "fewer than 50", until a new note speaks of it.
- **An id that was used again** for another claim, or a column that has a new name in one of the two versions (CTR-012 or CTR-013, HIGH).
- **A row that was reworded and opened again**, when its explanation was already there in the earlier version (CTR-013, HIGH). Say it again in a new note.
- **A row that was deleted** because it was no longer needed (CTR-013). Keep it and mark it dropped, or name it in a note.
- **A claim that was given up in words only**, while a date for the next check is left in its row (CTR-004).
- **A figure without a verdict word** (CTR-005), although every reader can judge it, such as "+14 percent" beside "at least +10 percent". In a log of finished experiments that can be every row.
- **A mark that begins like an answer**, such as "Yes: at least 50 of 100" under "Success criteria" (CTR-000). Write "At least 50 of 100 say yes".
- **A verdict word that means something else** in a column the tool does not use, such as "confirmed" under "Venue" (CTR-000). `--map "note=Venue"` settles it.
- **Principles, definitions, forecasts or working assumptions that nobody means to test** (CTR-001, CTR-003). Label the rows untestable, or switch the rules off.
- **Status words of your own, or in another language** (CTR-015). See `--word`.

**What it cannot see**

- What a text says. "Ok" answers a failed check, and any new remark accounts for a changed mark. A healthy list with lines under `for you to read` still has to be read.
- Whether a counter-condition is any good. "Fewer than 1 of 100" passes, and so does one that is aimed at a weaker claim than the one you hold.
- Which way an interim figure points. "41 of 100" beside "open" is shown and never reported, also when it already misses the mark.
- Whether a result is true, or fits its status: "did not reach the target" beside "validated" is not noticed.
- A failure that is not worded as a verdict at the start of its cell or entry, or that stands only in a note, a decision, under `evidence` or in a column the tool does not use. Such a column is listed under `not used`.
- Whether a `review date` asks for another look after the last one. It is taken as a due date, which any check meets. If yours comes round again, add `--map "next=Review date"`.
- Whether another table that is numbered 1, 2, 3 speaks of the same claims. It is taken to do so when all its columns are of a kind the tool knows, such as "No", "Date" and "Result", or when the number stands under "Claim no". Any other such table is only named under `passed over`.
- The order of events. A result stands *beside* changed wording; which came first is not known.
- Languages other than English, spreadsheets in their own format, and claims in ordinary sentences.

**Not yet shown.** The tool was tried on a published sample log and on a log modelled on a public template. There CTR-001, CTR-004 and CTR-005 fired. All other rules have so far fired only on files made for the purpose, and comparing two versions has only been tried on invented lists.

## What it is not for

Not for judging people. A list with many failed claims can belong to a team that tests its ideas well, and a list without any may belong to one that never looks. The tool uses no owner column and counts nothing per person, and `--where` refuses columns such as "Owner" or "Assigned to". It knows them only by their names, and cannot stop anybody from cutting the file up first. Please do not use it that way.

## How it differs from similar tools

- **Tools that collect assumptions from code comments** gather them. They do not ask what would count against one, or whether anybody checked.
- **Table validators** check types and required columns. They bring no rules for claims and do not compare the file with last month's.
- **Registration services, forecasting sites and experiment platforms** keep the claim, the mark and the history, and do it better than a file can, inside their own service. This tool works on the file a team already has.
- **In this lab**, [`threadkit`](../2026-10-23_threadkit/) asks how strongly an answer may state a claim, and [`gatecheck`](../2026-10-26_gatecheck/) reads promises.

Overdue dates alone a spreadsheet filter finds too. We know of no other tool that checks such a list for the rest, but our search was short.

## Where the rules come from

The questions were derived from the DIYAN Sciences by Devaraj S, used with the author's permission. [`DERIVATION.md`](DERIVATION.md) shows which rule comes from which passage, and what was added here. You do not need it to use the tool. That a rule has a source does not show that the tool works; that is a matter for its tests.

## How it is made

Every artifact in this lab is produced by **a human-machine hybrid intelligence**, under maker-checker, and passes an external, deterministic gate before publication. A passing gate means **origin-valid, content-unverified**. The engineering contract is in [`docs/CONVENTIONS.md`](../../docs/CONVENTIONS.md).

Run the tests with `python -m unittest discover -s tests`.

## License

Copyright 2026 the countercheck contributors. Apache-2.0, see [`LICENSE`](LICENSE). The quotations in `DERIVATION.md` are not covered by it; they stay under the licence named there.
