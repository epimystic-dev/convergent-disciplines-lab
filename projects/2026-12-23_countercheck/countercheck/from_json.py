"""Registers as JSON or JSON Lines.

A record is made flat by one rule. An object inside it gives fields with dotted names. A list of objects that
carry a date and a verdict or result is the history of the checks: the latest one is the current result, and all
of them are listed in the report. Any other list of objects stays as it is and is searched for verdicts and claims.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Set, Tuple

from .claims import History, Source, build
from .columns import DATES, NOT_YET, Header, announces_claims, exact_role, names_people, roles_of
from .dates import AMBIGUOUS, When, read_date
from .lexicon import NONE, is_placeholder, read_word, verdict_at_start
from .register import LOOKED_AT, ReadOptions, Register, name_list, new_sheet, no_claims, problem
from .text import InputError, clip, norm_label, norm_text, visible

MAX_DEPTH = 8                     # objects inside one record
MAX_JSON_DEPTH = 256              # brackets in the whole text
#: a list with such a name holds checks, although none of its entries has a field for the result
_CHECKS = frozenset(("check", "checks", "test", "tests", "retests", "result", "results"))


def _pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise InputError("the key %r appears twice in one object" % visible(clip(k, 40)))
        out[k] = v
    return out


def _constant(name: str) -> Any:
    raise InputError("%s is not a JSON value" % name)


def _float(s: str) -> float:
    if abs(float(s)) == float("inf"):
        raise InputError("the number %s is out of range" % visible(clip(s, 30)))
    return float(s)


_BRACKET = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"?|[\[\]{}]', re.S)


def _loads(text: str, line: int = 0) -> Any:
    try:
        depth = 0                                                   # how deep Python itself can go depends on its version
        for m in _BRACKET.finditer(text):
            depth += {"[": 1, "{": 1, "]": -1, "}": -1}.get(m.group(0), 0)
            if depth > MAX_JSON_DEPTH:
                raise InputError("the JSON is nested more than %d levels deep" % MAX_JSON_DEPTH)
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_float)
    except json.JSONDecodeError as exc:
        raise InputError("not valid JSON at line %d, column %d: %s" % (line or exc.lineno, exc.colno, exc.msg))
    except RecursionError:
        raise InputError("the JSON is nested too deeply to read")
    except InputError as exc:
        raise InputError("line %d: %s" % (line, exc) if line else str(exc))
    except ValueError as exc:
        raise InputError("not valid JSON: %s" % exc)


def _kind(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true or false"
    return {str: "text", list: "a list", dict: "an object"}.get(type(v), "a number")


def _objects(v: Any) -> bool:
    return isinstance(v, list) and any(isinstance(x, dict) for x in v)


def _role(key: str, opts: ReadOptions) -> str:
    named = [role for col, role in opts.columns.items() if norm_label(col) == norm_label(key)]
    return (named or roles_of(key)[0] or [""])[0]


def _is_table(key: str, v: Any, opts: ReadOptions) -> bool:
    """Is this a list of its own inside a record, and not the content of one of its cells?"""
    if not isinstance(v, list) or announces_claims(key):
        return isinstance(v, list)
    role = _role(key, opts)
    return not role and _objects(v) or role == "claim" and (_objects(v) or not exact_role(key))       # 'causal_assumptions'


def _leaves(v: Any) -> Iterator[Tuple[str, Any]]:
    """Every (key, value) inside a value that is neither an object nor a list."""
    todo = [("", v)]
    while todo:
        key, x = todo.pop()
        if isinstance(x, dict):
            todo.extend(reversed(list(x.items())))
        elif isinstance(x, list):
            todo.extend((key, y) for y in reversed(x))
        else:
            yield key, x


def _holds_claims(key: str, v: Any) -> bool:
    """Does this value, which is not going to be read, hold or announce a claim somewhere inside?"""
    return isinstance(v, (list, dict)) and bool(v) and (announces_claims(key) or any(
        isinstance(x, str) and x.strip() and (exact_role(k) == "claim" or norm_label(k) == "statement") for k, x in _leaves(v)))


def _entry(flat: Mapping[str, Any], opts: ReadOptions) -> Tuple[Dict[str, Tuple[Any, str]], str, bool, List[str]]:
    """One check of a list of checks: ({name: (value, role)}, the name of its date, is it only planned?, its other texts).

    A status or a true or false inside a check is a result: only the status of the record itself says where the claim stands.
    """
    cells: Dict[str, Tuple[Any, str]] = {}
    texts: List[str] = []
    remarks: List[str] = []                                         # the names of those that say what came back
    waits = False
    day = ""
    for want in ("day", "checked", "by", "next"):
        for k, v in flat.items():
            if not day and isinstance(v, str) and (_role(k, opts) == want or want == "day" and norm_label(k) in ("date", "day", "when", "on", "at", "time")):
                day = k
    for k, v in flat.items():
        role, name = _role(k, opts), norm_label(k.rpartition(".")[2])
        if k == day or v is None or v == "" or role in ("id", "claim", "testable"):          # these are about the check and not the claim
            continue
        if role in ("status", "result"):
            v = {True: "yes", False: "no"}[v] if isinstance(v, bool) else v
            if isinstance(v, str):
                v = "not " + name if name in NOT_YET and norm_label(v) == "no" else v       # after a check this is a result
                r = read_word(v, opts.words, "result")
                if is_placeholder(v) or (r.outcome == NONE and not (r.holding and r.rest)):           # but 'shipped: 4 percent more' is a result
                    waits = True
                    continue
            role = "result"
        elif isinstance(v, (str, int, float, list)) and not names_people(k):
            said = "; ".join(x for _, x in _leaves(v) if isinstance(x, str)) if isinstance(v, (str, list)) else "%s %s" % (k, json.dumps(v))
            texts += [said] if said else []
            remarks += [k] if said and role in ("", "note") else []
        cells[k] = v, role
    verdicts = [k for k, (_, role) in cells.items() if role == "result"]
    if waits and not verdicts:
        return cells, day, True, texts
    if not verdicts and texts and verdict_at_start("; ".join(texts), opts.words)[0]:
        cells["text"] = "; ".join(texts), "result"                  # {"date": ..., "summary": "failed: 2 of 10"}
    elif verdicts and remarks and all(isinstance(cells[k][0], str) and _bare(cells[k][0], opts) for k in verdicts):
        said = "; ".join(t for k in remarks for _, x in _leaves(cells[k][0]) for t in [x if isinstance(x, str) else "%s %s" % (k, json.dumps(x))])
        cells[verdicts[0]] = "%s: %s" % (cells[verdicts[0]][0], said), "result"               # {"status": "confirmed", "comment": "2 percent late"}
        cells = {k: x for k, x in cells.items() if x[1] or k not in remarks}
    return cells, day, False, texts


def _bare(text: str, opts: ReadOptions) -> bool:
    """Is this a verdict word and nothing else?"""
    r = read_word(text, opts.words, "result")
    return bool(r.outcome) and not r.rest


def _history(key: str, checks: Sequence[Any], opts: ReadOptions, own: Set[str]) -> Optional[Tuple[Dict[str, Tuple[Any, str]], History]]:
    """({name: (value, role)} for the latest of several dated checks, all of them as text), or None when this is no such list.

    Checks whose dates overlap ('2026-08' and '2026-08-20') all count. A date without a result is a plan, if it is the
    latest or the only one. A check with a result or a remark but no date that can be read is not used, and that is reported.
    `own` holds the texts of the record: a check that gives a claim of its own is no check of this one.
    """
    dated: List[Tuple[When, str, Dict[str, Tuple[Any, str]]]] = []
    plans: List[Tuple[When, str, str]] = []
    remarks: List[Tuple[When, str]] = []
    unclear: List[Tuple[str, str]] = []                             # dates that can be read in two ways, as (role, date)
    unplaced: List[Tuple[bool, str]] = []                           # (has it a result or a date?, what it says)
    shown: List[str] = []
    known = not _CHECKS.isdisjoint(norm_label(key).split()[-1:])
    for check in checks:
        flat = _flatten(check, opts)[0] if isinstance(check, dict) else {}
        cells, day, waits, texts = _entry(flat, opts)
        came = any(role == "result" for _, role in cells.values())
        when = read_date(flat[day], opts.order) if day else When("")
        if any(_role(k, opts) == "claim" and norm_text(str(v)) not in own for k, v in flat.items()) or not flat:
            return None
        known = known or any(_role(k, opts) in ("status", "result") for k in flat)
        shown.append("%s: %s" % (when.raw or "no date", "; ".join(
            str(v) if isinstance(v, str) else "%s %s" % (k, json.dumps(v)) for k, v in flat.items() if k != day and v not in (None, "")) or "nothing"))
        blank = not day and any(v in (None, "") and _role(k, opts) in ("status", "result") for k, v in flat.items())
        said = came or (bool(texts) and not waits and not blank)    # {"passed": null, "note": "asked Kim"} is no check
        if when.problem and (when.problem == AMBIGUOUS or not said):
            unclear.append(("checked" if said else "next", flat[day]))
        elif not when.ok:
            unplaced += [(came or bool(day), shown[-1])] if said else []
        elif came:
            dated.append((when, day, cells))
        elif texts and not waits:
            remarks.append((when, "; ".join(texts)))
        else:
            plans.append((when, day, flat[day]))
    some_day = dated or remarks or plans or unclear
    if not known or not (some_day or any(sure for sure, _ in unplaced)):
        # perhaps a list of tests that are only described: it stays as it is, and its texts are shown for a person to read
        return ({key: (list(checks), "")}, History(tuple(shown))) if known and unplaced else None
    last = max((w.lo for w, _, _ in dated), default=date.min)       # type: ignore[type-var]  # these dates could be read
    out: Dict[str, Tuple[Any, str]] = {}
    for n, (when, day, cells) in enumerate(d for d in dated if d[0].hi >= last):                  # type: ignore[operator]
        for k, cell in {day: (when.raw, "checked"), **cells}.items():
            out["%s.%s%s" % (key, k, " (%d)" % (n + 1) if n else "")] = cell
    for n, (when, day, raw) in enumerate(p for p in plans if p[0].lo > last):                     # type: ignore[operator]
        out["%s.%s (next%s)" % (key, day, " %d" % (n + 1) if n else "")] = raw, "next"
    for n, (role, raw) in enumerate(unclear):
        out["%s.date (unclear%s)" % (key, " %d" % (n + 1) if n else "")] = raw, role
    return out, History(tuple(shown), tuple(r for r in remarks if r[0].lo > last), tuple(text for _, text in unplaced))      # type: ignore[operator]


def _flatten(rec: Mapping[str, Any], opts: ReadOptions, prefix: str = "", depth: int = 0,
             past: Optional[List[History]] = None) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """({'forecast': {'window': {'to': x}}} -> {'forecast.window.to': x}, the roles that the fields of a history have).

    `past` collects the histories.
    """
    if depth > MAX_DEPTH:
        raise InputError("a record is nested too deeply to read")
    out: Dict[str, Any] = {}
    roles: Dict[str, str] = {}
    for k, v in rec.items():
        name = prefix + k
        role = _role(name, opts)
        if isinstance(v, bool) and not role and _role(name + "?", opts):       # true or false answers a question
            name += "?"
        inner: Dict[str, Any] = {name: v}
        if isinstance(v, dict) and role == "source":
            inner = {name: [v]}
        elif isinstance(v, dict):
            inner, more = _flatten(v, opts, name + ".", depth + 1, past)
            roles.update(more)
        elif _objects(v) and role not in ("source", "note") and not announces_claims(k):
            history = _history(name, v, opts, {norm_text(str(x)) for x in rec.values() if isinstance(x, (str, int))})
            if history:
                if past is not None:
                    past.append(history[1])
                inner = {n: x for n, (x, _) in history[0].items()}
                roles.update({n: r for n, (_, r) in history[0].items() if r})
        for n in inner:
            if n in out:
                raise InputError("two entries of a record are both called %r" % visible(clip(n, 40)))
        out.update(inner)
    return out, roles


def _have_claims(records: Sequence[Mapping[str, Any]], opts: ReadOptions) -> bool:
    keys = {k: None for rec in records for k, v in _flatten(rec, opts)[0].items() if not _is_table(k, v, opts)}
    return Header(list(keys), opts.columns).has_claims


def _records(data: Any, opts: ReadOptions, reg: Register) -> Tuple[List[Tuple[int, Any]], Dict[str, Any]]:
    """The numbered records, and what stands beside their list."""
    if opts.at:
        if not isinstance(data, dict) or not isinstance(data.get(opts.at), list):
            raise InputError("--at %s: there is no list under that key at the top level" % visible(opts.at))
        key = opts.at
    elif isinstance(data, list):
        if not data:
            raise InputError("the list is empty")
        return [(i + 1, r) for i, r in enumerate(data)], {}
    elif not isinstance(data, dict):
        raise InputError("expected an object or a list of objects, got %s" % _kind(data))
    elif any(_role(k, opts) == "claim" and isinstance(v, str) for k, v in data.items()):
        return [(1, data)], {}
    else:
        lists = [k for k, v in data.items() if v and _objects(v) and all(isinstance(r, dict) for r in v) and _have_claims(v, opts)]
        if len(lists) > 1:
            raise InputError("several lists could hold the claims (%s); choose one with --at KEY" % name_list(lists))
        if not lists:                                               # a single record: not before its lists, a file has a 'description' too
            return [(1, data)], {}
        key = lists[0]
    beside = {k: v for k, v in data.items() if k != key}
    for k, v in beside.items() if not opts.at else ():
        if _holds_claims(k, v):
            problem(reg, 0, "", "there are claims under %r too, and they were not read" % visible(clip(k, 40)),
                    "Put all claims into one list, or name the list to be read with --at KEY.")
    if beside:
        reg.passed_over.append("keys beside %r: %s" % (visible(key), name_list(list(beside))))
    return [(i + 1, r) for i, r in enumerate(data[key])], beside


def _source(item: Any) -> Optional[Source]:
    ref, base = (next((item[k] for k in keys if isinstance(item.get(k), str)), "") if isinstance(item, dict) else ""
                 for keys in (("ref", "url", "title", "name", "source"), ("based_on", "derived_from", "cites")))
    return Source(ref, base) if ref else None


def _as_text(role: str, v: Any, named: bool) -> Tuple[Optional[str], List[Source]]:
    """A JSON value as cell text, or (None, []) when its type does not fit the role. `named`: the role was given with --map."""
    if v is None:
        return "", []
    if isinstance(v, bool):
        return ("yes" if v else "no", []) if role in ("status", "testable") or (named and role in ("result", "note")) else (None, [])
    if isinstance(v, str):
        return v, []
    if role == "claim" or isinstance(v, dict):
        return None, []
    if not isinstance(v, list):
        return str(v), []                                           # a number, as a table would have it
    if role == "note":
        return "; ".join(x for _, x in _leaves(v) if isinstance(x, str)), []
    srcs = [_source(x) for x in v if not isinstance(x, str)] if role == "source" else []
    if None in srcs or len(srcs) + sum(isinstance(x, str) for x in v) < len(v):
        return None, []
    return "; ".join(x for x in v if isinstance(x, str)), [s for s in srcs if s]


def _read_records(records: List[Tuple[int, Any]], reg: Register, opts: ReadOptions, beside: Mapping[str, Any]) -> None:
    flats: List[Tuple[int, Dict[str, Any], History]] = []
    known: Dict[str, str] = {}
    for n, rec in records:
        if isinstance(rec, dict):
            past: List[History] = []
            flat, roles = _flatten(rec, opts, past=past)
            flats.append((n, flat, History(*(tuple(x for h in past for x in getattr(h, part)) for part in ("shown", "remarks", "unplaced")))))
            known.update(roles)
        else:
            problem(reg, n, "", "this record is %s, not an object" % _kind(rec))
    keys = list(dict.fromkeys(k for _, flat, _ in flats for k in flat))
    tables = {k for _, flat, _ in flats for k, v in flat.items() if _is_table(k, v, opts)}
    header = Header([k for k in keys if k not in tables], {**known, **opts.columns})
    if not header.has_claims:
        if not flats:
            return
        raise InputError("no claims found (keys: %s); %s" % (name_list(keys) or "none", no_claims(
            header.labels, ((k, str(v)) for _, flat, _ in flats for k, v in flat.items())).replace("COLUMN", "KEY")))
    filled: Dict[str, List[str]] = {}
    for _, flat, _ in flats:
        for k, v in flat.items():
            if v is not None and v != "":
                filled.setdefault(k.strip(), []).append(str(v))
    reg.settle(header, {i: filled.get(header.labels[i], []) for i in header.roles}, opts.words)
    named = {norm_label(x) for x in opts.columns}
    columns = new_sheet(reg, header, [k for k in keys if k in tables] + ["(a field without a name)"] * ("" in filled and "" in header.labels)).roles
    role_at = {header.labels[i]: role for i, role in header.roles.items()}
    nested: Dict[str, List[int]] = {}
    left_out = 0
    for n, flat, history in flats:
        by_name = {norm_label(k): v for k, v in flat.items()}
        if any(norm_label(str(by_name.get(norm_label(c), ""))) != norm_label(v) for c, v in opts.where):
            left_out += 1
            continue
        cells: List[Tuple[str, str, str]] = []
        srcs: List[Source] = []
        bad = ""
        for k, v in flat.items():
            role = role_at.get(k.strip(), "")
            if role and k not in tables:
                text, more = _as_text(role, v, norm_label(k) in named)
                if text is None:
                    bad = bad or k
                    continue
                cells.append((role, k, text))
                srcs.extend(more)
            elif k in tables and _holds_claims(k, v):
                nested.setdefault(k, []).append(n)
        c = build(reg.source, n, columns, cells, opts.order, opts.words, srcs, history)
        if bad:
            problem(reg, n, c.id, "%r is %s; expected text" % (visible(bad), _kind(flat[bad])),
                    "Write it as text, or as a list of checks that each have a date and a result.")
        elif not c.text:
            problem(reg, n, c.id, "this record has no claim")
        else:
            reg.claims.append(c)
            for said in history.unplaced:
                problem(reg, n, c.id, "a check has no date that can be read, so nobody can tell whether it is the latest: %s" % visible(clip(said, 80)),
                        "Write its date as YYYY-MM-DD.")
            for k, v in flat.items():
                role = "" if k in tables else role_at.get(k.strip(), "")
                if role in LOOKED_AT:
                    for inner, x in _leaves(v):
                        text = x if isinstance(x, str) else {True: "yes", False: "no"}[x] if isinstance(x, bool) else ""
                        if text:
                            reg.look(c, k, text, role, opts.words, (inner or k) + "?" * isinstance(x, bool))
    for k, at in nested.items():
        problem(reg, at[0], "", "%d record(s) hold a list %r with claims of its own, which was not read" % (len(at), visible(clip(k, 40))),
                "Give those claims records of their own, or name the list with --at KEY.")
    if left_out:
        reg.passed_over.append("%d record(s) left out by --where" % left_out)
    reg.texts += [x for _, flat, _ in flats for k, v in flat.items() if role_at.get(k.strip()) not in DATES for _, x in _leaves(v) if isinstance(x, str)]
    reg.texts += [" | ".join(str(x) for _, x in _leaves(part)) for v in beside.values() for part in (v if isinstance(v, list) else [v])]
    reg.elsewhere(beside.items(), opts.words)


def read_json(text: str, reg: Register, opts: ReadOptions) -> None:
    if reg.fmt == "json":
        records, beside = _records(_loads(text), opts, reg)
    else:                                                           # not splitlines(): a string may hold U+2028
        records, beside = [(n, _loads(raw, n)) for n, raw in enumerate(text.split("\n"), 1) if raw.strip()], {}
    _read_records(records, reg, opts, beside)
