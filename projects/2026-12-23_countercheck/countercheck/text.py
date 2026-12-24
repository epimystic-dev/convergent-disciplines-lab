"""Text helpers: decoding, label normalisation, word splitting and console-safe echo."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import FrozenSet, List, Tuple

MAX_BYTES = 5 * 1024 * 1024


class InputError(ValueError):
    """The input as a whole cannot be read. The message and the hint are shown to the user."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


def decode(data: bytes) -> str:
    """Bytes to text with LF line ends, or InputError. Nothing is guessed or replaced."""
    if len(data) > MAX_BYTES:
        raise InputError("the file is larger than %d bytes and was not read" % MAX_BYTES)
    if data.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        raise InputError("this is a spreadsheet or archive file; export the sheet as CSV first")
    if data.startswith(b"\xff\xfe\x00\x00") or data.startswith(b"\x00\x00\xfe\xff"):
        raise InputError("UTF-32 is not read; save the file as UTF-8")
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        codec, name = "utf-16", "UTF-16"
    else:
        codec, name = "utf-8-sig", "UTF-8"
    try:
        text = data.decode(codec)
    except UnicodeDecodeError as exc:
        raise InputError("not valid %s at byte %d; save the file as UTF-8" % (name, exc.start))
    if "\x00" in text:
        raise InputError("the text contains NUL characters; save the file as UTF-8")
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise InputError("the file is empty")
    return text


def visible(text: str) -> str:
    """Every character outside printable ASCII, line breaks included, as <U+XXXX>."""
    return "".join(ch if 32 <= ord(ch) < 127 else "<U+%04X>" % ord(ch) for ch in text)


#: characters that take up room without showing anything, although Unicode does not call them format characters
_BLANK = frozenset("\u034f\u115f\u1160\u2800\u3164\uffa0" + "".join(chr(n) for n in range(0xFE00, 0xFE10)))


def seen(text: str) -> str:
    """The text without characters that nobody can see (zero-width space, soft hyphen, byte-order mark ...)."""
    if text.isascii():
        return text
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf" and ch not in _BLANK)


def clip(text: str, limit: int = 90) -> str:
    """One line, shortened: for quoting a cell in a message."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit - 3].rstrip() + "..."


_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_NOT_WORD = re.compile(r"[^\w]+|_+")


@lru_cache(maxsize=1 << 17)       # the same names and claims come up again and again
def norm_label(text: str) -> str:
    """'Kill criteria?' -> 'kill criteria'; 'reviewDate' -> 'review date'."""
    s = _CAMEL.sub(" ", unicodedata.normalize("NFKC", seen(text)))
    return " ".join(_NOT_WORD.sub(" ", s).lower().split())


_TYPOGRAPHIC = str.maketrans(dict(zip("\u2018\u2019\u201c\u201d\u2010\u2011\u2012\u2013\u2014\u2212", "''\"\"------"),
                                  **{"\u2264": "<=", "\u2265": ">=", "\u2260": "!="}))
_THOUSANDS = re.compile(r"(?<![0-9.,])([1-9][0-9]{0,2})((?:,[0-9]{3})+)(?![0-9,])")


@lru_cache(maxsize=1 << 17)
def norm_text(text: str) -> str:
    """For comparing two wordings: case, spacing, emphasis marks, end punctuation, '%' for 'percent', '1,000' for
    '1000', the signs for 'at most' and 'at least', and the quotes and dashes that an editor sets by itself do not count."""
    s = unicodedata.normalize("NFKC", seen(text)).lower().translate(_TYPOGRAPHIC)
    s = " ".join(re.sub(r"[*_`]+", "", s).split()).replace(" %", "%").replace("%", " percent ").replace("per cent", "percent")
    s = _THOUSANDS.sub(lambda m: m.group(1) + m.group(2).replace(",", ""), re.sub(r"([<>]=?) ", r"\1", s))
    return " ".join(s.split()).rstrip(" .;:!,")


_WORD = re.compile(r"[^\W_]+")


def stem(word: str) -> str:
    w = word
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    for end in ("ing", "ed"):
        if len(w) > len(end) + 3 and w.endswith(end):
            w = w[:-len(end)]
            break
    return w[:-1] if len(w) > 3 and w.endswith("e") else w


def words(text: str) -> List[str]:
    return _WORD.findall(unicodedata.normalize("NFKC", text).lower())


def stems(text: str) -> FrozenSet[str]:
    return frozenset(stem(w) for w in words(text))


def split_items(text: str) -> List[str]:
    """Split a cell that lists several things: on semicolons, line breaks and <br>."""
    parts = re.split(r";|\n|<br\s*/?>", text)
    return [p.strip() for p in parts if p.strip()]


def split_lead(text: str) -> Tuple[str, str]:
    """'Failed: 0.4 points' -> ('Failed', '0.4 points'). The lead ends at the first separator."""
    m = re.search(r"[:;,.(\n]|\s-{1,2}\s|\s?[\u2013\u2014]\s?", text)
    if not m:
        return text.strip(), ""
    rest = text[m.end():].strip()
    return text[:m.start()].strip(), rest[:-1].strip() if m.group(0) == "(" and rest.endswith(")") else rest
