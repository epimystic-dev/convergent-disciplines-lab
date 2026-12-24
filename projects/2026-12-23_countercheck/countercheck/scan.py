"""Read registers, run the rules, roll up a verdict."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import lexicon as lx
from .claims import STATES, Claim
from .columns import names_people
from .compare import pair
from .dates import AMBIGUOUS
from .findings import UNREAD, Finding, Severity, sort_findings, verdict_from
from .from_csv import read_csv
from .from_json import read_json
from .from_markdown import read_markdown
from .register import ReadOptions, Register, kind_option, name_list
from .rules import ALL_RULES, Context, Hit, Rule, mentions, to_read
from .text import MAX_BYTES, InputError, clip, decode, norm_label, norm_text, visible

_READERS = {"csv": read_csv, "tsv": read_csv, "markdown": read_markdown, "json": read_json, "jsonl": read_json}
FORMATS = tuple(_READERS)
_SUFFIX = {".csv": "csv", ".tsv": "tsv", ".tab": "tsv", ".md": "markdown", ".markdown": "markdown",
           ".qmd": "markdown", ".txt": "markdown", ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl"}
PHRASES = "CTR-006"            # its notes are shown among the texts for a person to read, unless --strict lets them count
NEEDS_BEFORE = ("CTR-012", "CTR-013", "CTR-014")
NEVER_FAILED_AT = 10          # from this many verdicts on, "none ever failed" is worth a note


@dataclass(frozen=True)
class Options:
    today: Optional[date] = None
    disabled: Tuple[str, ...] = ()
    fmt: str = ""
    reading: ReadOptions = field(default_factory=ReadOptions)
    strict: bool = False

    def __post_init__(self) -> None:
        known = [r.id for r in ALL_RULES]
        for i in self.disabled:
            if i not in known:
                raise InputError("--disable: unknown rule id %r; the rules are %s to %s" % (visible(i), known[0], known[-1]))


def _settings(opts: Optional[Options] = None, left_out: int = 0) -> Dict[str, Any]:
    """What was asked for that changes how the file is read or which findings are shown."""
    o = opts or Options()
    return {"dates": o.reading.order, "words": {w: lx.meaning_name(m) for w, m in o.reading.words.items()},
            "rules_off": sorted(set(o.disabled)), "left_out": left_out}


@dataclass
class InputReport:
    """What is said about one file. The fields are the keys of the JSON report."""
    source: str
    format: str = ""
    claims: int = 0
    states: Dict[str, int] = field(default_factory=dict)
    columns: List[Dict[str, List[str]]] = field(default_factory=list)
    columns_not_used: List[str] = field(default_factory=list)
    passed_over: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    to_read: List[Dict[str, Any]] = field(default_factory=list)    # what only a person can judge; it never changes the verdict
    compared: Optional[Dict[str, Any]] = None
    settings: Dict[str, Any] = field(default_factory=_settings)


@dataclass
class ScanResult:
    findings: List[Finding]
    inputs: List[InputReport]
    verdict: str
    today: Optional[date] = None
    strict: bool = False           # do notes count?


def _check_active(opts: Options, compared: bool) -> None:
    """A run in which no rule could report anything must not end as healthy."""
    if not {r.id for r in ALL_RULES if compared or r.id not in NEEDS_BEFORE} - set(opts.disabled):
        raise InputError("--disable switches off every rule that could report something%s, so nothing would be checked"
                         % ("" if compared else " without --before"))


def read(text: str, fmt: str, source: str, opts: ReadOptions = ReadOptions(), earlier: bool = False) -> Register:
    """Parse one register. Raises InputError when the input as a whole is unreadable or holds no claims.

    `earlier` marks the older version in a comparison: it may have another format, and lack a column named with
    --map. A column named with --where has to be there in both.
    """
    if opts.at and fmt != "json" and not earlier:
        raise InputError("--at %s names a key in a JSON file, and this is not one" % visible(opts.at))
    if fmt not in _READERS:
        raise InputError("unknown format %r; choose one of %s" % (visible(fmt), ", ".join(FORMATS)))
    reg = Register(source, fmt)
    _READERS[fmt](text, reg, opts)
    reg.close()
    named = ([] if earlier else list(opts.columns)) + [c for c, _ in opts.where]
    for col in named:
        if norm_label(col) not in reg.labels:
            names = dict.fromkeys(x for s in reg.sheets for x in [n for ns in s.roles.values() for n in ns] + s.unused)
            raise InputError("there is no column named %r; the columns are: %s" % (visible(col), name_list(list(names)) or "none"))
    if not reg.claims and not reg.problems:
        raise InputError("the list holds no claims" + ("; --where left every row out" if opts.where else ""))
    return reg


def load(path: str, opts: Options, earlier: bool = False) -> Register:
    """Read one file. Raises InputError with a message fit for the user."""
    if os.path.isdir(path):
        raise InputError("this is a folder; name the files")
    try:
        with open(path, "rb") as fh:
            data = fh.read(MAX_BYTES + 1)
    except OSError as exc:
        raise InputError(exc.strerror or "cannot be opened")
    except ValueError:                                              # a NUL in the path
        raise InputError("this is not a path")
    text = decode(data)                                             # first, because it knows a spreadsheet by its first bytes
    fmt = opts.fmt or next((f for end, f in _SUFFIX.items() if path.lower().endswith(end)), "")
    if not fmt:
        raise InputError("the file name does not tell the format; add --format")
    return read(text, fmt, path, opts.reading, earlier)


def scan_register(reg: Register, opts: Options, old: Optional[Register] = None) -> Tuple[List[Finding], InputReport]:
    """Judge one register, optionally against an earlier version of it. Neither of them is changed."""
    _check_active(opts, old is not None)
    found: List[Finding] = list(reg.problems)
    info = InputReport(reg.source, reg.fmt, len(reg.claims), passed_over=list(reg.passed_over))
    found += _ambiguous_dates(reg)
    claims = [c.at(opts.today) for c in reg.claims]
    pairs: List[Tuple[Claim, Claim]] = []
    vanished: List[Tuple[Claim, str]] = []
    if old is not None:
        found += old.problems + _ambiguous_dates(old)
        pairs, gone, added = pair([c.at(opts.today) for c in old.claims], claims)
        before = set(map(norm_text, old.texts))
        vanished = list(zip(gone, mentions(gone, [t for t in dict.fromkeys(reg.texts) if norm_text(t) not in before])))
        info.compared = {"with": old.source, "format": old.fmt, "matched": len(pairs), "new": len(added), "gone": len(gone)}
        if old.claims and not pairs:
            info.notes.append("no claim of the earlier version was found in the new one; is it the same list?")
    ctx = Context(opts.today, tuple(pairs), tuple(vanished))
    for rule in ALL_RULES:
        found += _as_findings(rule, rule.check(claims, ctx), reg)
    kept = [f for f in found if f.rule_id not in opts.disabled]
    info.settings = _settings(opts, len(found) - len(kept))
    info.states = {s: 0 for s in STATES}
    for c in claims:
        info.states[c.state(opts.today)] += 1
    texts = [(c.source, c.line, c.id or clip(c.text, 60), said) for c, said in to_read(claims, ctx)]
    texts += [(f.path, f.line, f.claim or f.statement, f.message) for f in kept if f.rule_id == PHRASES and not opts.strict]
    info.to_read = [dict(zip(("path", "line", "claim", "message"), t)) for t in sorted(texts, key=lambda t: (t[0] != reg.source, t[1]))]
    info.columns = [s.roles for s in reg.sheets]
    info.columns_not_used = list(dict.fromkeys(u for s in reg.sheets for u in s.unused))
    info.notes += _notes(claims, reg)
    return kept, info


def _notes(claims: List[Claim], reg: Register) -> List[str]:
    out = []
    judged = [c for c in claims if c.outcome in (lx.FOR, lx.AGAINST, lx.UNCLEAR) and not c.untestable]
    if len(judged) >= NEVER_FAILED_AT and all(c.outcome == lx.FOR for c in judged):
        out.append("%d claims carry a verdict and every one is confirmed. That may be so; it is also what a list "
                   "looks like when failures are not written down." % len(judged))
    label, value = kind_option(reg.values)
    if label:
        out.append("the column %r holds %s; to judge only the claims add --where \"%s=%s\"" % (
            visible(label), ", ".join(map(visible, reg.values[label])), visible(label), visible(value)))
    if claims and all(c.untestable or c.gone and c.outcome == lx.NONE for c in claims):
        out.append("no claim in this list can be checked: all are labelled untestable or dropped.")
    return out


def _as_findings(rule: Rule, hits: List[Hit], reg: Register) -> List[Finding]:
    """Turn hits into findings; what a whole table lacks is said once for the table."""
    out: List[Finding] = []

    def add(claim: Optional[Claim], message: str, hint: str, severity: str = "") -> None:
        out.append(Finding(rule.id, severity or rule.severity, claim.source if claim else reg.source, claim.line if claim else 0,
                           claim.id if claim else "", message, hint, clip(claim.text, 60) if claim else ""))

    unused = {id(s.roles): s.unused for s in reg.sheets}
    grouped: Dict[Tuple[int, str], List[Hit]] = {}
    for h in hits:
        if h.claim is not None and h.once:
            grouped.setdefault((id(h.claim.columns), h.once), []).append(h)
        else:
            add(h.claim, h.message, h.hint, h.severity)
    for (table, _), same in grouped.items():
        h = same[0]
        hint = h.once_hint or h.hint
        if h.role and any(not names_people(u) for u in unused.get(table, ())):
            hint += " If one of the columns that were not used holds it, name it: --map \"%s=COLUMN\"." % h.role
        if len(same) == 1:
            add(h.claim, h.message, hint)
        else:
            add(None, h.once.replace("%d", str(len(same)), 1), hint)
    return out


def _ambiguous_dates(reg: Register) -> List[Finding]:
    dates = [w for c in reg.claims for _, w in c.dates]
    odd = [w for w in dates if w.problem == AMBIGUOUS]
    if not odd:
        return []
    hint = "Add --dates dmy or --dates mdy."
    clear = {w.order: w for w in dates if w.order}
    if len(clear) == 1:
        order, w = next(iter(clear.items()))
        hint = "Add --dates %s if that is right: %r in the same file can only be %s first." % (
            order, visible(clip(w.raw, 24)), "day" if order == "dmy" else "month")
    return [Finding(UNREAD, Severity.HIGH, reg.source, 0, "",
                    "%d date(s) such as %r can be read day first or month first, so they were not used"
                    % (len(odd), visible(clip(odd[0].raw, 24))), hint)]


def scan_paths(paths: Sequence[str], opts: Options, before: str = "") -> ScanResult:
    findings: List[Finding] = []
    inputs: List[InputReport] = []

    def unread(path: str, exc: InputError) -> None:
        findings.append(Finding(UNREAD, Severity.HIGH, path, 0, "", "not read: %s" % exc, exc.hint))

    before = os.fspath(before)
    if not paths:
        unread("", InputError("no file was named"))
    for path in dict.fromkeys(os.fspath(p) for p in paths):
        old = None
        if before:
            try:
                old = load(before, opts, earlier=True)
            except InputError as exc:
                unread(before, exc)
        try:
            found, info = scan_register(load(path, opts), opts, old)
        except InputError as exc:
            unread(path, exc)
            info = InputReport(path, settings=_settings(opts))
        else:
            findings += found
        inputs.append(info)
    findings = sort_findings(findings)
    return ScanResult(findings, inputs, verdict_from(findings, opts.strict), opts.today, opts.strict)
