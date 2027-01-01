# Dustbound: project rules

A MicroPython critter-catching RPG for the ClockworkPi PicoCalc (Pico 2 W) running Picoware.
`apps/Dustbound.py` is the entry point Picoware loads, and `apps/dbound/` holds the game. On the
card both lie in Picoware's games folder, `picoware/apps/games/`.
The plan is in [docs/ROADMAP.md](docs/ROADMAP.md) and the device's limits are in
[docs/HARDWARE.md](docs/HARDWARE.md).

## Rules

1. **Never run** `tools/push.py` (without `--dry-run`), `tools/install-to-sd.sh` or
   `tools/fix_picoware_dirs.py`. They write to a real device or a raw disk. Edit and unit-test them only.
2. **`~/Claude/picoware` is read-only.** Nothing in this repo writes into it.
3. **Do not push to origin, and do not delete branches or worktrees.** Commit locally. The owner
   pushes and cleans up.
4. **Saves stay compatible.** `tests/fixtures/save-playtest1.json` (v1),
   `tests/fixtures/playtest2/save.json` (v2) and `tests/fixtures/playtest3/save.json` (v2, both
   bosses beaten) must load. New save keys are optional with defaults in
   `World.from_dict`; update `REQUIRED`, `V2_KEYS` and `COUNTERS` in `tools/evaluate_save.py` with them.
5. **`picoware/dustbound/` holds at most six files**: `save.json`, `save2.json`, `save3.json`
   (the three save slots), `save.bak`, `options.json`, `log.txt`. Never add another, and never create
   a folder on the device.
6. **The target is MicroPython 1.28 on a 32-bit, 357 KB heap.** Integer math only in rules code. No
   new module-level tables, no new dependencies, no large temporaries. Do not add game modules:
   every `.py` costs compile memory on the device. (`link.py`, `cheats.py`, `commune.py`, `gamble.py` and
   `drifter.py` are the only exceptions: each is loaded only while LINK, CHEATS, a commune's page or the
   gambling tables are open, or a drifter is about, and nothing else may import them.)
7. **These modules must stay importable under CPython** (the tests need it): `data`, `mon`, `battle`,
   `world`, `savefile`, `notes`, `art`, `ui`.
8. **Every hardware call is guarded.** Anything from `picoware_southbridge` goes in `try/except` with
   a silent fallback: the simulator has no such module and the owner's card may run an older Picoware.
9. **Never add a top-level `from dbound import ...` to `apps/Dustbound.py`.** Picoware unloads app
   modules between importing the app and calling `start()`; the lazy imports are what make that work.
   Keep `apps/dbound/__init__.py` (one comment line): it gives the package the `__file__` Picoware
   looks for when it unloads the game. `start()` and `stop()` also unload every `dbound` module
   themselves, so a relaunch always runs on freshly imported ones.
10. `apps/dbound/sndinfo.py` and `apps/dbound/wav/*` are generated: edit `tools/make_audio.py`.
11. All text and data strings stay ASCII. Storage paths have no leading slash; `play_wav` paths do.
12. Change what the task asks for and nothing more: no refactors, renames or style changes on the
    side. Every fix comes with a host test where one is possible.

## How to run things

| What | Command |
|---|---|
| All host tests | `for t in tests/test_*.py; do python3 "$t"; done` |
| Gate without simulator | `tools/check.sh --quick` |
| Full gate (8-15 min) | `tools/check.sh` |
| Simulator scenarios | `python3 tools/sim_smoke.py [names] [--show]` |
| Balance targets | `python3 tools/balance_sim.py --targets -n 2400` (the test uses 2400; the default 1000 prints different numbers) |
| Economy | `python3 tools/balance_sim.py --economy` |
| Fixture saves | `python3 tools/evaluate_save.py tests/fixtures/save-playtest1.json` |
| Bots that hunt for bugs | `python3 tools/playbot.py` (a page in the browser; `--headless --minutes 2` for a summary, `--replay <report>` for one bug) |
| Pocket server for LINK | `python3 tools/make_server.py`, then `python3 dist/dustbound-server.py` ([docs/LINK.md](docs/LINK.md)) |

Set `PYTHONDONTWRITEBYTECODE=1` in agent runs (`tools/check.sh` sets it for itself).

**The gate.** Run `tools/check.sh` before every commit. It runs every step even when an earlier one
failed: each test file, both fixture saves, a compile under CPython and, when Picoware's desktop
MicroPython is built, under MicroPython as well (also with `--quick`), then the simulator. Failures
are reported where they happen and listed again at the end, and the exit code is non-zero if any
step failed. A test file is a plain script that stops at its first failing test.

**The simulator.** Each `tools/sim_smoke.py` run builds its own temporary SD card, linked to the
checkout the script lives in, so parallel runs and runs from a worktree are safe and test their own
code. The simulator is 64-bit with a 16 MB heap: it proves flows, never memory.
