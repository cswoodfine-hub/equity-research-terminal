"""The uses on a US label, one entry a use, in the label's own words.

A modern label numbers its uses and names each one ("1.2 Adjuvant Treatment of Melanoma"),
so those headings are the list: nothing is inferred and no disease is guessed from a word in
passing. A label with no numbered uses gives its indication as one entry with no name. Pure
text in, plain rows out; the words are cut to length and never rewritten.
"""

from __future__ import annotations

import functools
import re

WORDS = 900                    # the most of one use's own wording that is kept
TITLE = 230                    # longer than any heading on file: past it, it is not one

_MARK = re.compile(r"(?<![\w.(,])1\s?\.\s?(\d{1,2})\s+(?=von |[A-Z0-9\u2022\u201c\"])")
_AGAIN = re.compile(r"(?<![\w.])1\.?\s+INDICATIONS?\b", re.I)
_SEE = re.compile(r"\s*\[\s*see\b[^\]]*\]|\s*\(\s*see\b[^()]*(?:\([^()]*\)[^()]*)*\)", re.I)
_LIMITS = re.compile(r"\s*\blimitations?\s*(?:of|on)\s+use\b", re.I)
_NOT_A_USE = re.compile(r"^(?:important|limitations?|usage|general|indications?|(?:general|special) considerations)\b", re.I)
_OPENS = re.compile(r"\s(?=(?:The|These|Use|Prior|Long-term|Eradication|Because|To|For|In|As|An?|When|It|Adjunctive|Oral|Intravenous)\s[a-z])")
_NUMBERED = re.compile(r"\s*\(\s*1(?:\.\d+)?(?:\s*,\s*\d+(?:\.\d+)?)*\s*\)")
_HEAD = re.compile(r"^\s*(?:1\.?\s+)?INDICATIONS?\s+(?:AND|&)\s+USAGE\s*:?\s*", re.I)
_LEAD = re.compile(r"^(?![^.;:\u2022]{0,160}?\bin combination\b[^.;:\u2022]{0,160}?\bindicated\b)[^.;:\u2022]{0,200}?"
                   r"\b(?:is|are) (?:an? [^.;:\u2022]{3,160}?\s)?indicated\b[\s,:]*(?:for (?:the )?treatment of|for)?\s*(?:the\s+)?", re.I)
_HEADS_LEFT = re.compile(r"(?:\s*\b(?:INDICATIONS?\s+(?:AND|&)\s+USAGE|Uses?|INDICATIONS?)\s*)+$")
# The name a label calls the drug by, where it is not the one on file: "XELJANZ ... is indicated".
_CALLED = re.compile(r"\b([A-Z][A-Z0-9-]{3,})\b[\u00ae\u2122]?(?:\s*\([^)]{0,60}\)|,[^.;]{0,120}?,)?\s+(?:is|are) indicated\b")
_SMALL = {"of", "and", "in", "with", "to", "due", "the", "or", "for", "from", "after", "without", "on", "at", "by",
          "a", "an", "than", "who", "are", "not", "as", "using", "following"}


def _cut(text: str, most: int) -> str:
    """The text to its last whole sentence inside ``most``, or to a word where there is none."""
    if len(text) <= most:
        return text
    end = max(text.rfind(". ", 0, most), text.rfind("; ", 0, most))
    return text[:end + 1] if end > most / 2 else text[:most].rsplit(" ", 1)[0].rstrip(" ,;:") + "\u2026"


def _tidy(text: str) -> str:
    text = _NUMBERED.sub("", _SEE.sub("", text))
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s+", " ", text)).strip(" ,;")


def _sections(text: str) -> list:
    """The bodies of 1.1, 1.2 and on, the first run of them that counts up from one."""
    marks, want = [], 1
    for m in _MARK.finditer(text):
        n = int(m[1])
        if n == want:
            marks.append(m)
            want += 1
        elif n == 1 and want == 2:
            marks = [m]
    out = []
    for i, m in enumerate(marks):
        body = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        again = _AGAIN.search(body) or _MARK.search(body)
        out.append(body[:again.start()] if again else body)
    return out


def _sentence_at(body: str) -> int:
    """Where a sentence starts after a heading in capitals: "... (ALL) Adult patients with"."""
    words = list(re.finditer(r"\S+", body))
    for one, two in zip(words[1:], words[2:]):
        if one[0][:1].isupper() and one[0].isalpha() and two[0].isalpha() and two[0].islower() and two[0] not in _SMALL:
            return one.start()
    return 0


def _title(body: str, names: tuple) -> tuple:
    """(heading, wording). A heading runs until the drug is named or a sentence opens, and a
    section that is nothing but its heading is one."""
    ends = [m.start() for m in (re.search(r"\s*\u2022", body), _LIMITS.search(body), _OPENS.search(body)) if m]
    for n in names:
        m = re.search(rf"\s*(?<![\w-]){re.escape(n)}(?![\w-])", body, re.I)
        if m:
            ends.append(m.start())
    end = min(ends) if ends else _sentence_at(body) or (len(body) if len(body) <= TITLE else 0)
    title = re.sub(r"\s+(?:Patients|Adults) with$", "", re.sub(r"^1\.\d+\s+", "", body[:end]))
    return title.strip(" :.-\u2013"), body[end:].strip()


def _once_through(text: str) -> str:
    """One telling of an indication a label tells twice: "ACME is an X inhibitor indicated: To
    reduce the risk", when the text itself opened with that risk. The fuller one is kept."""
    plain = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())[:60]
    for m in re.finditer(r"\s[A-Z][\w\u00ae\u2122-]*(?:\s\([^)]{0,60}\)|,[^.;:\u2022]{0,80},)?\s(?:is|are)\b[^.;:\u2022]{0,160}?\bindicated\b(?:[\s:]*for\b(?: the)?(?: treatment of)?)?[\s,:\u2022]*", text):
        first, again = text[:m.start()], text[m.end():]
        if (len(plain(text)) == 60 and plain(again) == plain(text)
                or first.count("\u2022") == text.count("\u2022", m.start()) > 1):
            return first if len(first) >= 0.7 * len(again) else again
    return text


def _said_once(text: str) -> str:
    """The text without a sentence that only says again what one before it said, which is how a
    label's summary and its full section read when they are filed as one."""
    kept, seen = [], []
    for part in re.split(r"(?<=[.;])\s+(?=[A-Z\u2022])", text):
        words = set(re.findall(r"[a-z0-9]+", part.lower()))
        if any(len(old) > 3 and words and len(old & words) >= 0.85 * min(len(old), len(words)) for old in seen):
            continue
        kept.append(part)
        seen.append(words)
    return " ".join(kept)


@functools.lru_cache(maxsize=4096)
def uses(text: str, names: tuple) -> tuple:
    """(({"title", "words"}), ...) for a label's indications section. ``title`` is None where
    the label does not number its uses."""
    text = re.sub(r"\s*(?:\u25cf|(?<=[\s:])o(?=[A-Z][a-z]))\s*", " \u2022 ", re.sub(r"\s+", " ", text or "")).strip()
    if not text:
        return ()
    called = {n for whole in names if whole for n in (whole, *re.split(r"\s*[/,]\s*", whole), whole.split()[0])}
    called |= set(_CALLED.findall(text))
    names = tuple(sorted((n for n in called if len(n) > 3), key=len, reverse=True))
    out = []
    for body in _sections(text):
        title, words = _title(body, names)
        if _NOT_A_USE.match(title) or not title and _LIMITS.match(body):
            continue
        named = bool(title) and len(title) <= TITLE
        words = _cut(_tidy(_LIMITS.split(words if named else body)[0]), WORDS)
        out.append({"title": title if named else None, "words": words})
    if any(u["title"] for u in out):
        return tuple(out)
    text = _HEAD.sub("", text)
    # told again from the top: its first sentence, or enough of it that two uses which only
    # open alike are not taken for one
    opens = text[:min(text.find(". ") + 1 or 100, 100)]
    again = text.find(opens, len(opens)) if len(opens) > 40 else -1
    second = _AGAIN.search(text)
    ends = [x for x in (again if again > 0 else 0, second.start() if second else 0) if x]
    said = _HEADS_LEFT.sub("", _tidy(_LIMITS.split(text[:min(ends)] if ends else text)[0]))
    said = _said_once(_once_through(_LEAD.sub("", said, count=1)))
    return ({"title": None, "words": _cut(said[:1].upper() + said[1:], WORDS)},) if said else ()
