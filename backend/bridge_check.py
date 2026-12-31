"""The bridge's inputs against the filed balance sheet, for the weekly scorecard (audit SC-6).

The step from enterprise value to a value a share reads cash and debt from tags, and on
2026-12-26 it read them wrong for seventeen companies: $93.2bn of equity, 2.2% of the book,
measured by setting each input to the filed face (audit BS-1 to BS-7). Nothing measured it
again. ``run`` does, each week, for every SEC filer: on the newest balance sheet the SEC
Financial Statement Data Sets hold for it that the book also holds (fsds_faces.faces), the
book's total debt against the borrowings lines of the face, and the book's cash lines
against the face's cash and securities lines the cash sum reads. The error a company carries is the equity those two
differences move, in dollars; the metric is their sum over the book's equity. The target
in the accuracy plan is 0.25% or less.

It reads and changes nothing. The data sets come a quarter in arrears, so this measures
the readers, on the newest face they can be checked against, and not the age of the
balance sheet in use (register_renewal.stale_sheets does that).

    backend/.venv/bin/python backend/bridge_check.py [--json]
"""

from __future__ import annotations

import json
import pathlib
import sys

import cashflow
import db
import fsds_faces
import fx
import statements

CACHE_DIR = pathlib.Path(__file__).resolve().parent / "cache"
TARGET = 0.0025
# The tags each of the cash sum's lines is read from (statements.py), in the parser's order:
# the first of them the face carries is the face's figure for the line, as the parser takes
# the first that reaches the newest period. A face may print a line under a tag the parser
# does not read where a note gives it the parser's: Novo's "Cash at bank" is
# BalancesWithBanks on the face and CashAndCashEquivalents in the notes.
_LINES = {key: [name for _, name in statements.LINES_BY_KEY[key].candidates]
          for key in ("CashAndEquivalents", "ShortTermInvestments",
                      "MarketableSecuritiesNoncurrent", "LongTermInvestments")}
_LINES["CashAndEquivalents"].append("BalancesWithBanks")
# A row a person read off the filing (balance_updates.py) is the filed figure.
_READ_BY_HAND = "filing"


def _book_at(conn, cid, metric, day):
    """A stock line on a face's date, within the week the data sets round it by."""
    row = conn.execute(
        """SELECT value, period_end, source FROM financials WHERE company_id = ? AND metric = ?
            AND period_type = 'instant' AND period_end BETWEEN date(?, '-7 days')
            AND date(?, '+7 days') ORDER BY abs(julianday(period_end) - julianday(?))
            LIMIT 1""", (cid, metric, day, day, day)).fetchone()
    return row


def face_line(face: dict, key: str):
    """The face's figure for one of the cash sum's lines, or None where the face prints
    none of its tags."""
    by_tag = {line.get("tag"): line for line in face.get("lines") or []}
    for tag in _LINES[key]:
        if tag in by_tag:
            return fsds_faces.amount(by_tag[tag])
    return None


def company_rows(conn, faces_by_cik: dict, guards: bool = True) -> list:
    """One row a company: the newest face, the book's figures on its date, and the
    differences, in the reporting currency's millions. ``guards`` False reads the book's
    cash without the test that a long-term securities line fits beside current assets,
    which is how the cash sum read it before 2026-12-27 (for a baseline of that code)."""
    out = []
    for co in conn.execute("SELECT id, ticker, cik, reporting_currency FROM companies"
                           " WHERE cik IS NOT NULL AND cik != '' ORDER BY ticker"):
        found = faces_by_cik.get(str(int(co["cik"])))
        if not found:
            continue
        # The newest face whose date the book has a balance sheet for: the readers are
        # checked on the balance sheet the book holds. That a newer report exists is the
        # age check's (register_renewal.stale_sheets), not this one's.
        face = next((f for f in reversed(found)
                     if _book_at(conn, co["id"], "CashAndEquivalents", f["period"])), None)
        if face is None:
            continue
        day = face["period"]
        # The book's cash on the face's date, line by line as the cash sum takes it
        # (cashflow.build_cashflow): the long-term line only where it fits outside current
        # assets, long-term investments only where the register says they are bonds. A
        # line the face prints and the book does not read counts on the face's side alone:
        # Incyte's marketable securities were on its face and in no line the book read.
        cash_rows = {name: _book_at(conn, co["id"], name, day)
                     for name in ("CashAndEquivalents", "ShortTermInvestments",
                                  "MarketableSecuritiesNoncurrent")}
        held = cash_rows["MarketableSecuritiesNoncurrent"]
        if (guards and held is not None and held["value"]
                and not cashflow._fits_outside_current_assets(
                    conn, co["id"], held["period_end"], held["value"])):
            cash_rows["MarketableSecuritiesNoncurrent"] = None
        if (cash_rows["MarketableSecuritiesNoncurrent"] is None
                and cashflow.long_term_as_cash(co["ticker"], day) is not None):
            cash_rows["LongTermInvestments"] = _book_at(conn, co["id"], "LongTermInvestments", day)
        book_cash = filed_cash = 0.0
        for name, row in cash_rows.items():
            on_face = face_line(face, name)
            if row is None:
                filed_cash += on_face or 0.0
                continue
            book_cash += row["value"] or 0.0
            filed_cash += ((row["value"] or 0.0) if row["source"] == _READ_BY_HAND
                           else on_face or 0.0)
        # The debt the bridge nets on that date: the row of the day, else the newest within
        # the 400 days cashflow allows, else the filer's statement that it borrowed nothing.
        debt = _book_at(conn, co["id"], "TotalDebt", day) or cashflow._instant_at(
            conn, co["id"], "TotalDebt", day, cashflow.DEBT_WITHIN_DAYS)
        stated = cashflow.stated_no_borrowings(co["ticker"], day)
        book_debt = debt["value"] if debt else (0.0 if stated else None)
        filed_debt = (debt["value"] if debt is not None and dict(debt).get("source") == _READ_BY_HAND
                      else fsds_faces.borrowings(face)["total"])
        d_debt = None if book_debt is None else (book_debt - filed_debt) / 1e6
        d_cash = ((book_cash - filed_cash) / 1e6) if cash_rows["CashAndEquivalents"] else None
        out.append({"ticker": co["ticker"], "currency": co["reporting_currency"] or "USD",
                    "face_date": day, "form": face["form"], "accession": face["adsh"],
                    "debt_book": None if book_debt is None else book_debt / 1e6,
                    "debt_filed": filed_debt / 1e6, "debt_difference": d_debt,
                    "cash_book": book_cash / 1e6, "cash_filed": filed_cash / 1e6,
                    "cash_difference": d_cash,
                    # what the two differences do to equity: more cash read than filed adds
                    # to it, more debt read takes from it
                    "equity_effect": (d_cash or 0.0) - (d_debt or 0.0)})
    return out


def run(db_path=None, cache_dir: pathlib.Path = CACHE_DIR, equity: dict | None = None,
        guards: bool = True) -> dict:
    """{metric, abs_error_usd_mm, book_equity_usd_mm, companies, worst}.

    ``equity`` is {ticker: equity in dollars' millions}; where it is not given, each
    company's newest recorded value a share times its divisor is used
    (valuation_snapshots, forecast_view._diluted_shares)."""
    import forecast_view
    conn = db.get_connection(db_path)
    try:
        ciks = [r["cik"] for r in conn.execute(
            "SELECT cik FROM companies WHERE cik IS NOT NULL AND cik != ''")]
        rows = company_rows(conn, fsds_faces.faces(ciks, cache_dir), guards)
        rates = fx.latest_usd_rates(db_path)
        if equity is None:
            equity = {}
            for co in conn.execute("SELECT id, ticker FROM companies"):
                snap = conn.execute(
                    """SELECT equity_per_share FROM valuation_snapshots WHERE company_id = ?
                        AND equity_per_share IS NOT NULL ORDER BY as_of DESC, id DESC LIMIT 1""",
                    (co["id"],)).fetchone()
                shares = forecast_view._diluted_shares(conn, co["id"])
                if snap and shares:
                    equity[co["ticker"]] = snap["equity_per_share"] * shares / 1e6
    finally:
        conn.close()
    total_error = 0.0
    for row in rows:
        usd = fx.to_usd(1.0, row["currency"], rates) if row["currency"] != "USD" else 1.0
        row["equity_effect_usd_mm"] = row["equity_effect"] * usd
        total_error += abs(row["equity_effect_usd_mm"])
        held = equity.get(row["ticker"])
        row["share_of_equity"] = (abs(row["equity_effect_usd_mm"]) / held) if held else None
    book = sum(v for v in equity.values() if v and v > 0)
    worst = sorted((r for r in rows if abs(r["equity_effect_usd_mm"]) >= 1.0),
                   key=lambda r: -abs(r["equity_effect_usd_mm"]))
    return {"metric": (total_error / book) if book else None, "target": TARGET,
            "abs_error_usd_mm": total_error, "book_equity_usd_mm": book,
            "companies": len(rows), "worst": worst, "rows": rows}


if __name__ == "__main__":
    result = run()
    if "--json" in sys.argv:
        print(json.dumps(result, indent=1, default=str))
    else:
        print(f"bridge inputs against the filed face: {result['metric']:.3%} of book equity "
              f"(target {TARGET:.2%}); ${result['abs_error_usd_mm']:,.0f}mm over "
              f"{result['companies']} companies")
        for r in result["worst"][:20]:
            print(f"  {r['ticker']:6} {r['face_date']} {r['form']:5} debt {r['debt_book']} vs "
                  f"{r['debt_filed']:,.1f}, cash {r['cash_book']:,.1f} vs {r['cash_filed']:,.1f}:"
                  f" {r['equity_effect_usd_mm']:+,.0f} $mm")
