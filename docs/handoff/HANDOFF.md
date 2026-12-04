# Handoff: Dustbound v1.1.2 hardening session (Sonnet, ultracode)

Written 2026-12-04 from a full review of main at `e7c0ae0` (v1.1.1) and of the ClockworkPi PicoCalc
schematic and STM32 firmware. You are picking this up cold. Read this file fully, then the two
companions as you need them:

- [REVIEW-FINDINGS.md](REVIEW-FINDINGS.md): all 43 findings with evidence, fix and skeptic verdict.
  This plan refers to them by ID (for example `runtime:R1`).
- [PICOCALC-HARDWARE.md](PICOCALC-HARDWARE.md): pinout, power tree, southbridge registers, audio chain.
- [proposal-4.diff](proposal-4.diff): the chosen 1.3 rebalance, as a reference diff (do not `git apply` it).

## Goal

Ship **v1.1.2**: the commit gate green, roadmap 1.3 (starter and boss rebalance) landed, and the
confirmed bugs fixed, so the owner can run device playtest 3 on a build that is safe to exit,
relaunch and save on. **No new content.** Phase 2 of the roadmap (new maps, critters, the map loader)
waits for that playtest.

## Where things stand

- `tools/check.sh` is **red**. The untracked `tests/test_balance.py` fails 8 targets, and `set -e`
  stops the script there, so the battle, notes, save and world tests, the save evaluation, the
  compile and the simulator never run. Run alone, all of those pass (art 5, battle 23, notes 9,
  save 17, world 23, 14 simulator scenarios).
- 1.3 baseline (`python3 tools/balance_sim.py --targets -n 2400`): Lv9-10 party vs Vex wins
  Gilla 0% / Burrowl 0% / Tinker 18% (target 60-75%); solo spread 25/36/71/83 points at Lv11-14
  (target 15 or less); Burrowl vs Moe 40% (target 70% or more).
- Three old rebalance proposals sit in branches `worktree-wf_6d99a677-2b6-{1,2,4}`, based on
  `cf78813`, not main. All three pass the targets once re-applied to main. Proposal 4 is the smallest
  and keeps the boss's real moves and heal.
- The engine math is sound: no arithmetic, float or MicroPython-compatibility bugs were found. Every
  Picoware call matches the v2.6.0 source.

## Hard rules

1. **Never run** `tools/push.py` (without `--dry-run`), `tools/install-to-sd.sh` or
   `tools/fix_picoware_dirs.py`. They write to a real device or a raw disk. Edit and unit-test them only.
2. **`~/Claude/picoware` is read-only**, apart from the simulator's own scratch card.
3. **Do not push to origin, and do not delete the three proposal branches or worktrees.** Commit
   locally, one commit per work package. The owner pushes and cleans up.
4. **Saves stay compatible.** `tests/fixtures/save-playtest1.json` (v1) and
   `tests/fixtures/playtest2/save.json` (v2) must load. New save keys are optional with defaults in
   `World.from_dict`; update `REQUIRED`, `V2_KEYS` and `COUNTERS` in `tools/evaluate_save.py` with them.
5. **`picoware/dustbound/` holds exactly four files**: `save.json`, `save.bak`, `options.json`,
   `log.txt`. Never add a fifth, and never create a folder on the device.
6. **Target is MicroPython 1.28 on a 32-bit, 357 KB heap.** Integer math only in rules code. No new
   module-level tables, no new dependencies, no large temporaries. Do not add game modules except
   `apps/dbound/__init__.py`: every `.py` costs compile memory on the device (source is already 156 KB).
7. **These modules must stay importable under CPython** (the tests need it): `data`, `mon`, `battle`,
   `world`, `savefile`, `notes`, `art`, `ui`.
8. **Every hardware call is guarded.** Anything from `picoware_southbridge` goes in `try/except` with
   a silent fallback: the simulator has no such module and the owner's card may run an older Picoware.
9. **Never add a top-level `from dbound import ...` to `apps/Dustbound.py`.** Picoware cleans modules
   between importing the app and calling `start()`; the lazy imports are what make that work.
10. `apps/dbound/sndinfo.py` and `apps/dbound/wav/*` are generated: edit `tools/make_audio.py`.
11. All text and data strings stay ASCII. Storage paths have no leading slash; `play_wav` paths do.
12. Fix what the finding says and nothing more. No refactors, renames or style changes outside it.
    Each fix comes with a test where one is possible on the host.

## How to run things

| What | Command |
|---|---|
| All host tests | `for t in tests/test_*.py; do python3 "$t"; done` |
| Gate without simulator | `tools/check.sh --quick` |
| Full gate (8-15 min) | `tools/check.sh` |
| Balance targets | `python3 tools/balance_sim.py --targets -n 2400` (the test uses 2400; the default 1000 prints different numbers) |
| Economy | `python3 tools/balance_sim.py --economy` |
| Fixture saves | `python3 tools/evaluate_save.py tests/fixtures/save-playtest1.json` |

Set `PYTHONDONTWRITEBYTECODE=1` in agent runs.

**Simulator trap.** `tools/sim_smoke.py` uses one shared SD card, and its symlinks point at the
**main checkout**. Two runs at once corrupt each other, and a run from a worktree silently tests
main's code. Until WP0 fixes that, run the simulator only from main, one run at a time, by the
orchestrator and never by a parallel agent. The simulator has a 16 MB heap: it proves flows, never
memory.

## Orchestration

Use one workflow per stage and read the result before starting the next. Stages 0 and 1 are serial
on main. Stage 2 fans out with `isolation: 'worktree'`; each agent owns the files listed and may not
edit any other tracked file. Merge the branches one at a time and run `tools/check.sh --quick`
after each merge.

Give every implementing agent: the finding IDs with their full text from REVIEW-FINDINGS.md, the
files it owns, the relevant hard rules, and the exact command that proves it is done. Have it
return the diff summary, the test output and anything it could not do. After each package, one
skeptic agent reads the diff against the finding and tries to show the fix is wrong or incomplete.

### Stage 0: make the gate honest (serial, on main)

**WP0.** One agent, then the orchestrator runs the full gate including the simulator.

| Item | Change | Done when |
|---|---|---|
| `runtime:R1` | Add `apps/dbound/__init__.py` holding one comment line. Without it the modules have no package `__file__` match in Picoware's `cleanup_modules`, the game is never unloaded, and a relaunch runs on stale duplicate modules. In `Dustbound.stop()` also drop the art caches. | A host test simulates Picoware's rule (delete every `sys.modules` entry whose `__file__` contains `/picoware/apps/`) and finds no `dbound` module left; a second start gets fresh modules |
| `runtime:R7` | In `Dustbound.start()`'s except branch, call `_app.stop()` in a `try` before clearing `_app` | Covered by reading; add to the stub tests in WP7 |
| `tooling:F1`, `tooling:F13` | `tools/check.sh` runs every test file, reports every failure, and exits non-zero at the end if any failed. Add `PYTHONDONTWRITEBYTECODE=1`. When the desktop MicroPython binary exists, import-compile the game with it even under `--quick` | A deliberately failing test no longer hides the files after it |
| `tooling:F2` | `tools/sim_smoke.py`: copy the simulator card to a temp directory per run (or take a lock file), and always point the three app symlinks at the checkout the script runs from | Two runs back to back from different checkouts each test their own code |
| `tooling:F12` | Add `.claude/` to `.gitignore`. Write a `CLAUDE.md` from the "Hard rules" and "How to run things" sections above | Files exist |

Do not commit `tests/test_balance.py` yet: it goes in with Stage 1.

### Stage 1: roadmap 1.3 rebalance (serial, on main)

**WP1.** One agent owns `apps/dbound/data.py`, `tools/balance_sim.py`, `tests/test_balance.py`.

1. Record the baseline numbers (targets at `-n 2400`, and `--economy`).
2. Hand-apply proposal 4's edits to main's `data.py`. The branch is older than main, so never take
   its Vex block whole. Change only:
   - Gilla: base AGI 40 to 55; Jawlock at Lv10 instead of Lv12.
   - Burrowl: learns Rend at Lv7 (new learnset entry before Dust Cloud).
   - Clawmaw: types `(FERAL,)` instead of `(SCALE, FERAL)`; base AGI 70 to 48.
   - Vex's team: Rattler Lv8, Hornback Lv9, Clawmaw Lv9 with moves `Rend, Jawlock, Gamma Burst, Lunge`.
   - Keep main's `"reward": 25`, main's after-battle text and `"heals": ("Super Stim", 1)`.
3. Tighten the targets (`engine:R5`) in `balance_sim.py`: a lone Lv10 starter beats Vex at most 25%
   of the time, and no single party mix wins under 40%. Proposal 4 measured 10-19% and 46-90%.
4. Pin the crit threshold (`engine:R3`): a `test_battle` case asserting the Rend crit chance per
   species, and a comment by `SPECIES` that base AGI 64 or more makes high-crit moves a guaranteed crit.
5. Burrowl now has 5 learnset entries, so the forget-oldest-move branch in `Mon.gain_exp`
   (`mon.py:84-90`) runs for the first time in the real game. Add a test for it.
6. Commit `tests/test_balance.py` in the same commit.

Done when: `tests/test_balance.py` passes on seeds 1 to 8 at n=2400, `--economy` targets pass, all
other tests pass, and the before and after numbers are in the commit message and the ROADMAP 1.3 row.
Expected: party about 66-71% for each starter, solo spread up to 13 points, Moe 89% or more.

If the numbers miss, the levers are in REVIEW-FINDINGS.md under "Rules engine, Notes". The tuning is
tightly coupled: re-run the targets after any change to Clawmaw, Gilla's AGI or Burrowl's learnset.
Do not fall back to proposals 1 or 2 without the owner.

### Stage 2: bug fixes (parallel, one worktree each)

| WP | Owns | Findings | Notes |
|---|---|---|---|
| **WP2 app loop** | `apps/dbound/app.py`, `apps/dbound/scene.py` | `hardware:HW-1` = `runtime:R4`, `runtime:R2`, `hardware:HW-2`, `hardware:HW-7`, `hardware:HW-6` (code part), `runtime:R8`, `runtime:R9` | Battery gets its own 30-60 s timer that key presses do not reset; the autosave still fires only in world mode with nothing queued, with a pending latch. Treat a reading of 0 as "no battery". Brightness: read the live level, offer distinct steps snapped to multiples of 16 with a floor of 16, restore the exact level on exit. One guarded `draw_world` helper with the free-memory-and-retry-once logic, used by the step, spot and wipe animations; do not wrap `next(self.anim)`. `R9` may need two lines in `world.py`: coordinate with WP3 by doing it after WP3 merges |
| **WP3 saves** | `apps/dbound/savefile.py`, `apps/dbound/mon.py`, `apps/dbound/world.py`, `tests/test_save.py`, `tests/test_world.py` | `runtime:R3`, `runtime:R5`, `engine:R7`, `runtime:R10` | Abort before touching `save.json` when `save.bak` did not land. Compare sizes in bytes. Clamp loaded HP, drop unknown moves. Add an explicit `migrate(d)` keyed on `d.get("v", 1)`; after loading, a player on an unknown map or an unwalkable tile is moved to the heal spot and that is logged. Add fixtures for each case |
| **WP4 battle** | `apps/dbound/battle.py`, `apps/dbound/fight.py`, `tests/test_battle.py` | `engine:R4`, `engine:R6`, `engine:R8` | `R4`: a double KO with no player critter standing is a loss with no prize. `R6` and `R8` are design calls; apply the defaults below. Add the missing tests listed under "Rules engine, Notes, Test gaps": Struggle and AP exhaustion, sleep and stun flow, EXP split, a failed run. The damage roll loops until `rnd(256) >= 217`, so a fake `rnd` that never returns that hangs the test. Re-run the balance targets after any engine change |
| **WP5 audio** | `apps/dbound/snd.py`, `tools/make_audio.py`, generated `wav/` and `sndinfo.py` | `runtime:R6`, `hardware:HW-4`, `hardware:HW-5` | Restore the system volume in `Sound.stop()`. In the generator: raise the bass voices an octave or give them harmonics above 226 Hz (the speaker amps' high-pass), and budget peaks so music plus the loudest effect stays at or under full scale. Keep every file 8-bit mono 11025 Hz and keep loop lengths unchanged. This cannot be judged without the device: put it in its own commit and list it for the owner to listen to |
| **WP6 tools** | `tools/push.py`, `tools/install-to-sd.sh`, `tools/fix_picoware_dirs.py`, new `tests/test_tools.py` | `tooling:F3`, `tooling:F4`, `tooling:F5`, `tooling:F6` | Restore refuses unless the volume serial and geometry match the backup and the target cluster still looks like that folder. Treat entries with the directory attribute or a start cluster as data. Compare WAVs by digest. The installer creates `picoware/dustbound` on the Mac. Test the repair tool only against a synthetic FAT32 image file built in a temp directory. Flag the whole diff for owner review: it runs under sudo on a raw disk |
| **WP7 menus** | `apps/dbound/menus.py`, `apps/dbound/box.py` | `runtime:R13` | One shared windowed-list helper (cursor plus top index) lifted from `box.py`, used by the dex, notes, bag, shop and sell lists. No behaviour change at today's counts |

After WP2 to WP7 are merged:

**WP8 controller tests** (serial). Owns new files under `tests/stubs/` and `tests/test_controller.py`,
plus `tests/sim/DbScene.py` for `runtime:R14`. Build minimal stubs (`utime`, the `gc` calls used,
`picoware.system.buttons`, a fake `vm` with draw, storage, button, battery and audio) so `App`,
`Menus`, `Fight` and `Box` run headless under CPython (`tooling:F11`). First tests: options round
trip and the default volume reaching the mixer, the battery timer and low-battery autosave, the
relaunch from WP0, a failed start, the out-of-memory retry during a walk animation, brightness
restore on exit.

**WP9 docs** (serial, last). Owns `README.md` and `docs/*.md` except `docs/handoff/`.
`hardware:HW-3`, `hardware:HW-6` (doc part), `hardware:HW-8` (document the power cut-off only),
`tooling:F7` to `tooling:F10`. Bump `VERSION` in `data.py` to v1.1.2, update the ROADMAP header,
"where the game stands" and Progress sections, mark 1.3 done with its numbers, say 4 files
everywhere, and record that HARDWARE.md's device memory numbers are from v1.1.0 and that upstream
fixed the folder bug only on Picoware's `dev` branch (commit `7d80fff7`), not in v2.6.0.

### Stage 3: final check

1. Orchestrator, on main, alone: `tools/check.sh` in full, simulator included. All 14 scenarios pass.
2. A review workflow over `git diff e7c0ae0..HEAD`: one reviewer each for device runtime, rules and
   saves, and tools, then a skeptic per finding. Fix what is confirmed.
3. Re-run the balance targets on seeds 1 to 8 and both fixture saves through `evaluate_save.py`.
4. Write `docs/PLAYTEST-3-CHECKLIST.md` for the owner (see below). Stop there.

## Design defaults (the owner can overrule; nothing is blocked)

| | Question | Default to implement |
|---|---|---|
| 1.3 | Which rebalance? | Proposal 4. Consequences to state in the commit: Vex's team is Lv8/9/9, his prize falls to 225 caps, a caught Clawmaw is pure FERAL, and post-game wild critters in Cactus Flats out-level the boss |
| `engine:R6` | Should a status move respect type immunity (Neurotoxin on TECH)? | Yes: "shrugs it off", mirrored in `Battle.immune()` so the AI does not waste the move |
| `engine:R8` | Should the player's poison tick on item, switch and failed-run turns, as the enemy's does? | Yes, make both sides the same |
| `hardware:HW-8` | Add a "save and power off" menu entry? | No, document only |
| `hardware:HW-3` | Use the keyboard backlight? | No, document that it is reachable; leave it for roadmap 4.2 |

## Out of scope

- `runtime:R11` and `runtime:R12` (map loader, multi-town and multi-boss support) and roadmap 0.5.
  They are the first work after playtest 3. Do not start them.
- Precompiled `.mpy`, new content, track S items S.2 onward, WiFi play.
- Anything upstream in Picoware.

## What only the device can confirm

Put these in `docs/PLAYTEST-3-CHECKLIST.md` for the owner:

- Exit to Picoware and relaunch in the same power-on; compare the log's title heap numbers between
  the two sessions (`runtime:R1`).
- Heap at title, map entry and battle start and end against the v1.1.0 table in HARDWARE.md.
- The four SCREEN levels look distinct, and the backlight returns to its level on exit.
- The battery figure moves during active play; the low-battery autosave fires.
- Music bass is audible on the speakers and effects over battle music do not crackle (WP5).
- Whether F1 screenshots work at all: Picoware builds the file name from a date containing slashes.
- The HOME key exits without saving. Decide whether `stop()` should autosave.
- A full run against the rebalanced Vex with each starter.

## Final report

End the session with: commits made, findings fixed and findings left (with the reason), before and
after balance numbers, the full gate result, everything the owner must review by hand (WP5 audio,
WP6 raw-disk code), and the playtest checklist path.
