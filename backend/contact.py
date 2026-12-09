"""Who the book's requests say they come from.

Public data services ask an automated client to say who runs it, and SEC EDGAR refuses
one that does not. The address used to be written into twenty-eight fetchers as a
literal, which put a person's email in the source of every copy of the repository. It
lives in ``.env`` now, with the other settings that belong to whoever runs the book:

  CONTACT_EMAIL     an address for every other service, only if the person running the
                    book sets one;
  SEC_USER_AGENT    EDGAR's identifier, sent to the SEC's own hosts and nowhere else
                    (``sec_agent``).

Without CONTACT_EMAIL every other service gets the project's name alone, and every one
answers that. The address inside SEC_USER_AGENT used to be taken as the contact for all
of them, so a person's email went to fda.gov, DailyMed, CMS, the Federal Register and
every company's IR host; the analyst's rule is that it goes to the SEC only (2026-12-09).
"""

from __future__ import annotations

import os
import re

import env  # noqa: F401  loads .env for the side effect

NAME = "Novatalis Research"
PRODUCT = "NovatalisResearch/0.1"
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def address() -> str | None:
    """The contact address for services other than the SEC: CONTACT_EMAIL, or None.
    Never the address inside SEC_USER_AGENT."""
    stated = (os.getenv("CONTACT_EMAIL") or "").strip()
    return stated or None


def sec_agent() -> str:
    """EDGAR's identifier, for requests to the SEC's own hosts only."""
    return (os.getenv("SEC_USER_AGENT") or "").strip() or NAME


def user_agent() -> str:
    """'Novatalis Research <address>', or the name alone."""
    found = address()
    return f"{NAME} {found}" if found else NAME


def product_agent() -> str:
    """'NovatalisResearch/0.1 (contact <address>)', the product-token form some APIs
    ask for, or the token alone."""
    found = address()
    return f"{PRODUCT} (contact {found})" if found else PRODUCT
