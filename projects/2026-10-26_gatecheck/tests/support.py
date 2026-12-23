"""Shared helpers for the gatecheck tests."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
from contextlib import redirect_stdout
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(PKG_DIR, "examples")

# The day the examples are judged on, so that no test depends on the real date.
AS_OF = date(2026, 12, 1)


def ok(name: str) -> str:
    return os.path.join(EXAMPLES, "conforming", name + ".json")


def bad(name: str) -> str:
    return os.path.join(EXAMPLES, "non_conforming", name + ".json")


def load(path: str) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def run_cli(*args: str, env_extra: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = PKG_DIR + os.pathsep + env.get("PYTHONPATH", "")
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, "-m", "gatecheck"] + list(args),
                          capture_output=True, env=env, timeout=60, cwd=PKG_DIR)


def run_main(*args: str) -> Tuple[int, str, str]:
    from gatecheck.cli import main
    out, err = io.StringIO(), io.StringIO()
    rc = main(list(args), stdout=out, stderr=err)
    return rc, out.getvalue(), err.getvalue()


def read_readme() -> str:
    with open(os.path.join(PKG_DIR, "README.md"), encoding="utf-8") as fh:
        return fh.read()


def run_readme_example() -> Dict[str, Any]:
    """Execute the README's library example as printed there and return its variables."""
    block = re.search(r"```python\n(.*?)```", read_readme(), re.S).group(1)
    names: Dict[str, Any] = {}
    with redirect_stdout(io.StringIO()):
        exec(block, names)
    return names


def codes(findings) -> List[str]:
    return [f.code for f in findings]
