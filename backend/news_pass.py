"""The news-only pass: the watch's full look and its readers, with no price and no refresh.

Step 9 of docs/plans/2026-12-08-news-to-valuation.md, and the stage 3 backstop of
2026-12-08-backend-for-news-pipeline.md. The watch reads the news on the analyst's Mac
every few minutes; when the Mac is off, the published book heard nothing between one
morning's refresh and the next. So ``refresh.yml`` runs this at 12:30, 14:30 and 21:45
UTC on weekdays (the hours filings and releases arrive), on the database the last run
published, and publishes the result as the other passes do.

What it is: one watch pass (``watch.run_once``). Every company's press feed and filing
list, FDA's and EMA's feeds, the pending deals' targets, and, where any of them carried
something new, the readers in the refresh's order: readouts, regulatory decisions,
filing dates, the resolver, the stepper. What it is not: no price, no benchmark, no
registry, no options (MarketData's credits are the scheduled refresh's alone), no
snapshot of a source that said nothing new, and no ``refresh_runs`` row, so the top bar's
"last refresh" still means the last time the universe was fetched. The sizer and the
company writes stand aside on the runner as they do in every run there (one writer: the
Mac).

    python backend/news_pass.py
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import env  # noqa: F401,E402  the SEC User-Agent and the reader's key, from .env

import scheduled_refresh  # noqa: E402
import watch  # noqa: E402


def run(pass_fn=None, db_path=None) -> int:
    """One watch pass over the book. 0 when it ran, found something or not; 2 on a hard
    failure to run at all."""
    pass_fn = pass_fn or (lambda path: watch.run_once(path))
    if not scheduled_refresh._acquire_lock():
        scheduled_refresh._log("news pass skipped: a refresh is already running")
        return 0
    try:
        # The Mac's decisions first (one_writer.py), so this pass decides only what the
        # Mac has not, as the refresh does.
        try:
            import db as db_module
            import local_edits
            import one_writer
            conn = db_module.get_connection(db_path)
            try:
                local_edits.apply(conn)
                one_writer.apply(conn)
                conn.commit()
            finally:
                conn.close()
        except Exception as exc:                                     # noqa: BLE001
            scheduled_refresh._log(f"news pass: the Mac's decisions were not applied: {exc}")
        result = pass_fn(db_path)
        scheduled_refresh._log("news pass: " + watch.sentence(result))
        problems = ((result.get("look") or {}).get("errors") or []) + (
            (result.get("read") or {}).get("errors") or [])
        for line in problems[:10]:
            scheduled_refresh._log(f"news pass: {line}")
        return 0
    except Exception as exc:                       # a hard failure to run at all
        scheduled_refresh._log(f"news pass failed: {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 2
    finally:
        scheduled_refresh.LOCK_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(run())
