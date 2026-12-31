"""Design system: palette, type, chart theme, and number formatting.

The palette is the token set in ``components/tokens.py`` (mirrored in
``assets/tokens.css``): six values plus the phase ramp, nothing else. Ground and
panel build every piece of chrome; hue is spent only on encoded meaning: direction,
modality, materiality, and the phase ramp. Colour is never the only signal; every
coloured mark also carries a label, glyph, or position.

Type has three roles, bundled locally in ``assets/fonts`` and inlined as
``@font-face`` so nothing loads from a CDN. Structure and UI take Archivo (Archivo
Narrow for dense table headers); figures, tickers and dates take IBM Plex Mono with
tabular numerals; the written note alone takes Newsreader, so analyst prose reads as
research rather than as chrome.
"""

from __future__ import annotations

import base64
import math
from dataclasses import dataclass
from pathlib import Path

from components import tokens as TK

_ASSETS = Path(__file__).resolve().parent / "assets"


@dataclass(frozen=True)
class Palette:
    """One set of colour roles. Legacy field names kept so every module shifts
    palette in one move: ink is the text token, data is the up token, oxblood the
    down token, stale the muted token, raised the panel token."""

    name: str
    ground: str          # the absence of signal
    ink: str             # text, rules, axes
    data: str            # a plotted series and the positive direction
    orange_book: str     # small-molecule modality
    purple_book: str     # biologic modality
    oxblood: str         # negative direction and high severity, single pole
    stale: str           # secondary text, past-TTL values
    rule: str            # hairline
    rule_strong: str     # structural hairline
    raised: str          # raised surface
    flag: str            # material change, needs review, uncurated
    phase_tints: tuple   # continuous heatmap stops, ground toward data

    @property
    def modality(self) -> dict:
        return {"small molecule": self.orange_book, "biologic": self.purple_book}

    @property
    def severity(self) -> dict:
        return {"high": self.oxblood, "medium": self.ink, "low": self.stale}

    @property
    def muted(self) -> str:
        """Body text one step down from ink. Captions and secondary labels."""
        return self.stale if self.name == "dark" else "#5A564E"


# Retained for the ramp tests and as the record of the pre-terminal palette. The
# running app always uses DARK, which is the token set.
LIGHT = Palette(
    name="light", ground="#F2EFE9", ink="#1C1B19", data="#116765",
    orange_book="#B04E0C", purple_book="#5B4B8A", oxblood="#8C2F39", stale="#6E6A61",
    rule="#DCD7CC", rule_strong="#B9B3A6", raised="#EDE9E1", flag="#9A7B2F",
    phase_tints=("#DCE8E7", "#A9CFCD", "#6FAFAC", "#37827F", "#116765"),
)

DARK = Palette(
    name="dark", ground=TK.GROUND, ink=TK.TEXT, data=TK.UP,
    orange_book=TK.ORANGE_BOOK, purple_book=TK.PURPLE_BOOK, oxblood=TK.DOWN,
    stale=TK.MUTED, rule=TK.RULE, rule_strong=TK.RULE_STRONG, raised=TK.PANEL,
    flag=TK.FLAG,
    # Continuous stops for density heatmaps, ground toward the data colour.
    phase_tints=("#122122", "#1C3A36", "#2A5A4E", "#3B7A64", TK.UP),
)

P = DARK

# --- Type roles -----------------------------------------------------------
DISPLAY = TK.FONT_PROSE      # the note prose only
BODY = TK.FONT_UI            # structure and UI
NARROW = TK.FONT_UI_NARROW   # dense table headers
MONO = TK.FONT_MONO          # figures, tickers, dates, identifiers

# family name -> filename stem prefix in assets/fonts
_FONT_FILES = (
    ("Archivo", 400, "archivo-latin-400-normal.woff2"),
    ("Archivo", 500, "archivo-latin-500-normal.woff2"),
    ("Archivo", 600, "archivo-latin-600-normal.woff2"),
    ("Archivo", 700, "archivo-latin-700-normal.woff2"),
    ("Archivo Narrow", 600, "archivo-narrow-latin-600-normal.woff2"),
    ("IBM Plex Mono", 400, "ibm-plex-mono-latin-400-normal.woff2"),
    ("IBM Plex Mono", 500, "ibm-plex-mono-latin-500-normal.woff2"),
    ("IBM Plex Mono", 600, "ibm-plex-mono-latin-600-normal.woff2"),
    ("Newsreader", 400, "newsreader-latin-400-normal.woff2"),
    ("Newsreader", 500, "newsreader-latin-500-normal.woff2"),
)


def _font_faces() -> str:
    """Bundled fonts as inline @font-face rules. Base64 keeps them one file with the
    stylesheet, which sidesteps static-file serving entirely; a missing file falls
    back to the system stack rather than erroring."""
    faces = []
    for family, weight, filename in _FONT_FILES:
        path = _ASSETS / "fonts" / filename
        if not path.exists():
            continue
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        faces.append(
            f"@font-face {{ font-family: '{family}'; font-weight: {weight}; "
            f"font-style: normal; font-display: swap; "
            f"src: url(data:font/woff2;base64,{data}) format('woff2'); }}")
    return "\n".join(faces)


_FONT_FACE_CSS = _font_faces()
_TOKENS_CSS = (_ASSETS / "tokens.css").read_text()
# The shared primitives of the research tabs (.u- classes and the derived colour roles).
# Injected after the tokens it reads; the Comps valuation component receives the same
# text as its shared_css arg, so both surfaces draw from one file. Read when this module
# loads: a running app picks up an edit to the sheet only once a .py file changes too.
_RESEARCH_CSS = (_ASSETS / "research.css").read_text()
# The redesigned Universe tab's own rules (.uv-), read the same way and injected after the
# research primitives it builds on; its click component receives the same text.
_UNIVERSE_CSS = (_ASSETS / "universe.css").read_text()
# The stylesheets are read once, on import. Bumped when one changes, so a running server
# reloads this module and serves the new text (streamlit_app.py).
REVISION = 5
# The redesigned Catalysts tab's own rules (.cx-), read and injected the same way; its click
# component receives the same text.
_CATALYSTS_CSS = (_ASSETS / "catalysts.css").read_text()
# The drug card of Comps > Indications (.dc-) and the scorecard's click affordances, read
# and injected the same way.
_DRUGCARD_CSS = (_ASSETS / "drugcard.css").read_text()
# The top bar (.tb-) and the tab strip it carries.
_TOPBAR_CSS = (_ASSETS / "topbar.css").read_text()
_FIXEDPAGE_CSS = (_ASSETS / "fixedpage.css").read_text()
# The Holdings tab around its frame.
_HOLDINGS_CSS = (_ASSETS / "holdings.css").read_text()


# The ring's key rows each light their own wedge: one pair of rules a row, for as many
# areas as a company's pipeline spans (the registry's twelve and a few spare).
_APIE_KEY_HOVER = "\n".join(
    f'.apie:has(.kr[data-i="{i}"]:hover) .s[data-i="{i}"] path {{ opacity: 1; }}\n'
    f'.apie:has(.kr[data-i="{i}"]:hover) .s[data-i="{i}"] .ct {{ opacity: 1; }}'
    for i in range(16))


def css() -> str:
    """Scoped stylesheet: tokens, fonts, shell, and every component class."""
    tokens_root = _TOKENS_CSS.replace("/* Design tokens. Mirrored in "
                                      "components/tokens.py; a test keeps the two in "
                                      "step.\n   No colour or spacing value may be "
                                      "hardcoded outside these two files. */\n", "")
    return f"""
<style>
{_FONT_FACE_CSS}
{tokens_root}
{_RESEARCH_CSS}
{_UNIVERSE_CSS}
{_CATALYSTS_CSS}
{_DRUGCARD_CSS}
{_TOPBAR_CSS}
{_HOLDINGS_CSS}

/* Legacy variable names, aliased onto the tokens so existing rules keep reading. */
:root {{
  --ink: var(--text); --stale: var(--muted);
  --oxblood: var(--down); --data: var(--up);
}}

html, body, [class*="css"], .stApp {{
  background: var(--ground);
  color: var(--text);
  font-family: var(--font-ui);
  /* Base size, and the rem root: headings and the large figures are in rem, so they
     scale with this; a modest bump lifts the whole UI's legibility at once. */
  font-size: 14px;
  -webkit-font-smoothing: antialiased;
}}
/* Streamlit sets its own face on every markdown container, by a generated class, so the
   face above stops one level down and any class that sets no family of its own drew in
   Streamlit's Source Sans: section labels, tab labels, tile keys, bylines. The
   [class*="css"] selector above was the hook into those containers and matches nothing
   since Streamlit renamed its classes. Scoped under .stApp so it outranks the generated
   class whatever order the two stylesheets load in. Family only: a container inside a
   panel must keep the panel's ground, and its size is its own.
   A card opens outside .stApp, at the foot of the body, so it is named as well: without
   it every card over the page was still set in Streamlit's face. */
.stApp [data-testid="stMarkdownContainer"],
[data-testid="stDialog"] [data-testid="stMarkdownContainer"] {{ font-family: var(--font-ui); }}

/* Every figure holds its column when values change on refresh. */
.stApp, table, td, th, .stMetric, [data-testid="stMetricValue"], .num, .mono {{
  font-variant-numeric: tabular-nums;
  font-feature-settings: "tnum" 1, "lnum" 1;
}}

/* Streamlit's header takes no height: its two controls (the sidebar's >> and the menu)
   float in the top corners, the Deploy button goes, and the top bar starts at the top of
   the page with room left at each end for those controls. */
header[data-testid="stHeader"] {{
  background: transparent !important; height: 0 !important; min-height: 0 !important;
  overflow: visible; pointer-events: none;
}}
header[data-testid="stHeader"] * {{ pointer-events: auto; }}
[data-testid="stAppDeployButton"] {{ display: none !important; }}
/* Density: an instrument, not a landing page. 8px base scale. */
[data-testid="stMainBlockContainer"], .block-container {{
  padding: 0 16px 0.6rem !important; max-width: 100% !important;
}}
/* The stylesheet's own block at the top of the page draws nothing but still took a gap
   above the top bar; a <style> applies whatever its container's display. */
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"]:first-child:has(style) {{ display: none; }}
[data-testid="stVerticalBlock"] {{ gap: 8px; }}
[data-testid="stHorizontalBlock"] {{ gap: 16px; }}

h1, h2, h3, h4, h5 {{
  font-family: var(--font-ui); font-weight: 600; letter-spacing: -0.01em;
  color: var(--text); margin: 0 0 0.15rem;
}}
h1 {{ font-size: 1.15rem; }}
h2 {{ font-size: 1.0rem; }}
h3 {{ font-size: 0.9rem; }}

/* Inputs are square everywhere: radius 0 is the terminal's whole border language.
   Styled globally because a markdown-injected wrapper div is closed by the
   sanitiser before the widget mounts, so scoped wrappers never contain them. */
[data-baseweb="select"] > div {{
  border-radius: var(--radius) !important; border-color: var(--rule-strong);
  background: var(--panel);
  min-height: 30px; font-weight: 700; font-size: 13px;
  font-family: var(--font-mono);
}}
[data-baseweb="popover"] [data-baseweb="menu"] {{ border-radius: var(--radius); }}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input,
[data-testid="stDateInput"] input {{
  border-radius: var(--radius) !important; border-color: var(--rule);
  background: var(--panel); color: var(--text);
  font-family: var(--font-mono); font-size: 12px; min-height: 30px;
}}
[data-testid="stTextInput"] > div, [data-testid="stDateInput"] > div {{
  border-radius: var(--radius) !important; background: var(--panel);
}}
[data-testid="stTextInput"] input:focus {{ border-color: var(--muted); }}

/* Section rule: a hairline and a caps label, never a card. */
.sec {{
  display: flex; align-items: baseline; justify-content: flex-start;
  border-bottom: 1px solid var(--rule-strong);
  padding: 0 0 0.2rem; margin: 0;
}}
/* A label sits close to what it labels and far from what came before, so the air between
   sections is what separates them. The old spacing had the two nearly equal, which cost a
   screen's worth of height and read as a list of loose blocks rather than sections. */
[data-testid="stElementContainer"]:has(.sec) {{ margin-top: 0.9rem; }}
[data-testid="stElementContainer"]:has(.sec) + [data-testid="stElementContainer"] {{
  margin-top: 0.55rem;
}}
.sec-label {{
  font-size: 12.5px; font-weight: 700; letter-spacing: 0.055em;
  text-transform: uppercase; color: var(--text);
  flex: 0 0 auto;                 /* the label keeps its width; the count gives way */
}}
/* Wraps rather than overlapping. At half the page width a long count ran under its own
   label, and "MAP16 sized by revenue" is two facts printed on top of each other. */
.sec-count {{ font-size: 11px; color: var(--muted); font-family: var(--font-mono);
             text-align: right; min-width: 0; margin-left: auto; }}
/* The period a section's figures are measured over, said loudly enough that two
   sections on different bases cannot be read as one. A quarter's revenue sitting above
   a year's free cash flow is the case: same tiles, same weight, and the only thing
   between them was muted text at the far right of the rule. */
.sec-basis {{
  font-family: var(--font-mono); font-size: 9.5px; font-weight: 600;
  letter-spacing: 0.08em; text-transform: uppercase; white-space: nowrap;
  color: var(--text); border: 1px solid var(--rule-strong);
  border-radius: var(--radius-small); padding: 1px 6px;
  margin-left: 0.6rem; flex: 0 0 auto; position: relative; top: -1px;
}}

/* Identity strip (legacy, used by error paths before the top bar mounts). */
.ident {{ display: flex; align-items: baseline; gap: 0.55rem; flex-wrap: wrap; }}
.ident .tk {{ font-size: 1.25rem; font-weight: 700; letter-spacing: -0.02em; }}
.ident .nm {{ font-size: 0.95rem; }}
.ident .meta {{ font-size: 11px; color: var(--muted); }}

/* A byline folded to one line. The Universe tab has to fit a screen and its notes are
   long, so they collapse rather than going away. */
/* Closed, the note is a one-line label, but it sat in a full element slot with the 8px
   block gap above and below, so a line that says nothing cost thirty pixels of the page.
   The slot is pulled in to the height of the label itself and gives the space back when
   the note is opened. */
.note-d {{ margin: 0; }}
[data-testid="stElementContainer"]:has(.note-d) {{ margin: -4px 0 -7px; }}
[data-testid="stElementContainer"]:has(.note-d[open]) {{ margin: -4px 0 0.2rem; }}
.note-d > summary {{ list-style: none; cursor: pointer; display: inline-block;
                    font-size: 9.5px; letter-spacing: 0.07em; text-transform: uppercase;
                    color: var(--rule-strong); padding: 0; line-height: 1.3; }}
.note-d > summary::-webkit-details-marker {{ display: none; }}
.note-d > summary:hover, .note-d[open] > summary {{ color: var(--muted); }}
.note-d .byline {{ margin-top: 0.2rem; }}

/* Headlines and the forward view. Two questions, what happened and what is coming, and
   one form for both so a reader learns the box once. Each carries its kind as a single
   accent colour set here and used by the rail, the chip and the open state, so a kind
   cannot be one colour in one place and another somewhere else.

   No caption under either block: with the chip naming the kind, the ticker leading the
   line and the date on the right, a paragraph explaining the layout was explaining
   something the layout already said. */
/* The column count comes from the number of boxes, set as --lead-cols on the container,
   not from auto-fill. auto-fill packs each row to the width and leaves the remainder
   alone on the last one, so six headlines in a five-column width came out five and a
   stray. Counting them instead puts the same number in every row.

   stretch, not start: boxes in a row share a height, so the row ends on one baseline
   rather than a ragged edge set by whichever headline ran longest. */
.leads {{ display: grid;
         grid-template-columns: repeat(var(--lead-cols, 3), minmax(0, 1fr));
         gap: 8px; align-items: stretch; margin: 0.2rem 0 0.4rem; }}
/* Equal heights are for the closed row. Once a box is open its neighbours have no
   reason to grow with it, and stretching them left five empty panels beside the one
   being read. An open box also takes two cells: at one column its terms table had a
   136px label column in a 248px box and the values came out a word per line. */
.leads:has(.lead[open]) {{ align-items: start; }}
.lead[open] {{ grid-column: span 2; }}
.lead {{
  --accent: var(--rule-strong);
  background: var(--panel);
  border: 1px solid var(--rule); border-left: 2px solid var(--accent);
  transition: border-color 120ms linear, transform 120ms ease-out;
}}
.lead:hover {{ border-color: var(--rule-strong); border-left-color: var(--accent);
              transform: translateY(-1px); }}
.lead[open] {{ border-color: var(--rule-strong); }}
.lead-deal {{ --accent: var(--up); }}
.lead-approval {{ --accent: var(--phase-approved); }}
.lead-regulatory {{ --accent: var(--flag); }}
/* A panel vote and a PDUFA sit in the same forward list, so they cannot share the amber
   the phase ramp gives a filed application. */
.lead-panel {{ --accent: var(--orange-book); }}
.lead-filing {{ --accent: var(--muted); }}
.lead-PDUFA {{ --accent: var(--phase-filed); }}
.lead-data_readout {{ --accent: var(--phase-3); }}
.lead-leadership {{ --accent: var(--purple-book); }}
.lead-trial_stopped {{ --accent: var(--down); }}
/* Key insights carries signed readouts, where the endpoint was either met or missed.
   Those are the two most different items on the page and cannot share the green the
   phase ramp gives them both. */
.lead-readout_hit {{ --accent: var(--up); }}
.lead-readout_miss {{ --accent: var(--down); }}
/* A deal the press reports is being discussed, which nobody has announced. The flag
   token, which everywhere else in this app means uncurated or needs review, because
   that is exactly what an unannounced report is. */
.lead-reported {{ --accent: var(--flag); }}
.lead-catalyst {{ --accent: var(--phase-filed); }}
.lead-loe {{ --accent: var(--orange-book); }}

/* Two rows: what kind of thing this is and when, then the sentence across the full box.
   On one row the chip and the date took their width first and the headline took what was
   left, so a wide chip like "label expansion" squeezed the sentence to a word per line
   and that box ran three lines deeper than the ones beside it. */
.lead > summary {{
  display: grid; grid-template-columns: 10px 1fr auto;
  grid-template-areas: "chev chip date" ".    head head";
  /* The column gap is tight because the chip and the date share this row inside a box a
     sixth of the page wide, and every pixel between them is one the chip cannot have. */
  gap: 0.22rem 0.4rem;
  align-items: start; padding: 0.35rem 0.6rem; cursor: pointer; list-style: none;
}}
.lead > summary::-webkit-details-marker {{ display: none; }}
/* The disclosure affordance, drawn rather than a glyph so it sits on the baseline and
   turns with the box. Without a caption the box has to say it opens. */
.lead-chev {{
  grid-area: chev;
  width: 5px; height: 5px; margin-top: 3px;
  border-right: 1.5px solid var(--muted); border-bottom: 1.5px solid var(--muted);
  transform: rotate(-45deg); transition: transform 140ms ease-out, border-color 120ms;
}}
.lead[open] .lead-chev {{ transform: rotate(45deg); border-color: var(--accent); }}
.lead:hover .lead-chev {{ border-color: var(--accent); }}
/* The figure as a chip in the kind's colour: it is a label, not a measurement, and
   reading it as running text made "label expansion" look like the start of a sentence. */
.lead-f {{
  font-family: var(--font-mono); font-size: 9.5px; font-weight: 600;
  letter-spacing: 0.04em; text-transform: uppercase; white-space: nowrap;
  color: var(--accent); border: 1px solid var(--accent);
  border-radius: var(--radius-small); padding: 1px 3px; opacity: 0.92;
  grid-area: chip; justify-self: start;
}}
/* A money figure keeps its own case: "$2.58bn" is a measurement, not a label. */
.lead-f-num {{ text-transform: none; letter-spacing: 0; font-size: 10.5px; }}
/* Wraps rather than truncates. An ellipsis was eating the drug name, which is the part
   of "NVO efficacy supplement: Macrilen approved" a reader is looking for. */
.lead-h {{ grid-area: head; font-size: 12px; line-height: 1.28; }}
.lead-tk {{ font-family: var(--font-mono); font-weight: 600; margin-right: 0.4rem; }}
/* The forecast's answer, stated once at the top of its tab. Larger than a byline and
   quieter than a heading: it is a sentence to be read, not a label to be scanned, and
   everything under it is the working. */
.call-lead {{ font-size: 15px; line-height: 1.45; color: var(--text);
             max-width: 74ch; margin: 0.2rem 0 0.7rem 0; }}
.lead[open] .lead-tk {{ color: var(--accent); }}
.lead-d {{ grid-area: date; font-family: var(--font-mono); font-size: 10px;
          color: var(--muted); white-space: nowrap; padding-top: 2px; }}

.lead-body {{ padding: 0.1rem 0.7rem 0.6rem 1.25rem; }}
.lead-r {{ display: grid; grid-template-columns: 8.5rem 1fr; gap: 0.6rem;
          align-items: baseline; font-size: 11px; padding: 3px 0;
          border-top: 1px solid var(--rule); }}
.lead-rk {{ color: var(--muted); font-size: 10px; letter-spacing: 0.03em;
           text-transform: uppercase; }}
.lead-rv {{ font-family: var(--font-mono); }}
.lead-q {{ font-size: 11px; color: var(--muted); font-style: italic; line-height: 1.45;
          margin-top: 0.45rem; padding-left: 0.55rem;
          border-left: 1px solid var(--rule-strong); }}
.lead-l {{ display: inline-block; margin-top: 0.5rem; font-size: 9.5px;
          color: var(--muted); letter-spacing: 0.06em; text-transform: uppercase;
          text-decoration: none; }}
.lead-l:hover {{ color: var(--accent); }}

/* Feed items: a typographic list, not a table. */
.feed {{ margin: 0.1rem 0 0.3rem; }}
/* The changes list is the last thing in the column beside the note and the only element
   on the tab that gives way. The note is read at its own length and never scrolls, and
   the forward list above this one is capped at four, so this takes exactly the depth the
   note leaves and scrolls past it. Measured against the note rather than the viewport:
   a note runs 850 to 1500 characters depending on the week, so a height guessed from the
   screen was either short of the note or past the bottom of it. */
/* The row runs to the bottom of the screen whatever the note's length, so the changes
   list rather than the page carries the slack. Without it a short note left the tab
   ending two thirds down with a band of empty page under it, which is the state this
   layout was built to get rid of. A note longer than the screen still wins: min-height
   cannot shrink content, so the note is never the thing that gives. */
[data-testid="stHorizontalBlock"]:has(.note-fit) {{ min-height: calc(100vh - 405px + var(--bar-saved)); }}
/* The list takes the free space its column has left, which is what makes it the element
   that gives: flex-basis zero, so its own content length never widens the column. */
[data-testid="stElementContainer"]:has(.changes-block) {{ flex: 1 1 0; min-height: 5rem; }}
[data-testid="stElementContainer"]:has(.changes-block) .stMarkdown,
[data-testid="stElementContainer"]:has(.changes-block) [data-testid="stMarkdownContainer"] {{
  height: 100%;
}}
/* The list and its notes line as one column: the list is the part that shrinks and the
   notes line keeps its size, so on a quiet company the list ends after its last row with
   the notes directly under it, and on a busy one the list scrolls with the notes still
   sitting at the bottom of the block rather than off the end of it. */
.changes-block {{ display: flex; flex-direction: column; height: 100%; min-height: 0; }}
.feed.changes {{ flex: 0 1 auto; min-height: 0; overflow-y: auto; scrollbar-width: thin; }}
.changes-block > .note-d {{ flex: 0 0 auto; }}
.fitem {{
  display: grid; grid-template-columns: 84px 1fr auto auto; gap: 0.85rem;
  align-items: baseline; padding: 0.34rem 0;
  border-bottom: 1px solid var(--rule);
}}
.fitem:last-child {{ border-bottom: none; }}
/* A row or card that has a source reads as itself, not as a link: the underline and
   the blue belong to prose. The cursor and a lift on hover say it is clickable. */
.fitem.link {{ text-decoration: none; color: inherit; cursor: pointer; }}
.fitem.link:hover {{ background: var(--panel); }}
.fitem.link:hover .t {{ color: var(--up); }}
.fitem .d {{ font-family: var(--font-mono); font-size: 11px; color: var(--muted); }}
.fitem .t {{ font-size: 12.5px; line-height: 1.35; }}
.fitem .s {{ font-size: 10px; letter-spacing: 0.07em; text-transform: uppercase;
            color: var(--muted); white-space: nowrap; }}
.fitem .s.high {{ color: var(--down); font-weight: 700; }}
.fitem .m {{ font-weight: 600; }}
.fitem .m.small {{ color: var(--orange-book); }}
.fitem .m.bio {{ color: var(--purple-book); }}
/* The materiality reason, when a feed line carries one. */
.fitem .why {{ font-size: 10px; color: var(--flag); letter-spacing: 0.04em;
              text-transform: uppercase; white-space: nowrap; }}

/* The announcements list scrolls inside itself so the filing-text section under it stays
   on the screen. Forty headlines down the page pushed it two screens away. */
.feed.news {{ max-height: clamp(12rem, calc(100vh - 330px + var(--bar-saved)), 34rem);
             overflow-y: auto; scrollbar-width: thin; }}

/* The label's own sentence on what the drug is, set as prose above the figures. */
/* The patent that sets the cliff, named beside the date on the card. Quiet, because it
   is a reference and the date is the fact. */
.pf-pat {{ display: block; font-family: var(--font-mono); font-size: 8.5px;
          color: var(--muted); letter-spacing: 0; }}

/* The patent stack. The one that sets the date leads and is marked; the rest fold. A
   patent number is a reference, so it sits in the mono face beside its kind. */
.prof-row.pt .prof-k {{ font-family: var(--font-mono); font-size: 10.5px; }}
.pt-kind {{ display: block; font-family: var(--font-ui); font-size: 9px;
           color: var(--muted); letter-spacing: 0.03em; }}
.prof-row.pt.gov .prof-k, .prof-row.pt.gov .prof-v {{ color: var(--text); }}
.prof-row.pt.gov {{ border-left: 2px solid var(--up); padding-left: 6px; }}
.pt-gov {{ display: block; font-size: 9px; color: var(--up); letter-spacing: 0.04em;
          text-transform: uppercase; }}
.pt-ped {{ display: block; font-size: 9px; color: var(--muted); }}
.pt-use {{ font-size: 9.5px; color: var(--muted); padding: 0 0 3px 12px; }}
.pulse-read {{ font-size: 12px; color: var(--muted); margin: 0.1rem 0 0.4rem; }}
.pulse-day {{ font-size: 10px; color: var(--muted); text-transform: uppercase;
  letter-spacing: 0.04em; margin: 0.5rem 0 0.15rem; }}
.pulse-item {{ padding: 4px 0; border-bottom: 1px solid var(--rule); }}
.pulse-item a {{ font-size: 12.5px; font-weight: 600; color: var(--text);
  text-decoration: none; }}
.pulse-tier {{ display: inline-block; min-width: 18px; font-size: 9.5px;
  color: var(--muted); margin-right: 4px; }}
.pulse-meta {{ font-size: 10.5px; color: var(--muted); padding-left: 22px; }}
details.pt-more {{ margin: 0.15rem 0 0.35rem; }}
details.pt-more > summary {{ list-style: none; cursor: pointer; font-size: 10px;
  color: var(--muted); padding: 2px 0; }}
details.pt-more > summary::-webkit-details-marker {{ display: none; }}
details.pt-more > summary:hover {{ color: var(--text); }}
details.pt-more[open] > summary {{ color: var(--text); }}

.prof-summary {{ font-size: 12.5px; line-height: 1.5; color: var(--text);
                max-width: 78ch; margin: 0.1rem 0 0.55rem; }}
/* A label that does not write in sentences, folded to its opening. The marker is the
   word "more" rather than a triangle, so the fold reads as a sentence continuing. */
details.prof-summary.long {{ cursor: pointer; }}
details.prof-summary.long > summary {{ list-style: none; }}
details.prof-summary.long > summary::-webkit-details-marker {{ display: none; }}
/* A dialog puts the focus on the first thing in it that can take one, and here that is
   this fold: the browser's own ring then boxed the label's sentence in white the moment
   the sheet opened. The fold keeps a ring for the keyboard, in the rule's colour. */
details.prof-summary.long > summary:focus {{ outline: none; }}
details.prof-summary.long > summary:focus-visible {{ outline: 1px solid var(--rule-strong);
  outline-offset: 3px; }}
details.prof-summary.long .more {{ color: var(--up); margin-left: 0.4rem;
  font-size: 11px; }}
details.prof-summary.long[open] .more {{ display: none; }}
details.prof-summary.long[open] > summary {{ display: none; }}
/* The endpoint a completed study measured, quieter than its title. */
.prof-line .ep {{ display: block; font-size: 10.5px; color: var(--muted);
                 margin-left: 92px; }}

/* Portfolio: one card per approved product, a modality stripe down the left, the
   figures in mono. A near-term loss of exclusivity reads in the down colour. */
.pf {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
      gap: 8px; margin: 0.4rem 0 0.3rem; }}
.pf-card {{ background: var(--panel); border: 1px solid var(--rule);
           border-left: 3px solid var(--rule-strong); padding: 0.5rem 0.65rem; }}
.pf-card.small {{ border-left-color: var(--orange-book); }}
.pf-card.bio {{ border-left-color: var(--purple-book); }}
.pf-head {{ display: flex; align-items: baseline; justify-content: space-between;
           gap: 0.5rem; }}
.pf-brand {{ font-size: 13px; font-weight: 600; letter-spacing: -0.01em; }}
.pf-mod {{ font-size: 8.5px; letter-spacing: 0.06em; text-transform: uppercase;
          color: var(--muted); white-space: nowrap; }}
.pf-generic {{ font-size: 10.5px; color: var(--muted); margin: 1px 0 5px;
              line-height: 1.25; }}
.pf-row {{ display: flex; justify-content: space-between; align-items: baseline;
          font-size: 11px; padding: 1px 0; }}
.pf-k {{ color: var(--muted); }}
.pf-v {{ font-family: var(--font-mono); }}
.pf-v.none {{ color: var(--muted); }}
.pf-v.near {{ color: var(--down); font-weight: 600; }}

/* Catalyst boxes: one per company, the coverage grid's shape carried onto the
   next-30-days readouts, so the calendar reads company by company not one long list. */
.cat-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(232px, 1fr));
            gap: 8px; margin: 0.4rem 0 0.3rem; }}
.cat-box {{ background: var(--panel); border: 1px solid var(--rule);
           border-left: 3px solid var(--flag); padding: 0.45rem 0.6rem; }}
.cat-box-head {{ display: flex; align-items: baseline; justify-content: space-between;
                gap: 0.5rem; margin-bottom: 3px; }}
.cat-tk {{ font-size: 13px; font-weight: 600; letter-spacing: -0.01em; }}
.cat-n {{ font-size: 8.5px; letter-spacing: 0.06em; text-transform: uppercase;
         color: var(--muted); white-space: nowrap; }}
.cat-item {{ display: flex; gap: 7px; align-items: baseline; font-size: 10.5px;
            padding: 3px 0; border-top: 1px solid var(--rule); line-height: 1.25; }}
.cat-d {{ font-family: var(--font-mono); color: var(--muted); white-space: nowrap;
         min-width: 40px; }}
.cat-t {{ color: var(--text); }}
.cat-ph {{ color: var(--muted); }}
.cat-t .rv {{ color: var(--flag); font-size: 8px; letter-spacing: 0.04em;
             text-transform: uppercase; margin-left: 4px; white-space: nowrap; }}
.cat-more {{ font-size: 9.5px; color: var(--muted); padding-top: 3px; }}
/* The row carries the full registry title as its tooltip and links to the study. The
   link inherits its colour so the box stays a quiet list rather than a page of blue. */
.cat-item {{ cursor: default; }}
.cat-item a {{ color: inherit; text-decoration: none; cursor: pointer; }}
.cat-item a:hover {{ text-decoration: underline; text-underline-offset: 2px; }}
.cat-item:hover {{ background: var(--rule); }}

/* Product fact profile: the panel that opens when a product card is clicked. Sourced
   rows on the left, the analyst's curated view on the right, one bordered surface. */
.prof {{ background: var(--panel); border: 1px solid var(--rule-strong);
        border-left: 3px solid var(--up); padding: 0.6rem 0.85rem;
        margin: 0.2rem 0 0.5rem; }}
.prof-sub {{ font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
            color: var(--muted); margin: 0.5rem 0 0.25rem; }}
.prof-sub:first-child {{ margin-top: 0; }}
.prof-row {{ display: flex; justify-content: space-between; align-items: baseline;
            gap: 0.75rem; font-size: 11.5px; padding: 2px 0;
            border-bottom: 1px solid var(--rule); }}
.prof-row:last-child {{ border-bottom: 0; }}
.prof-k {{ color: var(--muted); }}
.prof-v {{ font-family: var(--font-mono); text-align: right; }}
.prof-v.none {{ color: var(--muted); }}
.prof-line {{ font-size: 11px; padding: 3px 0; border-bottom: 1px solid var(--rule);
             line-height: 1.3; }}
.prof-line:last-child {{ border-bottom: 0; }}
.prof-line .d {{ font-family: var(--font-mono); color: var(--muted);
                margin-right: 8px; }}
.prof-line .ph {{ font-size: 9px; letter-spacing: 0.04em; text-transform: uppercase;
                 color: var(--muted); margin-right: 4px; }}
.prof-line a {{ color: inherit; text-decoration: none; }}
.prof-line a:hover {{ text-decoration: underline; text-underline-offset: 2px; }}
.prof-note {{ font-size: 11px; line-height: 1.35; padding: 2px 0 6px;
             white-space: pre-wrap; }}
.prof-note.empty {{ color: var(--muted); font-style: italic; }}

/* FDA regulatory stream: advisory votes and announcement feeds on one timeline. A
   coloured rail per kind replaces the source column, so the type is read at a glance
   rather than looked up, and an upcoming panel vote is visually distinct from news. */
.reg {{ margin: 0.2rem 0 0.3rem; }}
.reg-when {{ font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
            color: var(--muted); margin: 0.55rem 0 0.2rem; }}
.reg-item {{ display: grid; grid-template-columns: 74px 88px 1fr auto; gap: 0.7rem;
            align-items: baseline; font-size: 11.5px; padding: 4px 0 4px 8px;
            border-bottom: 1px solid var(--rule); border-left: 2px solid var(--rule-strong);
            line-height: 1.3; }}
.reg-item:last-child {{ border-bottom: 0; }}
.reg-item.panel {{ border-left-color: var(--flag); }}
.reg-item.safety {{ border-left-color: var(--down); }}
.reg-item.drugs {{ border-left-color: var(--up); }}
.reg-item.press {{ border-left-color: var(--rule-strong); }}
.reg-d {{ font-family: var(--font-mono); color: var(--muted); white-space: nowrap; }}
.reg-kind {{ font-size: 8.5px; letter-spacing: 0.06em; text-transform: uppercase;
            color: var(--muted); white-space: nowrap; }}
.reg-item.panel .reg-kind {{ color: var(--flag); }}
.reg-item.safety .reg-kind {{ color: var(--down); }}
.reg-t {{ color: var(--text); }}
.reg-t .sub {{ color: var(--muted); }}
.reg-tag {{ font-family: var(--font-mono); font-size: 9.5px; color: var(--muted);
           white-space: nowrap; text-align: right; }}
.reg-item a {{ color: inherit; text-decoration: none; }}
.reg-item a:hover {{ text-decoration: underline; }}

/* A second heading inside one section: same weight as a section label but without
   the rule above it, so a block can change basis without reading as a new page. */
.subhead {{ display: flex; justify-content: space-between; align-items: baseline;
           font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
           color: var(--muted); margin: 0.7rem 0 0.1rem; }}
.subhead span {{ font-family: var(--font-mono); }}

/* A quiet row of secondary figures. The headline strip above it carries the numbers
   a reader comes for; these support them and should not compete, so they sit inline at
   label size rather than as a second wall of cards. */
.metricbar {{ display: flex; flex-wrap: wrap; gap: 0 1.6rem; align-items: baseline;
             border-top: 1px solid var(--rule); border-bottom: 1px solid var(--rule);
             padding: 7px 2px; margin: 0.35rem 0 0.2rem; }}
.metricbar > div {{ display: flex; align-items: baseline; gap: 0.4rem; }}
.metricbar .k {{ font-size: 9.5px; letter-spacing: 0.05em; text-transform: uppercase;
                color: var(--muted); white-space: nowrap; }}
.metricbar .v {{ font-family: var(--font-mono); font-size: 13px; color: var(--text); }}
.metricbar .v.none {{ font-size: 11px; color: var(--muted); }}
.metricbar .v .u {{ font-size: 9.5px; color: var(--muted); margin-left: 1px; }}

/* A partial run's own error text, one line per failing source. */
.runerr {{ display: grid; grid-template-columns: 132px 1fr; gap: 0.6rem;
          align-items: baseline; font-size: 11px; padding: 2px 0; line-height: 1.35; }}
.runerr .s {{ font-family: var(--font-mono); color: var(--down); }}
.runerr .e {{ color: var(--text); }}
.runkept {{ font-size: 10.5px; color: var(--muted); margin-top: 4px; }}

/* Programmes in development, grouped by phase. Each compound is a disclosure that
   opens onto its own studies, so the link from programme to trial is one click and
   needs no rerun. */
.progs {{ margin: 0.2rem 0 0.3rem; }}
/* A phase group, folded where it is early-stage. The summary is the old heading, so a
   folded group and an open one carry the same rule and the same count. */
.prog-g {{ margin: 0; }}
.prog-g > summary {{ list-style: none; cursor: pointer; }}
.prog-g > summary::-webkit-details-marker {{ display: none; }}
.prog-g:not([open]) > summary {{ color: var(--muted); }}
/* The group's own money, beside its count. Brighter than the count, because a folded
   heading is read for this and not for how many rows it hides. */
.prog-gv {{ margin-left: 0.9rem; color: var(--text); }}
.prog-g:not([open]) .prog-gv {{ color: var(--text); }}
.prog-g > summary:hover {{ color: var(--text); }}
.prog-h {{ display: flex; justify-content: space-between; align-items: baseline;
          font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
          color: var(--muted); margin: 0.6rem 0 0.15rem;
          border-bottom: 1px solid var(--rule-strong); padding-bottom: 2px; }}
.prog-h span {{ font-family: var(--font-mono); }}
.prog {{ border-bottom: 1px solid var(--rule); }}
.prog > summary {{ display: grid; grid-template-columns: 1fr 170px 74px 84px 76px;
                  gap: 0.7rem; align-items: baseline; font-size: 11.5px;
                  padding: 3px 2px; cursor: pointer; list-style: none; }}
.prog-a {{ font-size: 9.5px; color: var(--muted); white-space: nowrap;
          overflow: hidden; text-overflow: ellipsis; }}
.prog > summary::-webkit-details-marker {{ display: none; }}
.prog > summary:hover {{ background: var(--rule); }}
.prog[open] > summary {{ color: var(--up); }}
.prog-n {{ color: var(--text); }}
.prog[open] .prog-n {{ color: var(--up); }}
.prog-t, .prog-d {{ font-family: var(--font-mono); color: var(--muted);
                   text-align: right; }}
/* What the compound is worth a share, where the forecast reaches it. Bright, because
   it is the only number in the row that is a view rather than a fact; muted where the
   model refused the asset or ran it on a placeholder curve and does not count it. */
.prog-v {{ font-family: var(--font-mono); text-align: right; color: var(--text); }}
.prog-v.off {{ color: var(--muted); }}
/* The studies behind one compound. */
.prog-s {{ display: grid; grid-template-columns: 74px 62px 1fr auto; gap: 0.6rem;
          align-items: baseline; font-size: 10.5px; line-height: 1.3;
          padding: 2px 2px 2px 12px; border-left: 2px solid var(--rule-strong);
          margin-left: 2px; }}
.prog-s .d {{ font-family: var(--font-mono); color: var(--muted); }}
.prog-s .ph {{ font-size: 9px; letter-spacing: 0.04em; text-transform: uppercase;
              color: var(--muted); }}
.prog-s .st {{ font-size: 9px; color: var(--muted); text-align: right;
              white-space: nowrap; }}
.prog-s a {{ color: var(--text); text-decoration: none; }}
.prog-s a:hover {{ text-decoration: underline; text-underline-offset: 2px; }}
/* A programme with no study opens onto the sentence it was read from instead, so the
   evidence for the weaker kind of row is the thing sitting behind it. Flagged rather than
   plotted: this came out of prose, and the colour says so. */
.prog-s.prog-ev {{ grid-template-columns: 96px 1fr; border-left-color: var(--flag); }}
.prog-s.prog-ev .q {{ color: var(--muted); font-style: italic; }}

/* Chart mounts: a chart is a fixed-width SVG. By default it centres in its column and an
   over-wide one shrinks to fit; the "stretch" variant fills the column edge to edge, used
   where a chart is meant to span its space. The horizon rail keeps its own class. */
.chart-mount {{ margin: 0.3rem 0 0.1rem; }}
.chart-mount svg {{ display: block; max-width: 100%; height: auto; margin: 0 auto; }}
.chart-mount.stretch svg {{ width: 100%; }}

/* Position strip. */
/* Headline figures as one grid, so every block that shows numbers reads the same way.
   A hairline between tiles rather than a card each: the page already has a border
   language and eight bordered cards competed with it. The unit rides with the number,
   since a scale stated three lines away has to be worked out, and a change sits under
   the number in its own colour rather than colouring it, because it is the change that
   is up or down and not the level. */
.tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(168px, 1fr));
         border-top: 1px solid var(--rule-strong);
         border-bottom: 1px solid var(--rule); margin: 0.25rem 0 0.5rem; }}
.tiles > div {{ padding: 0.5rem 0.6rem 0.55rem 1rem;
               border-left: 1px solid var(--rule); }}
.tiles > div:first-child {{ border-left: 0; padding-left: 2px; }}
/* Every figure on one line, however many there are, for a block with the full width of
   the page. The rules come off with it: the section heading already separates one row
   from the next, and a box per cell drew nine lines to say what the spacing said. */
.tiles.tiles-row {{ grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr);
                   grid-template-columns: none; border: 0; margin: 0.1rem 0 0; }}
.tiles.tiles-row > div {{ border-left: 0; padding: 0.35rem 1.1rem 0.4rem 0; }}
.tiles.tiles-row .k, .tiles.tiles-row .n {{ overflow: hidden; text-overflow: ellipsis; }}
/* Rows that stand one above another, on one grid. The financials tab stacks a row of
   four figures, a row of five and a row of eight, and each divided the width its own
   way, so only the first figure of each row stood under another. On eight shared tracks
   a tile takes one or two (the builder decides, leading figures first), and every edge
   in one row is an edge in the other two. */
.tiles.tiles-row.tiles-t8 {{ grid-auto-flow: row;
                            grid-template-columns: repeat(8, minmax(0, 1fr)); }}
.tiles.tiles-t8 > .s2 {{ grid-column: span 2; }}
/* A tile is a column with its note at the foot. Where one figure's change wraps under
   it, that tile is a line deeper than its neighbours, and their notes used to sit a
   line above its own; at the foot they share a line across the row. */
.tiles.tiles-t8 > div {{ display: flex; flex-direction: column; }}
.tiles.tiles-t8 .n {{ margin-top: auto; padding-top: 4px; }}
/* Eight tracks need the page's width. Under it a track is too narrow for its own label
   ("FY2026 EPS guidance" was cut short and "USD per share" broke in two), so the grid
   drops to four and the rows wrap rather than truncate. */
@media (max-width: 1179.98px) {{
  .tiles.tiles-row.tiles-t8 {{ grid-template-columns: repeat(4, minmax(0, 1fr));
                              row-gap: var(--space); }}
  .tiles.tiles-t8 > .s2 {{ grid-column: span 1; }}
}}
/* Narrower still, a strip that sits in half the page has four tracks of seventy pixels,
   and "Net income" and "Free cash flow" were cut to their first word. Two tracks there:
   four figures stand two by two and each keeps its label and its note. */
@media (max-width: 899.98px) {{
  .tiles.tiles-row.tiles-t8 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
}}
/* The financials tab's rhythm, found by the gridded rows it alone carries. A section
   label stood 7px under the block before it and 3px over its own, so the two gaps read
   as one and the rule did the separating. The section gap above a label and its own
   block close under it: the space says where a section starts, and the rule confirms
   it. The first section keeps the terminal's own margin, since what is above it is the
   tab strip and not another section. */
[data-baseweb="tab-panel"]:has(.tiles-t8) [data-testid="stElementContainer"]:has(.sec) {{
  margin-top: var(--section-gap); }}
[data-baseweb="tab-panel"]:has(.tiles-t8) [class*="st-key-fin_lead_"]
  [data-testid="stElementContainer"]:has(.sec) {{ margin-top: 0.9rem; }}
/* The fold under a block of figures holds what they rest on: that EBITDA here is derived,
   that a line is missing. In the hairline colour it stood at 1.8 to 1 against the page
   and could not be found; in the label colour it is as quiet as a label and can be
   read. Here only: on the Universe tab the same fold is one of a dozen on a screen that
   has to stay still. */
[data-baseweb="tab-panel"]:has(.tiles-t8) .note-d > summary {{ color: var(--muted); }}
[data-baseweb="tab-panel"]:has(.tiles-t8) .note-d > summary:hover,
[data-baseweb="tab-panel"]:has(.tiles-t8) .note-d[open] > summary {{ color: var(--text); }}
[data-baseweb="tab-panel"]:has(.tiles-t8) .note-d .byline {{ max-width: 74ch; }}
.tiles .k {{ display: block; font-size: 9.5px; letter-spacing: 0.07em;
            text-transform: uppercase; color: var(--muted); margin-bottom: 5px;
            white-space: nowrap; }}
/* Number and change share a baseline, so the change reads as part of the figure. */
.tiles .row {{ display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }}
.tiles .v {{ font-family: var(--font-mono); font-size: 1.25rem; font-weight: 600;
            line-height: 1; letter-spacing: -0.02em; color: var(--text); }}
.tiles .v .u {{ font-size: 0.66rem; font-weight: 500; color: var(--muted);
               letter-spacing: 0; margin-left: 2px; }}
.tiles .v.none {{ font-size: 0.95rem; font-weight: 400; color: var(--muted); }}
.tiles .d {{ font-family: var(--font-mono); font-size: 11.5px; color: var(--muted);
            white-space: nowrap; }}
.tiles .d.up {{ color: var(--up); }}
.tiles .d.down {{ color: var(--down); }}
/* A qualifier the number cannot be read without, and nothing else. */
.tiles .n {{ display: block; margin-top: 4px; font-size: 10.5px; color: var(--muted); }}

/* Eight cells since the twelve-month value and rating joined the position: a column gap
   of 1.25rem keeps them on one row at full width, where 2rem wrapped the last. */
.pos {{ display: flex; gap: 0.6rem 1.25rem; flex-wrap: wrap; padding: 0.1rem 0 0.5rem; }}
.pos .k {{ font-size: 10px; letter-spacing: 0.07em; text-transform: uppercase;
          color: var(--muted); display: block; }}
.pos .v {{ font-size: 1.15rem; font-weight: 600; letter-spacing: -0.01em;
          font-family: var(--font-mono); }}
.pos .v.none {{ color: var(--muted); font-weight: 400; font-size: 1rem;
               font-family: var(--font-ui); }}
.pos .v.up {{ color: var(--up); }}
.pos .v.down {{ color: var(--down); }}
.pos .sub {{ font-size: 10.5px; color: var(--muted); display: block; margin-top: 1px; }}

/* Stat strip. */
.stats {{ display: flex; gap: 2.1rem; padding: 0.5rem 0 0.1rem; margin-bottom: 0.8rem;
         border-bottom: 1px solid var(--rule); flex-wrap: wrap; }}
/* The prices tab reads these beside the window picker rather than as a band under it, so
   they carry no rule and no trailing margin: the row itself is the separation. */
.stats.stats-tight {{ padding: 0; margin-bottom: 0; border-bottom: none;
                     gap: 1.5rem; justify-content: flex-end; }}
.chart-legend {{ margin-top: 0.25rem; }}
.stat .k {{ font-size: 10.5px; letter-spacing: 0.07em; text-transform: uppercase;
           color: var(--muted); display: block; }}
.stat .v {{ font-size: 1.05rem; font-weight: 600; font-family: var(--font-mono); }}
.stat .v.none {{ color: var(--muted); font-weight: 400; }}
.stat .v.risk {{ color: var(--down); }}
/* The move against the sector, inside the change cell rather than beside it. Smaller
   and lighter than the figure it qualifies, because it is a reading on that figure and
   not a second one competing with it. A sixth stat in this strip wraps at the app's
   narrower width. */
.stat .rel {{ font-size: 10.5px; font-family: var(--font-mono); color: var(--muted);
             margin-left: 0.45rem; white-space: nowrap; }}
.stat .rel.risk {{ color: var(--down); opacity: 0.85; }}

/* A quiet list of dated rows with a sentence on the end, used by the China-linked
   business development table. It carried the policy rail too until those documents
   moved to their own view and became boxes, which is what everything else dated on
   this app already is. */
.pol {{ width: 100%; border-collapse: collapse; font-size: 11.5px; margin-bottom: 0.7rem; }}
.pol td {{ padding: 4px 8px 4px 0; border-bottom: 1px solid var(--rule);
          vertical-align: top; }}
.pol-d {{ font-family: var(--font-mono); color: var(--muted); white-space: nowrap; }}
.pol-l {{ color: var(--muted); white-space: nowrap; text-transform: uppercase;
         font-size: 9.5px; letter-spacing: 0.06em; }}
.pol-k {{ font-family: var(--font-mono); color: var(--muted); white-space: nowrap; }}
.pol-t {{ color: var(--text); }}
.pol-t a {{ color: var(--text); text-decoration: none; }}
.pol-t a:hover {{ text-decoration: underline; }}


/* The indication landscape: one row per candidate or per arm, many columns, read
   across. Mono for the figures so a column of rates lines up. */
.land-wrap {{ overflow-x: auto; }}
.land {{ width: 100%; min-width: 880px; border-collapse: collapse; font-size: 11.5px; margin: 0.2rem 0 0.6rem; }}
.land th {{ text-align: left; font-weight: 500; font-size: 9.5px; letter-spacing: 0.06em;
           text-transform: uppercase; color: var(--muted); padding: 3px 8px 5px 0;
           border-bottom: 1px solid var(--rule-strong); white-space: nowrap; }}
.land td {{ padding: 4px 8px 4px 0; border-bottom: 1px solid var(--rule); vertical-align: top; }}
.land td.n {{ font-family: var(--font-mono); text-align: right; white-space: nowrap; }}
.land td.m {{ color: var(--muted); }}
.land td.w {{ color: var(--flag); font-size: 10.5px; }}
.land tr.grp td {{ border-top: 1px solid var(--rule-strong); }}
.land a {{ color: var(--text); text-decoration: none; }}
.loe-stack .m {{ color: var(--muted); font-size: 10px; }}
.loe-stack .d {{ font-family: var(--font-mono); white-space: nowrap; }}
.loe-stack td:nth-child(2) {{ max-width: 240px; }}
.loe-stack a {{ border-bottom: 1px dotted var(--rule-strong); }}
/* The Medicare growth split (docs/design/medicare-demand-split.md): the sentence first,
   each figure with the tracked median under it, flags as numbered notes. */
.mc-sentence {{ font-family: var(--font-prose); font-size: 14px; color: var(--text);
               margin: 0.35rem 0 0.4rem; line-height: 1.45; }}
.mc-sub {{ display: block; font-size: 9.5px; color: var(--muted); white-space: nowrap; }}
.mc-flag {{ border-left: 2px solid var(--flag); padding: 0.2rem 0 0.2rem 0.6rem;
           font-size: 11.5px; color: var(--text); margin: 0.2rem 0 0.4rem; }}
.mc-table tr.nlfl td:first-child {{ color: var(--flag); }}
.mc-table tr.mc-model td {{ color: var(--muted); font-size: 11px; }}
.mc-table sup {{ color: var(--flag); font-size: 8.5px; margin-left: 1px; }}
.mc-minor td {{ color: var(--muted); }}
.mc-dis {{ font-size: 9.5px; color: var(--flag); margin-left: 4px; }}
.mc-notes {{ font-size: 11px; color: var(--muted); padding-left: 1.2rem; margin: 0.3rem 0; }}
.mc-more summary {{ cursor: pointer; font-size: 11px; color: var(--muted); }}
/* The fact profile's payer row: one figure, one small picture, the rest folded. */
.pa-scope {{ margin: -0.1rem 0 0.25rem; }}
.pa-lead {{ font-size: 13px; color: var(--text); margin: 0.2rem 0 0.1rem; }}
.pa-lead b {{ font-family: var(--font-mono); font-weight: 600; }}
.pa-sub {{ font-size: 11px; color: var(--muted); margin-bottom: 0.3rem; }}
.pa-text {{ font-size: 11.5px; color: var(--text); margin-top: 0.3rem; max-width: 60ch; }}
.pa-co {{ color: var(--flag); }}
.pa-more {{ margin: 0.3rem 0 0.4rem; max-width: 96ch; }}
.pa-more > summary {{ cursor: pointer; font-size: 11px; color: var(--muted); }}
/* The clinical scorecard: a score out of 100 as its figure and a bar, the open company's
   rows marked. */
.land.sc-table {{ min-width: 0; }}
.land.sc-table td {{ vertical-align: middle; }}
.land .sc {{ display: inline-block; width: 44px; height: 4px; margin-right: 6px;
  background: var(--rule); vertical-align: middle; }}
.land .sc i {{ display: block; height: 100%; background: var(--muted); }}
.land .sc.sc-f i {{ background: var(--up); }}
.land tr.sc-mine td:first-child {{ box-shadow: inset 2px 0 0 var(--up); }}
.land tr.sc-mine td {{ background: var(--panel); }}
.sc-why {{ font-size: 11.5px; line-height: 1.5; color: var(--text); margin: 0.35rem 0;
  padding-left: 8px; border-left: 2px solid var(--rule-strong); max-width: 110ch; }}
.sc-why .m {{ color: var(--muted); }}
/* The notes under a drug's lines, on demand: the same words, a step quieter. */
.sc-why .sc-notes {{ color: var(--muted); margin-top: 0.2rem; }}
/* The rank range: narrow, muted, never wrapped. The dagger is a caveat, so it is amber,
   and it sits in a slot every cell of its column has, so the figures still line up. */
.land.sc-table .sc-rng {{ width: 1%; white-space: nowrap; color: var(--muted); }}
.land.sc-table th.sc-rng {{ cursor: help; }}
/* The scorecard table beside its chart: rank and range in one cell, how each drug was
   given in muted narrow columns after the scores, nothing wrapping. */
.land.sc-table td.sc-rk {{ white-space: nowrap; }}
.land.sc-table td:nth-child(2) {{ white-space: nowrap; }}
.land.sc-table td.sc-rk .sc-rng {{ font-size: 10px; }}
.land.sc-table td.sc-txt, .land.sc-table th.sc-reg {{ white-space: nowrap; }}
.land.sc-table td.sc-txt {{ font-size: 11px; color: var(--muted); }}
.land.sc-table th[title] {{ cursor: help; }}
.sc-dg {{ display: inline-block; width: 0.8em; text-align: left; color: var(--flag);
  padding-left: 1px; }}
.how-read.sc-foot {{ margin-top: -0.2rem; }}
/* How it is scored: a labelled line a part, then the terms in plain words. */
.how-read.sc-how {{ margin: 0.5rem 0 1rem; }}
.how-read.sc-how > div + div {{ margin-top: 0.3rem; }}
.how-read.sc-how .k {{ color: var(--text); }}
.how-read.sc-how .sc-terms {{ margin-top: 0.5rem; padding-top: 0.4rem;
  border-top: 1px solid var(--rule); }}
.how-read.sc-how .sc-terms > div + div {{ margin-top: 0.15rem; }}
/* A narrow screen stacks the chart over the table: side by side the chart's text shrinks
   past reading and the table is cut off. Scoped to the scorecard's own keyed container,
   which holds no other columns. */
@media (max-width: 1099.98px) {{
  .st-key-sc_map [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  .st-key-sc_map [data-testid="stColumn"] {{ flex: 1 1 100% !important;
    width: 100% !important; min-width: 100% !important; }}
}}
/* An indication's overview on one screen. --sc-h is the height the screen leaves the chart
   and the table once the head line, the figures, the scorecard's head and the card row
   are drawn; the chart keeps its own shape at that height and the table fills the rest of
   the width, scrolling inside it, down and across, its head held at the top. */
:root {{ --sc-h: clamp(250px, calc(100vh - 432px + var(--bar-saved)), 620px); }}
@media (min-width: 1100px) {{
  .st-key-sc_map [data-testid="stColumn"]:first-child {{
    flex: 0 0 calc(var(--sc-h) * 1.5) !important; width: auto !important; min-width: 0; }}
  .st-key-sc_map [data-testid="stColumn"]:last-child {{ flex: 1 1 0 !important;
    width: auto !important; min-width: 0; }}
  .st-key-sc_map .chart-mount {{ margin: 0 !important; height: var(--sc-h); line-height: 0;
    overflow: hidden; }}
  .st-key-sc_map .chart-mount svg {{ width: 100% !important; height: var(--sc-h) !important; }}
  .st-key-sc_map .land-wrap {{ height: var(--sc-h); overflow: auto; }}
}}
.st-key-sc_map .land.sc-table {{ table-layout: fixed; width: 1030px; min-width: 1030px; margin: 0; }}
.st-key-sc_map .sc-table thead th {{ position: sticky; top: 0; z-index: 1;
  background: var(--ground); }}
.st-key-sc_map .sc-table th, .st-key-sc_map .sc-table td {{ box-sizing: border-box;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.st-key-sc_map .sc-table tr > :nth-child(1) {{ width: 60px; }}
.st-key-sc_map .sc-table tr > :nth-child(2) {{ width: 190px; }}
.st-key-sc_map .sc-table tr > :nth-child(3) {{ width: 78px; }}
.st-key-sc_map .sc-table tr > :nth-child(4) {{ width: 104px; }}
.st-key-sc_map .sc-table tr > :nth-child(5) {{ width: 64px; }}
.st-key-sc_map .sc-table tr > :nth-child(6) {{ width: 60px; }}
.st-key-sc_map .sc-table tr > :nth-child(7) {{ width: 68px; }}
.st-key-sc_map .sc-table tr > :nth-child(8) {{ width: 56px; }}
.st-key-sc_map .sc-table tr > :nth-child(9) {{ width: 120px; }}
.st-key-sc_map .sc-table tr > :nth-child(10) {{ width: 58px; }}
.st-key-sc_map .sc-table tr > :nth-child(11) {{ width: 92px; }}
.st-key-sc_map .sc-table tr > :nth-child(12) {{ width: 80px; }}
/* The bottom line and the readout cards: one row of equal boxes under the chart and the
   table, each cut to a few lines with the whole of it on hover. */
.sc-cards {{ display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 8px;
  margin-top: 12px; position: relative; z-index: 1; }}
/* A card holds its title on one line, a headline of at most two lines (the bottom line's
   five) and a detail of at most three, so its text always ends inside the box. */
.sc-cards .vc {{ margin: 0; padding: 7px 10px 8px; height: 124px; box-sizing: border-box;
  overflow: hidden; cursor: help; display: flex; flex-direction: column; }}
.sc-cards .vc-title {{ margin-bottom: 2px; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }}
.sc-cards .vc-head {{ font-size: 12.5px; line-height: 1.3; display: -webkit-box;
  -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
.sc-cards .vc-lead .vc-head {{ font-size: 13px; -webkit-line-clamp: 5; }}
.sc-cards .vc-lead .vc-title {{ color: var(--text); }}
.sc-cards .vc-detail {{ font-size: 11px; line-height: 1.35; margin-top: 3px;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
@media (max-width: 1099.98px) {{
  .sc-cards {{ grid-auto-flow: row; grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .sc-cards .vc {{ height: auto; }}
}}
/* The overview's head: the indication beside the view switch, the figures tight under it,
   the scorecard's head with its two pop-outs. */
.st-key-land_head [data-testid="stColumn"]:last-child [data-testid="stVerticalBlock"] {{
  align-items: flex-end; }}
.pos.land-pos {{ gap: 0.3rem 1.7rem; padding: 0; flex-wrap: wrap; justify-content: space-between; }}
.st-key-land_head {{ margin-top: -12px; margin-bottom: -10px; }}
.pos.land-pos .v {{ font-size: 1.02rem; line-height: 1.25; }}
.pos.land-pos .sub {{ margin-top: 0; white-space: nowrap; }}
.st-key-sc_head .sec {{ margin: 0; }}
.st-key-sc_head [data-testid="stPopover"] button,
.st-key-land_head [data-testid="stPopover"] button {{ min-height: 30px; padding: 1px 8px;
  font-size: 11.5px; }}
.sc-cards .vc-head {{ font-size: 13px; line-height: 1.3; }}
.sc-cards .vc-detail {{ font-size: 11.5px; line-height: 1.4; margin-top: 4px; cursor: help;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
/* A disease area's overview (frontend/areas_view.py): the indication overview's layout and
   classes under its own keys, so the two read as one view. The table is the area's own:
   the four pillar scores in view, the raw figures behind them a scroll across. */
.st-key-area_head [data-testid="stColumn"]:last-child [data-testid="stVerticalBlock"] {{
  align-items: flex-end; }}
.st-key-area_head {{ margin-top: -12px; margin-bottom: -10px; }}
.st-key-area_head [data-testid="stPopover"] button {{ min-height: 30px; padding: 1px 8px;
  font-size: 11.5px; }}
.ar-basis {{ font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; text-align: right; }}
.st-key-area_sc_head .sec {{ margin: 0; }}
@media (max-width: 1099.98px) {{
  .st-key-area_map [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  .st-key-area_map [data-testid="stColumn"] {{ flex: 1 1 100% !important;
    width: 100% !important; min-width: 100% !important; }}
}}
/* --ar-h is --sc-h for this view: the same head, figures, scorecard head and card row,
   measured to end inside the screen at 1366x768, 1440x780, 1440x840 and 1440x900 with
   the company header at its taller height (every ticker but the default one). */
:root {{ --ar-h: clamp(250px, calc(100vh - 402px + var(--bar-saved)), 660px); }}
@media (min-width: 1100px) {{
  .st-key-area_map [data-testid="stColumn"]:first-child {{
    flex: 0 0 calc(var(--ar-h) * 1.5) !important; width: auto !important; min-width: 0; }}
  .st-key-area_map [data-testid="stColumn"]:last-child {{ flex: 1 1 0 !important;
    width: auto !important; min-width: 0; }}
  .st-key-area_map .chart-mount {{ margin: 0 !important; height: var(--ar-h); line-height: 0;
    overflow: hidden; }}
  .st-key-area_map .chart-mount svg {{ width: 100% !important; height: var(--ar-h) !important; }}
  .st-key-area_map .land-wrap {{ height: var(--ar-h); overflow: auto; }}
}}
.st-key-area_map .land.ar-table {{ table-layout: fixed; width: 992px; min-width: 992px; margin: 0; }}
.st-key-area_map .ar-table thead th {{ position: sticky; top: 0; z-index: 1;
  background: var(--ground); }}
.st-key-area_map .ar-table th, .st-key-area_map .ar-table td {{ box-sizing: border-box;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.st-key-area_map .ar-table tr > :nth-child(1) {{ width: 30px; }}
.st-key-area_map .ar-table tr > :nth-child(2) {{ width: 150px; }}
.st-key-area_map .ar-table tr > :nth-child(3) {{ width: 112px; }}
.st-key-area_map .ar-table tr > :nth-child(4) {{ width: 74px; }}
.st-key-area_map .ar-table tr > :nth-child(5) {{ width: 74px; }}
.st-key-area_map .ar-table tr > :nth-child(6) {{ width: 80px; }}
.st-key-area_map .ar-table tr > :nth-child(7) {{ width: 74px; }}
.st-key-area_map .ar-table tr > :nth-child(8) {{ width: 84px; }}
.st-key-area_map .ar-table tr > :nth-child(9) {{ width: 56px; }}
.st-key-area_map .ar-table tr > :nth-child(10) {{ width: 76px; }}
.st-key-area_map .ar-table tr > :nth-child(11) {{ width: 84px; }}
.st-key-area_map .ar-table tr > :nth-child(12) {{ width: 58px; }}
.st-key-area_map .ar-table tr > :nth-child(13) {{ width: 60px; }}
.land.ar-table .sc {{ width: 30px; margin-right: 5px; }}
.land.ar-table td.ar-nd {{ font-family: var(--font-ui); font-size: 10px; cursor: help; }}
.land.ar-table .ar-pc {{ color: var(--muted); font-size: 10px; margin-left: 5px; cursor: help; }}
/* A pillar's weight under its name in the head, and the rule above the companies with
   too little on file to rank. */
.land.ar-table th .ar-w {{ display: block; font-size: 9px; letter-spacing: 0.04em;
  color: var(--muted); opacity: 0.8; margin-top: 1px; text-transform: none; }}
.land.ar-table tr.ar-thin td {{ font-family: var(--font-ui); font-size: 9.5px;
  letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted);
  padding-top: 6px; background: var(--ground); }}
.land a:hover {{ text-decoration: underline; }}
.land .tag {{ display: inline-block; font-size: 9.5px; letter-spacing: 0.05em;
             text-transform: uppercase; color: var(--muted);
             border: 1px solid var(--rule-strong); padding: 0 4px; margin: 0 4px 2px 0;
             white-space: nowrap; }}
.land .tag.warn {{ color: var(--flag); border-color: var(--flag); cursor: help; }}
/* A stage reads as a chip in its phase colour, so the column scans by colour and the
   word is still there for anyone who does not read the colour. */
.land .stage {{ display: inline-block; padding: 1px 6px; font-size: 10.5px;
               white-space: nowrap; color: var(--ground); font-weight: 600; }}
.land .stage.s-mkt {{ background: var(--phase-approved); }}
.land .stage.s-mkt-here {{ background: transparent; color: var(--text);
                          border: 1px solid var(--phase-approved); font-weight: 500; }}
.land .stage.s-p3 {{ background: var(--phase-3); }}
.land .stage.s-p2 {{ background: var(--phase-2); }}
.land .stage.s-p1 {{ background: var(--phase-1); color: var(--text); }}
.land td .sub {{ display: block; color: var(--muted); font-size: 10.5px; margin-top: 1px; }}
.land tbody tr:hover td {{ background: var(--panel); }}

/* The landscape's verdict: a lead card with the bottom line, then one card a finding.
   Each says the finding, the numbers behind it and what it means, in that order, so a
   reader can stop at the first line. */
.vc {{ border: 1px solid var(--rule-strong); background: var(--panel); padding: 12px 14px;
      margin: 0 0 10px; }}
.vc-lead {{ border-left: 3px solid var(--up); padding: 14px 16px; margin-bottom: 12px; }}
.vc-lead .vc-head {{ font-family: var(--font-prose); font-size: 18px; font-weight: 500;
                    line-height: 1.4; }}
.vc-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
           gap: 10px; margin-bottom: 8px; }}
.vc-grid .vc {{ margin: 0; }}
/* An indication's verdict cards under the scorecard: one row, equal widths and heights,
   two to a row on a narrow screen. */
.vc-grid.vc-row {{ grid-template-columns: none; grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr); align-items: stretch; }}
@media (max-width: 1099.98px) {{
  .vc-grid.vc-row {{ grid-auto-flow: row; grid-template-columns: repeat(2, minmax(0, 1fr)); }}
}}
@media (max-width: 700px) {{
  .vc-grid.vc-row {{ grid-template-columns: minmax(0, 1fr); }}
}}
.vc-title {{ font-size: 10px; letter-spacing: 0.08em; text-transform: uppercase;
            color: var(--muted); margin-bottom: 4px; }}
.vc-head {{ font-size: 15px; font-weight: 600; color: var(--text); line-height: 1.35; }}
.vc-detail {{ font-size: 12.5px; line-height: 1.5; color: var(--text); margin-top: 6px; }}
.vc-mean {{ font-family: var(--font-prose); font-size: 13px; line-height: 1.45;
           color: var(--text); opacity: 0.8; margin-top: 8px; padding-top: 7px;
           border-top: 1px solid var(--rule); }}
.vc-mean span {{ display: block; font-family: var(--font-ui); font-size: 9.5px;
                letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted);
                margin-bottom: 2px; opacity: 1; }}
.vc-warnings {{ border-left: 3px solid var(--flag); }}
.how-read {{ font-size: 12px; line-height: 1.5; color: var(--muted); max-width: 90ch;
            margin: 0.1rem 0 0.5rem; }}

/* The note is the one piece of prose, so it gets the reading face. Sized to sit in a
   column rather than across the page: at 15.5px over the full width it set a measure of
   around two hundred characters, which is twice what prose is read at, and it was the
   loudest thing on a tab whose subject is the boxes above it. */
.note {{ font-family: var(--font-prose); font-size: 13.5px; line-height: 1.5;
        max-width: 68ch; margin: 0.35rem 0 0.2rem; }}
/* The note is never bounded and never scrolls. It is the one piece of writing on the tab
   and the reason a reader opens it, so it is read at its own length and everything else
   is sized around it: the forward list beside it grows to match, and the changes band
   under it takes what is left. */
.note.note-fit {{ padding-right: 0.6rem; }}
.note h4 {{ font-family: var(--font-ui); font-size: 10.5px; letter-spacing: 0.09em;
           text-transform: uppercase; color: var(--muted); margin: 0.7rem 0 0.1rem; }}
.note ul {{ margin: 0.1rem 0; padding-left: 1.1rem; }}
.note li {{ margin: 0.05rem 0; }}
.byline {{ font-size: 11px; color: var(--muted); margin-top: 0.35rem; }}

/* Ask: a transcript, not a chat application. A question is the heading of its own answer,
   the answer is prose at a reading measure, and what it was read from folds beneath it,
   one line a read. No bubbles and no avatars: the rest of the terminal has neither, and
   a column of rounded balloons would be the one thing on the page dressed as a different
   product. */
/* The Ask tab's own page is a frame (components/askboard). A rerun dims what it has not
   drawn again yet, and an answer is a rerun of half a minute: the page stays lit. */
.st-key-askboard iframe {{ display: block; }}
.st-key-askboard, .st-key-askboard[data-stale] {{ opacity: 1 !important; }}
/* One measure for the question, its answer, its reads and the box, so the column has an
   edge: about seventy characters of the answer's size, which is the line a paragraph of
   figures is read at. */
.ask-q, .ask-reads, .ask-by,
[class*="st-key-ask_answer_"] [data-testid="stMarkdownContainer"],
[class*="st-key-ask_box_"] [data-testid="stChatInput"] {{ max-width: 41rem; }}
/* More room above a question than below it: it belongs to the answer under it. */
.ask-q {{ font-size: 15px; font-weight: 600; color: var(--text); line-height: 1.35;
         margin: 1.1rem 0 0.4rem; text-wrap: balance; }}
[class*="st-key-ask_answer_"] [data-testid="stMarkdownContainer"] {{
  font-size: 13.5px; line-height: 1.55; }}
[class*="st-key-ask_answer_"] [data-testid="stMarkdownContainer"] p {{ margin: 0 0 0.55rem; }}
[class*="st-key-ask_answer_"] [data-testid="stMarkdownContainer"] ul,
[class*="st-key-ask_answer_"] [data-testid="stMarkdownContainer"] ol {{
  margin: 0 0 0.55rem; padding-left: 1.1rem; }}
[class*="st-key-ask_answer_"] [data-testid="stMarkdownContainer"] li {{ margin: 0.15rem 0; }}
.ask-reads {{ margin: 0.15rem 0 0.6rem; }}
.ask-reads > summary {{ font-size: 11px; color: var(--muted); cursor: pointer;
                       list-style: none; padding: 0.15rem 0; }}
.ask-reads > summary::-webkit-details-marker {{ display: none; }}
.ask-reads > summary:hover, .ask-reads[open] > summary {{ color: var(--text); }}
.ask-reads > summary:focus {{ outline: none; }}
.ask-reads > summary:focus-visible {{ outline: 1px solid var(--rule-strong);
                                     outline-offset: 3px; }}
.ask-read {{ display: grid; grid-template-columns: 11.5rem minmax(0, 1fr) auto;
            gap: 0.75rem; align-items: baseline; padding: 0.3rem 0;
            border-top: 1px solid var(--rule); font-size: 11.5px; }}
.ask-read .t {{ color: var(--text); }}
.ask-read .a, .ask-read .d {{ font-family: var(--font-mono); font-size: 10.5px;
                             color: var(--muted); }}
.ask-read .a {{ overflow-wrap: anywhere; }}
.ask-read .d {{ white-space: nowrap; }}
.ask-read.err .d {{ color: var(--down); white-space: normal; text-align: right; }}
/* The question box: square and quiet like every other control, with the rule's colour
   for its focus ring in place of Streamlit's red. */
[class*="st-key-ask_box_"] {{ margin-top: 0.9rem; }}
[class*="st-key-ask_box_"] [data-testid="stChatInput"] > div {{
  border-radius: var(--radius) !important; border: 1px solid var(--rule-strong) !important;
  background: var(--panel) !important; box-shadow: none !important; }}
[class*="st-key-ask_box_"] [data-testid="stChatInput"] > div:focus-within {{
  border-color: var(--muted) !important; }}
[class*="st-key-ask_box_"] [data-testid="stChatInputTextArea"] {{
  font-family: var(--font-ui); font-size: 13.5px; color: var(--text);
  caret-color: var(--text); }}
[class*="st-key-ask_box_"] [data-testid="stChatInputTextArea"]::placeholder {{
  color: var(--muted); opacity: 1; }}
[class*="st-key-ask_box_"] [data-testid="stChatInputSubmitButton"] {{
  border-radius: var(--radius) !important; color: var(--muted); }}
[class*="st-key-ask_box_"] [data-testid="stChatInputSubmitButton"]:hover {{
  background: var(--rule) !important; color: var(--text); }}
/* The opening questions sit as a row of quiet controls and wrap rather than stretch. */
[class*="st-key-ask_starters_"] .stButton button {{ font-weight: 400; text-align: left; }}
/* The Trading tab's board. A panel is a section like any other, a rule and a caps label,
   with a body that scrolls inside itself so twelve panels are a board and not a scroll
   of twelve pages. No card and no border: the rule above each panel is the frame. */
[class*="st-key-td_body_"] {{ scrollbar-width: thin; padding-right: 0.35rem; }}
[class*="st-key-td_body_"]::-webkit-scrollbar {{ width: 5px; }}
[class*="st-key-td_body_"]::-webkit-scrollbar-thumb {{ background: var(--rule-strong); }}
/* The board is a grid twelve columns wide and as deep as its panels need, each row
   24 px with the house's 16 px between rows and columns (trading_view.GRID_COLS,
   ROW_PX, GAP_PX: the three are one fact, kept in step by a test). Where each panel
   sits is written per panel by trading_view.grid_css. */
.st-key-td_grid {{ display: grid !important; grid-template-columns: repeat(12, minmax(0, 1fr));
                  grid-auto-rows: 24px; gap: 16px !important; align-items: stretch; }}
/* A panel's box is exactly its cells. The app spaces a block holding a segmented
   control with margins (the price panel holds two), which here would leave the box short
   of its cells and the handles laid over it out of line. */
.st-key-td_grid > [data-testid="stLayoutWrapper"] {{ min-width: 0; min-height: 0;
  margin: 0 !important; align-self: stretch !important; }}
/* A panel fills its cells and keeps to them: its body scrolls, the panel never grows. */
[class*="st-key-td_p_"] {{ height: 100%; overflow: hidden; gap: 0.4rem !important; }}
/* A panel's body takes the height left under its rule, whatever the panel is sized to,
   and follows it while a corner is dragged. Python gives the body a height from the
   panel's rows; that is the first draw, and this is every size after it. */
[class*="st-key-td_p_"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-td_body_"]) {{
  flex: 1 1 0 !important; min-height: 0 !important; height: auto !important; }}
[class*="st-key-td_body_"] {{ height: 100% !important; max-height: none !important; }}
/* Where the panels sit, and the frame that moves them, take no room of their own. */
[data-testid="stElementContainer"]:has(.td-gridcss),
[data-testid="stElementContainer"]:has(iframe[title*="boardgrid"]) {{
  position: absolute !important; width: 0; height: 0; overflow: hidden; }}
.td-hint {{ margin: 0; align-self: center; }}
/* --- The Strategy page (strategy_page.py) ---------------------------------------- */
.sg-title {{ font-family: var(--font-ui); font-size: 0.95rem; font-weight: 700;
            letter-spacing: 0.22em; text-transform: uppercase; align-self: center;
            margin-right: auto; }}
.st-key-sg_head, .st-key-sg_controls, .st-key-sg_size_controls, .st-key-sg_lab_controls {{
  align-items: flex-end; gap: 1rem; }}
.sg-standing {{ border-left: 2px solid var(--flag); padding: 0.4rem 0.7rem;
               font-size: 12px; color: var(--text); background: var(--panel);
               margin: 0.4rem 0 0.2rem; }}
.sg-fig {{ margin-bottom: 0.4rem; }}
/* The chart's place before a stock is chosen: the price panel's frame and a faint grid,
   at the height the chart will take, so choosing one does not move the page. */
.sg-empty {{ height: 560px; border: 1px solid var(--rule); position: relative;
            background-color: var(--ground);
            background-image: linear-gradient(var(--rule) 1px, transparent 1px),
                              linear-gradient(90deg, var(--rule) 1px, transparent 1px);
            background-size: 100% 70px, 120px 100%; display: grid; place-items: center; }}
.sg-empty-in {{ background: var(--ground); padding: 0.8rem 1.2rem; text-align: center;
               border: 1px solid var(--rule-strong); max-width: 28rem; }}
.sg-empty-in .t {{ font-family: var(--font-ui); font-size: 0.9rem; letter-spacing: 0.18em;
                  text-transform: uppercase; color: var(--text); }}
.sg-empty-in .d {{ font-size: 12px; color: var(--muted); margin-top: 0.35rem; }}
.sg-hw {{ align-self: center; margin: 0 0 0.4rem; }}
.st-key-sg_pickrow_day, .st-key-sg_pickrow_swing, .st-key-sg_pickrow_growth {{ gap: 1rem; }}
.sg-h {{ font-size: 10.5px; color: var(--muted); text-transform: uppercase;
        letter-spacing: 0.12em; margin: 0.5rem 0 0.1rem; }}
.sg-list {{ font-size: 12px; }}
/* A row is the date and the line on top, and its figures and risk under the line, so it
   reads in a column a third of the page wide as well as in one the whole width. */
.sg-row {{ display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 0.55rem;
          row-gap: 0.15rem; padding: 0.32rem 0; border-bottom: 1px solid var(--rule); }}
.sg-row .d {{ flex: 0 0 72px; color: var(--muted); font-family: var(--font-mono);
             font-size: 11px; }}
.sg-row .t {{ flex: 1 1 calc(100% - 72px - 0.6rem); min-width: 0; }}
.sg-row .v {{ margin-left: calc(72px + 0.55rem); font-family: var(--font-mono);
             font-size: 11px; }}
.sg-row .sg-risk {{ margin-left: auto; }}
.sg-row .m, .sg-lab .m {{ color: var(--muted); }}
.sg-row .up {{ color: var(--up); }}
.sg-row .dn {{ color: var(--down); }}
.sg-row a, .sg-lab a {{ color: inherit; }}
.sg-tk {{ font-family: var(--font-mono); font-weight: 600; text-decoration: none; }}
.sg-tk:hover {{ text-decoration: underline; }}
.sg-quiet .sg-row {{ opacity: 0.8; }}
.sg-risk {{ font-family: var(--font-mono); font-size: 10px; text-transform: uppercase;
           letter-spacing: 0.06em; padding: 0 0.3rem; border: 1px solid var(--rule-strong);
           border-radius: var(--radius-small); color: var(--muted); cursor: help; }}
.sg-risk.high {{ color: var(--down); border-color: var(--down); }}
.sg-risk.low {{ color: var(--up); border-color: var(--up); }}
/* The Hunt deck (strategy_view.deck_html): the whole tab in one grid the height of the
   window, the moves and the price against the book first, the three horizons beside them,
   each column scrolling on its own under a sticky head. */
.sg-deck {{ display: grid; column-gap: 22px; margin-top: 4px;
           grid-template-columns: minmax(0, 1.2fr) repeat(3, minmax(0, 1fr));
           height: calc(100dvh - 184px); min-height: 460px; }}
.sg-deck.sg-deck3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); height: auto; }}
.sg-cell {{ min-height: 0; overflow-y: auto; overscroll-behavior: contain;
           scrollbar-width: thin; padding-right: 4px; }}
.sg-cell > .ki-sec {{ position: sticky; top: 0; z-index: 1; background: var(--ground);
                     margin-top: 0; }}
@media (max-width: 1099.98px) {{
  .sg-deck {{ grid-template-columns: repeat(2, minmax(0, 1fr)); height: auto; row-gap: 22px; }}
  .sg-cell {{ overflow: visible; }}
}}
@media (max-width: 699.98px) {{ .sg-deck {{ grid-template-columns: minmax(0, 1fr); }} }}
.sg-hblock + .sg-hblock {{ margin-top: 10px; }}
.sg-hsub {{ display: flex; align-items: baseline; justify-content: space-between;
           font-size: 10px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase;
           color: var(--muted); margin: 6px 0 2px; }}
.sg-hsub .c {{ font-family: var(--font-mono); letter-spacing: 0; white-space: nowrap;
            padding-left: 8px; }}
.sg-hr {{ display: grid; grid-template-columns: 72px minmax(0, 1fr) auto; gap: 0 8px;
         align-items: center; height: 22px; border-bottom: 1px solid var(--rule);
         font-size: 12px; }}
.sg-hr .d {{ font-family: var(--font-mono); font-size: 11px; color: var(--muted);
            white-space: nowrap; cursor: help; }}
.sg-hr .d.x {{ color: var(--text); font-weight: 600; }}
.sg-hr .d.g {{ color: var(--text); }}
.sg-hr .d .dd {{ color: var(--muted); font-weight: 400; margin-left: 2px; }}
/* A trial's ticker and drug open its card; the rest of a company's row folds it. */
.sg-hr a.sg-ev {{ color: inherit; text-decoration: none; }}
.sg-hr a.sg-ev:hover, .sg-hr a.sg-tk:hover {{ text-decoration: underline;
  text-decoration-color: var(--rule-strong); text-underline-offset: 2px; }}
.sg-unsized > summary, .sg-quiet > summary {{ color: var(--muted); }}
.sg-quiet .sg-hr {{ opacity: 0.75; }}
/* The next 90 days, drawn as an instrument line under the controls: a caps key, an axis
   with month and week ticks, FDA days in FDA blue and company days in paper white. */
.sg-linebox {{ margin: 4px 0 6px; padding-bottom: 4px; border-bottom: 1px solid var(--rule); }}
.sg-line {{ display: block; max-height: 48px; overflow: visible; }}
.sg-line .tl-k {{ font-family: var(--font-ui); font-size: 11px; font-weight: 700;
  letter-spacing: 0.055em; fill: var(--text); }}
.sg-line .tl-m {{ font-family: var(--font-ui); font-size: 9.5px; font-weight: 600;
  letter-spacing: 0.08em; fill: var(--muted); }}
.sg-line .tl-ax {{ stroke: var(--rule-strong); stroke-width: 1; }}
.sg-line .tl-wk {{ stroke: var(--rule-strong); stroke-width: 1; opacity: 0.6; }}
.sg-line .tl-now {{ stroke: var(--text); stroke-width: 1.5; }}
.sg-line .tl-t {{ font-family: var(--font-mono); font-size: 10px; font-weight: 600;
  fill: var(--text); }}
.sg-line .tl-c {{ font-family: var(--font-mono); font-size: 9.5px; fill: var(--muted); }}
.sg-line .tl-p rect {{ fill: color-mix(in oklab, var(--text) 45%, var(--ground)); }}
.sg-line .tl-p:hover rect {{ fill: var(--text); }}
.sg-line .tl-p:hover text {{ fill: var(--text); }}
.sg-line .tl-d {{ stroke-width: 1.25; cursor: pointer; transition: fill-opacity 120ms linear; }}
.sg-line .tl-d.fda {{ fill: var(--fda); fill-opacity: 0.6; stroke: var(--fda); }}
.sg-line .tl-d.co {{ fill: var(--text); fill-opacity: 0.45; stroke: var(--text); }}
.sg-line .tl-d.none {{ fill-opacity: 0; stroke: var(--muted); }}
.sg-line a:hover .tl-d, .sg-line a:focus-visible .tl-d {{ fill-opacity: 0.95; }}
/* Phase tags take the phase ramp, decisions FDA blue and readouts violet. The tag's own
   word is the second signal; the ramp only makes Ph3 and Ph1 findable at a glance. */
.sg-hr .ph.p1, .sg-card .ph.p1 {{ color: color-mix(in oklab, var(--phase-1) 60%, var(--text));
  border-color: var(--phase-1); }}
.sg-hr .ph.p2, .sg-card .ph.p2 {{ color: color-mix(in oklab, var(--phase-2) 70%, var(--text));
  border-color: var(--phase-2); }}
.sg-hr .ph.p3, .sg-card .ph.p3 {{ color: var(--phase-3);
  border-color: color-mix(in oklab, var(--phase-3) 70%, var(--ground)); }}
.sg-hr .ph.fda, .sg-card .ph.fda {{ color: var(--fda);
  border-color: color-mix(in oklab, var(--fda) 70%, var(--ground)); }}
.sg-hr .ph.rd, .sg-card .ph.rd {{ color: var(--purple-book);
  border-color: color-mix(in oklab, var(--purple-book) 70%, var(--ground)); }}
/* Folds open with the house chevron, drawn, not typed. */
.sg-hmore > summary {{ display: flex; align-items: center; gap: 7px; }}
.sg-hmore > summary::before {{ content: ""; width: 4px; height: 4px; flex: 0 0 auto;
  border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor;
  transform: rotate(-45deg); transition: transform 140ms ease-out; }}
.sg-hmore[open] > summary::before {{ transform: rotate(45deg); }}
.sg-cell {{ scrollbar-color: var(--rule-strong) transparent; }}
.sg-cell::-webkit-scrollbar {{ width: 6px; }}
.sg-cell::-webkit-scrollbar-thumb {{ background: var(--rule-strong); }}
/* One trial's readout in the popup: a head, the verdict, a strip of four figures on
   hairlines, then the lines. Not a card: the popup is already the overlay. */
.sg-card {{ margin: 0 0 14px; font-family: var(--font-ui); }}
.sg-card .sg-ch {{ display: flex; align-items: baseline; gap: 10px; }}
.sg-card .sg-ct {{ font-family: var(--font-mono); font-weight: 600; font-size: 15px; }}
.sg-card .sg-cn {{ font-size: 15px; font-weight: 600; }}
.sg-card .ph {{ font-family: var(--font-mono); font-size: 10px; border: 1px solid var(--rule-strong);
  border-radius: var(--radius-small); padding: 0 4px; position: relative; top: -1px; }}
.sg-card .sg-cs {{ color: var(--muted); font-size: 12px; margin: 3px 0 10px; }}
.sg-card .sg-cv {{ font-size: 14px; font-weight: 600; margin-bottom: 10px; }}
.sg-card .sg-kpi {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
  border-top: 1px solid var(--rule-strong); border-bottom: 1px solid var(--rule);
  margin-bottom: 12px; }}
.sg-card .sg-k {{ padding: 7px 12px 8px; display: flex; flex-direction: column; gap: 2px; }}
.sg-card .sg-k + .sg-k {{ border-left: 1px solid var(--rule); }}
.sg-card .sg-k:first-child {{ padding-left: 0; }}
.sg-card .sg-k .k {{ font-size: 9.5px; font-weight: 600; letter-spacing: 0.08em;
  text-transform: uppercase; color: var(--muted); }}
.sg-card .sg-k .f {{ font-family: var(--font-mono); font-size: 17px; font-weight: 600;
  font-variant-numeric: tabular-nums; line-height: 22px; }}
.sg-card .sg-k .f.none {{ color: var(--muted); font-weight: 400; }}
.sg-card .sg-k .m {{ font-size: 10.5px; color: var(--muted); }}
.sg-card dl {{ display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 7px 12px;
  margin: 0; font-size: 12.5px; line-height: 1.45; }}
.sg-card dt {{ color: var(--muted); font-size: 9.5px; font-weight: 600; letter-spacing: 0.08em;
  text-transform: uppercase; padding-top: 2px; }}
.sg-card dd {{ margin: 0; }}
.sg-card dd a {{ color: var(--up); text-decoration: none; }}
.sg-card dd a:hover {{ text-decoration: underline; text-underline-offset: 2px; }}
.sg-card .sg-cq {{ font-family: var(--font-prose); font-size: 13.5px; line-height: 1.5;
  color: var(--text); margin: 6px 0 0; padding: 0 0 0 10px; max-width: 74ch;
  border-left: 1px solid var(--rule-strong); }}
@media (max-width: 699.98px) {{
  .sg-card .sg-kpi {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .sg-card .sg-k:nth-child(3) {{ border-left: 0; padding-left: 0; }}
}}
.sg-hr .n {{ min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
            color: var(--text); }}
.sg-hr .n .sg-tk {{ color: var(--text); text-decoration: none; }}
.sg-hr .n .sg-tk:hover {{ text-decoration: underline; text-underline-offset: 2px; }}
.sg-hr .w {{ color: var(--muted); font-size: 11.5px; }}
.sg-hr .ph {{ font-family: var(--font-mono); font-size: 9.5px; color: var(--muted);
             border: 1px solid var(--rule-strong); border-radius: var(--radius-small);
             padding: 0 3px; }}
.sg-hr .sg-n {{ font-family: var(--font-mono); font-size: 10px; color: var(--text);
               background: var(--panel); border-radius: var(--radius-small); padding: 0 4px; }}
.sg-hr .v {{ font-family: var(--font-mono); font-size: 11px; color: var(--text);
            text-align: right; white-space: nowrap; }}
.sg-hr .v.none {{ color: var(--muted); }}
.sg-hr .v.b {{ font-weight: 600; }}
.sg-hr .v.l {{ color: var(--muted); }}
.sg-hr:hover {{ background: var(--panel); }}
/* An event row carries two figures: the book's stake and the options' priced move. */
/* Event, move and gate rows name the drug in a cell of its own: beside the ticker on a
   wide screen, on a second line under it on a narrow one. */
.sg-hr.ev, .sg-hr.mv, .sg-hr.gp {{ column-gap: 6px; }}
.sg-hr.ev {{ grid-template-columns: 72px auto minmax(0, 1fr) 42px 46px;
            grid-template-areas: "d n w a1 a2"; }}
.sg-hr.mv {{ grid-template-columns: 72px auto minmax(0, 1fr) 46px 34px 54px;
            grid-template-areas: "d n w a1 a2 a3"; }}
.sg-hr.gp {{ grid-template-columns: 72px auto minmax(0, 1fr) 38px 46px;
            grid-template-areas: "d n w a1 a2"; }}
.sg-hr:is(.ev, .mv, .gp) > .d {{ grid-area: d; }}
.sg-hr:is(.ev, .mv, .gp) > .n {{ grid-area: n; overflow: visible; }}
.sg-hr:is(.ev, .mv, .gp) > .w {{ grid-area: w; min-width: 0; white-space: nowrap;
                                overflow: hidden; text-overflow: ellipsis; }}
.sg-hr:is(.ev, .mv, .gp) > .a1 {{ grid-area: a1; }}
.sg-hr:is(.ev, .mv, .gp) > .a2 {{ grid-area: a2; }}
.sg-hr:is(.ev, .mv, .gp) > .a3 {{ grid-area: a3; }}
.sg-hr .n .sg-tk + .sg-n {{ margin-left: 4px; }}
.sg-hr.h {{ height: 16px; border-bottom-color: var(--rule-strong); }}
.sg-hr.h .v {{ font-family: var(--font-ui); font-size: 9.5px; letter-spacing: 0.07em;
              text-transform: uppercase; color: var(--muted); cursor: help; font-weight: 400; }}
.sg-hr.h:hover {{ background: none; }}
.sg-hr.sub {{ height: 20px; border-bottom-color: var(--rule-faint); }}
.sg-hr.sub .n {{ padding-left: 10px; }}
.sg-hr .sg-ox {{ font-size: 10px; color: var(--flag); border: 1px solid var(--flag);
                border-radius: var(--radius-small); padding: 0 3px; cursor: help; }}
/* A company with several trials: its key trial is the summary, the rest fold under it. */
.sg-co > summary {{ list-style: none; cursor: pointer; display: block; }}
.sg-co > summary::-webkit-details-marker {{ display: none; }}
.sg-co[open] > summary .sg-hr {{ background: var(--panel); }}
.sg-co-body {{ border-left: 2px solid var(--rule-strong); margin-left: 2px; }}
.sg-hmore > summary {{ list-style: none; cursor: pointer; font-size: 11.5px;
                      color: var(--muted); padding: 4px 0 0; width: max-content; }}
.sg-hmore > summary::-webkit-details-marker {{ display: none; }}
.sg-hmore > summary:hover {{ color: var(--text); }}
.sg-hmore[open] > summary {{ padding-bottom: 2px; }}
/* Under 1600px a column is too narrow for the drug beside the ticker: the drug takes a
   second line, the figures stay on the first. */
@media (max-width: 1599.98px) {{
  .sg-hr.ev, .sg-hr.mv, .sg-hr.gp {{ height: auto; padding: 3px 0 2px; row-gap: 1px; }}
  .sg-hr.ev {{ grid-template-columns: 72px minmax(0, 1fr) 42px 46px;
              grid-template-areas: "d n a1 a2" ". w w w"; }}
  .sg-hr.mv {{ grid-template-columns: 72px minmax(0, 1fr) 46px 34px 50px;
              grid-template-areas: "d n a1 a2 a3" ". w w w w"; }}
  .sg-hr.gp {{ grid-template-columns: 72px minmax(0, 1fr) 38px 46px;
              grid-template-areas: "d n a1 a2" ". w w w"; }}
  .sg-hr.h {{ height: 16px; padding: 0; }}
  .sg-hr.h > .w {{ display: none; }}
}}
.sg-foot {{ font-size: 11px; color: var(--muted); margin-top: 6px; }}
.sg-foot > summary {{ cursor: pointer; white-space: nowrap; overflow: hidden;
                     text-overflow: ellipsis; }}
.sg-foot[open] > summary {{ white-space: normal; }}
.sg-foot .sg-standing {{ margin-top: 0.4rem; }}
.st-key-sg_head {{ gap: 0.6rem; flex-wrap: wrap; }}
.st-key-sg_head [data-testid="stSelectbox"] {{ max-width: 220px; min-width: 150px; }}
.sg-pickname {{ font-size: 14px; }}
.sg-pickname b {{ font-family: var(--font-mono); }}
.sg-size {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
           gap: 0.6rem; margin: 0.4rem 0; }}
.sg-tile {{ background: var(--panel); border: 1px solid var(--rule); padding: 0.5rem 0.7rem; }}
.sg-tile .k {{ font-size: 11px; color: var(--muted); }}
.sg-tile .v {{ font-family: var(--font-mono); font-size: 1.05rem; margin-top: 0.15rem; }}
.sg-lab {{ font-size: 12px; overflow-x: auto; }}
.sg-lab-row {{ display: grid; align-items: baseline; column-gap: 0.5rem; padding: 0.28rem 0;
              grid-template-columns: 9rem 4.5rem minmax(12rem, 1fr) repeat(6, 4.6rem) 4rem;
              border-bottom: 1px solid var(--rule); min-width: 52rem; }}
.sg-lab-head {{ color: var(--muted); font-size: 10.5px; text-transform: lowercase; }}
.sg-lab-row .h, .sg-lab-row .sg-c {{ text-align: center; }}
.sg-lab-row .n {{ font-family: var(--font-mono); text-align: right; }}
.sg-c.yes {{ color: var(--up); }}
.sg-c.no {{ color: var(--muted); }}
.sg-c.unk {{ color: var(--flag); }}
/* --- The Strategy lab's own rows (lab_view.py) --------------------------------------- */
.st-key-sg_lead_controls, .st-key-sg_pickrow, .st-key-sg_new {{ align-items: flex-end;
  gap: 1rem; }}
[class*="st-key-sg_rule_"], [class*="st-key-sg_read_"] {{ align-items: flex-end;
  gap: 0.8rem; flex-wrap: wrap; }}
.lb-tagline {{ margin: 0.1rem 0 0.3rem; }}
.lb-rows {{ font-size: 12px; }}
.lb-row {{ display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 0.6rem;
          row-gap: 0.1rem; padding: 0.3rem 0; border-bottom: 1px solid var(--rule); }}
.lb-row .lb-day {{ flex: 0 0 76px; color: var(--muted); font-family: var(--font-mono);
                  font-size: 11px; }}
.lb-row .lb-name {{ flex: 0 0 auto; font-family: var(--font-mono); font-weight: 600; }}
.lb-row .lb-words {{ flex: 1 1 18rem; min-width: 0; }}
.lb-row .lb-meta {{ flex: 1 1 100%; margin-left: calc(76px + 0.6rem); color: var(--muted); }}
.lb-reg .lb-meta {{ margin-left: 0; }}
.lb-st {{ font-family: var(--font-mono); font-size: 10px; text-transform: uppercase;
         border: 1px solid var(--rule-strong); padding: 0 0.3rem; color: var(--muted); }}
.lb-st.passed {{ color: var(--up); border-color: var(--up); }}
.lb-st.dropped {{ color: var(--muted); text-decoration: line-through; }}
.lb-st.registered, .lb-st.open {{ color: var(--flag); border-color: var(--flag); }}
.lb-st.forward-only {{ color: var(--text); }}
.lb-sentence {{ font-family: var(--font-prose); font-size: 1.05rem; margin: 0.5rem 0 0.3rem;
               color: var(--text); }}
.lb-warn {{ border-left: 2px solid var(--flag); padding: 0.3rem 0.6rem; font-size: 12px;
           background: var(--panel); margin: 0.3rem 0; }}
.lb-flash {{ border-left: 2px solid var(--up); padding: 0.3rem 0.6rem; font-size: 12px;
            background: var(--panel); margin: 0.3rem 0; }}
.lb-verdict {{ font-size: 12.5px; margin: 0.4rem 0; }}
.lb-verdict .lb-v {{ font-family: var(--font-ui); font-weight: 700; text-transform: uppercase;
                    letter-spacing: 0.08em; margin-right: 0.4rem; }}
.lb-verdict.no .lb-v {{ color: var(--muted); }}
.lb-verdict.pass .lb-v {{ color: var(--up); }}
.lb-stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
            gap: 0.5rem; margin: 0.5rem 0; }}
.lb-stat {{ background: var(--panel); border: 1px solid var(--rule); padding: 0.45rem 0.6rem; }}
.lb-stat .k {{ font-size: 11px; color: var(--muted); }}
.lb-stat .v {{ font-family: var(--font-mono); font-size: 1.05rem; margin-top: 0.1rem; }}
.lb-stat .n {{ font-size: 10.5px; color: var(--muted); margin-top: 0.1rem; }}
.sg-sub {{ font-size: 11px; color: var(--muted); text-transform: uppercase;
          letter-spacing: 0.06em; margin: 0.2rem 0 0.3rem; }}
/* News to value: each event, what it moved and by how much a share, or why nothing. */
.nv-counts {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
             gap: 0; border: 1px solid var(--rule); background: var(--panel);
             margin: 0.3rem 0 0.15rem; }}
.nv-count {{ padding: 0.5rem 0.7rem; border-left: 1px solid var(--rule); min-width: 0; }}
.nv-count:first-child {{ border-left: none; }}
.nv-n {{ font-family: var(--font-mono); font-size: 1.3rem; color: var(--text); }}
.nv-count.ok .nv-n {{ color: var(--up); }}
.nv-count.warn .nv-n {{ color: var(--flag); }}
.nv-count.bad .nv-n {{ color: var(--down); }}
.nv-count.m .nv-n {{ color: var(--muted); }}
.nv-k {{ font-size: 11px; color: var(--muted); }}
.nv-sub {{ font-size: 11px; color: var(--muted); margin: 0.1rem 0 0.4rem; }}
.nv-head {{ display: flex; align-items: baseline; gap: 0.6rem; margin: 0.7rem 0 0.15rem;
           padding-left: 0.55rem; border-left: 3px solid var(--rule-strong); }}
.nv-head.nv-moved {{ border-left-color: var(--up); }}
.nv-head.nv-waiting {{ border-left-color: var(--flag); }}
.nv-head.nv-reversed {{ border-left-color: var(--down); }}
.nv-tk {{ font-family: var(--font-mono); font-weight: 700; font-size: 12px; flex: 0 0 auto; }}
.nv-when {{ font-family: var(--font-mono); font-size: 11px; color: var(--muted); flex: 0 0 auto; }}
.nv-title {{ font-size: 12.5px; min-width: 0; overflow-wrap: anywhere; }}
.nv-title a, .nv-nothing a {{ color: var(--text); text-decoration: none;
                              border-bottom: 1px solid var(--rule-strong); }}
.nv-item {{ padding: 0.15rem 0 0.15rem 0.9rem; }}
.nv-lead {{ font-size: 12.5px; }}
.nv-v {{ font-family: var(--font-mono); }}
.nv-fx {{ font-family: var(--font-mono); font-size: 11.5px; color: var(--text); margin-top: 0.1rem; }}
.nv-why {{ font-size: 11px; color: var(--muted); line-height: 1.4; margin-top: 0.1rem;
          max-width: 92ch; }}
.nv-also {{ padding-left: 0.9rem; }}
.nv-rule {{ font-family: var(--font-mono); font-size: 10px; color: var(--muted); }}
.nv-chip {{ display: inline-block; font-size: 9.5px; font-weight: 600; letter-spacing: 0.04em;
           text-transform: uppercase; padding: 0 0.35rem; margin-left: 0.3rem;
           border: 1px solid currentColor; border-radius: var(--radius); vertical-align: 1px; }}
.nv-chip.ok {{ color: var(--up); }}
.nv-chip.warn {{ color: var(--flag); }}
.nv-chip.bad {{ color: var(--down); }}
.nv-chip.m {{ color: var(--muted); }}
.nv-nothing {{ margin: 0; padding-left: 1rem; font-size: 12px; max-height: 26rem; overflow-y: auto; }}
.nv-nothing li {{ margin: 0.25rem 0 !important; }}
.nv-rules {{ border-collapse: collapse; font-size: 11.5px; margin: 0.3rem 0; }}
.nv-rules th {{ text-align: left; font-weight: 600; color: var(--muted); font-size: 10.5px;
               padding: 0.15rem 0.8rem 0.15rem 0; border-bottom: 1px solid var(--rule); }}
.nv-rules td {{ padding: 0.15rem 0.8rem 0.15rem 0; font-family: var(--font-mono);
               border-bottom: 1px solid var(--rule); }}
/* Book and data: sources in lineage order, then the checks as tiles. */
.bd-cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 0; border: 1px solid var(--rule); background: var(--panel);
            margin: 0.3rem 0 0.6rem; }}
.bd-card {{ position: relative; padding: 0.55rem 0.7rem 0.6rem; font-size: 11.5px;
           border-left: 1px solid var(--rule); min-width: 0; }}
.bd-card:first-child {{ border-left: none; }}
.bd-arrow {{ position: absolute; left: -6px; top: 0.55rem; color: var(--muted);
            background: var(--panel); line-height: 1; }}
.bd-h {{ font-weight: 600; font-size: 12px; margin-bottom: 0.2rem; display: flex;
        align-items: center; gap: 0.35rem; }}
.bd-dot {{ width: 7px; height: 7px; border-radius: 50%; background: var(--up);
          flex: 0 0 7px; }}
.bd-card.warn .bd-dot {{ background: var(--flag); }}
.bd-card.bad .bd-dot {{ background: var(--down); }}
.bd-l {{ color: var(--text); margin-top: 0.08rem; overflow-wrap: anywhere; }}
.bd-m {{ color: var(--muted); }}
.bd-w {{ color: var(--flag); }}
.bd-more {{ margin-top: 0.3rem; }}
.bd-more summary {{ cursor: pointer; color: var(--muted); font-size: 11px; }}
.bd-more ul, .bd-list {{ margin: 0.3rem 0 0; padding-left: 1rem; font-size: 11px;
                        max-height: 16rem; overflow-y: auto; }}
.bd-src {{ font-family: var(--font-mono); }}
.bd-list li, .bd-more li {{ font-size: 11.5px !important; margin: 0.1rem 0 !important;
                          line-height: 1.35; }}
.bd-tiles {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
            gap: 0.5rem; margin: 0.3rem 0 0.6rem; align-items: start; }}
.bd-tile {{ background: var(--panel); border: 1px solid var(--rule);
           padding: 0.55rem 0.7rem; min-width: 0; }}
.bd-tile summary {{ cursor: pointer; list-style: none; }}
.bd-tile summary::-webkit-details-marker {{ display: none; }}
.bd-tile[open] {{ grid-column: 1 / -1; }}
.bd-fig {{ font-family: var(--font-mono); font-size: 1.35rem; color: var(--up); }}
.bd-tile.warn .bd-fig {{ color: var(--flag); }}
.bd-tile.pending .bd-fig {{ color: var(--muted); }}
.bd-of {{ font-size: 0.85rem; color: var(--muted); }}
.bd-lab {{ font-size: 11.5px; margin-top: 0.1rem; }}
.bd-note {{ font-size: 10.5px; color: var(--muted); margin-top: 0.2rem; }}
.lb-table {{ font-size: 12px; border-collapse: collapse; width: 100%; }}
/* The Investment Portfolio's holdings: weight as a bar, the five signal ranks as pips. */
.pf-table td {{ vertical-align: middle; white-space: nowrap; }}
.pf-table td .up {{ color: var(--up); }}
.pf-table td .down {{ color: var(--down); }}
.pf-table .pf-na, .pf-table .pf-co {{ color: var(--muted); font-family: var(--font-ui); }}
.pf-table .pf-name {{ margin-left: 0.5rem; color: var(--muted); font-family: var(--font-ui);
                     font-size: 11px; }}
.pf-wcol {{ min-width: 9rem; }}
.pf-w {{ display: inline-block; width: 3rem; }}
.pf-bar {{ display: inline-block; width: 5rem; height: 6px; background: var(--rule);
          vertical-align: middle; }}
.pf-bar i {{ display: block; height: 100%; background: var(--text); }}
.pf-pips {{ display: inline-flex; align-items: flex-end; gap: 2px; height: 14px; }}
.pf-pip {{ display: block; width: 5px; background: var(--muted); }}
.pf-pip.neutral {{ background: repeating-linear-gradient(45deg, var(--muted) 0 1px,
                  transparent 1px 3px); height: 14px !important; }}
@media (max-width: 760px) {{ .pf-table {{ display: block; overflow-x: auto; }} }}
.lb-table th {{ color: var(--muted); font-weight: 500; text-align: left;
               border-bottom: 1px solid var(--rule); padding: 0.25rem 0.4rem; }}
.lb-table td {{ font-family: var(--font-mono); padding: 0.25rem 0.4rem;
               border-bottom: 1px solid var(--rule); }}
/* A list on the board runs in a panel that can be a sixth of the page wide (three across,
   beside the Ask box) or all of it (one across). The feed's four columns in a row left the
   headline a few characters at the narrow end, so a row is measured against its own
   panel: narrow, it is the date and the headline, with the qualifier and the tag on a
   line under them; from about 35rem it is the date, the headline and the tag in columns,
   as the feed is elsewhere. */
[class*="st-key-td_body_"] {{ container-type: inline-size; }}
.td-list .fitem {{ display: flex; flex-wrap: wrap; align-items: baseline;
                  column-gap: 0.6rem; row-gap: 0.1rem; }}
.td-list .fitem .d {{ flex: 0 0 72px; }}
.td-list .fitem .t {{ flex: 1 1 calc(100% - 72px - 0.6rem); min-width: 0; }}
.td-list .fitem .why {{ flex: 0 1 auto; margin-left: calc(72px + 0.6rem);
                       white-space: normal; }}
.td-list .fitem .why:empty {{ display: none; }}
.td-list .fitem .s {{ flex: 0 1 auto; margin-left: auto; white-space: normal;
                     text-align: right; }}
@container (min-width: 35rem) {{
  .td-list .fitem {{ display: grid; row-gap: 0.1rem;
                    grid-template-columns: 72px minmax(0, 1fr) minmax(0, 8.5rem); }}
  .td-list .fitem .d {{ grid-column: 1; grid-row: 1; }}
  .td-list .fitem .t {{ grid-column: 2; grid-row: 1; }}
  .td-list .fitem .s {{ grid-column: 3; grid-row: 1; margin-left: 0; }}
  .td-list .fitem .why {{ grid-column: 2; grid-row: 2; margin-left: 0; }}
}}
/* A panel leads with its figure. It is drawn at about the panel's width and stretched
   the rest of the way, so the type stays near its drawn size. */
.td-fig {{ margin: 0.1rem 0 0.45rem; }}
.td-fig svg .unit {{ transition: opacity 100ms linear; }}
.td-fig svg g:hover .unit {{ opacity: 0.6; }}
/* The items named under a figure: a tag for the kind, the date, the headline. A rail in
   the colour of the row it sits in on the figure, so the two read as one thing; the tag
   beside it says the same in words. Raised panel and a hairline, as a lead box is. */
.td-leads {{ display: grid; gap: 4px; margin: 0 0 0.45rem;
            grid-template-columns: repeat(auto-fit, minmax(13.5rem, 1fr)); }}
.td-lead {{ --accent: var(--rule-strong); display: grid; grid-template-columns: 1fr auto;
           column-gap: 0.5rem; row-gap: 0.15rem; padding: 0.4rem 0.55rem 0.45rem;
           background: var(--panel); border: 1px solid var(--rule);
           border-left: 2px solid var(--accent); color: inherit; text-decoration: none;
           transition: border-color 120ms linear; }}
/* A lead that opens a source reads as itself, not as a link: Streamlit's markdown gives
   every anchor the link colour and an underline, and its rule outranks a single class. */
a.td-lead, a.td-lead:visited, a.td-lead:hover {{ color: inherit !important;
                                                text-decoration: none !important; }}
a.td-lead:hover {{ border-color: var(--rule-strong); border-left-color: var(--accent); }}
a.td-lead:hover .t {{ color: var(--up); }}
.td-lead .k {{ font-family: var(--font-mono); font-size: 9.5px; letter-spacing: 0.06em;
              text-transform: uppercase; color: var(--muted); }}
.td-lead .d {{ font-family: var(--font-mono); font-size: 10px; color: var(--muted);
              white-space: nowrap; }}
.td-lead .t {{ grid-column: 1 / -1; font-family: var(--font-ui); font-size: 12.5px;
              line-height: 1.35; color: var(--text); display: -webkit-box;
              -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
.td-lead.td-high, .td-lead.td-pulse {{ --accent: var(--flag); }}
.td-lead.td-medium, .td-lead.td-company {{ --accent: var(--text); }}
.td-lead.td-low, .td-lead.td-filing {{ --accent: var(--muted); }}
.td-lead.td-fda {{ --accent: var(--fda); }}
/* What the changes were, counted: a figure and its kind, a row of them that wraps. */
.td-kinds {{ display: flex; flex-wrap: wrap; gap: 0.2rem 0.9rem; margin: 0 0 0.5rem; }}
.td-kind {{ font-family: var(--font-ui); font-size: 11px; color: var(--muted);
           white-space: nowrap; }}
.td-kind b {{ font-family: var(--font-mono); font-weight: 600; color: var(--text);
             margin-right: 0.3rem; }}
/* The nearest dated events, as tiles: how far off, the date, what it is. */
.tiles.td-next {{ grid-template-columns: repeat(auto-fit, minmax(8.5rem, 1fr));
                 margin: 0 0 0.45rem; }}
.tiles.td-next .v {{ font-size: 0.95rem; }}
.tiles.td-next .n {{ display: -webkit-box; -webkit-line-clamp: 2;
                    -webkit-box-orient: vertical; overflow: hidden; }}
/* The whole list, folded. Its handle is a control, so it reads as one: Slate, and Paper
   White when it is open or under the pointer. */
.note-d.td-all {{ margin: 0 0 0.3rem; }}
.note-d.td-all > summary {{ font-family: var(--font-ui); font-size: 11px;
                           letter-spacing: 0; text-transform: none; color: var(--muted);
                           border-bottom: 1px dotted var(--rule-strong); }}
.note-d.td-all > summary:hover, .note-d.td-all[open] > summary {{ color: var(--text); }}
.note-d.td-all[open] > summary {{ margin-bottom: 0.3rem; }}
/* The price panel: the window's control and its figures on one line. The control is a
   row of five two-character choices, so it is drawn at the height of a chip and not of a
   form control; the figures beside it are set small and in a line. */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-td_pricectl_"]) {{ margin: 0 !important; }}
[class*="st-key-td_pricectl_"] {{ flex-wrap: wrap; row-gap: 0.2rem; column-gap: 1rem !important; }}
[class*="st-key-td_pricectl_"] [data-testid="stButtonGroup"] button {{
  min-height: 22px !important; height: 22px; padding: 0 0.5rem !important;
  font-size: 10.5px !important; font-family: var(--font-mono); }}
[class*="st-key-td_pricectl_"] [data-testid="stElementContainer"] {{ width: auto !important; }}
.td-stats {{ margin: 0; flex-wrap: wrap; gap: 0.2rem 1.1rem; }}
.td-stats .stat .k {{ font-size: 9.5px; }}
.td-stats .stat .v {{ font-size: 0.92rem; }}
.td-legend {{ margin-top: 0; }}
/* Fundamentals: one grid of tiles that wraps to the panel's width, seven across on a
   panel the board's width. */
.tiles.td-ftiles {{ grid-template-columns: repeat(auto-fill, minmax(9.4rem, 1fr));
                   margin: 0.1rem 0 0; border-top: 0; }}
/* A tile keeps to its cell: a label too long for it ends in an ellipsis, and the whole
   label is the tile's hover. */
.tiles.td-ftiles > div {{ border-bottom: 1px solid var(--rule); padding-left: 0.7rem;
                         min-width: 0; overflow: hidden; }}
.tiles.td-ftiles .k, .tiles.td-ftiles .n {{ white-space: nowrap; overflow: hidden;
                                          text-overflow: ellipsis; }}
.tiles.td-ftiles .row {{ column-gap: 0.4rem; }}
.tiles.td-ftiles .v {{ font-size: 1.05rem; }}
.tiles.td-ftiles .d {{ font-size: 10.5px; }}
.tiles.td-ftiles .n {{ font-size: 10px; margin-top: 2px; }}
/* The board's two menus. A group of kinds is a caps label, as a section is; a row of
   the arranger names its panel in the text colour. */
.td-group {{ font-family: var(--font-ui); font-size: 9.5px; letter-spacing: 0.08em;
            text-transform: uppercase; color: var(--muted); margin: 0.5rem 0 0.1rem; }}
.td-arr {{ font-family: var(--font-ui); font-size: 12.5px; color: var(--text); }}
/* The arranger is six columns wide, a name, a company and four controls, and a
   popover's own width left the company two letters. */
[data-testid="stPopoverBody"]:has(.td-arr) {{ min-width: 33rem; }}
.td-said {{ color: var(--text); margin: 0 0 0.4rem; }}
/* The Ask box as a panel. A conversation, set quietly: the question right-aligned on the
   raised tone, the answer as prose under a green rail that says it is the book's, what
   it was read from folded under that. The transcript scrolls inside the panel with the
   newest at its foot, and the box sits square at the bottom. No suggested questions. */
/* The box is drawn as a fragment of its own, which Streamlit wraps in a block of its own,
   so the block, and the conversation inside it, are each told to take the height left. */
[class*="st-key-td_p_"] > [data-testid="stLayoutWrapper"]:has([class*="st-key-td_chat_"]),
[class*="st-key-td_p_"] [data-testid="stLayoutWrapper"]:has(> [class*="st-key-td_chat_"]) {{
  flex: 1 1 0 !important; min-height: 0 !important; height: auto !important; }}
[class*="st-key-td_p_"] > [data-testid="stLayoutWrapper"]:has([class*="st-key-td_chat_"])
  > [data-testid="stVerticalBlock"] {{ min-height: 0; gap: 0.4rem; }}
[class*="st-key-td_chat_"] {{ height: 100%; overflow-y: auto; scrollbar-width: thin;
                             gap: 0.35rem !important; padding: 0.2rem 0.35rem 0.4rem 0; }}
[class*="st-key-td_chat_"]::-webkit-scrollbar {{ width: 5px; }}
[class*="st-key-td_chat_"]::-webkit-scrollbar-thumb {{ background: var(--rule-strong); }}
[class*="st-key-td_chat_"]:has(.td-ask-empty) {{ justify-content: center; }}
.td-ask-empty {{ padding: 1rem 0.6rem; text-align: center; }}
.td-ask-empty .t {{ font-family: var(--font-ui); font-size: 13.5px; color: var(--text); }}
.td-ask-empty .d {{ font-family: var(--font-ui); font-size: 11.5px; color: var(--muted);
                   margin-top: 0.35rem; line-height: 1.45; }}
.td-ask-q {{ margin: 0.7rem 0 0.15rem auto; width: fit-content; max-width: 88%;
            padding: 0.38rem 0.65rem; background: var(--panel); border: 1px solid var(--rule);
            border-radius: 2px; font-family: var(--font-ui); font-size: 12.5px;
            line-height: 1.4; color: var(--text); }}
[class*="st-key-td_ans_"] {{ border-left: 2px solid var(--up); padding-left: 0.7rem; }}
[class*="st-key-td_ans_"] [data-testid="stMarkdownContainer"] {{
  font-family: var(--font-ui); font-size: 13px; line-height: 1.55; color: var(--text); }}
[class*="st-key-td_ans_"] [data-testid="stMarkdownContainer"] p {{ margin: 0 0 0.5rem; }}
[class*="st-key-td_ans_"] [data-testid="stMarkdownContainer"] ul {{ margin: 0 0 0.5rem;
                                                                   padding-left: 1.1rem; }}
[class*="st-key-td_chat_"] .ask-reads {{ margin: 0 0 0.2rem 0.85rem; max-width: none; }}
.td-ask-fail {{ border-left: 2px solid var(--down); padding: 0.2rem 0 0.2rem 0.7rem;
               font-family: var(--font-ui); font-size: 12.5px; color: var(--text); }}
[class*="st-key-td_askbox_"] {{ margin-top: 0.15rem; }}
[class*="st-key-td_askbox_"] [data-testid="stChatInput"] > div {{
  border-radius: var(--radius) !important; border: 1px solid var(--rule-strong) !important;
  background: var(--panel) !important; box-shadow: none !important; }}
[class*="st-key-td_askbox_"] [data-testid="stChatInput"] > div:focus-within {{
  border-color: var(--muted) !important; }}
[class*="st-key-td_askbox_"] [data-testid="stChatInputTextArea"] {{
  font-family: var(--font-ui); font-size: 13px; color: var(--text); caret-color: var(--text); }}
[class*="st-key-td_askbox_"] [data-testid="stChatInputTextArea"]::placeholder {{
  color: var(--muted); opacity: 1; }}
[class*="st-key-td_askbox_"] [data-testid="stChatInputSubmitButton"] {{
  border-radius: var(--radius) !important; color: var(--muted); }}
[class*="st-key-td_askbox_"] .stButton button {{ font-size: 11px; color: var(--muted);
                                                 padding: 0 0.3rem; min-height: 0; }}
.td-left-out {{ color: var(--flag); margin: 0 0 0.4rem; }}
[class*="st-key-td_controls"] {{ margin-bottom: 0.2rem; }}
/* The engine's own account of what it decided, one line per judgement. Read rather than
   scanned, so it takes the body size and a measure that does not run the width of a
   wide screen. */
.workings {{ margin: 0.2rem 0 0.4rem; padding-left: 1.05rem; max-width: 92ch; }}
.workings li {{ font-size: 12px; line-height: 1.5; margin: 0.22rem 0;
               color: var(--text); }}
.workings li::marker {{ color: var(--muted); }}
/* Why a value moved: the three histories read together. The first line carries the move
   itself, so it sits at the weight of a figure rather than of a footnote. */
.whym {{ margin: 0.25rem 0 0.2rem; padding-left: 1.05rem; max-width: 92ch; }}
.whym li {{ font-size: 12px; line-height: 1.5; margin: 0.22rem 0; color: var(--text); }}
.whym li:first-child {{ font-size: 13px; color: var(--text); }}
.whym li::marker {{ color: var(--muted); }}
.whym li.warn {{ color: var(--flag); }}
/* The move itself, above the fold and at the weight of a figure. The reasoning folds
   under it, because the price tab has to fit one screen and the chart takes most of it. */
.whym-lead {{ font-size: 12px; color: var(--text); margin-top: 0.3rem; }}
/* A readout that has landed, or a report that is held. Its own class rather than
   the why-moved lead's: the two say different things and Streamlit keeps every tab's
   markup mounted, so one class across both is a collision waiting to be styled wrong. */
.prop-lead {{ font-size: 12px; color: var(--text); margin-top: 0.3rem; }}
.prop-lead b {{ color: var(--flag); }}
/* A passage added to a filing section, quoted full width for review. */
.rf-add {{ font-size: 12px; line-height: 1.42; border-left: 2px solid var(--flag);
          padding: 2px 0 2px 10px; margin: 5px 0; }}

/* The full trial description, shown when a pipeline row is clicked. */
/* Identifiers are codes, so they take the mono face. */
.mono {{ font-family: var(--font-mono); font-size: 11.5px; letter-spacing: -0.01em; }}
.neg {{ color: var(--down); }}

/* Annotations: the analyst's own line, attached to the item it belongs to. */
.anno {{ border-left: 2px solid var(--flag); background: var(--panel);
        padding: 0.35rem 0.6rem; margin: 0.25rem 0; font-size: 12px;
        line-height: 1.4; max-width: 70ch; }}
.anno .who {{ font-family: var(--font-mono); font-size: 10px; color: var(--muted);
             display: block; margin-bottom: 1px; }}

/* Coverage small-multiple panels are links to the clicked company; outline on hover. */
.chart-mount a {{ cursor: pointer; }}
.chart-mount a:hover rect {{ stroke: var(--muted); stroke-width: 1; }}

/* Time machine banner: unmissable, the whole terminal is historical while it shows. */
.asof-banner {{
  background: var(--flag); color: var(--ground);
  font-weight: 700; font-size: 12.5px; letter-spacing: 0.04em;
  padding: 6px 12px; margin: 4px 0 8px;
}}

/* Designed empty and error states. */
.state {{ border-left: 2px solid var(--rule-strong); padding: 0.4rem 0 0.4rem 0.7rem;
         margin: 0.3rem 0; max-width: 68ch; }}
.state.err {{ border-left-color: var(--down); }}
.state .t {{ font-weight: 600; font-size: 12.5px; }}
.state .d {{ font-size: 12px; color: var(--muted); margin-top: 0.1rem; }}
.state.err .t {{ color: var(--down); }}

/* Tables: hairlines, no card, no radius. Tabular data takes the mono face and
   right alignment; headers take the narrow face. */
[data-testid="stDataFrame"] {{ border: 1px solid var(--rule); border-radius: var(--radius); }}
[data-testid="stDataFrame"] * {{ font-family: var(--font-mono) !important; font-size: 11.5px; }}

/* Statement grid. */
.fin-wrap {{ overflow-x: auto; margin: 0.2rem 0 0.1rem; }}
.fin {{
  width: 100% !important; table-layout: fixed; min-width: 30rem; max-width: none;
  border-collapse: collapse; font-variant-numeric: tabular-nums;
}}
.fin th.l, .fin td.l {{ width: 27%; text-align: left; padding-left: 0; }}
.fin th, .fin td {{ border-left: 0; border-right: 0; border-top: 0; }}
.fin th {{
  font-family: var(--font-ui-narrow);
  font-size: 10.5px; letter-spacing: 0.07em; text-transform: uppercase;
  color: var(--muted); font-weight: 600; text-align: right; white-space: nowrap;
  padding: 0 0 0.3rem 1.1rem; border-bottom: 1px solid var(--rule-strong);
}}
.fin td {{
  font-family: var(--font-mono);
  font-size: 12px; text-align: right; white-space: nowrap;
  padding: 0.26rem 0 0.26rem 1.1rem; border-bottom: 1px solid var(--rule);
}}
.fin td.l {{ font-family: var(--font-ui); font-size: 12.5px; }}
.fin td.now, .fin th.now {{ color: var(--text); font-weight: 600; }}
.fin tr:last-child td {{ border-bottom: none; }}
.fin tr.subtotal td, .fin tr.total td {{ font-weight: 600; }}
.fin tr.total td {{ border-top: 1px solid var(--rule-strong); }}
.fin tr.memo td.l {{ color: var(--muted); }}
.fin td.neg {{ color: var(--down); }}
.fin td.gap {{ color: var(--muted); }}
.fin .der {{
  text-decoration: underline dotted; text-decoration-color: var(--muted);
  text-underline-offset: 3px;
}}
.fin .lu {{ color: var(--muted); font-size: 11px; }}
.fin-note {{ font-size: 11px; color: var(--muted); margin: 0.45rem 0 0; max-width: 70ch; }}

/* Chart mount: the SVG always draws at its own declared size. */
.trend {{ margin: 0.35rem 0 0.1rem; }}
/* Width from the column, height from the viewBox. A chart primitive that sets both
   attributes keeps its declared height while the width shrinks to fit, and the default
   preserveAspectRatio then letterboxes the drawing inside it: the allocation band came
   out with fifty pixels of blank above and below the bars. */
.trend svg {{ display: block; width: 100%; height: auto; }}
/* Pure-CSS hover on SVG charts: a transparent band per x slot reveals its readout. */
.hoverband .tip {{ display: none; }}
.hoverband:hover .tip {{ display: block; }}

/* The statement selectors, above the grid they drive and below the rule that heads the
   section. Segmented controls carry no outer margin and sit higher than their container
   implies, so the section's bottom border ran straight through the pills and the row
   below them sat on the table's first line. Cleared on both sides. */
[data-testid="stLayoutWrapper"]:has([data-testid="stButtonGroup"]) {{
  margin-top: 0.75rem; margin-bottom: 0.55rem;
}}
/* The portfolio's area pills are not a statements row: they sit under their own heading
   with the cards directly beneath, and the air above was pushing the grid down a third
   of a card. Tight above, tighter below. */
[data-baseweb="tab-panel"]:has(.no-rail)
  [data-testid="stElementContainer"]:has([data-testid="stButtonGroup"]) {{
  margin-top: 0.9rem; margin-bottom: -0.15rem;
}}
[data-baseweb="tab-panel"]:has(.no-rail)
  [data-testid="stElementContainer"]:has(.sec) {{ margin-top: 0.5rem; }}

/* Lifecycle studies scroll inside their own box. A large filer has over a hundred and
   they sit at the foot of the tab, so unbounded they were most of its height. */
.feed.post-approval {{ max-height: clamp(9rem, calc(100vh - 460px + var(--bar-saved)), 22rem);
                      overflow-y: auto; scrollbar-width: thin; }}

/* The revenue donuts read at a glance and do not get better with size. Left to scale to
   the column they came out near five hundred pixels tall each and were most of the tab;
   capped, they still carry every label and the rest of the page fits behind them. */
.mix-donut svg {{ max-height: clamp(160px, calc(100vh - 560px + var(--bar-saved)), 240px);
                 width: auto; max-width: 100%; }}
/* Left-aligned, not centred: two donuts centred in their own halves left a channel of
   empty page down the middle of the pair. */
.mix-donut {{ display: flex; justify-content: flex-start; }}

/* An inline frame leaves a line of text's descent under itself, five pixels the page
   would scroll by. */
iframe[title*="components.financials"], iframe[title*="components.catalysts"],
iframe[title*="components.compsboard"], iframe[title*="components.tradingboard"] {{ display: block; }}
/* The Comps board says which of its panels is still being read; the page stays lit meanwhile. */
[data-testid="stElementContainer"]:has(iframe[title*="components.compsboard"]) {{ opacity: 1 !important; }}
/* A rerun dims what it has not drawn again yet. The trading board reruns to read, each
   minute while the market is open, and stays as it is; its Ask panel says it is reading. */
.st-key-trading_board, .st-key-trading_board[data-stale] {{ opacity: 1 !important; }}
.st-key-tb_ask_wait {{ display: none; }}
/* The product card grid scrolls inside its own box. One franchise can hold sixteen
   products, which is four hundred and seventy pixels of cards before the tables under
   them begin; the component sizes its own iframe, so the cap goes on the slot. */
[data-testid="stElementContainer"]:has(iframe[title$="prodcards"]) {{
  /* Three rows of two cards before anything scrolls. Two rows was the whole of a
     franchise on a screen and the fourth product needed a scrollbar to reach. */
  max-height: clamp(26rem, calc(100vh - 400px + var(--bar-saved)), 36rem);
  overflow-y: auto; scrollbar-width: thin;
}}
/* The detail panel under the cards takes what is left of the screen, not what its own
   table wants. Medicare demand runs to forty drugs and was the tallest thing on the tab
   once the cards were capped. */
[data-baseweb="tab-panel"]:has(.no-rail) [data-testid="stDataFrame"] {{
  max-height: clamp(8rem, calc(100vh - 600px + var(--bar-saved)), 16rem);
}}

/* Comps draws four cross-sectional charts and a reference grid. Each is read as a shape
   rather than off an axis, so they take what the screen has rather than what their own
   viewBox asks for, and the tab stops being a scroll. */
/* The cohort charts below take the height. A scatter of eighteen companies and a matrix
   of eighteen rows are the two that reward size; the pair at the top is a list beside a
   two-line chart, and neither needs as much. */
/* No height cap any more. Each chart now has a view of its own, and a cap on height
   with the width at 100% shrank a wide chart's width to keep its aspect, and its text
   with it: the trend chart's axis labels came out at four pixels, and a forty-arm
   efficacy chart would have been squeezed to a quarter of its size. */
[data-baseweb="tab-panel"]:has(.comps-anchor) svg {{ max-width: 100%; }}

/* The question a view answers, above it. Prose face, one step up from a note, so it
   reads as the view's opening line rather than a caption. */
.view-intro {{ font-family: var(--font-prose); font-size: 14px; line-height: 1.45;
              color: var(--text); opacity: 0.86; max-width: 88ch; margin: 0.2rem 0 0.7rem; }}

/* Catalyst calendar. */
.cal {{
  display: grid; grid-template-columns: repeat(auto-fill, minmax(224px, 1fr));
  grid-auto-rows: auto;
  gap: 1px; background: var(--rule); border: 1px solid var(--rule);
  margin: 0.3rem 0 0.2rem;
}}
/* A fixed, short box. Before this the grid rows sized to the busiest month, so one
   month with fourteen readouts made every box in the calendar fourteen deep and the
   year ran off the screen. The entries scroll inside instead. */
.cal-month {{
  background: var(--ground); padding: 0.45rem 0.6rem 0.5rem;
  height: 132px; display: flex; flex-direction: column; position: relative;
}}
.cal-body {{ overflow-y: auto; min-height: 0; flex: 1 1 auto; scrollbar-width: thin; }}
.cal-body::-webkit-scrollbar {{ width: 5px; }}
.cal-body::-webkit-scrollbar-thumb {{ background: var(--rule-strong); }}
.cal-month.empty {{ background: var(--panel); }}
.cal-month.now {{ box-shadow: inset 2px 0 0 var(--up); }}
.cal-head {{
  display: flex; justify-content: space-between; align-items: baseline;
  font-size: 10px; font-weight: 700; letter-spacing: 0.09em; text-transform: uppercase;
  color: var(--muted); padding-bottom: 0.3rem;
}}
.cal-month.now .cal-head {{ color: var(--up); }}
.cal-n {{ font-weight: 600; letter-spacing: 0; }}
.cal-item {{
  display: grid; grid-template-columns: 20px 1fr; gap: 0.4rem;
  align-items: baseline; padding: 0.22rem 0; border-top: 1px solid var(--rule);
  position: relative; cursor: default;
}}
.cal-item:hover {{ background: var(--panel); }}
.cal-item.uncurated .cal-day {{ color: var(--flag); }}
.cal-pop {{
  display: none; position: absolute; left: 0; top: calc(100% + 4px); z-index: 40;
  width: max(100%, 280px); padding: 0.5rem 0.6rem;
  background: var(--panel); border: 1px solid var(--rule-strong);
  font-size: 11.5px; line-height: 1.4; color: var(--text);
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);
}}
.cal-item:hover .cal-pop {{ display: block; }}
.cal-pop b {{ font-family: var(--font-mono); font-size: 11px; font-weight: 600; }}
.cal-pop-k {{
  display: block; font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
  color: var(--muted); margin: 0.1rem 0 0.3rem;
}}
.cal-item:nth-last-child(1) .cal-pop {{ top: auto; bottom: calc(100% + 4px); }}
.cal-day {{
  font-family: var(--font-mono); font-size: 11px; font-weight: 600; text-align: right;
  color: var(--text);
}}
.cal-day.none {{ color: var(--muted); font-weight: 400; }}
.cal-title {{ font-size: 11.5px; line-height: 1.3; color: var(--text); }}
.cal-kind {{
  grid-column: 2; font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
  color: var(--muted);
}}

/* Tabs as a plain text strip. */
.stTabs [data-baseweb="tab-list"] {{ gap: 1.1rem; border-bottom: 1px solid var(--rule-strong); }}
/* A tab's content starts close under its strip, so the page's content gets the height. */
.stTabs [data-baseweb="tab-panel"] {{ padding-top: 6px; }}
.stTabs [data-baseweb="tab"] {{
  height: auto; padding: 0.3rem 0; background: transparent;
  font-size: 12px; font-weight: 500; letter-spacing: 0.01em; color: var(--muted);
}}
.stTabs [aria-selected="true"] {{ color: var(--text); font-weight: 700; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: var(--up); height: 2px; }}

/* A linked slice. Cursor and a lift on hover, so a ring that can be opened says so
   before it is clicked, and the wedge under the pointer separates from its neighbours. */
.chart-mount a.slice {{ cursor: pointer; }}
.chart-mount a.slice:hover path {{ stroke: var(--text); stroke-width: 1.6; }}
.chart-mount a.slice:hover text {{ fill: var(--text); }}

/* The forecast page. One view at a time, chosen by the pair of buttons at its head, so
   each view has the whole screen and neither is scrolled past to reach the other. A
   caption is one line under its chart: the unit, the basis and what the figure is built
   on. The More row is the company blocks that left the page, each a button that opens
   its block as a card. */
.fc-cap {{ margin-top: 0.1rem; line-height: 1.4; max-width: 110ch; }}
.fc-ctl-k, .fc-head-k {{ font-family: var(--font-mono); font-size: 9.5px; font-weight: 600;
  letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted);
  white-space: nowrap; }}
/* The page's own rhythm. The terminal spaces a button row as a statement selector, with
   most of a line above it; here a chart has two or three rows of choices, and at that
   spacing they stood further from each other than from the chart they change. Rows of
   choices sit close together, a section sits further from the one before it, and a
   chart sits directly under its choices. */
/* The Forecast page's frame (components/forecasttab): never dimmed while a rerun reads on. */
[class*="st-key-forecasttab_"], [class*="st-key-forecasttab_"][data-stale] {{ opacity: 1 !important; }}
[class*="st-key-forecasttab_"] iframe {{ display: block; }}
/* It fits the window, so the page behind it holds still. Its frame takes the mark off on a phone. */
[data-testid="stMain"]:has([role="tabpanel"]:not([hidden]) [class*="st-key-forecasttab_"] iframe[data-fixed]) {{
  overflow: hidden; overscroll-behavior: none; }}
[class*="st-key-fcb_page_"] [data-testid="stVerticalBlock"] {{ gap: 0.45rem; }}
[data-baseweb="tab-panel"]:has(.no-rail) [class*="st-key-fcb_page_"]
  [data-testid="stElementContainer"]:has([data-testid="stButtonGroup"]),
[class*="st-key-fcb_page_"] [data-testid="stLayoutWrapper"]:has([data-testid="stButtonGroup"]) {{
  margin-top: 0; margin-bottom: 0;
}}
[data-baseweb="tab-panel"]:has(.no-rail) [class*="st-key-fcb_page_"]
  [data-testid="stElementContainer"]:has(.sec) {{ margin-top: 0.55rem; }}
[class*="st-key-fcb_page_"] [data-testid="stColumn"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"]:first-child:has(.sec) {{ margin-top: 0 !important; }}
[class*="st-key-fcb_page_"] .chart-mount {{ margin: 0.15rem 0 0; }}
/* A row of choices clears the rule of the heading above it, and the figures at the head
   of a view clear the charts under them. */
[class*="st-key-fcb_page_"] [class*="st-key-fcb_ctl_"] {{ margin-top: 0.3rem; }}
[class*="st-key-fcb_page_"] [class*="st-key-fcb_strip_"] {{ margin-bottom: 0.75rem; }}
/* A row of choices: each named in small caps, the buttons after the name, the next
   choice a little further off, and the row wrapping where the column is narrow. */
[class*="st-key-fcb_ctl_"], [class*="st-key-fcb_morerow_"], [class*="st-key-fcb_head_"],
[class*="st-key-fin_ctl_"] {{
  align-items: center; gap: 0.3rem 0.5rem; flex-wrap: wrap; }}
/* The statements' three choices are the same kind of row as a forecast chart's: a key,
   its buttons, the next key. They stood in three columns 130 and 300px apart, which
   read as three unrelated controls and left a quarter of the row empty at its end. */
[class*="st-key-fcb_ctl_"] [data-testid="stElementContainer"]:has(.fc-ctl-k):not(:first-child),
[class*="st-key-fin_ctl_"] [data-testid="stElementContainer"]:has(.fc-ctl-k):not(:first-child) {{
  margin-left: 0.7rem; }}
[class*="st-key-fcb_ctl_"] [data-testid="stSelectbox"] > div > div {{ min-height: 28px; }}
[class*="st-key-fin_ctl_"] [data-testid="stSelectbox"] > div > div {{ min-height: 28px; }}
[class*="st-key-fin_ctl_"] [data-baseweb="select"] > div {{ font-family: var(--font-ui);
  font-weight: 600; font-size: 12.5px; }}
/* The head: the two views as the page's own tabs, a size up from a chart's choices, with
   what the figures cover said once, at the far end of the row. */
[class*="st-key-fcb_head_"] {{ border-bottom: 1px solid var(--rule-strong);
  padding: 0.35rem 0 0.5rem; margin-bottom: 0.1rem; }}
[class*="st-key-fcb_head_"] [data-testid="stButtonGroup"] button {{
  font-size: 13px; font-weight: 600; padding: 5px 16px; }}
[class*="st-key-fcb_head_"] [data-testid="stElementContainer"]:has(.fc-head-k) {{
  margin-left: auto; }}
[class*="st-key-fcb_morerow_"] {{ border-top: 1px solid var(--rule); padding-top: 0.55rem;
  margin-top: 0.4rem; }}
[class*="st-key-fcb_morerow_"] button {{ min-height: 0; padding: 2px 10px; font-size: 11.5px; }}
/* Seven figures on one line need the page's width. On a narrow screen they wrap, since
   a row that does not fit prints one figure over the next. */
/* Two charts side by side need a wide screen. Under it they stack, each at full width,
   since half of a narrow screen fits neither the columns nor their headings. */
@media (max-width: 1000px) {{
  [class*="st-key-fcb_page_"] [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  [class*="st-key-fcb_page_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
    min-width: 100%; flex: 1 1 100%; }}
  [class*="st-key-fcb_page_"] [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"] + [data-testid="stColumn"] {{ margin-top: 1rem; }}
}}
@media (max-width: 900px) {{
  [class*="st-key-fcb_strip_"] .tiles.tiles-row {{
    grid-auto-flow: row; grid-template-columns: repeat(auto-fit, minmax(128px, 1fr)); }}
  [class*="st-key-fcb_head_"] [data-testid="stElementContainer"]:has(.fc-head-k) {{
    margin-left: 0; }}
}}
/* The forecast workbench. A rule above the picker separates the product from the book
   over it, since both are the same kind of block and the eye needs to be told where one
   company ends and one product begins. */
[data-testid="stElementContainer"]:has(.fc-bench) {{
  border-top: 1px solid var(--rule-strong); margin-top: 1.1rem; padding-top: 0.4rem;
}}
/* The product's identity as chips beside the picker: how it is built, what it is, when
   exclusivity ends. Facts rather than figures, so they take the form the section basis
   uses, and the two the reader needs first are the brighter ones. */
.fc-id {{ display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center;
         padding-top: 0.5rem; }}
.fc-id span {{ font-family: var(--font-mono); font-size: 9.5px; font-weight: 600;
              letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted);
              border: 1px solid var(--rule-strong); border-radius: var(--radius-small);
              padding: 1px 6px; white-space: nowrap; }}
.fc-id span.hot {{ color: var(--text); }}
.fc-id span.warn {{ color: var(--flag); border-color: var(--flag); }}
/* Revenue by year, split: a small table in the tab's own mono, not a dataframe. */
.rs {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 0.4rem;
  font-variant-numeric: tabular-nums; }}
.rs thead th {{ font-family: var(--font-mono); font-size: 10px; letter-spacing: 0.06em;
  font-weight: 600; color: var(--muted); text-align: right; padding: 6px 10px;
  background: var(--panel); border-bottom: 1px solid var(--rule-strong); }}
.rs thead th:first-child {{ text-align: left; }}
.rs td {{ padding: 6px 10px; border-bottom: 1px solid var(--rule); }}
.rs tbody tr:hover td {{ background: var(--panel); }}
.rs .rs-k {{ color: var(--muted); white-space: nowrap; }}
.rs .rs-v {{ font-family: var(--font-mono); text-align: right; color: var(--text); }}
.rs .rs-v.none {{ color: var(--rule-strong); }}
.rs .rs-v.up {{ color: var(--up); }}
.rs .rs-v.down {{ color: var(--down); }}
.rs .rs-total td {{ color: var(--text); font-weight: 700; border-top: 1px solid var(--rule-strong);
  background: var(--panel); }}
.rs .rs-total .rs-k {{ color: var(--text); }}
/* Guidance, the street and the book (the forecast tab's card). A cell is a figure with
   its unit beside it and, under it, the range it sits in and the day it was read: the
   sources move on different days, and a figure without its date reads as current. Cells
   sit at the top of the row, so a figure with a line under it and one without share a
   baseline. */
.rs.rs-street td {{ vertical-align: top; }}
/* Rows only. Streamlit draws a box round every cell of a table in markdown, and six
   columns of mostly empty cells came out as a grid of boxes with a figure in a few. */
.rs.rs-street th, .rs.rs-street td {{ border-left: 0; border-right: 0; border-top: 0; }}
.rs-by {{ max-width: 74ch; }}
/* A table that shares a row with a strip of tiles is as deep as they are: four rows in
   the height of one figure, its key and its note. */
.rs.rs-tight {{ margin-top: 0.1rem; font-size: 11.5px; }}
.rs.rs-tight td {{ padding: 3px 10px; }}
.rs.rs-tight thead th {{ padding: 4px 10px; background: transparent; }}
.rs.rs-tight td:first-child, .rs.rs-tight th:first-child {{ padding-left: 0; }}
.rs.rs-tight .rs-d {{ color: var(--muted); }}
/* The latest report (the financials tab). A word and a sentence, on one baseline: the
   word is a chip that draws its own direction, the sentence is at the size of the page's
   figures and no larger, because it is a reading of them and not a heading over them. */
.rep-lead {{ display: flex; align-items: baseline; gap: var(--sp-12); flex-wrap: wrap;
            margin: 0.35rem 0 0.1rem; }}
.rep-lead .u-chip {{ flex: 0 0 auto; font-weight: 600; color: var(--text);
                    height: 20px; padding: 0 8px; position: relative; top: -1px; }}
.rep-lead .u-chip.flag {{ color: var(--flag); }}
.rep-s {{ font-size: 14px; line-height: 1.45; color: var(--text); max-width: 110ch; }}
.rep-g {{ font-size: 11px; color: var(--muted); margin-top: 3px; }}
.rep-fold {{ margin-top: 0.35rem; }}
.rep-fold[open] > summary {{ margin-bottom: 0.2rem; }}
/* The figure from revenue to cash is drawn at the page's width and stands under its own
   basis control, close as a chart stands under its choices. */
.trend.biz {{ margin: 0.1rem 0 0; }}
/* The tab is one screen at any size, and the screen's height is shared out, not left at
   the foot. The gap between the tab's sections grows with the screen, from the
   terminal's own 24px on a laptop to 40 on a tall monitor; the figure takes what is
   left once everything else on the tab has its own height. Nothing is measured to do
   it. Every box between the page and the open Financials panel is made a column that
   fills its parent, so the panel is as tall as the screen under the top bar, and the
   figure is the one row in it that grows. A fixed allowance for the bar was tried and
   was wrong one load in three: the bar is 54px or 64 by what its status line says. An
   annual filer has a shorter report than a quarterly one and its figure is the deeper
   for it. The rules hold only while the Financials panel is the one showing, so no
   other tab is laid out by them. The figure is placed in percentages of its box with
   its type in pixels, so a taller box is deeper bands and not larger letters. No
   shallower than its marks need to stay apart, when the tab scrolls instead, and no
   deeper than reads as one chart. */
[data-baseweb="tab-panel"]:has(.tiles-t8) {{ --section-gap: clamp(24px, 3.2vh, 40px); }}
[data-testid="stMainBlockContainer"]:has([data-baseweb="tab-panel"]:not([hidden]) .trend.biz) {{
  display: flex; flex-direction: column; flex: 1 0 auto; }}
:is([data-testid="stLayoutWrapper"], [data-testid="stTabs"], [data-testid="stTabs"] > div):has(
    [data-baseweb="tab-panel"]:not([hidden]) .trend.biz) {{
  display: flex; flex-direction: column; flex: 1 1 auto; }}
[data-testid="stHorizontalBlock"]:has([data-baseweb="tab-panel"]:not([hidden]) .trend.biz) {{
  align-items: stretch; }}
[data-testid="stColumn"]:has([data-baseweb="tab-panel"]:not([hidden]) .trend.biz),
[data-baseweb="tab-panel"]:not([hidden]):has(.trend.biz) {{
  display: flex; flex-direction: column; }}
[data-baseweb="tab-panel"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"]:has(.trend.biz) {{ flex: 1 1 auto; }}
[data-testid="stElementContainer"]:has(.trend.biz),
[data-testid="stElementContainer"]:has(.trend.biz) [data-testid="stMarkdown"],
[data-testid="stElementContainer"]:has(.trend.biz) [data-testid="stMarkdownContainer"],
.trend.biz {{ display: flex; flex-direction: column; }}
[data-testid="stElementContainer"]:has(.trend.biz) [data-testid="stMarkdown"],
[data-testid="stElementContainer"]:has(.trend.biz) [data-testid="stMarkdownContainer"],
.trend.biz {{ flex: 1 1 auto; }}
.trend.biz > svg {{ flex: 1 1 0; height: auto; min-height: 270px; max-height: 620px; }}
/* The fold keeps the height it has closed, and the open statements run on below it and
   out of the column's reckoning. Counted in, they would take the figure's share and the
   chart would drop to its floor the moment the table was asked for. The height is the
   fold's own line (a 1px rule and a 30px label, fixed below) and the 1.3rem Streamlit
   sets around a container. The table stays in the flow of the fold itself: Streamlit
   closes a fold by animating its height, and one whose contents are lifted out of it
   never closes again. */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-fin_stmt_"]) {{
  flex: 0 0 auto; height: calc(31px + 1.3rem); }}
/* The statements' fold reads as a section that happens to be closed: the rule and the
   caps label every section on the tab opens with, and Streamlit's box and corners off. */
[class*="st-key-fin_stmt_"] [data-testid="stExpander"] details {{
  border: 0; border-top: 1px solid var(--rule-strong); border-radius: var(--radius);
  background: transparent; }}
[class*="st-key-fin_stmt_"] [data-testid="stExpander"] summary {{
  padding: 0.35rem 0; min-height: 0; height: 30px; box-sizing: border-box;
  border-radius: var(--radius); }}
[class*="st-key-fin_stmt_"] [data-testid="stExpander"] summary:hover {{ color: var(--text); }}
[class*="st-key-fin_stmt_"] [data-testid="stExpander"] summary p {{
  font-family: var(--font-ui); font-size: 12.5px; font-weight: 700;
  letter-spacing: 0.055em; text-transform: uppercase; color: var(--text); }}
[class*="st-key-fin_stmt_"] [data-testid="stExpanderDetails"] {{ padding: 0.2rem 0 2rem; }}
/* A marketed product's fact sheet, in the dialog its card opens. Its blocks are a caps
   label over rows with no box round them: inside a dialog a bordered panel is a card in
   a card. One line under the title says what kind of thing the product is. */
.ps-kind {{ font-size: 12px; color: var(--muted); margin: -0.5rem 0 0.5rem; }}
.ps {{ padding: 0; }}
.ps.narrow {{ max-width: 760px; }}
.ps .prof-sub:first-child {{ margin-top: 0.2rem; }}
/* An absence, said once in a line. The three panels that each said "nothing here" were
   most of what a new product's sheet showed. */
.ps-none {{ font-size: 12px; line-height: 1.45; color: var(--muted); max-width: 62ch;
           padding: 2px 0 6px; }}
/* A figure a period, with its bar: the label, the bar on the block's own scale, the
   figure. Read down, the bars are the product's growth; read across, each is exact. */
.pb {{ display: grid; row-gap: 5px; padding: 2px 0 6px; }}
.pb-r {{ display: grid; grid-template-columns: 74px minmax(40px, 1fr) max-content;
         column-gap: 10px; align-items: center; font-size: 12px; }}
.pb-r .l {{ font-family: var(--font-mono); font-size: 11px; color: var(--muted);
            white-space: nowrap; }}
.pb-r .b {{ height: 6px; background: var(--rule); }}
.pb-r .b i {{ display: block; height: 100%; background: var(--up); }}
.pb-r .v {{ font-family: var(--font-mono); font-variant-numeric: tabular-nums;
            color: var(--text); white-space: nowrap; }}
/* A compound's studies, in the dialog a pipeline card opens. What the card said, as a
   row of figures, then every study as a line of a table: when it is due, its phase, its
   status, its patients, and the registry's own title as the link to the record. The
   selectors carry the markdown container because Streamlit styles a table inside one,
   with a border on every cell, and a class alone loses to it. */
.pt-facts {{ display: flex; flex-wrap: wrap; gap: 8px 28px; padding: 2px 0 12px;
            border-bottom: 1px solid var(--rule-strong); }}
.pt-facts > div {{ display: flex; flex-direction: column; }}
.pt-facts .k {{ font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
               color: var(--muted); line-height: 1.6; }}
.pt-facts .v {{ font-family: var(--font-mono); font-variant-numeric: tabular-nums;
               font-size: 13px; color: var(--text); }}
.pt-count {{ font-size: 11px; color: var(--muted); margin: 10px 0 4px; }}
.pt-none {{ font-size: 12.5px; color: var(--muted); padding: 10px 0; }}
[data-testid="stMarkdownContainer"] table.pt-tbl {{ width: 100%; border-collapse: collapse;
  font-size: 12px; margin: 0; }}
[data-testid="stMarkdownContainer"] table.pt-tbl th {{ text-align: left; font-size: 9.5px;
  font-weight: 500; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted);
  padding: 4px 12px 4px 0; border: 0; border-bottom: 1px solid var(--rule-strong);
  background: transparent; }}
[data-testid="stMarkdownContainer"] table.pt-tbl td {{ padding: 6px 12px 6px 0; border: 0;
  border-bottom: 1px solid var(--rule); vertical-align: top; color: var(--text);
  background: transparent; }}
[data-testid="stMarkdownContainer"] table.pt-tbl .n {{ text-align: right; }}
[data-testid="stMarkdownContainer"] table.pt-tbl td.d,
[data-testid="stMarkdownContainer"] table.pt-tbl td.n {{ font-family: var(--font-mono);
  font-variant-numeric: tabular-nums; white-space: nowrap; }}
/* A study past its registry date and still open: the flag colour, the terminal's mark
   for a date that needs a look. */
[data-testid="stMarkdownContainer"] table.pt-tbl td.d.late {{ color: var(--flag); }}
[data-testid="stMarkdownContainer"] table.pt-tbl td:nth-child(2),
[data-testid="stMarkdownContainer"] table.pt-tbl td:nth-child(3) {{ white-space: nowrap;
  color: var(--muted); }}
table.pt-tbl td.t a {{ color: var(--text); text-decoration: underline;
  text-decoration-color: var(--rule-strong); text-underline-offset: 2px; }}
table.pt-tbl td.t a:hover {{ text-decoration-color: var(--up); }}
/* A study whose registry date moved says under the date what it was. */
table.pt-tbl td.d .was {{ display: block; font-size: 10px; color: var(--flag); }}

/* The pipeline's compounds by disease area: a ring with its key beside it. Hovering a
   wedge or a row of the key dims the others and puts that area's count and phases in the
   middle of the ring, where the total stands when nothing is hovered. CSS only, so the
   ring is markdown like every other chart here. */
.apie {{ display: flex; flex-direction: column; align-items: center; gap: 10px; }}
.apie svg {{ display: block; overflow: visible; }}
.apie .s path {{ stroke: var(--ground); stroke-width: 2px; transition: opacity 90ms linear; }}
.apie text {{ pointer-events: none; text-anchor: middle; font-family: var(--font-ui); }}
.apie text.n {{ font-family: var(--font-mono); font-size: 22px; font-weight: 600;
               fill: var(--text); }}
.apie text.a {{ font-size: 10.5px; fill: var(--text); }}
.apie text.b {{ font-size: 8.5px; fill: var(--muted); }}
.apie .c0 text.a {{ fill: var(--muted); }}
.apie .ct, .apie .c0 {{ transition: opacity 90ms linear; }}
.apie .ct {{ opacity: 0; }}
.apie svg:has(.s:hover) .s:not(:hover) path,
.apie:has(.kr:hover) .s path {{ opacity: 0.25; }}
.apie .s:hover .ct {{ opacity: 1; }}
.apie svg:has(.s:hover) .c0, .apie:has(.kr:hover) .c0 {{ opacity: 0; }}
{_APIE_KEY_HOVER}
/* A completed study clicked open: its clinical scorecard (five rows, each a coloured
   mark, the rule's name, its reading and the figures it read), the results in words, the
   arms and safety side by side, the company's words and the points to weigh. */
.tr {{ margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--rule-strong); }}
.tr-title {{ font-size: 14px; font-weight: 600; color: var(--text); line-height: 1.3; }}
.tr-head {{ font-size: 11px; color: var(--muted); margin: 3px 0 4px; }}
.tr-head a {{ color: var(--muted); text-decoration: underline;
             text-decoration-color: var(--rule-strong); text-underline-offset: 2px; }}
.tr-sub {{ font-size: 9.5px; letter-spacing: 0.06em; text-transform: uppercase;
          color: var(--muted); margin: 14px 0 5px; }}
.tr-card {{ display: flex; flex-direction: column; }}
.tr-row {{ display: grid; grid-template-columns: 10px 170px 230px minmax(0, 1fr);
          gap: 0.7rem; align-items: baseline; padding: 5px 0;
          border-bottom: 1px solid var(--rule); font-size: 12px; }}
.tr-row i {{ width: 8px; height: 8px; border-radius: 2px; background: var(--muted);
            align-self: center; }}
.tr-row.good i {{ background: var(--up); }}
.tr-row.bad i {{ background: var(--down); }}
.tr-row.good .v {{ color: var(--up); }}
.tr-row.bad .v {{ color: var(--down); }}
.tr-row .k {{ color: var(--text); }}
.tr-row .v {{ font-family: var(--font-mono); font-size: 11.5px; color: var(--text); }}
.tr-row .t {{ color: var(--muted); font-size: 11px; }}
.tr-sum {{ font-size: 12.5px; line-height: 1.55; color: var(--text); margin: 0; }}
.tr-two {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0 28px; }}
.tr-what {{ font-size: 11px; color: var(--muted); margin-bottom: 4px; }}
.tr-role {{ font-size: 8.5px; letter-spacing: 0.05em; text-transform: uppercase;
           padding: 0 3px; border: 1px solid var(--rule-strong); color: var(--muted); }}
.tr-role.ref {{ border-color: var(--flag); color: var(--flag); }}
.tr-q {{ font-size: 12px; line-height: 1.45; color: var(--text); padding: 4px 0 6px 10px;
        border-left: 2px solid var(--rule-strong); margin-bottom: 6px; }}
.tr-q span {{ display: block; font-size: 10.5px; color: var(--muted); margin-top: 2px; }}
.tr-factors {{ margin: 0; padding-left: 1.1rem; font-size: 12px; line-height: 1.5;
              color: var(--text); }}
.tr-factors li {{ margin-bottom: 3px; }}
/* The Portfolio tab starts directly under the tab row. Its marker takes no row, and the
   air the stylesheet gives every block holding a row of buttons (the tab's own wrapper,
   the Assets row, the pipeline's columns) is taken out here, where the rows follow one
   another tightly. */
[data-testid="stElementContainer"]:has(.pf-top) {{ display: none; }}
[data-baseweb="tab-panel"]:has(.pf-top) [data-testid="stLayoutWrapper"] {{
  margin-top: 0 !important; margin-bottom: 0 !important; }}
[data-baseweb="tab-panel"]:has(.pf-top)
  [class*="st-key-fin_ctl_pf_"] [data-testid="stElementContainer"] {{
  margin-top: 0 !important; margin-bottom: 0 !important; }}
[data-baseweb="tab-panel"]:has(.pf-top) .pos {{ padding: 0 0 0.25rem; }}
/* The line above and below the pipeline's card grid: what is shown, and what the grid
   could not place. */
.pipe-line {{ font-size: 11px; color: var(--muted); margin: 0 0 6px; line-height: 1.4; }}
/* The card grid scrolls in place, sized to the window so the whole side is one screen:
   the window less the top bar, the tabs, the figures and the filters above the grid.
   Streamlit sizes the grid's wrapper by its flex basis, so that is what is set. */
div:has(> [class*="st-key-pipe_grid_"]) {{
  flex: 0 0 max(300px, calc(100vh - 360px + var(--bar-saved))) !important;
  height: max(300px, calc(100vh - 360px + var(--bar-saved))) !important; }}
[class*="st-key-pipe_grid_"] {{ height: 100% !important; }}
.apie-key {{ width: 100%; display: flex; flex-direction: column; gap: 1px; }}
.apie-key .kr {{ display: flex; align-items: center; gap: 7px; font-size: 11.5px;
                padding: 2px 4px; border-radius: 2px; cursor: default; }}
.apie-key .kr:hover {{ background: var(--panel); }}
.apie-key .kr i {{ flex: 0 0 auto; width: 9px; height: 9px; border-radius: 2px; }}
.apie-key .kr .l {{ flex: 1 1 auto; color: var(--text); overflow: hidden;
                   text-overflow: ellipsis; white-space: nowrap; }}
.apie-key .kr .c {{ font-family: var(--font-mono); font-variant-numeric: tabular-nums;
                   color: var(--muted); }}
table.pt-tbl td.t span {{ display: block; font-family: var(--font-mono); font-size: 10.5px;
  color: var(--muted); margin-top: 2px; }}
/* A link on a section's rule reads as part of the rule until the pointer is on it. */
.sec-count a {{ color: inherit; text-decoration: underline;
               text-decoration-color: var(--rule-strong); text-underline-offset: 2px; }}
.sec-count a:hover {{ color: var(--text); text-decoration-color: var(--muted); }}
.rs.rs-street .rs-k {{ color: var(--text); }}
.rs .rs-u {{ margin-left: 4px; font-size: 10px; color: var(--muted); }}
.rs .rs-n {{ display: block; margin-top: 2px; font-size: 10.5px; color: var(--muted); }}
/* A gap is a sentence in the cell, one to a line, its direction in the colour and in
   its own sign. */
.rs .rs-g {{ display: block; font-size: 11px; color: var(--muted); white-space: nowrap; }}
.rs .rs-g.up {{ color: var(--up); }}
.rs .rs-g.down {{ color: var(--down); }}
/* The sentences the guidance figures were read out of, one to a line at a reading
   measure, each led by the figure it belongs to. */
.rs-quotes {{ max-width: 74ch; margin-top: var(--sp-12); }}
.rs-quotes .lead-q + .lead-q {{ margin-top: var(--sp-8); }}
.rs-quotes .rs-qk {{ font-style: normal; font-family: var(--font-mono); font-size: 10px;
  letter-spacing: 0.04em; text-transform: uppercase; color: var(--text); }}
.rs .rs-growth td {{ border-bottom: 1px solid var(--rule-strong); }}
.rs .rs-ref td {{ color: var(--muted); font-size: 11px; }}
.rs .rs-ref .rs-v {{ color: var(--muted); }}
.call-lead.fc-summary {{ font-size: 14px; margin-bottom: 0; max-width: none; }}
/* The Forecast tab opens on its figures. The marker that hides the rail takes no line
   of its own, the tab's body drops the air the scenario pills would otherwise give it,
   and the first section sits straight under the tabs. */
[data-baseweb="tab-panel"] > [data-testid="stVerticalBlock"]
  > [data-testid="stLayoutWrapper"]:has(.fc-anchor) {{ margin-top: 0; margin-bottom: 0; }}
[data-baseweb="tab-panel"] [data-testid="stElementContainer"]:has(.fc-anchor) {{
  display: none;
}}
[data-baseweb="tab-panel"] [data-testid="stElementContainer"]:has(.fc-anchor)
  + [data-testid="stElementContainer"] {{ margin-top: 0; }}
/* The value and the forecast end on one line. The columns already share a height, so
   the forecast half fills its own and the revenue bars take up the slack. */
[data-testid="stColumn"]:has(> [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) {{ display: flex; flex-direction: column; }}
[data-testid="stColumn"]:has(> [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) > [data-testid="stVerticalBlock"] {{
  flex: 1 1 auto;
}}
[data-testid="stColumn"]:has(> [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary)
  > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.rbar),
[data-testid="stColumn"]:has(> [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary)
  [data-testid="stElementContainer"]:has(.rbar) div:has(.rbar) {{
  flex: 1 1 auto; display: flex; flex-direction: column;
}}
/* The value and the forecast are two halves of one row: a gutter twice the page margin,
   so their section rules read as two lines and not one with a break in it, and the row
   clears the build under it by the air its own sections take. The direct child chain
   keeps this to the row: the page-level split holds its tabs as stTabs, not an element
   container. */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) {{ gap: 32px; margin-bottom: 0.5rem; }}
/* Whichever half is shorter gives way above its second section, so the two end on one
   line however long the summary runs: the forecast half grows its bars first, the value
   half takes the air above the lens chart. Each section in the row gets back the space
   the tab's no-rail rule had cut to half a rem. */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) > [data-testid="stColumn"] {{
  display: flex; flex-direction: column; }}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) > [data-testid="stColumn"]
  > [data-testid="stVerticalBlock"] {{ flex: 1 1 auto; }}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) > [data-testid="stColumn"]
  > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.sec) {{
  margin-top: 1rem; }}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) > [data-testid="stColumn"]
  > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.sec)
  ~ [data-testid="stElementContainer"]:has(.sec) {{ margin-top: auto; padding-top: 1rem; }}
/* A chart's fold sits close under it, not on it: the markdown pull had left the
   waterfall's axis labels 3px off the box. */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] .fc-summary) > [data-testid="stColumn"]
  [data-testid="stMarkdownContainer"]:has(> .chart-mount) {{ margin-bottom: -0.5rem; }}
/* Revenue by year as stacked columns. Heights are flex shares of the tallest stack, so
   the plot can be any height and the bars stay in proportion. */
.rbar {{ display: flex; flex-direction: column; flex: 1 1 auto; margin-top: 0.4rem; }}
/* Streamlit pulls a markdown block up by a rem to eat a paragraph's margin. The chart, the
   summary and the note under the bars have none, so the pull would sink each into
   whatever follows. */
[data-testid="stMarkdownContainer"]:has(> .rbar),
[data-testid="stMarkdownContainer"]:has(> .fc-summary),
[data-testid="stMarkdownContainer"]:has(> .rb-foot) {{ margin-bottom: 0; }}
.rb-legend {{ display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 10.5px;
  color: var(--muted); margin-bottom: 0.3rem; }}
.rb-legend span {{ display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }}
.rb-sw {{ display: inline-block; width: 10px; height: 10px; background: var(--c); }}
.rb-sw.hatch, .rb-seg.hatch {{
  background: repeating-linear-gradient(135deg, var(--c) 0 1.5px, transparent 1.5px 5px),
              var(--c2, transparent);
}}
.rb-sw.dash {{ height: 0; background: none; border-top: 1px dashed var(--text); }}
.rb-plot {{ position: relative; flex: 1 1 auto; min-height: 200px; display: flex;
  padding-top: 20px; }}
.rb-col {{ flex: 1 1 0; display: flex; flex-direction: column; min-width: 0; }}
.rb-stack {{ flex: 1 1 auto; display: flex; flex-direction: column; width: 58%;
  max-width: 64px; margin: 0 auto; }}
/* A segment that is not zero is never drawn thinner than 2px, as the football field does
   for a range: thinner, it paints as nothing and states a zero. The shares in the markup
   stay exact, the overstatement is at most 2px, and the hover title and The figures carry
   the value. */
.rb-seg {{ position: relative; min-height: 2px; background: var(--c); }}
.rb-v {{ position: absolute; bottom: 100%; left: 50%; transform: translateX(-50%);
  padding: 0 3px 2px; font-family: var(--font-mono); font-size: 11px; color: var(--text);
  background: var(--ground); white-space: nowrap; font-variant-numeric: tabular-nums;
  z-index: 2; }}
.rb-x {{ height: 40px; display: flex; flex-direction: column; align-items: center;
  padding-top: 5px; font-family: var(--font-mono); font-size: 10px; line-height: 15px;
  color: var(--muted);
  letter-spacing: 0.04em; border-top: 1px solid var(--rule-strong); }}
.rb-g {{ font-size: 10.5px; line-height: 15px; margin-top: 2px; }}
.rb-g.up {{ color: var(--up); }}
.rb-g.down {{ color: var(--down); }}
.rb-ref {{ position: absolute; left: 0; right: 0; top: 20px; bottom: 40px; display: flex;
  flex-direction: column; pointer-events: none; z-index: 1; }}
.rb-line {{ height: 0; border-top: 1px dashed var(--text); opacity: 0.7; }}
/* The reset sits on the sliders' baseline rather than on their labels'. */
.fc-reset {{ height: 1.55rem; }}

/* The forecast tab's own layers. A second tab strip directly under the first reads as
   a second navigation unless it is quieter than the one above it, so this one is
   smaller, spaced wider, upper-case like a section rule, and marks the selected layer
   with the muted rule rather than the accent. It is a table of contents for one page,
   not a way out of it. */
.fc-layers + div .stTabs [data-baseweb="tab-list"] {{
  gap: 1.5rem; border-bottom: 1px solid var(--rule);
  margin: 0.35rem 0 0.15rem;
}}
.fc-layers + div .stTabs [data-baseweb="tab"] {{
  font-size: 9.5px; letter-spacing: 0.07em; text-transform: uppercase;
  font-weight: 600; padding: 0.25rem 0;
}}
.fc-layers + div .stTabs [data-baseweb="tab-highlight"] {{
  background: var(--rule-strong); height: 1px;
}}
.fc-layers + div .stTabs [aria-selected="true"] {{ color: var(--text); }}

/* Controls: square, quiet, legible; hover, focus and disabled states. */
.stButton button {{
  border-radius: var(--radius); border: 1px solid var(--rule-strong);
  background: var(--panel);
  color: var(--text); font-size: 12px; font-weight: 600; padding: 0.2rem 0.7rem;
}}
.stButton button:hover {{ background: var(--rule); border-color: var(--muted); }}
.stButton button:disabled {{ color: var(--muted); border-color: var(--rule); }}
/* The two note actions sit beside the position strip as secondary controls, so they
   are smaller and quieter than a primary button. */
.st-key-gen_note button, .st-key-gen_sheet button {{
  min-height: 22px; padding: 0.02rem 0.4rem; font-size: 10.5px; line-height: 1.2;
}}
/* The engine chip: the door back to the front door. Quiet enough to sit beside the
   search without competing with the company name, and carrying its engine's own colour
   on one edge, which is the only thing that marks it until the pointer is on it.
   --chip is set per render beside the button, from the same tokens the dial is drawn in. */
/* The coverage board: a work queue, so it reads as a dense table rather than cards. */
table.cov {{ width: 100%; border-collapse: collapse; font-size: 12px;
            font-family: var(--font-mono); margin-top: 0.4rem; }}
table.cov th {{ text-align: left; font-weight: 600; color: var(--muted);
                font-size: 10.5px; letter-spacing: 0.06em; text-transform: uppercase;
                border-bottom: 1px solid var(--rule-strong); padding: 0 8px 4px 0; }}
table.cov td {{ padding: 3px 8px 3px 0; border-bottom: 1px solid var(--rule-faint);
                vertical-align: top; }}
table.cov th.n, table.cov td.n {{ text-align: right; font-variant-numeric: tabular-nums; }}
table.cov td.t {{ font-weight: 700; color: var(--text); }}
table.cov td.s.ok {{ color: var(--up); }}
table.cov td.s.warn {{ color: var(--flag); }}
table.cov td.s.bad {{ color: var(--down); }}
table.cov td.g, table.cov td.w {{ color: var(--muted); }}
table.cov tbody tr:hover td {{ background: var(--panel); }}

.st-key-gen_note {{ margin-bottom: 3px; }}
section[data-testid="stSidebar"] {{ background: var(--panel);
  border-right: 1px solid var(--rule-strong); }}
section[data-testid="stSidebar"] .block-container {{ padding-top: 1.2rem; }}
/* The Portfolio tab's frame, the same way as the Financials one above. */
iframe[title*="components.portfolio"] {{ display: block; }}

/* Radios and pills follow the same quiet square language. */
.stRadio [role="radiogroup"] label, .stPills [data-baseweb] {{ border-radius: var(--radius); }}

/* Quality floor: focus must be visible, and motion is opt-out. */
*:focus-visible {{ outline: 2px solid var(--text); outline-offset: 1px; }}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{
    animation-duration: 0.001ms !important; animation-iteration-count: 1 !important;
    transition-duration: 0.001ms !important; scroll-behavior: auto !important;
  }}
}}
@media (max-width: 1400px) {{
  .stats {{ gap: 1.4rem; }}
  .block-container {{ padding-left: 8px; padding-right: 8px; }}
  /* Fewer per row, still split evenly: six headlines become three and three rather
     than four and two. The second count is computed alongside the first. */
  .leads {{ grid-template-columns: repeat(var(--lead-cols-narrow, 2), minmax(0, 1fr)); }}
}}
{_FIXEDPAGE_CSS}
</style>
"""


# --- Ordinal ramps -------------------------------------------------------
# Steps are spaced in Oklab rather than in sRGB, because even sRGB steps are not even
# to the eye: the dark end of a ramp bunches up and the light end spreads out.
def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def _to_rgb(value: str):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _oklab(value: str):
    r, g, b = (_srgb_to_linear(c) for c in _to_rgb(value))
    long = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    med = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    short = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * long + 0.7936177850 * med - 0.0040720468 * short,
            1.9779984951 * long - 2.4285922050 * med + 0.4505937099 * short,
            0.0259040371 * long + 0.7827717662 * med - 0.8086757660 * short)


def _from_oklab(lightness, green_red, blue_yellow):
    long = (lightness + 0.3963377774 * green_red + 0.2158037573 * blue_yellow) ** 3
    med = (lightness - 0.1055613458 * green_red - 0.0638541728 * blue_yellow) ** 3
    short = (lightness - 0.0894841775 * green_red - 1.2914855480 * blue_yellow) ** 3
    channels = (4.0767416621 * long - 3.3077115913 * med + 0.2309699292 * short,
                -1.2684380046 * long + 2.6097574011 * med - 0.3413193965 * short,
                -0.0041960863 * long - 0.7034186147 * med + 1.7076147010 * short)
    return "#" + "".join(f"{round(_linear_to_srgb(c) * 255):02X}" for c in channels)


def _mix(start: str, end: str, position: float) -> str:
    first, second = _oklab(start), _oklab(end)
    return _from_oklab(*(first[i] + (second[i] - first[i]) * position
                         for i in range(3)))


def _relative_luminance(value: str) -> float:
    r, g, b = (_srgb_to_linear(c) for c in _to_rgb(value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(first: str, second: str) -> float:
    """WCAG contrast ratio between two colours."""
    high, low = sorted((_relative_luminance(first), _relative_luminance(second)),
                       reverse=True)
    return (high + 0.05) / (low + 0.05)


# WCAG 1.4.11 asks 3:1 of any graphical object carrying meaning.
GRAPHIC_CONTRAST = 3.0


def _oklch(value: str):
    lightness, green_red, blue_yellow = _oklab(value)
    return (lightness, math.hypot(green_red, blue_yellow),
            math.atan2(blue_yellow, green_red))


def _from_oklch(lightness: float, chroma: float, hue: float) -> str:
    """Back to sRGB, giving up chroma rather than accuracy when out of gamut."""
    for attempt in range(24):
        candidate = chroma * (1 - attempt / 24)
        hexv = _from_oklab(lightness, candidate * math.cos(hue),
                           candidate * math.sin(hue))
        if all(0.0005 < channel < 0.9995 for channel in _to_rgb(hexv)) or attempt == 23:
            return hexv
    return _from_oklab(lightness, 0, 0)


def ordinal_ramp(steps: int, palette: "Palette" = None) -> list:
    """``steps`` evenly spaced tints, every one visible against the ground.

    Lightness varies; chroma and hue are held at the data colour's. The floor is
    placed by contrast: WCAG 1.4.11 asks 3:1 of a graphical object carrying meaning.
    """
    palette = palette or P
    if steps < 2:
        return [palette.data]
    top, chroma, hue = _oklch(palette.data)
    ground = _oklch(palette.ground)[0]

    low, high = 0.0, 1.0
    for _ in range(32):
        middle = (low + high) / 2
        lightness = ground + (top - ground) * middle
        if contrast(_from_oklch(lightness, chroma, hue), palette.ground) \
                < GRAPHIC_CONTRAST:
            low = middle
        else:
            high = middle
    floor = ground + (top - ground) * high

    return [_from_oklch(floor + (top - floor) * index / (steps - 1), chroma, hue)
            for index in range(steps)]


def categorical(count: int, palette: "Palette" = None) -> list:
    """``count`` colours of equal weight, for categories that have no order.

    An ordinal ramp says one value is more than another, which is right for phases and
    wrong for therapeutic areas: oncology is not more than neuroscience. So lightness
    and chroma are held at the data colour's and only the hue turns, which gives every
    category the same presence and lets the eye read the slice sizes instead of the
    shading. Chroma is pulled in a little from the data colour, since a full-chroma
    rotation puts a red next to the loss colour and a green next to the gain one.
    """
    palette = palette or P
    lightness, chroma, hue = _oklch(palette.data)
    chroma *= 0.82
    if count < 2:
        return [palette.data]
    step = 2 * math.pi / count
    out = []
    for index in range(count):
        # Alternate the lightness a touch either side of the data colour, so two
        # neighbouring hues stay apart for a viewer who cannot separate them by hue.
        shift = 0.055 * (1 if index % 2 else -1)
        out.append(_from_oklch(min(max(lightness + shift, 0.25), 0.92), chroma,
                               hue + step * index))
    return out


MINUS = "−"  # true minus, digit-width under tabular figures


def _missing(value) -> bool:
    """True for None and for pandas NaN, which is what an absent figure becomes."""
    return value is None or value != value


def num(value, decimals: int = 1, dash: str = "—") -> str:
    """A figure at fixed precision. Missing renders as a dash, never as zero."""
    if _missing(value):
        return dash
    text = f"{abs(value):,.{decimals}f}"
    return f"{MINUS}{text}" if value < 0 else text


def pct(value, decimals: int = 1, dash: str = "—") -> str:
    if _missing(value):
        return dash
    return f"{num(value, decimals)}%"
