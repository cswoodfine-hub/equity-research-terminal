"""News on Key insights: the company's own, newest first, a line each.

/companies/{ticker}/news holds everything that names the company: its releases and
filings, the FDA's feeds, and every daily pulse item that lists it among others. On a
company's page most pulse items were somebody else's story (Lilly's list on 2026-12-03
opened with Biogen's LNP deal, a Senate pricing story and Bachem's capital markets day)
and most of a foreign filer's 6-Ks are housekeeping (total voting rights, admission of
securities, director dealings). So a line is kept when it is the company's own release or
filing, an FDA item, or a pulse item whose headline names the company; housekeeping
filings go. Nothing is rewritten: the headline is the source's, cut to one line.
"""

from __future__ import annotations

import html
import re

SHOWN = 3
HEADLINE_CHARS = 70
OWN = ("press_ir", "press_page", "edgar_8k", "fda_press", "fda_drugs", "fda_safety")
TAGS = {"press_ir": "Release", "press_page": "Release", "edgar_8k": "Filing",
        "fda_press": "FDA", "fda_drugs": "FDA", "fda_safety": "FDA", "pulse": "Pulse"}
# A filing headline that says only that a routine notice was filed.
HOUSEKEEPING = re.compile(
    r"total voting rights|admission of further securities|director/pdmr|pdmr shareholding|"
    r"transaction in own shares|block listing|form 8\.3|holding\(s\) in company|"
    r"annual information update|publication of (a )?(prospectus|supplement)|"
    r"notification of major holdings|director declaration|statement re", re.I)
# A filing headline that is only its form and a generic item, saying nothing of what
# happened: "8-K: Other events", "6-K: FORM 6-K".
BARE_FILING = re.compile(
    r"^(8-K|6-K)(/A)?:\s*(form 6-k|other events|regulation fd disclosure|"
    r"financial statements and exhibits)(;\s*(other events|regulation fd disclosure|"
    r"financial statements and exhibits))*\s*$", re.I)
# A pulse headline is the company's story when it names the company near its start; one
# that reaches it late is somebody else's ("SABCS abstracts are live: J&J's ..., and
# Novartis ...").
NAMED_WITHIN = 60
# Words a company name carries that do not identify it.
GENERIC = {"inc", "plc", "co", "company", "corp", "corporation", "holdings", "group", "ltd",
           "limited", "ag", "sa", "nv", "se", "the", "and", "of", "therapeutics",
           "pharmaceuticals", "pharmaceutical", "pharma", "biosciences", "bioscience",
           "biotherapeutics", "biopharma", "biotech", "biologics", "medicines", "sciences",
           "laboratories", "international", "health", "healthcare", "eli", "class", "adr"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def names(ticker: str, name: str) -> list:
    """The words a headline names the company by: the ticker and the name's own words."""
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name or "")
             if len(w) > 2 and w.lower() not in GENERIC]
    return [ticker] + words if ticker else words


def _names_it(title: str, words: list) -> bool:
    return any(re.search(rf"(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])", title,
                         0 if w.isupper() else re.I) for w in words if w)


def relevant(payload, ticker: str, name: str = "") -> list:
    """The company's own lines, newest first, one of each headline."""
    words = names((ticker or "").upper(), name)
    seen, out = set(), []
    rows = sorted((r for r in ((payload or {}).get("news") or []) if isinstance(r, dict)),
                  key=lambda r: str(r.get("published_at") or ""), reverse=True)
    for r in rows:
        title = re.sub(r"\s+", " ", str(r.get("title") or "")).strip()
        source = str(r.get("source") or "")
        if not title or HOUSEKEEPING.search(title) or BARE_FILING.match(title):
            continue
        # Another company's news that says what this one's shares did is this one's too:
        # "AbbVie licenses a Phase 3 GLP-1 ...; Viking (VKTX) -21%".
        moved = ticker and re.search(rf"\({re.escape(ticker.upper())}\)[^;,.]{{0,12}}[-+\u2212]\d", title)
        if source not in OWN and not moved and not _names_it(title[:NAMED_WITHIN], words):
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({**r, "title": title})
    return out


def day(iso) -> str:
    text = str(iso or "")
    try:
        return f"{int(text[8:10])} {MONTHS[int(text[5:7]) - 1]}"
    except (ValueError, IndexError):
        return text[:10]


def short(title: str, limit: int = HEADLINE_CHARS) -> str:
    if len(title) <= limit:
        return title
    cut = title[:limit - 1]
    space = cut.rfind(" ")
    if space > limit * 2 // 3:
        cut = cut[:space]
    return cut.rstrip(" ,;:") + "…"


# One line a row: the day, the headline, the source. The What changed rows this block
# replaced are two columns (the day, the headline), so the news rows set their own.
CSS = ("<style>.feed.ki-news .fitem{grid-template-columns:56px minmax(0,1fr) auto;"
       "column-gap:12px}.feed.ki-news .fitem .why{display:none}"
       ".feed.ki-news .fitem .s{color:var(--muted);font-size:11px}</style>")


def html_rows(rows: list, shown: int = SHOWN) -> str:
    """The feed's own row markup: the day, the headline opening its source, the tag."""
    lines = []
    for r in rows[:shown]:
        url = str(r.get("url") or "").strip()
        tag = TAGS.get(str(r.get("source") or ""), "Source")
        inner = (f'<span class="d">{esc(day(r.get("published_at")))}</span>'
                 f'<span class="t">{esc(short(r["title"]))}</span>'
                 f'<span class="why"></span><span class="s">{esc(tag)}</span>')
        tip = f' title="{esc(r["title"])}"'
        if re.match(r"^https?://", url, re.I):
            lines.append(f'<a class="fitem link" href="{esc(url)}" target="_blank" '
                         f'rel="noopener noreferrer"{tip}>{inner}</a>')
        else:
            lines.append(f'<div class="fitem"{tip}>{inner}</div>')
    return CSS + '<div class="feed ki-changes ki-news">' + "".join(lines) + "</div>"


def basis(rows: list, shown: int = SHOWN) -> str:
    """"4 of 31 · releases, filings, FDA, the pulse where it names the company"."""
    return f"{min(shown, len(rows))} of {len(rows)}, newest first" if rows else ""
