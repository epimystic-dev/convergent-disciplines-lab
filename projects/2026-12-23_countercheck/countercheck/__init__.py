"""countercheck: does each claim say what would count against it, and did anyone look?"""

from __future__ import annotations

__version__ = "0.1.0"

from .findings import Finding, Severity, Verdict, exit_code, verdict_from
from .rules import ALL_RULES, Rule
from .register import ReadOptions, Register
from .scan import InputReport, Options, ScanResult, read, scan_paths, scan_register
from .text import InputError

__all__ = ["__version__", "Finding", "Severity", "Verdict", "exit_code", "verdict_from", "ALL_RULES", "Rule",
           "Options", "ScanResult", "InputReport", "scan_paths", "scan_register", "ReadOptions", "Register", "read",
           "InputError"]
