"""The success label: was the primary endpoint met?

Fixed 7 December 2026 (research/edge/PREREGISTRATION.md, "The success label"). Read from
the result sentence the reader stored verbatim. Every earlier score used the reader's
positive or negative sign, which counts "positive topline results" on a secondary or
safety endpoint as a win; this label counts only a stated primary endpoint.

    label(quote, endpoint, sign) -> "met" | "missed" | "unclear" | "conflict"
"""

from __future__ import annotations

import re

_PRIMARY = re.compile(r"\b(co-?|dual[- ]|both )?primar(y|ies)\b", re.I)

# Rule 1: a primary endpoint not met. Checked first.
_MISSED = re.compile(
    r"did not (meet|achieve|reach|show)|failed to (meet|achieve|reach|show)|"
    r"\bnot met\b|\bmissed\b|not (statistically )?significant|"
    r"no (statistically )?significant|did not demonstrate|failed to demonstrate|"
    r"\bneither\b|unable to meet|unlikely to meet|futility|non-statistically significant",
    re.I)

# Rule 2: a primary endpoint met, or a significant result on it.
_MET = re.compile(
    r"\b(met|meets|achieved|achieves|achieving|hit|reached)\b|"
    r"statistically significant|highly significant|\bp\s*[<=≤]\s*0?\.0\d|"
    r"superior|demonstrated (a )?(significant|superiority)",
    re.I)

_SENTENCE = re.compile(r"(?<=\.)\s+(?=[A-Z])")


def _sentences(text: str) -> list:
    return [s for s in _SENTENCE.split(text or "") if s.strip()]


def label(quote: str | None, endpoint: str | None = None, sign: str | None = None) -> str:
    """The primary-endpoint label of one readout.

    A sentence counts only where it names the primary endpoint (or the endpoint field,
    which the reader fills with the primary endpoint where it found one, is non-empty and
    the sentence speaks of it). Missed wins over met within a sentence."""
    text = (quote or "").strip()
    found = None
    for sentence in _sentences(text):
        about_primary = bool(_PRIMARY.search(sentence))
        if not about_primary and endpoint:
            words = [w for w in re.findall(r"[a-z]{5,}", endpoint.lower())][:3]
            about_primary = bool(words) and all(w in sentence.lower() for w in words[:2])
        if not about_primary:
            continue
        if _MISSED.search(sentence):
            found = "missed"
            break
        if _MET.search(sentence):
            found = found or "met"
    if found is None:
        return "unclear"
    if sign == "negative" and found == "met":
        return "conflict"
    if sign == "positive" and found == "missed":
        return "conflict"
    return found


def binary(value: str) -> int | None:
    """1 for met, 0 for missed, None for anything the primary analysis leaves out."""
    return {"met": 1, "missed": 0}.get(value)
