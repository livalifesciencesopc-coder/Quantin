#!/bin/bash
# Runs `python -m quantin refresh` every Tuesday to Saturday at 08:13 (after each US trading day).
# If the Mac is asleep at that time, macOS runs it when the Mac wakes.
# Install:   bash ~/quantin/scripts/install_schedule.sh
# Remove:    bash ~/quantin/scripts/install_schedule.sh remove
set -e
Q="$HOME/quantin"; PLIST="$HOME/Library/LaunchAgents/com.quantin.refresh.plist"; LABEL="com.quantin.refresh"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "$1" = "remove" ]; then rm -f "$PLIST"; echo "Quantin schedule removed."; exit 0; fi
[ -x "$Q/.venv/bin/python" ] || { echo "No virtual environment at $Q/.venv"; exit 1; }
mkdir -p "$HOME/Library/LaunchAgents" "$Q/logs"
{
cat <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>WorkingDirectory</key><string>$Q</string>
  <key>ProgramArguments</key><array><string>$Q/.venv/bin/python</string><string>-m</string><string>quantin</string><string>refresh</string></array>
  <key>StartCalendarInterval</key><array>
XML
for d in 2 3 4 5 6; do echo "    <dict><key>Weekday</key><integer>$d</integer><key>Hour</key><integer>8</integer><key>Minute</key><integer>13</integer></dict>"; done
cat <<XML
  </array>
  <key>StandardOutPath</key><string>$Q/logs/launchd.log</string>
  <key>StandardErrorPath</key><string>$Q/logs/launchd.log</string>
</dict></plist>
XML
} > "$PLIST"
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Quantin will refresh every Tuesday to Saturday at 08:13. Log: $Q/logs/refresh.log"
