"""Conditional requests for the watch: an unchanged feed answers 304 and costs nothing.

Step 9 of docs/plans/2026-12-08-news-to-valuation.md. The watch asks every source on
every pass, about 143 of them, and most answer with exactly what they said fifteen
minutes before. A source that sends an ``ETag`` or a ``Last-Modified`` with its answer
can be asked again with ``If-None-Match`` and ``If-Modified-Since``, and where nothing
has changed it answers 304 with no body: no download, no parse, no comparison with the
book. Checked live on 2026-12-09: FDA's and EMA's feeds answer 304; EDGAR's submissions
lists send neither validator and are asked in full as before.

The validators are kept per address in a JSON file beside the watch's log
(``validators.json``), outside the book, so keeping them moves no cache stamp. The suite
turns the log off, and with it this file: every request is then a plain one.

**A validator is kept only once its answer is safely in the book.** A fetcher holds what
the source sent (``Validators.hold``) and the watch keeps it (``Validators.keep``) only
after that source's rows were compared and written. A pass that dies between the two
asks in full next time; were it kept at once, the source would answer 304 to a feed
whose new items had never been written, and they would stay unread until the feed
changed again.

Only the watch sends validators. The refresh asks for everything, because it snapshots
what each source says whether or not it changed.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import urllib.error
import urllib.request

FILE_NAME = "validators.json"
# A validator older than this is dropped: a feed that has not changed in a month is
# asked in full once, which also catches a server that answers 304 for ever.
KEEP_DAYS = 30


class Validators:
    """The ETag and Last-Modified each address last answered with."""

    def __init__(self, path: pathlib.Path | None, book: str = ""):
        self.path, self.book = path, book
        self.kept: dict = {}
        self.held: dict = {}
        self.unchanged = 0
        if path is not None and path.exists():
            try:
                saved = json.loads(path.read_text(encoding="utf-8")) or {}
            except (OSError, ValueError):
                saved = {}
            # Kept for one book only. A 304 says "nothing since the answer this book
            # stored"; after the morning swap the book is another file, which may lack
            # what the last one stored, so every feed is asked in full once.
            if saved.get("book", "") == book:
                self.kept = saved.get("urls") or {}

    def headers(self, url: str) -> dict:
        """The conditional headers to send for ``url``, or none."""
        got = self.kept.get(url) or {}
        out = {}
        if got.get("etag"):
            out["If-None-Match"] = got["etag"]
        if got.get("last_modified"):
            out["If-Modified-Since"] = got["last_modified"]
        return out

    def hold(self, url: str, response_headers) -> None:
        """What the source answered with, to keep once its rows are written."""
        etag = response_headers.get("ETag") if response_headers else None
        modified = response_headers.get("Last-Modified") if response_headers else None
        if etag or modified:
            self.held[url] = {"etag": etag, "last_modified": modified,
                              "at": dt.date.today().isoformat()}

    def keep(self, urls=None) -> None:
        """Keep what was held, for ``urls`` or for everything held."""
        for url in list(self.held if urls is None else urls):
            if url in self.held:
                self.kept[url] = self.held.pop(url)

    def drop(self, urls) -> None:
        """Forget what was held for ``urls``: their answer did not reach the book."""
        for url in urls:
            self.held.pop(url, None)

    def save(self) -> None:
        if self.path is None:
            return
        cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
        fresh = {u: v for u, v in self.kept.items() if str(v.get("at") or "") >= cutoff}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"book": self.book, "urls": fresh}, sort_keys=True,
                                      indent=0), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass


def store(db_path=None) -> Validators:
    """The validators file beside the watch's log, for the book at ``db_path`` (the file
    it resolves to), or an empty store where the log is off (the suite) or
    ``ER_TOOL_CONDITIONAL=0`` turns conditional requests off."""
    if os.getenv("ER_TOOL_CONDITIONAL", "1") == "0":
        return Validators(None)
    import db
    import watch_files
    log = watch_files.log_path()
    return Validators(log.with_name(FILE_NAME) if log is not None else None,
                      book=db.version(db_path)[0])


def get(url: str, headers: dict, timeout: float, validators: Validators | None = None,
        opener=None) -> bytes | None:
    """The body at ``url``, or None where the source says it has not changed (304).

    With no ``validators`` this is a plain request. Any other HTTP error is raised as
    urllib raises it, so a fetcher's own handling of a refusal is unchanged.
    """
    opener = opener or urllib.request.urlopen
    sent = dict(headers)
    if validators is not None:
        sent.update(validators.headers(url))
    request = urllib.request.Request(url, headers=sent)
    try:
        with opener(request, timeout=timeout) as resp:
            body = resp.read()
            if validators is not None:
                validators.hold(url, resp.headers)
            return body
    except urllib.error.HTTPError as exc:
        if exc.code == 304 and validators is not None:
            validators.unchanged += 1
            return None
        raise


def of(fetcher) -> Validators | None:
    """The validators a fetcher was handed by the watch, if any."""
    return getattr(fetcher, "validators", None)
