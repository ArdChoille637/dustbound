#!/bin/sh
# One command before every commit: all host tests, the real playtest save, and a compile of the game.
# Stops at the first failure. Exit 0 means safe to commit.
set -e
cd "$(dirname "$0")/.."
for t in tests/test_*.py; do
    python3 "$t"
done
python3 tools/evaluate_save.py tests/fixtures/save-playtest1.json >/dev/null && echo "playtest save: valid"
python3 -m py_compile apps/Dustbound.py apps/dbound/*.py && echo "game code compiles"
echo "all checks passed"
