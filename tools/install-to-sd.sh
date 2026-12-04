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
# The save folder, made here so that it is a properly zeroed one (the game makes it itself if it is
# missing, and a folder the device makes is only safe for a few files). Existing saves are untouched.
mkdir -p "$SD/picoware/dustbound"
if ! diff -rq -x __pycache__ -x .DS_Store -x '._*' apps/dbound "$SD/picoware/apps/dbound" \
   || ! cmp -s apps/Dustbound.py "$SD/picoware/apps/Dustbound.py"; then
    echo "VERIFY FAILED - the card doesn't match apps/ (card left mounted so you can look)"
    exit 1
fi
# On a FAT card macOS keeps the extended attribute it puts on new files (com.apple.provenance) in
# a "._name" sidecar file. Picoware doesn't need them. Sweep them up last, after a sync, once
# nothing else will touch the card (the v1.0.1 install left two behind), and say if any remain.
sync
find "$SD/picoware/apps/dbound" -name '._*' -delete
rm -f "$SD/picoware/apps/._Dustbound.py" "$SD/picoware/apps/._dbound"
sync
left=$(find "$SD/picoware/apps/dbound" "$SD/picoware/apps/._Dustbound.py" "$SD/picoware/apps/._dbound" \
       -name '._*' 2>/dev/null || true)
[ -z "$left" ] || echo "note: macOS sidecar files are still on the card: $left"
diskutil eject "$SD" >/dev/null && echo "Dustbound installed and verified - card ejected"
