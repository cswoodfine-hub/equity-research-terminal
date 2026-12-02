#!/usr/bin/env bash
# Start the terminal from a fresh checkout: one venv, the API on 8000, the UI on
# 8501. Idempotent. Ctrl-C stops both. Set ER_THEME=light for the light palette.
set -euo pipefail
cd "$(dirname "$0")"

VENV="backend/.venv"
PY="$VENV/bin/python"
API_PORT="${API_PORT:-8000}"
UI_PORT="${UI_PORT:-8501}"

if [ ! -d "$VENV" ]; then
  echo "Creating virtualenv and installing dependencies…"
  python3 -m venv "$VENV"
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -r backend/requirements.txt
fi

# Create the schema (and apply migrations) if the database is absent, then seed the
# universe when it is empty. Both steps are no-ops once done.
"$PY" -c "import sys; sys.path.insert(0,'backend'); import db; db.init()"
if [ -z "$("$PY" -c "import sys; sys.path.insert(0,'backend'); import db; c=db.get_connection(); print(c.execute('SELECT COUNT(*) FROM companies').fetchone()[0])")" ] \
   || [ "$("$PY" -c "import sys; sys.path.insert(0,'backend'); import db; c=db.get_connection(); print(c.execute('SELECT COUNT(*) FROM companies').fetchone()[0])")" = "0" ]; then
  echo "Seeding the 18-company universe…"
  ( cd backend && "../$PY" seed.py ) || echo "Seed step reported an issue; check network for CIK resolution."
fi

# The morning's briefing, before the app opens. The daily pulse commits it to its own
# branch at about 08:40 UTC and the scheduled pass reads it into the published book, not
# this one: started here without this step, the terminal showed the day before's news
# until somebody ran a refresh or `make pulse`. Soft: no network, no branch or a briefing
# not yet written leaves the copy last read. No price is touched. ER_PULSE_ON_START=0 skips it.
if [ "${ER_PULSE_ON_START:-1}" != "0" ]; then
  "$PY" backend/pulse_refresh.py || echo "The daily pulse was not read; the last copy stands."
fi

echo "API  → http://localhost:$API_PORT"
echo "UI   → http://localhost:$UI_PORT"

# The reloader is pointed at backend/ and nothing else. Left to its default it watches
# the whole checkout, which includes every copy under .claude/worktrees: making one put
# thousands of new .py files in front of it, it restarted the API in the middle of a
# refresh, and the API then sat in shutdown behind that refresh for half an hour.
"$VENV/bin/uvicorn" main:app --app-dir backend --port "$API_PORT" --reload --reload-dir backend &
API_PID=$!
ER_API_BASE="http://localhost:$API_PORT" \
  "$VENV/bin/streamlit" run frontend/streamlit_app.py --server.port "$UI_PORT" &
UI_PID=$!

trap 'echo; echo "Stopping…"; kill $API_PID $UI_PID 2>/dev/null || true' INT TERM
wait
