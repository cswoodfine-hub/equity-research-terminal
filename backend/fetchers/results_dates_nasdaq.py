"""When each company reports next, from Nasdaq's earnings date page.

The surprise table (earnings_nasdaq) holds the days results were reported. This reads the
day the next are due, one call a company. Nasdaq marks a date it has worked out from past
reports with an asterisk, so a row says whether the date is projected; nothing here turns a
projection into a date. The parser is ``event_moves.parse_earnings``, which the options
comparison already reads the same page with.

Free, keyless and unofficial, like the two pages beside it: it can change or refuse without
notice, so a failure is a soft, reported error, never a crash.
"""

from __future__ import annotations

import datetime as dt
import json

import db
import event_moves
from fetchers.base import BaseFetcher, RefreshResult

SOURCE = "results_dates_nasdaq"
TTL_SECONDS = 20 * 60 * 60


class ResultsDatesNasdaqFetcher(BaseFetcher):
    source = SOURCE
    ttl_seconds = TTL_SECONDS

    def __init__(self, ticker: str, db_path=None, get=None):
        super().__init__(db_path)
        self.ticker = ticker.upper()
        self._get = get or event_moves._get

    @property
    def entity_key(self) -> str:
        return self.ticker

    def fetch(self) -> dict:
        conn = db.get_connection(self.db_path)
        try:
            company = conn.execute("SELECT id, ticker, us_adr_ticker FROM companies"
                                   " WHERE ticker = ?", (self.ticker,)).fetchone()
        finally:
            conn.close()
        if not company:
            raise ValueError(f"no company {self.ticker}")
        symbol = company["us_adr_ticker"] or company["ticker"]
        return {"company_id": company["id"], "payload": json.loads(
            self._get(event_moves.EARNINGS_URL.format(symbol=symbol)))}

    def normalise(self, raw) -> list[dict]:
        got = event_moves.parse_earnings(raw["payload"])
        if got is None:
            return []
        return [{"company_id": raw["company_id"], "results_date": got["date"].isoformat(),
                 "projected": int(got["expected"]), "said": got["text"]}]

    def snapshot(self, rows: list[dict]) -> None:
        self._write({"results_date": rows[0]["results_date"] if rows else None,
                     "fetch_kind": "live"})

    def _snapshot_cache(self) -> None:
        conn = db.get_connection(self.db_path)
        try:
            row = conn.execute(
                "SELECT r.results_date FROM results_dates r JOIN companies c"
                " ON c.id = r.company_id WHERE c.ticker = ? ORDER BY r.last_seen DESC, r.id DESC"
                " LIMIT 1", (self.ticker,)).fetchone()
        finally:
            conn.close()
        self._write({"results_date": row[0] if row else None, "fetch_kind": "cache"})

    def _write(self, payload: dict) -> None:
        conn = db.get_connection(self.db_path)
        try:
            conn.execute("INSERT INTO snapshots (source, entity_type, entity_key, payload,"
                         " refresh_run_id) VALUES (?, 'company', ?, ?, ?)",
                         (SOURCE, self.entity_key, json.dumps(payload), self.refresh_run_id))
            conn.commit()
        finally:
            conn.close()

    def upsert(self, rows: list[dict]) -> RefreshResult:
        today = dt.date.today().isoformat()
        conn = db.get_connection(self.db_path)
        try:
            for r in rows:
                conn.execute(
                    """INSERT INTO results_dates (company_id, results_date, projected, said,
                                                  first_seen, last_seen)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(company_id, results_date, projected)
                       DO UPDATE SET last_seen = excluded.last_seen, said = excluded.said""",
                    (r["company_id"], r["results_date"], r["projected"], r["said"], today, today))
            conn.commit()
        finally:
            conn.close()
        return RefreshResult(SOURCE, len(rows))
