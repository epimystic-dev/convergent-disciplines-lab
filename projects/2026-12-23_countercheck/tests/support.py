"""Shared helpers for the countercheck tests. Nothing here writes inside the checkout."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from typing import Any, Dict, List, Optional, Tuple, Union

sys.dont_write_bytecode = True

PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(PKG_DIR, "examples")
TODAY = date(2026, 12, 23)
AT = ("--today", "2026-12-23")
ALL_IDS = ["CTR-%03d" % n for n in range(1, 16)]      # written out on purpose, not taken from the code
SEVERITIES = {"CTR-002": "INFO", "CTR-006": "INFO", "CTR-009": "HIGH", "CTR-012": "HIGH", "CTR-013": "HIGH"}      # all others: MEDIUM

#: a register with one claim and nothing wrong, in each format
CSV = "ID,Claim,Falsifier,Due,Status\nA1,Texts help,8 percent are missed,2027-01-31,open\n"
MD = ("| ID | Claim | Falsifier | Due | Status |\n|---|---|---|---|---|\n"
      "| A1 | Texts help | 8 percent are missed | 2027-01-31 | open |\n")
RECORD = {"id": "A1", "claim": "Texts help", "falsifier": "8 percent are missed", "due": "2027-01-31",
          "status": "open"}


def row(**changes: Any) -> Dict[str, Any]:
    """A claim with nothing wrong. An underscore in a keyword stands for a space in the column name."""
    r = {"id": "A1", "claim": "Reminder texts cut missed appointments",
         "against": "missed appointments stay at 8 percent or more", "due": "2027-01-31",
         "status": "open", "result": "", "decision": "", "notes": ""}
    r.update({k.replace("_", " "): v for k, v in changes.items()})
    return r


def without(r: Dict[str, Any], *names: str) -> Dict[str, Any]:
    return {k: v for k, v in r.items() if k not in names}


def register(rows: Any, **reading: Any) -> Any:
    from countercheck import ReadOptions, read
    return read(json.dumps(rows), "json", "new.json", ReadOptions(**reading))


def scan(rows: List[Dict[str, Any]], old: Optional[List[Dict[str, Any]]] = None, today: Optional[date] = TODAY,
         **reading: Any) -> Tuple[List[Any], Any]:
    from countercheck import Options, ReadOptions, read, scan_register
    opts = ReadOptions(**reading)
    new_reg = read(json.dumps(rows), "json", "new.json", opts)
    old_reg = read(json.dumps(old), "json", "old.json", opts, earlier=True) if old else None
    return scan_register(new_reg, Options(today=today, reading=opts), old_reg)


def codes(rows: List[Dict[str, Any]], **kw: Any) -> List[str]:
    """The distinct rule ids found, sorted."""
    return sorted({f.rule_id for f in scan(rows, **kw)[0]})


def run_main(*args: str) -> Tuple[int, str, str]:
    """The command in this process: exit code, stdout, stderr."""
    from countercheck.cli import main
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err                  # argparse writes here
    try:
        rc = main(list(args), stdout=out, stderr=err)
    except SystemExit as exc:                          # argparse
        rc = exc.code if isinstance(exc.code, int) else 0 if exc.code is None else 1
    finally:
        sys.stdout, sys.stderr = old
    return rc, out.getvalue(), err.getvalue()


def run_cli(*args: str, cwd: str = PKG_DIR, **env_extra: str) -> "subprocess.CompletedProcess[bytes]":
    """The command as a user starts it, through `python -m countercheck`."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **env_extra)
    env["PYTHONPATH"] = PKG_DIR
    return subprocess.run([sys.executable, "-m", "countercheck"] + list(args), capture_output=True, env=env,
                          timeout=120, cwd=cwd)


class Files(unittest.TestCase):
    """A test case with a temporary folder."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name

    def write(self, name: str, data: Union[str, bytes, list, dict]) -> str:
        path = os.path.join(self.dir, name)
        if isinstance(data, (list, dict)):
            data = json.dumps(data)
        with open(path, "wb") as fh:
            fh.write(data.encode("utf-8") if isinstance(data, str) else data)
        return path

    def run_on(self, name: str, data: Union[str, bytes, list, dict], *args: str) -> Tuple[int, str, str]:
        """Scan one file as of 2026-12-23, or as of the day in `args`."""
        return run_main("scan", self.write(name, data), *(args if "--today" in args else AT + args))

    def report(self, name: str, data: Union[str, bytes, list, dict], *args: str) -> Dict[str, Any]:
        """The same, as the parsed JSON report."""
        return json.loads(self.run_on(name, data, "--json", *args)[1])

    def assert_not_read(self, result: Tuple[int, str, str], msg: Any = None) -> None:
        """Exit code 2, the verdict unknown, CTR-000 in the report, a word on stderr, no traceback."""
        rc, out, err = result
        self.assertEqual(rc, 2, (msg, out, err))
        self.assertIn("CTR-000", out, msg)
        self.assertIn("verdict: unknown", out, msg)
        self.assertNotEqual(err.strip(), "", msg)
        self.assertNotIn("Traceback", err, msg)
