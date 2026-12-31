#!/bin/bash
# Install, or remove, the launchd jobs that start the refresh and the news passes from this
# Mac (deploy/trigger_refresh.py says why), and the one that says when the watch has gone
# silent (deploy/watch_alarm.py).
#
#   bash deploy/install_trigger.sh            install, or reinstall after a change
#   bash deploy/install_trigger.sh remove     take every job out
#
# The script is copied out of the repository to ~/Library/Application Support, because
# the repository sits in iCloud Drive, which macOS protects from background jobs and
# which can offload a file to a placeholder a job cannot read. The token stays in the
# login keychain. Logs go to ~/Library/Logs/NovatalisLens/trigger.log. After each trigger
# the job runs deploy/sync_book.py, which waits for the run and swaps in the book it
# publishes; the book lives in ~/Library/Application Support/NovatalisLens/book, outside
# iCloud, and backend/er_tool.db links to it (sync_book.py --adopt, once).
#
# Times are this Mac's local time: the refresh at 06:00 every day and the pulse pass at
# 10:00 on weekdays. In London that is 06:00 UTC in winter and 05:00 UTC in summer,
# before any market the book quotes opens either way. The news pass at 07:15 (European
# releases), 12:30 and 14:30 (before the US open), 21:45 and 23:00 (after its close) on
# weekdays; the book it publishes is taken by the watch's own look for a newer one. A time missed while the Mac
# sleeps runs at the next wake, which is launchd's own rule; the script then sends
# nothing if GitHub has already done that day's run.
#
# For the Mac to be awake at 06:00 it has to wake itself, which needs your password:
#   sudo pmset repeat wakeorpoweron MTWRFSU 05:58:00
set -euo pipefail

HOME_DIR="$HOME"
APP_DIR="$HOME_DIR/Library/Application Support/NovatalisLens"
LOG_DIR="$HOME_DIR/Library/Logs/NovatalisLens"
AGENTS="$HOME_DIR/Library/LaunchAgents"
UID_NOW="$(id -u)"
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/trigger_refresh.py"
SYNC="$HERE/sync_book.py"
ALARM="$HERE/watch_alarm.py"
LABELS=("com.novatalis.lens.trigger.refresh" "com.novatalis.lens.trigger.pulse"
        "com.novatalis.lens.trigger.news" "com.novatalis.lens.alarm")

remove() {
  for label in "${LABELS[@]}"; do
    launchctl bootout "gui/$UID_NOW/$label" 2>/dev/null || true
    rm -f "$AGENTS/$label.plist"
  done
}

if [ "${1:-}" = "remove" ]; then
  remove
  echo "Removed the trigger jobs and the alarm. The copied scripts and the logs are left in place."
  exit 0
fi

[ -f "$SRC" ] || { echo "trigger_refresh.py not found beside this script"; exit 1; }
mkdir -p "$APP_DIR" "$LOG_DIR" "$AGENTS"
cp "$SRC" "$APP_DIR/trigger_refresh.py"
cp "$SYNC" "$APP_DIR/sync_book.py"
cp "$ALARM" "$APP_DIR/watch_alarm.py"
chmod 700 "$APP_DIR/trigger_refresh.py" "$APP_DIR/sync_book.py" "$APP_DIR/watch_alarm.py"
# The copied sync carries the Mac's edits with the repository's backend, so it is told
# where the repository is.
dirname "$HERE" > "$APP_DIR/repo_path"

RUN="/usr/bin/python3 \"$APP_DIR/trigger_refresh.py\""
SYNC_RUN="/usr/bin/python3 \"$APP_DIR/sync_book.py\""

plist() {   # label, command, when (a launchd key and its value), log
  cat > "$AGENTS/$1.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>$1</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/sh</string>
        <string>-c</string>
        <string>$2</string>
    </array>
    $3
    <key>StandardOutPath</key><string>$LOG_DIR/$4</string>
    <key>StandardErrorPath</key><string>$LOG_DIR/$4</string>
</dict>
</plist>
PLIST
}

weekdays() {   # hour:minute ... -> the launchd array for Monday to Friday
  local out="<key>StartCalendarInterval</key><array>" at day
  for at in "$@"; do
    for day in 1 2 3 4 5; do
      out="$out<dict><key>Weekday</key><integer>$day</integer><key>Hour</key><integer>$((10#${at%:*}))</integer><key>Minute</key><integer>$((10#${at#*:}))</integer></dict>"
    done
  done
  echo "$out</array>"
}
DAILY='<key>StartCalendarInterval</key><dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>0</integer></dict>'

remove
# Start the run, then wait for it and bring this Mac's book up to the one it publishes
# (deploy/sync_book.py). The sync waits up to six hours and logs why if it does not swap.
plist "${LABELS[0]}" "$RUN refresh; $SYNC_RUN --kind refresh --wait" "$DAILY" trigger.log
plist "${LABELS[1]}" "$RUN pulse; $SYNC_RUN --kind pulse --wait" "$(weekdays 10:00)" trigger.log
plist "${LABELS[2]}" "$RUN news" "$(weekdays 07:15 12:30 14:30 21:45 23:00)" trigger.log
plist "${LABELS[3]}" "/usr/bin/python3 \"$APP_DIR/watch_alarm.py\"" \
  "<key>StartInterval</key><integer>600</integer>" alarm.log
for label in "${LABELS[@]}"; do
  plutil -lint "$AGENTS/$label.plist" >/dev/null
  launchctl bootstrap "gui/$UID_NOW" "$AGENTS/$label.plist"
done

echo "Installed: refresh at 06:00 daily, pulse at 10:00 on weekdays (this Mac's local time),"
echo "each followed by a sync of this Mac's book to the one the run publishes; the news pass at"
echo "07:15, 12:30, 14:30, 21:45 and 23:00 on weekdays; and, every ten minutes, a check that the"
echo "watch is alive."
echo "Send one test notification, and turn alerts to your phone on:"
echo "  /usr/bin/python3 \"$APP_DIR/watch_alarm.py\" --test"
echo "  /usr/bin/python3 \"$APP_DIR/watch_alarm.py\" --phone-on"
echo "Check the sync without changing anything:"
echo "  /usr/bin/python3 \"$APP_DIR/sync_book.py\" --dry-run"
echo "Check the token without sending anything:"
echo "  /usr/bin/python3 \"$APP_DIR/trigger_refresh.py\" refresh --dry-run"
echo "Log: $LOG_DIR/trigger.log"
