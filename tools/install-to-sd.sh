#!/bin/sh
# Copy Dustbound (code + sound pack) onto the PicoCalc SD card (volume PICOCALC) and eject it.
# Saves live in picoware/dustbound/ on the card and are never touched by this script.
set -e
SD=/Volumes/PICOCALC
[ -d "$SD/picoware/apps" ] || { echo "SD card $SD not mounted (or no picoware/apps on it)"; exit 1; }
cd "$(dirname "$0")/.."
rsync -rt --exclude='__pycache__' --exclude='.DS_Store' apps/Dustbound.py apps/dbound "$SD/picoware/apps/"
find "$SD/picoware/apps/dbound" -name '._*' -delete
diff -rq -x __pycache__ apps/dbound "$SD/picoware/apps/dbound" && cmp apps/Dustbound.py "$SD/picoware/apps/Dustbound.py"
sync && diskutil eject "$SD" && echo "Dustbound installed - card ejected"
