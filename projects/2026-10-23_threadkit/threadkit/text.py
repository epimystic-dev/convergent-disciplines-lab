"""Console-safe text.

The threads data carries terms from many traditions (Sanskrit and Pali in IAST, Chinese in
pinyin, Maori, German) with diacritics. A console on a legacy code page cannot encode them,
and echoing them raw would crash a report mid-write. For terminal output `fold` turns the
lab's own texts into plain ASCII ("sunyata" for the term with a palatal s and a long a), which
keeps the word readable; anything that does not fold is shown as <U+XXXX>. Values that come from
the input go through `visible` instead: nothing is folded away, and a line break in a record
cannot add a line to the report. JSON output is escaped by the encoder, and files are written as
UTF-8 with diacritics intact.
"""

from __future__ import annotations

import unicodedata


def fold(text: str) -> str:
    """Return printable ASCII: diacritics dropped, anything else made visible as <U+XXXX>."""
    out = []
    for ch in unicodedata.normalize("NFKD", text):
        cp = ord(ch)
        if 32 <= cp < 127 or ch in "\n\t":
            out.append(ch)
        elif unicodedata.combining(ch):
            continue
        else:
            out.append("<U+%04X>" % cp)
    return "".join(out)


def visible(text: str) -> str:
    """Escape every character outside printable ASCII, line breaks included, as <U+XXXX>."""
    return "".join(ch if 32 <= ord(ch) < 127 else "<U+%04X>" % ord(ch) for ch in text)
