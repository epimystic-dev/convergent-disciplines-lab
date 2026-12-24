"""Console-safe text.

A commitment record may carry an organisation name or a cited source in a script that a
legacy console cannot encode. In terminal output this module shows every character outside
printable ASCII as `<U+XXXX>`: a report is always writable, look-alike letters stay visible,
and a line break in a record cannot add a line to the report. JSON output is ASCII-escaped by
the encoder instead.
"""

from __future__ import annotations


def visible(text: str) -> str:
    """Escape every character outside printable ASCII, line breaks included, as <U+XXXX>."""
    return "".join(ch if 32 <= ord(ch) < 127 else "<U+%04X>" % ord(ch) for ch in text)
