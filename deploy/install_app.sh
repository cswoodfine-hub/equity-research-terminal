#!/bin/bash
# Run the app (API on 8000, UI on 8501, the news watch) at login, with no terminal open,
# and start it again if it stops. run.sh is what runs; this only gives it a home.
#
#   bash deploy/install_app.sh            install, or reinstall after a change
#   bash deploy/install_app.sh status     is it up, and what did the watch last do
#   bash deploy/install_app.sh restart    stop and start it (after a change to run.sh or the UI)
#   bash deploy/install_app.sh remove     take the login job out; run ./run.sh by hand again
#   bash deploy/install_app.sh travel on  push this Mac's decisions to the published book (off by default)
#
# Why an app and not a plain launchd job: the repository sits in iCloud Drive, and macOS
# refuses a background job's own shell any file there ("Operation not permitted";
# install_trigger.sh copies its scripts out for the same reason). A small app may be
# allowed in, so the job starts "Novatalis Lens.app" in Application Support, which runs
# run.sh. The first start may ask once whether Novatalis Lens may use files in iCloud
# Drive; allow it. The app is rebuilt only when what it runs changes, since a rebuilt app
# is a new app to macOS and would ask again.
#
# The book swap (install_trigger.sh) needs nothing from this: it changes the book under
# the running API, takes the watch's lock while it does, and asks the API to warm its
# reads after. Code saved under backend/ reloads the API and, at the end of its pass, the
# watch. A change to the UI or run.sh needs `restart`.
#
# Output: ~/Library/Logs/NovatalisLens/app.log, moved to app.log.1 at each start once
# it passes 20 MB. The watch's own record stays in watch.ndjson beside it.
set -euo pipefail

LABEL="com.novatalis.lens.app"
UID_NOW="$(id -u)"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(dirname "$HERE")"
APP_DIR="$HOME/Library/Application Support/NovatalisLens"
APP="$APP_DIR/Novatalis Lens.app"
LOG_DIR="$HOME/Library/Logs/NovatalisLens"
LOG="$LOG_DIR/app.log"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
API_PORT="${API_PORT:-8000}"
UI_PORT="${UI_PORT:-8501}"

loaded() { launchctl print "gui/$UID_NOW/$LABEL" >/dev/null 2>&1; }
listening() { { lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null || true; } | head -1; }

stop() {
  launchctl bootout "gui/$UID_NOW/$LABEL" 2>/dev/null || true
  for _ in $(seq 1 20); do
    [ -z "$(listening "$API_PORT")" ] && [ -z "$(listening "$UI_PORT")" ] && return 0
    sleep 1
  done
}

status() {
  if loaded; then
    echo "Login job: loaded ($(launchctl print "gui/$UID_NOW/$LABEL" | awk '/state =/{print $3; exit}'))"
  else
    echo "Login job: not installed"
  fi
  if curl -fsS -m 5 "http://localhost:$API_PORT/book/revision" >/dev/null 2>&1; then
    echo "API  http://localhost:$API_PORT  answering"
  else
    echo "API  http://localhost:$API_PORT  not answering"
  fi
  if curl -fsS -m 5 "http://localhost:$UI_PORT/_stcore/health" >/dev/null 2>&1; then
    echo "UI   http://localhost:$UI_PORT  answering"
  else
    echo "UI   http://localhost:$UI_PORT  not answering"
  fi
  if [ -f "$LOG_DIR/watch.ndjson" ]; then
    /usr/bin/python3 -c 'import json,sys; l=json.loads(open(sys.argv[1]).read().splitlines()[-1]); print("Watch, last pass", l.get("finished_at"), "-", l.get("sentence"))' "$LOG_DIR/watch.ndjson" 2>/dev/null || true
  fi
  echo "Log: $LOG"
}

case "${1:-install}" in
  status) status
    if [ -f "$LOG_DIR/travel_on" ]; then echo "Travel: on (the watch pushes the Mac's decisions to mac-edits hourly)"; else echo "Travel: off"; fi
    exit 0 ;;
  travel)
    # One writer (backend/one_writer.py): the watch pushes this Mac's decisions to the
    # mac-edits branch at most hourly, and the scheduled run applies them before it sizes
    # anything. A standing automatic push to GitHub, so it is off until switched on here.
    case "${2:-}" in
      on) mkdir -p "$LOG_DIR"; touch "$LOG_DIR/travel_on"; echo "Travel on: the next watch pass pushes to mac-edits." ;;
      off) rm -f "$LOG_DIR/travel_on"; echo "Travel off." ;;
      *) echo "usage: bash deploy/install_app.sh travel on|off"; exit 2 ;;
    esac
    exit 0 ;;
  remove)
    stop
    rm -f "$PLIST"
    echo "Removed the login job. The app is left in $APP_DIR; start the terminal with ./run.sh."
    exit 0 ;;
  restart)
    loaded || { echo "Not installed; run: bash deploy/install_app.sh"; exit 1; }
    launchctl kickstart -k "gui/$UID_NOW/$LABEL"
    echo "Restarted. Give it a minute, then: bash deploy/install_app.sh status"
    exit 0 ;;
  install) ;;
  *) echo "usage: bash deploy/install_app.sh [install|status|restart|remove|travel on|off]"; exit 2 ;;
esac

# A terminal started by hand holds the same ports; the login job would fail behind it.
if ! loaded; then
  for port in "$API_PORT" "$UI_PORT"; do
    pid="$(listening "$port")"
    if [ -n "$pid" ]; then
      echo "Port $port is in use (pid $pid, $(ps -o command= -p "$pid" | cut -c1-80))."
      echo "Stop the terminal started with ./run.sh (Ctrl-C in its tab), then run this again."
      exit 1
    fi
  done
fi

mkdir -p "$APP_DIR" "$LOG_DIR" "$HOME/Library/LaunchAgents"

# What the app runs. Errors are caught, so a stop never leaves a dialog on screen; the
# job starts it again whatever its exit (KeepAlive), at most once in 30 seconds.
WORK="$(mktemp -d)"
SCRIPT="$WORK/app.applescript"
trap 'rm -rf "$WORK"' EXIT
COMMAND="export LANG=en_GB.UTF-8 ER_HEADLESS=1; cd '$REPO' || exit 1; \
if [ -f '$LOG' ] && [ \$(stat -f%z '$LOG') -gt 20000000 ]; then mv '$LOG' '$LOG.1'; fi; \
echo \"\$(date -u +%FT%TZ) starting the app from the login job\" >> '$LOG'; \
exec ./run.sh >> '$LOG' 2>&1 < /dev/null"
ESCAPED="$(printf '%s' "$COMMAND" | sed 's/\\/\\\\/g; s/"/\\"/g')"
cat > "$SCRIPT" <<APPLESCRIPT
-- Novatalis Lens: runs run.sh for the login job ($LABEL). Built by deploy/install_app.sh.
try
	do shell script "$ESCAPED"
end try
APPLESCRIPT

STAMP="$APP/Contents/Resources/novatalis-command.txt"
if [ -d "$APP" ] && [ -f "$STAMP" ] && [ "$(cat "$STAMP")" = "$COMMAND" ]; then
  echo "The app is current; not rebuilt."
else
  rm -rf "$APP"
  osacompile -o "$APP" "$SCRIPT"
  # No Dock icon: it is a background app.
  plutil -replace LSUIElement -bool true "$APP/Contents/Info.plist"
  plutil -replace CFBundleIdentifier -string "$LABEL" "$APP/Contents/Info.plist"
  plutil -replace CFBundleName -string "Novatalis Lens" "$APP/Contents/Info.plist"
  printf '%s' "$COMMAND" > "$STAMP"
  codesign --force --sign - "$APP" 2>/dev/null
  echo "Built $APP"
fi

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$APP/Contents/MacOS/applet</string>
    </array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
    <key>ThrottleInterval</key><integer>30</integer>
    <key>ProcessType</key><string>Interactive</string>
    <key>StandardOutPath</key><string>$LOG</string>
    <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLIST
plutil -lint "$PLIST" >/dev/null

stop
launchctl bootstrap "gui/$UID_NOW" "$PLIST"

echo "Installed: the app starts at login and again if it stops."
echo "Waiting for it to answer (the first start runs the morning briefing first)…"
for _ in $(seq 1 90); do
  if curl -fsS -m 3 "http://localhost:$UI_PORT/_stcore/health" >/dev/null 2>&1 \
     && curl -fsS -m 3 "http://localhost:$API_PORT/book/revision" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
status
