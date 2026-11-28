#!/bin/sh
# Copy Dustbound (code + sound pack) onto the PicoCalc SD card (volume PICOCALC), verify, eject.
# Saves live in picoware/dustbound/ on the card and are never touched by this script.
#
# Do the FIRST install this way, not over WiFi: folders that Picoware creates itself are only
# partly initialised and break after 7 files (see docs/HARDWARE.md). The Mac creates them properly.
set -e
SD=${SD:-/Volumes/PICOCALC}
[ -d "$SD/picoware/apps" ] || { echo "SD card $SD not mounted (or no picoware/apps on it)"; exit 1; }
cd "$(dirname "$0")/.."
rsync -rt --exclude='__pycache__' --exclude='.DS_Store' apps/Dustbound.py apps/dbound "$SD/picoware/apps/"
find "$SD/picoware/apps/dbound" -name '._*' -delete
rm -f "$SD/picoware/apps/._Dustbound.py" "$SD/picoware/apps/._dbound"     # macOS sidecar litter
if ! diff -rq -x __pycache__ -x .DS_Store apps/dbound "$SD/picoware/apps/dbound" \
   || ! cmp -s apps/Dustbound.py "$SD/picoware/apps/Dustbound.py"; then
    echo "VERIFY FAILED - the card doesn't match apps/ (card left mounted so you can look)"
    exit 1
fi
sync
diskutil eject "$SD" >/dev/null && echo "Dustbound installed and verified - card ejected"
