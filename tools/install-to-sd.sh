#!/bin/sh
# Copy Dustbound (code + sound pack) onto the PicoCalc SD card (volume PICOCALC), verify, eject.
# The game goes into Picoware's games folder, picoware/apps/games/, and is opened from the Games
# menu. Saves live in picoware/dustbound/ on the card and are never touched by this script.
#
# Do the FIRST install this way, not over WiFi: folders that Picoware creates itself are only
# partly initialised and break after 7 files (see docs/HARDWARE.md). The Mac creates them properly.
set -e
SD=${SD:-/Volumes/PICOCALC}
[ -d "$SD/picoware/apps" ] || { echo "SD card $SD not mounted (or no picoware/apps on it)"; exit 1; }
cd "$(dirname "$0")/.."
APPS="$SD/picoware/apps"
GAMES="$APPS/games"
mkdir -p "$GAMES"
# A compiled copy (.mpy, from Picoware's own apps folder or its App Store) beside the .py would be
# listed a second time, and the .py wins the import anyway: the games folder keeps the .py only.
rm -f "$GAMES/Dustbound.mpy"
[ ! -d "$GAMES/dbound" ] || find "$GAMES/dbound" -iname '*.mpy' -delete
rsync -rt --exclude='__pycache__' --exclude='.DS_Store' apps/Dustbound.py apps/dbound "$GAMES/"
# The save folder, made here so that it is a properly zeroed one (the game makes it itself if it is
# missing, and a folder the device makes is only safe for a few files). Existing saves are untouched.
mkdir -p "$SD/picoware/dustbound"
if ! diff -rq -x __pycache__ -x .DS_Store -x '._*' apps/dbound "$GAMES/dbound" \
   || ! cmp -s apps/Dustbound.py "$GAMES/Dustbound.py"; then
    echo "VERIFY FAILED - the card doesn't match apps/ (card left mounted so you can look)"
    exit 1
fi
# Earlier versions lay in picoware/apps itself, as .py from this script or as .mpy from
# Picoware's apps folder. Picoware looks there before it looks in games/, so a copy left there is
# the one that would run. It goes now that the new copy is verified; it never held a save.
rm -rf "$APPS/Dustbound.py" "$APPS/Dustbound.mpy" "$APPS/dbound" \
       "$APPS/._Dustbound.py" "$APPS/._Dustbound.mpy" "$APPS/._dbound"
# On a FAT card macOS keeps the extended attribute it puts on new files (com.apple.provenance) in
# a "._name" sidecar file. Picoware doesn't need them. Sweep them up last, after a sync, once
# nothing else will touch the card (the v1.0.1 install left two behind), and say if any remain.
sync
find "$GAMES/dbound" -name '._*' -delete
rm -f "$GAMES/._Dustbound.py" "$GAMES/._Dustbound.mpy" "$GAMES/._dbound"
sync
left=$(find "$GAMES/dbound" "$GAMES/._Dustbound.py" "$GAMES/._dbound" \
       -name '._*' 2>/dev/null || true)
[ -z "$left" ] || echo "note: macOS sidecar files are still on the card: $left"
diskutil eject "$SD" >/dev/null && echo "Dustbound installed in Games and verified - card ejected"
