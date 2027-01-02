#!/bin/sh
# One command before every commit. It runs, in this order:
#   - every host test (tests/test_*.py)
#   - tools/evaluate_save.py on both playtest saves in tests/fixtures
#   - the map, dialogue and art checks (tools/map_check.py, talk_check.py, art_tool.py check)
#   - a CPython compile of the game code (in memory: no __pycache__ is written)
#   - the same compile under MicroPython, when Picoware's desktop build of it exists (the device
#     runs MicroPython, which rejects some syntax that CPython accepts), and the pocket server's
#     tests under it as well (a microcontroller can be the server)
#   - a smoke run of every simulator scenario (8-15 minutes), when that build exists
# --quick skips only the simulator. PICOWARE=<dir> names a Picoware checkout other than
# ~/Claude/picoware.
# Every step runs even when an earlier one failed. A failure is reported where it happens and
# again in the list at the end. Exit 0 means safe to commit; exit 1 means a step failed.
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.." || exit 1
quick=$1
MPY="${PICOWARE:-$HOME/Claude/picoware}/builds/MicroPython/desktop/micropython"
set -- apps/Dustbound.py apps/dbound/*.py server/*.py tests/sim/DbScene.py  # the game code
failed=""
nfailed=0

step() {        # step NAME COMMAND [ARG...]: run it; report and remember a failure, then go on
    name=$1
    shift
    "$@" && return 0
    echo "FAILED: $name"
    failed="$failed
  $name"
    nfailed=$((nfailed + 1))
}

valid_save() {  # valid_save FILE: quiet unless the save is not valid
    out=$(python3 tools/evaluate_save.py "$1" 2>&1) || { echo "$out"; return 1; }
    echo "playtest save valid: $1"
}

quiet() {       # quiet COMMAND [ARG...]: only its last line, unless it fails
    out=$("$@" 2>&1) || { echo "$out"; return 1; }
    echo "$out" | tail -1
}

compiles() {    # compiles INTERPRETER LABEL FILE...: compile every file, writing nothing
    py=$1
    label=$2
    shift 2
    bad=0
    for p in "$@"; do
        "$py" -c "compile(open('$p').read(), '$p', 'exec')" || bad=1
    done
    [ $bad = 0 ] && echo "game code compiles ($label, $# files)"
}

for t in tests/test_*.py; do
    step "$t" python3 "$t"
done
for f in tests/fixtures/save-playtest1.json tests/fixtures/playtest2/save.json tests/fixtures/playtest3/save.json; do
    step "evaluate_save $f" valid_save "$f"
done
step "map check" quiet python3 tools/map_check.py            # rows, ways out, people, reachability
step "dialogue check" quiet python3 tools/talk_check.py     # links, conditions, effects, sizes
step "art check" quiet python3 tools/art_tool.py check       # hand-drawn portraits and looks
step "CPython compile" compiles python3 CPython "$@"
if [ -x "$MPY" ]; then
    step "MicroPython compile" compiles "$MPY" MicroPython "$@"
    for t in tests/test_link_server.py tests/test_link_net.py; do
        step "$t under MicroPython" quiet "$MPY" "$t"
    done
else
    echo "MicroPython compile: skipped (Picoware's desktop MicroPython isn't built)"
fi
if [ "$quick" = "--quick" ]; then
    echo "simulator smoke: skipped (--quick)"
elif [ -x "$MPY" ]; then
    step "simulator smoke" python3 tools/sim_smoke.py
else
    echo "simulator smoke: skipped (Picoware's desktop simulator isn't built)"
fi
if [ $nfailed -gt 0 ]; then
    echo "FAILED steps ($nfailed):$failed"
    exit 1
fi
echo "all checks passed"
