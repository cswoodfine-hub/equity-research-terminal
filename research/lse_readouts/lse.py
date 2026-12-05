"""London Strategic Edge's API, read once and kept in a local cache.

The licence is personal use: the data may be stored for one's own research and never
passed on, published or uploaded (https://londonstrategicedge.com/licence). So everything
fetched here lives in ``STORE``, under Application Support, outside the repository and
outside the book the sync publishes; only results computed from it reach ``docs/``.

The key is read from ``LSE_API_KEY`` in the project's ``.env`` and sent in the
``X-API-Key`` header, never in a URL. Calls are paced under the plan's 60 a minute, and a
refused or failed call is retried with backoff before it is reported. Exports (files) are
metered in rows and bytes; JSON reads (chains, flow, listings) are not, but every answer
is cached by its request so a rerun asks nothing twice.
"""

from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
import env  # noqa: E402,F401  loads .env

STORE = pathlib.Path(os.path.expanduser("~/Library/Application Support/NovatalisLens/lse"))
BASE = "https://download.londonstrategicedge.com"
PAUSE_S = 1.05
AGENT = "novatalis-lens-research"


class Client:
    def __init__(self, store: pathlib.Path = STORE):
        store.mkdir(parents=True, exist_ok=True)
        self.key = os.environ.get("LSE_API_KEY") or ""
        if not self.key:
            raise SystemExit("LSE_API_KEY is not set in .env")
        self.db = sqlite3.connect(store / "cache.db")
        self.db.execute("CREATE TABLE IF NOT EXISTS answers (request TEXT PRIMARY KEY,"
                        " status INTEGER, body TEXT, fetched_at TEXT)")
        self._last = 0.0
        self.calls = 0

    def _fetch(self, url: str) -> tuple[int, str]:
        for attempt in range(6):
            wait = PAUSE_S - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            self.calls += 1
            req = urllib.request.Request(url, headers={"X-API-Key": self.key,
                                                       "User-Agent": AGENT})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")[:2000]
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(min(60, 2 ** attempt * 2))
                    continue
                return e.code, body
            except (urllib.error.URLError, OSError, TimeoutError):
                time.sleep(min(60, 2 ** attempt * 2))
        return 0, "no answer after retries"

    def get(self, path: str, **params) -> tuple[int, str]:
        request = path + "?" + urllib.parse.urlencode(sorted(params.items()))
        row = self.db.execute("SELECT status, body FROM answers WHERE request = ?",
                              (request,)).fetchone()
        if row is not None:
            return row[0], row[1]
        status, body = self._fetch(BASE + request)
        if status in (200, 400, 403, 404, 413):
            self.db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?, datetime('now'))",
                            (request, status, body))
            self.db.commit()
        return status, body

    def json(self, path: str, **params):
        status, body = self.get(path, **params)
        if status != 200:
            return status, None
        try:
            return status, json.loads(body)
        except ValueError:
            return 0, None

    def flow(self, underlying: str, start: str, end: str, **filters) -> list:
        """Every option trade on ``underlying`` from ``start`` to ``end`` (dates, end
        included), oldest first, read a page of 5000 at a time."""
        rows, offset = [], 0
        while True:
            status, d = self.json("/v3/options/flow", underlying=underlying,
                                  **{"from": start, "to": end}, order="asc", limit=5000,
                                  offset=offset, **filters)
            if status != 200 or not d:
                return rows if rows else None
            page = d.get("rows") or []
            rows.extend(page)
            if len(page) < 5000:
                return rows
            offset += 5000

    def usage(self) -> dict:
        status, body = self._fetch(BASE + "/v3/usage")
        return json.loads(body) if status == 200 else {}
