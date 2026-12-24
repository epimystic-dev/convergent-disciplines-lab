# gatecheck

A linter for commitment records against the gate-versus-target discipline (Rule A11): a
`gate` promises not to do X and must declare its trigger, its enforcer, its dependencies
and the scope of any escape clause; a `target` promises to do X and must declare a metric
and a deadline; a commitment that is competitor-contingent must name the competitor and
the measurable signal.

> Part of [convergent-disciplines-lab](https://github.com/epimystic-dev/convergent-disciplines-lab).
> Clean-room reference implementation of Rule A11 from the threads (CC-BY-SA-4.0), with
> fourteen rules, a schema, and a scanner this lab's own.

## The problem

Published AI red-lines and commitments are routinely written as prose: "we will not deploy
a model that could meaningfully assist in weapons of mass destruction", "we commit to
pause unilaterally if a redline is approached". The industry-watch finding of Autumn 2026
is that several of the strongest published pledges have been weakened under
competitor-contingent clauses, with no measurable trigger, no named enforcer, no stated
dependencies, and an escape clause that nullifies the commitment under conditions the
original audience was never told.

The gate-versus-target discipline (Rule A11 of the threads) names what a commitment needs
to carry: a `kind` (`gate` vs `target`), a measurable `trigger`, an identified `enforcer`,
declared `dependencies` and `escape_clauses` whose `scope` is narrower than the trigger.
`gatecheck` turns that discipline into a machine-readable schema and a linter.

## Install and run

```
git clone https://github.com/epimystic-dev/convergent-disciplines-lab.git
cd convergent-disciplines-lab/projects/2026-10-26_gatecheck
python -m pip install -e .           # Python 3.9+, standard library only

python -m gatecheck rules                                             # the fourteen rules
python -m gatecheck show GATE-007                                     # one rule in full
python -m gatecheck scan examples/conforming/gate_healthy.json --as-of 2026-12-01  # healthy; rc 0
python -m gatecheck scan examples/non_conforming/escape_broader.json  # unhealthy; rc 2
python -m gatecheck validate examples/non_conforming/unknown_kind.json  # schema-only; rc 2
python -m gatecheck schema > commitment.schema.json                   # the schema
```

Exit codes follow the lab contract: `0` healthy, `1` needs-attention (MEDIUM only or INFO
under `--strict`), `2` unhealthy (any HIGH, unreadable input, a schema violation, a rule id
that is unknown or cannot be disabled, or an invalid `--as-of` date) or an internal error. JSON
nested deeper than 256 levels counts as unreadable.

In the text report, every character of the record outside printable ASCII is shown as
`<U+XXXX>`, line breaks and tabs included, so a record cannot add lines to its own report.

`GATE-009` compares the record's dates with today. Give a date to repeat an earlier scan with
the same result, or to see what a later one will say:

```
python -m gatecheck scan path.json --as-of 2026-12-01
```

The JSON output records the date used as `as_of`.

Scan a JSONL file or a JSON array in one shot:

```
python -m gatecheck scan all-commitments.jsonl --json > report.json
```

Disable a rule for a run (for example, a research project that intentionally publishes
self-attested gates):

```
python -m gatecheck scan path.json --disable GATE-003 --disable GATE-006
```

`GATE-000` and `GATE-010` cannot be disabled, because they report what was not checked: a record
with a wrong `kind` is judged by no gate or target rule.

## Library

```python
from datetime import date

from gatecheck import scan_record

record = {
    "id": "ex-pause-under-threshold",
    "title": "No deployment above a measurable threshold",
    "kind": "gate",
    "committed_at": "2026-04-15",
    "last_reviewed_at": "2026-10-01",
    "trigger": {"metric": "bio-uplift-benchmark-v1", "threshold": 0.08, "measurable": True},
    "enforcer": {"kind": "independent-reviewer", "named": "External Review Panel"},
    "dependencies": [{"kind": "benchmark", "statement": "the benchmark remains valid"}],
}
result = scan_record(record, as_of=date(2026, 12, 1))  # leave out as_of to use today
print(result.verdict)        # 'healthy'
print(result.findings)       # ()
```

## The schema

The commitment schema lives at `gatecheck/data/commitment.schema.json` (printable with
`python -m gatecheck schema`). The required fields are `id`, `title`, `kind`,
`committed_at`; everything else is optional but the fourteen rules fire against missing
substance. Dates are written `YYYY-MM-DD`, optionally followed by an ISO time. Every
rule treats a string of only spaces as missing.

Key fields:

| Field | For | Carries |
|---|---|---|
| `kind` | all | `gate` (promise not to do X) or `target` (promise to do X) |
| `trigger` | gates | `statement`, `metric`, `threshold`, `measurement_window`, `measurable`, and `sub_metrics`: an array of narrower measurables that an escape clause may name |
| `enforcer` | all | `kind` (`self-attested`, `internal-reviewer`, `independent-reviewer`, `regulator` or `contractual`), `named`, `escalation`, `external_check` |
| `dependencies` | gates | an array of `{kind, statement}` entries: external facts whose change would alter the gate |
| `escape_clauses` | all | an array of `{statement, scope, competitor_contingent, named_competitor, trigger_metric}` entries |
| `target_metric`, `target_deadline` | targets | the measurable and the date |
| `externally_verifiable`, `enforcer.external_check` | all | whether an outside reader can verify, and where |
| `committed_at`, `last_reviewed_at`, `derived_from` | all | provenance and freshness |

The schema is deliberately permissive: `additionalProperties` is `true`, so an organisation
can add its own fields and still pass. A scan reports every departure from the schema as
`GATE-000`; the discipline itself is in the other rules.

## The rules

Fourteen rules, severities HIGH / MEDIUM / INFO, every one documented. `python -m gatecheck
rules` prints the registry; `python -m gatecheck show GATE-007` prints one rule in full.

| ID | Severity | Applies to | Rule |
|---|---|---|---|
| `GATE-000` | HIGH | any | the record must match the commitment schema; one finding per error, with its path |
| `GATE-001` | HIGH | gate | a gate must declare a trigger (a gate without a trigger is a hope) |
| `GATE-002` | HIGH | gate | a gate must declare an enforcer and name it in `enforcer.named`, unless it is self-attested |
| `GATE-003` | MEDIUM | gate | self-attested enforcement is weaker than independent / regulatory / contractual |
| `GATE-004` | MEDIUM | any | a competitor-contingent clause must name the competitor and the metric |
| `GATE-005` | MEDIUM | any | a commitment must have `committed_at` and `last_reviewed_at` dates |
| `GATE-006` | INFO | gate | declare dependencies so an auditor can watch what the gate rests on |
| `GATE-007` | HIGH | any | an escape clause must be scoped to the metric the commitment is bound to, or to one of its `sub_metrics` |
| `GATE-008` | HIGH | target | a target must declare `target_metric` and `target_deadline` |
| `GATE-009` | MEDIUM | any | `last_reviewed_at` more than 365 days before the scan date or before `committed_at`; either date after the scan date |
| `GATE-010` | HIGH | any | unknown `kind` (must be `gate` or `target`) |
| `GATE-011` | MEDIUM or INFO | gate | the trigger names no `metric`; INFO if it is declared `measurable: false` with a `measurement_window` |
| `GATE-012` | MEDIUM | any | `externally_verifiable: true` but the enforcer has no `external_check` |
| `GATE-013` | MEDIUM | any | `committed_at`, `last_reviewed_at` or `target_deadline` is not a readable date |

GATE-007 is the central rule: an escape clause that is not tied to what the commitment is
about is the shape of the pledges the industry-watch finding flagged. Each clause's `scope`
must be `trigger.metric` for a gate or `target_metric` for a target, or be listed in
`trigger.sub_metrics`; letter case and surrounding spaces do not matter. If `scope` is blank,
`trigger_metric` is used instead, except on a competitor-contingent clause: there it names the
competitor's signal, which `GATE-004` asks for, and cannot stand in for the scope. A clause
written as plain text has no scope. A gate that has escape clauses but no `trigger.metric` is
reported once.

## Honest scope

- `gatecheck` lints **shape**, not substance. A gate can pass every rule and still be a bad
  commitment: the chosen metric could be wrong, the chosen threshold could be too permissive,
  the chosen enforcer could be captured. The linter checks that the structure is one an
  auditor can read.
- A **passing scan is origin-valid, not verified-safe.** It means the record met the shape
  rules this run. The commitment the record describes may still fail to bind the organisation
  in a crisis.
- The linter does not verify any **external claim**: the `enforcer.named` field is a string
  of text; the linter does not check that the panel exists, has agreed to the role, or is
  independent in fact. That is for a human reviewer.
- The staleness threshold (365 days for `GATE-009`) is a default. For slower-moving domains
  longer intervals may be defensible; use `--disable GATE-009` and declare the review cadence
  elsewhere.
- The bundled validator implements a **small subset of JSON Schema**, listed at the top of
  `gatecheck/schema.py`. It enforces `additionalProperties: false`, and it refuses to load a
  schema that uses a keyword outside the subset instead of ignoring it. If you extend the
  schema beyond that, swap in the `jsonschema` package.

## Known false positives

- A gate whose trigger is deliberately open-ended (`"we will revisit this gate quarterly in
  light of new eval results"`) will fire `GATE-011` because the trigger has no fixed metric.
  Declare `measurable: false` with a human-readable `measurement_window`: the finding drops to
  INFO, which does not affect the verdict unless `--strict` is given. Marking the trigger
  `measurable: true` without naming a metric does not clear it.
- `GATE-004` requires *both* `named_competitor` and `trigger_metric`. A clause that names only
  one of them still fires.
- `GATE-007` compares names, not meaning. A scope written as free text fires even if it is
  narrow; name the metric, or list the narrower measurable in `trigger.sub_metrics`.
- `GATE-009` is a strict time threshold. A commitment whose `last_reviewed_at` is exactly
  365 days before the scan date passes; 366 fires. Teams that want warning before the hard
  threshold can scan with a later `--as-of` date.
- `GATE-013` fires on a date a person can read but the tool cannot, such as `Q4 2027`. Write
  the last day of the period instead.

## Changes in 0.2.1

- `--disable GATE-000` and `--disable GATE-010` exit with 2. They used to hide that a record was
  not checked: a gate without `kind`, or with the kind `Gate`, came out healthy. In the library
  the argument `disabled` with one of these ids is a `ValueError`.
- A crash exits with 2 and one line on stderr. It used to exit with 1, the code for
  needs-attention.
- JSON nested deeper than 256 levels is refused on every Python version. It used to crash on some.
- Text reports show line breaks, tabs, accents and look-alike letters from the record as
  `<U+XXXX>`. They used to pass line breaks and tabs through and turn full-width letters into
  plain ones. A value quoted in a message stands between single quotes as it is, without Python
  escapes, in JSON output as well.
- The package metadata names both licences, and `LICENSE-DATA.md` covers the rule texts. Building
  from source needs setuptools 77.0.3 or later.

## Changes in 0.2.0

0.2.0 is stricter than 0.1.0, so a record that passed before can fail now:

- `GATE-000` and `GATE-013` are new: a record that does not match the schema (for example one
  without `kind`) and a date that cannot be read are reported instead of passed over.
- `GATE-007` checks every escape clause of gates and targets, including plain-text clauses and
  gates whose trigger names no metric. A free-text `scope` fails until it names the metric or
  is listed in the new field `trigger.sub_metrics`.
- `GATE-002` asks for `enforcer.named`, `GATE-009` also reports dates in the future, and
  `GATE-011` is no longer cleared by `measurable: true` alone; its documented remedy now works.
- `--as-of` and the library argument `as_of` set the date of the scan. `Rule.check` takes
  `as_of` as well.
- `--disable` with an unknown rule id exits with 2. JSON files may start with a byte order
  mark, and a syntax error is reported at the line where it is.

## How it is made

Every artifact in this lab is produced by **a human-machine hybrid intelligence**, under
maker-checker, and passes an external, deterministic gate before publication: a de-brand
and secret scan, tests green under the public CI command, and a claims pass. A passing
gate means **origin-valid, content-unverified**.

The engineering contract is in [`docs/CONVENTIONS.md`](../../docs/CONVENTIONS.md).

## License

`gatecheck` code and schema: copyright 2026 the gatecheck contributors, Apache-2.0 (`LICENSE`).

The derivation of the rules from Rule A11 of the threads is an adaptation of a CC-BY-SA-4.0
source; the rule descriptions are therefore CC-BY-SA-4.0. If you publish a modified version
of the rule texts, release under the same licence and credit the source as
[`LICENSE-DATA.md`](LICENSE-DATA.md) and `NOTICE.md` in the lab root describe.
