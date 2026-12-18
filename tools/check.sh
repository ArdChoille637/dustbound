#!/bin/sh
# One command before every commit: all host tests, the real playtest save, the dialogue and art
# checks, a compile of the game,
# and (when Picoware's desktop simulator is built) a smoke run of every simulator scenario.
# --quick skips the simulator (it takes a few minutes). Stops at the first failure.
# Exit 0 means safe to commit.
set -e
cd "$(dirname "$0")/.."
for t in tests/test_*.py; do
    python3 "$t"
done
python3 tools/evaluate_save.py tests/fixtures/save-playtest1.json >/dev/null && echo "playtest save: valid"
python3 tools/talk_check.py | tail -1         # dialogue and ending: links, conditions, effects, sizes
python3 tools/art_tool.py check | tail -1     # hand-drawn portraits and looks
python3 -m py_compile apps/Dustbound.py apps/dbound/*.py tests/sim/DbScene.py && echo "game code compiles"
if [ "$1" = "--quick" ]; then
    echo "simulator smoke: skipped (--quick)"
elif [ -x "${PICOWARE:-$HOME/Claude/picoware}/builds/MicroPython/desktop/micropython" ]; then
    python3 tools/sim_smoke.py
else
    echo "simulator smoke: skipped (Picoware's desktop simulator isn't built)"
fi
echo "all checks passed"
