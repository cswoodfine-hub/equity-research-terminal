"""Whether a document states what a reader quoted from it, and names the drug it named.

Every model read is kept only where its quote is in the document. That guard is right and
its test was too literal. Measured on the model's own stored replies from 2026-12-10 to
2026-12-30 (docs/changes/claude-project-thread-5wsxom.md), it threw away correct readings:

- Cabaletta's clinical hold of 2026-12-23. The reader named "rese-cel (resecabtagene
  autoleucel)", the filing says 'resecabtagene autoleucel ("rese-cel")', and the one string
  is not in the other.
- The FDA's approval of Glemway on 2026-12-17. The page would not open, so the document
  was an error notice; the headline said it and the headline was not looked at.
- The acceptance of islatravir/lenacapavir on 2026-12-14, twice. The release writes
  "islatravir 2 mg/lenacapavir 300 mg".
- The sizer's step for Saphnelo's lupus win on 2026-12-22, for spaces in a cited phrase.

What is compared here is the words and the figures, in order. Case, accents, punctuation,
spacing, trade marks and character codes are not. Nothing else is given up: a figure must be
the same figure, a word left out or put in ("not") is a different sentence, and a quote with
an ellipsis must have every part in the document, in order.
"""
from __future__ import annotations

import html
import re
import unicodedata

# A figure keeps its decimal point, so 0.867 is not 867 and 1.0 is not 1; a thousands
# comma goes, so 1,304 is 1304.
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_WORD = re.compile(r"\d+(?:\.\d+)+(?![a-z])|[a-z0-9]+")
_MARKS = re.compile("[\u00ae\u2122\u2120\u00a9]|\\((?:r|tm|sm)\\)", re.I)
_HIDDEN = re.compile("[\u00ad\u200b-\u200f\u2060\ufeff]")
_ELLIPSIS = re.compile(r"\s*(?:\[\s*(?:\.\.\.|\u2026)\s*\]|\.\.\.|\u2026)\s*")
# What joins two names in the way a reader writes a drug down.
_JOINS = re.compile(r"\s*(?:[()\[\];,/+]|\bplus\b|\band\b|\bor\b|\bwith\b|\bin combination\b)\s*",
                    re.I)
_FILLER = {"the", "a", "an", "drug", "injection", "tablets", "tablet", "capsules", "oral",
           "formerly", "known", "as", "also", "called", "mg", "ml", "mcg", "once", "daily",
           "weekly"}
# Quotes shorter than this say too little to be evidence.
MIN_QUOTE = 25


def words(text: str | None) -> list:
    """The words and figures of ``text`` in order, as they are compared."""
    text = html.unescape(html.unescape(str(text or "")))
    text = _MARKS.sub(" ", _HIDDEN.sub("", text))
    text = "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()
    return _WORD.findall(_THOUSANDS.sub("", text))


def _joined(text: str | None) -> str:
    return " " + " ".join(words(text)) + " "


def states(document: str | None, quote: str | None, least: int = MIN_QUOTE) -> bool:
    """Whether every word and figure of ``quote`` is in ``document``, in order and
    together. ``least`` is the shortest quote taken, in characters of its words."""
    hay, at = _joined(document), 0
    if len(_joined(quote).strip()) < least:
        return False
    for part in _ELLIPSIS.split(quote or ""):
        want = _joined(part)
        if not want.strip():
            continue
        found = hay.find(want, at)
        if found < 0:
            return False
        at = found + len(want) - 1
    return True


def names_of(drug: str | None) -> list:
    """The separate names in the way a reader wrote a drug: 'rese-cel (resecabtagene
    autoleucel)' is two, 'islatravir/lenacapavir (ISL/LEN)' four."""
    out = []
    for piece in _JOINS.split(drug or ""):
        kept = [w for w in words(piece) if w not in _FILLER]
        if kept and len("".join(kept)) >= 3 and kept not in out:
            out.append(kept)
    return out


def names(document: str | None, drug: str | None) -> bool:
    """Whether ``document`` names ``drug``: the string as the reader wrote it, or every
    name in it on its own, whatever order and brackets the document puts them in. One name
    of several missing is no match, since a reader that adds a drug has misread."""
    hay = _joined(document)
    whole = _joined(drug)
    if not whole.strip():
        return False
    if whole in hay:
        return True
    pieces = names_of(drug)
    return bool(pieces) and all(" " + " ".join(p) + " " in hay for p in pieces)


# What a page says when it is not the release. The text proxy hands the notice back as if
# it were the page, so the reader was shown "403: Forbidden" and asked for a decision.
_NOT_THE_PAGE = re.compile(
    r"target url returned error \d{3}|the request could not be satisfied|page not found"
    r"|access (?:to this page has been )?denied|just a moment\.\.\.|enable javascript and cookies"
    r"|verify(?:ing)? (?:that )?you are (?:a )?human", re.I)
SHORT_PAGE = 1500


def unreadable(document: str | None) -> bool:
    """Whether what came back is an error notice, not the document. Only a short page or
    one whose first words say so: a release may mention any of these in passing."""
    text = str(document or "")
    if not text.strip():
        return True
    if len(text) <= SHORT_PAGE:
        return bool(_NOT_THE_PAGE.search(text))
    return bool(_NOT_THE_PAGE.search(text[:300]))
