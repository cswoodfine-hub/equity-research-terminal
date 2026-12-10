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

# A server left over from an earlier start, still holding a port, makes every new start
# fail with "address in use". On 2026-12-08 an API busy in a computation ignored the stop
# signal, stayed on 8000 answering nothing, and the login job restarted into that wall for
# half an hour. Only this app's own servers are stopped, matched by their command line.
free_port() {   # port, pattern
  for pid in $(lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null || true); do
    if ps -o command= -p "$pid" | grep -q "$2"; then
      echo "Port $1 is held by an earlier start (pid $pid); stopping it."
      kill -9 "$pid" 2>/dev/null || true
    fi
  done
}
free_port "$API_PORT" "main:app --app-dir backend"
free_port "$UI_PORT" "streamlit run frontend/streamlit_app.py"

echo "API  → http://localhost:$API_PORT"
echo "UI   → http://localhost:$UI_PORT"

# The reloader is pointed at backend/ and nothing else. Left to its default it watches
# the whole checkout, which includes every copy under .claude/worktrees: making one put
# thousands of new .py files in front of it, it restarted the API in the middle of a
# refresh, and the API then sat in shutdown behind that refresh for half an hour.
#
# The watch runs beside the API as a process of its own, not on the API's timer: the
# reloader restarted it on every saved file, half way through a pass (watch.py). It
# writes one line a pass to ~/Library/Logs/NovatalisLens/watch.ndjson, which is how Book
# and data knows it is alive. ER_WATCH_ON_START=0 leaves it off.
# Under the login job (ER_HEADLESS=1) the request log is left out: the UI asks the API
# many times a minute, and those lines would fill app.log with nothing worth reading.
ACCESS_LOG=""
[ "${ER_HEADLESS:-0}" = "1" ] && ACCESS_LOG="--no-access-log"
ER_TOOL_WATCH_EXTERNAL=1 \
  "$VENV/bin/uvicorn" main:app --app-dir backend --port "$API_PORT" --reload --reload-dir backend $ACCESS_LOG &
API_PID=$!
WATCH_PID=""
if [ "${ER_WATCH_ON_START:-1}" != "0" ]; then
  ( sleep 60; exec "$PY" backend/watch.py --loop ) &
  WATCH_PID=$!
fi
ER_API_BASE="http://localhost:$API_PORT" \
  "$VENV/bin/streamlit" run frontend/streamlit_app.py --server.port "$UI_PORT" &
UI_PID=$!

# Stop asks first and then insists: the API's reloader waits for its worker, and a worker
# busy in a long computation can outlast the asking (see free_port above).
stop_all() {
  kill $API_PID $UI_PID $WATCH_PID 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    alive "$API_PID" || alive "$UI_PID" || { [ -n "$WATCH_PID" ] && alive "$WATCH_PID"; } || return 0
    sleep 1
  done
  pkill -9 -P "$API_PID" 2>/dev/null || true
  kill -9 $API_PID $UI_PID $WATCH_PID 2>/dev/null || true
}
alive() { kill -0 "$1" 2>/dev/null; }
trap 'echo; echo "Stopping…"; stop_all; exit 0' INT TERM

# Supervise. The watch stops itself when the backend's code changes (watch.py
# CODE_CHANGED) and is started again here on the new code; if it dies any other way it
# is started again too. If the API or the UI stops, everything stops and this script
# exits non-zero, so the login job (deploy/install_app.sh) starts the whole app again.
while alive "$API_PID" && alive "$UI_PID"; do
  if [ -n "$WATCH_PID" ] && ! alive "$WATCH_PID"; then
    wait "$WATCH_PID" 2>/dev/null && status=0 || status=$?
    echo "$(date -u +%FT%TZ) watch stopped (status $status); starting it on the current code"
    "$PY" backend/watch.py --loop &
    WATCH_PID=$!
  fi
  sleep 15 & wait $! 2>/dev/null || true
done
echo "$(date -u +%FT%TZ) the API or the UI stopped; stopping the rest"
stop_all
exit 1
