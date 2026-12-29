# Handoff: the Picoware track (Sonnet, ultracode)

Written 2026-12-04. The owner contributes to [jblanked/Picoware](https://github.com/jblanked/Picoware),
and Dustbound is one of its apps: PR #439 merged it into `dev` on 2026-11-30, with the FAT32 fix
#441. This plan covers everything that touches Picoware: keeping the upstream copy of Dustbound in
step, the upstream fixes the review found, and getting the owner's PicoCalc onto `dev`.

You are picking this up cold. Read this file fully, then the companions as you need them:

- [HANDOFF.md](HANDOFF.md): the **Dustbound v1.1.2 hardening** plan. It is a separate session's
  plan and it lists "anything upstream in Picoware" as out of scope. This file is that scope.
- [PICOWARE-REVIEW-FINDINGS.md](PICOWARE-REVIEW-FINDINGS.md): 57 findings with evidence, fix and
  skeptic verdict. This plan cites them as `area:ID`, for example `upstream:U1`.
- [PICOWARE-REVIEW-NOTES.md](PICOWARE-REVIEW-NOTES.md): verified facts for implementers, including
  the hardware fact sheet read from the PicoCalc schematic and STM32 firmware.
- [PICOCALC-HARDWARE.md](PICOCALC-HARDWARE.md): the other session's hardware fact sheet.

The two reviews overlap, with different IDs. Where they describe the same defect this plan says so.
`<scratch>` paths in the findings pointed at a temporary folder that may be gone; nothing here
depends on it.

## Goal

1. Dustbound upstream matches this repo, at a version the manifest states, and a tool keeps it so.
2. Five small, single-topic pull requests are **staged** for Picoware `dev`: branch, tested diff and
   a written PR body each. The owner opens them.
3. The owner's PicoCalc runs firmware built from `dev`, with a playtest that says whether Dustbound
   is healthy there.

## Where things stand

**Upstream**
- Picoware `dev` (`00bbd7bc`, 2026-12-03) ships Dustbound **v1.1.1**, byte-identical to `apps/`
  here. The maintainer has not edited it. It exists as `.py` in
  `builds/MicroPython/apps_unfrozen/` and as `.mpy` in `builds/MicroPython/apps/`; the maintainer
  produces the `.mpy` copy with `tools/freeze-all.sh`.
- Both manifests give Dustbound's version as `"1.0"` (`upstream:F1`).
- That shipped v1.1.1 fails Dustbound's own balance targets: Gilla and Burrowl parties win 0%
  against Boss Vex (`engine:E5`). HANDOFF.md Stage 1 fixes it here; it then needs a sync PR.
- The latest **release** is v2.6.0 (2026-11-04). It has neither FAT32 fix. Both are on `dev` only.
- Every Picoware call Dustbound makes has the same signature on v2.6.0 and `dev`.
- Picoware has no CI and no `.github` directory.

**Local checkouts**

| Path | What it is | Rule |
|---|---|---|
| `~/Claude/dustbound` | This repo, the source of truth for the game | Work here |
| `~/Claude/picoware-fork` | The owner's fork (`origin` = ArdChoille637/Picoware), currently on branch `fix/fat32-lfn-bounds`, clean. No `upstream` remote; its `dev` has diverged from upstream (`upstream:F6`) | Never switch its checked-out branch. Add worktrees |
| `~/Claude/picoware` | Upstream `main` at v2.6.0 with a built desktop simulator | Read-only apart from the simulator's scratch card |
| `~/Claude/picoware-build/Picoware` | Fresh clone of upstream `dev` at `00bbd7bc` | Build tree for the device firmware |
| `~/Claude/picoware-build/micropython` | MicroPython at `e48f50b56f` (v1.30.0-preview.237), the commit the maintainer's firmware reports, with the Pico 2 W submodules | Build tree. `~/Claude/micropython` (v1.28.0) stays untouched and is the wrong version for firmware |
| `~/Claude/picoware-build/sd-backup-2026-12-04` | Copy of the card's whole `picoware/` folder | Do not modify |
| `~/Claude/picoware-issues/fat32-host-harness` | Host test harness for the FAT32 driver, with ASan builds | Use for `upstream:U1` |

**The device and its card (read 2026-12-04, nothing written)**
- The card holds Dustbound **v1.1.0** as `.py`, sideloaded. Picoware's own apps on it are `.mpy`.
- The save is valid: 1 h 40 min, 35 battles, 7 of 10 critters, Vex not yet fought. The log has
  9 sessions, 0 errors. The copy is in the SD backup under `picoware/dustbound/`. It is a newer run
  than the playtest-2 fixture.
- Free heap at the title was about 101 KB in the first six sessions and about 203 KB in the last
  three, with the same game version. The cause is not confirmed. The likely one is Picoware's
  **LCD Mode** setting: in PSRAM mode the 100 KB framebuffer leaves the MicroPython heap
  (`hardware:HW-11`). The owner can confirm it under Settings.
- `picoware/cache/` on the card lists junk entries with unreadable names. That fits the
  stale-sector folder bug of issue #430 on a device-created folder; the raw sectors were not read.
- The card's `Picoware-PicoCalcPico2W.uf2` is byte-identical to the prebuilt one committed on
  `dev`. That file was last built on 2026-11-24, before #441 and a week of source changes, so
  "running dev" needs a build from source.
- **Picoware firmware is built on MicroPython v1.30.0-preview, not 1.28.** The maintainer's
  prebuilt UF2 reports `v1.30.0-preview.237.ge48f50b56f.dirty`, GCC 14.2.1. `docs/ROADMAP.md` item
  0.3 says 1.28; that is wrong and A5 should correct it. A first build on v1.28.0 compiled without
  error and gave a **blank screen** on the device; the prebuilt UF2 was flashed back and boots.
- `.dirty` means the maintainer's MicroPython checkout has local changes to tracked files. They are
  not in the Picoware repo and nobody here knows what they are. A stock-tree build may still fail.
- The toolchain is installed: Arm GNU Toolchain 15.3 from `brew install --cask gcc-arm-embedded`.
  The maintainer uses 14.2.1.
- The card now holds `dev`'s `apps`, `scripts`, `mmbasic` and `c` folders (2026-12-04), with
  Dustbound as upstream's v1.1.1 `.mpy`. The owner's Dustline (`Dustline.py`, `dust/*.py`) differs
  from upstream and was left alone. The device runs the prebuilt 2026-11-24 firmware.
- Recovery from a bad flash is proven: hold BOOT, plug in, copy
  `~/Claude/picoware-build/Picoware-PicoCalcPico2W-prebuilt-2026-11-24.uf2` to the `RP2350` drive.

## Hard rules

1. **Nothing leaves this Mac without the owner.** Do not `git push`, do not `gh pr create`, do not
   comment on or open issues, do not force-push. Stage branches and write PR bodies; the owner
   publishes. `gh` is for reading only.
2. **One topic per PR, based on upstream `dev`.** The maintainer closed a two-app PR from the
   fork's `dev` (#438) and merged the same work split in two (#439, #440). In the fork, run once:
   `git -C ~/Claude/picoware-fork remote add upstream https://github.com/jblanked/Picoware.git` and
   `git fetch upstream dev`. Cut every branch from `upstream/dev` with
   `git worktree add ../picoware-wt/<name> -b <name> upstream/dev`. Never branch from the fork's
   `dev` or `main`.
3. **PR shape the maintainer has accepted:** a short imperative title; a body with Problem, Change
   and Testing sections; fix PRs limited to one driver or one app. An app change bumps that app's
   `version` in `apps_unfrozen/manifest.json`. Do not edit `builds/MicroPython/apps/` (the `.mpy`
   mirror) or any `.uf2`: the maintainer regenerates them.
4. **Never write to the SD card or the device** (`tools/push.py` without `--dry-run`,
   `tools/install-to-sd.sh`, `tools/fix_picoware_dirs.py`, any copy to `/Volumes/PICOCALC`) unless
   this plan's Stage D says so and the owner has confirmed that step in the session.
5. **HANDOFF.md's hard rules apply to all Dustbound code**: saves stay loadable, the save folder
   holds four files, every hardware call is guarded, modules listed there stay CPython-importable.
6. **C changes stay minimal and match the file's style.** No reformatting. Picoware carries several
   copies of some drivers; change only the copies the PR names.
7. Fix what the finding says and nothing more.

## Order of work

Stage A needs HANDOFF.md's Stage 0 and Stage 1 finished first (gate green, 1.3 landed,
`apps/dbound/__init__.py` added). If they are not, do them first or stop and say so. Stages B and C
do not depend on Dustbound and can run in parallel with anything. Stage D needs the toolchain and
the owner at the device.

Use one workflow per stage. Parallel agents get their own worktree and own the files listed. After
each package a skeptic agent reads the diff against the finding and tries to show it wrong.

### Stage A: Dustbound as an upstream app (in this repo)

| WP | Owns | Findings | What to do | Done when |
|---|---|---|---|---|
| **A1 sync tool** | new `tools/upstream_sync.py`, `tests/test_upstream_sync.py`, a line in `tools/check.sh` | `upstream:S1`, `upstream:F1`, `tooling:T9` | Build the two subcommands exactly as `upstream:S1` specifies. `check` compares `apps/` with `builds/MicroPython/apps_unfrozen/` at a git ref, checks the manifest's `file_structure` and that its version equals `data.VERSION` without the `v`. `stage` builds a PR branch in a fork worktree from `upstream/dev` and never pushes. `check.sh` runs `check --expect-ahead` only when a Picoware clone is present | The test builds a throwaway git repo shaped like Picoware and shows: in sync exits 0, a changed file exits 1 and names it, a wrong manifest version exits 1 |
| **A2 store-user safety** | `apps/Dustbound.py`, `apps/dbound/blackbox.py` | `runtime:RT-3` = `upstream:F8`, `upstream:F3`, `runtime:RT-9` | Refuse to start on a screen smaller than 320x320 with a one-line alert. Log one `install incomplete` line when expected game files are missing. Decide `RT-9` by the default below | Stub-based host tests for the size guard and the missing-file line |
| **A3 sideload tools** | `tools/push.py`, `tools/install-to-sd.sh` | `upstream:F4`, `tooling:T10` | Before copying `.py`, detect and remove `Dustbound.mpy` and `dbound/*.mpy` at the destination so both forms never coexist; a `.py` wins the import and hides a store update. Unit-test against a temp directory and a fake FTP object. If HANDOFF.md WP6 is running, this WP merges after it | Tests pass; neither tool was run against a device |
| **A4 simulator on dev** | `tools/sim_smoke.py` | `upstream:F7`, `tooling:T6` | Add `--picoware PATH` and print the simulator path and Picoware's `git describe` at the start. Build the `dev` simulator in `~/Claude/picoware-build/Picoware` (command in PICOWARE-REVIEW-NOTES.md, tooling section; set `PICOWARE_DESKTOP_SOURCE_ALIAS` to a unique path). Requires HANDOFF.md's `tooling:F2` isolation fix | All 14 scenarios pass on v2.6.0 and on `dev`, run one at a time |
| **A5 docs** | `README.md`, `docs/HARDWARE.md`, `docs/ROADMAP.md` | `upstream:F5`, `tooling:T7`, `hardware:HW-03`, `HW-04`, `HW-08`, `HW-11` | Say that Dustbound ships in Picoware, add the App Store install path with its minimum firmware (first release after v2.6.0), describe the FAT32 bugs as fixed on `dev` by #389 and #441 and unfixed in v2.6.0, correct the keyboard-backlight claim, record that roadmap 0.3 (`.mpy`) is already done upstream. Coordinate with HANDOFF.md WP9, which owns the same files: one docs agent, last | Every claim checked against PICOWARE-REVIEW-NOTES.md |

### Stage B: the Dustbound sync PR (staged in the fork)

**B1.** After v1.1.2 passes the full gate on both simulators and `data.VERSION` is bumped:
`python3 tools/upstream_sync.py stage --fork ~/Claude/picoware-fork`. The branch must contain only
`builds/MicroPython/apps_unfrozen/Dustbound.py`, `dbound/` (now with `__init__.py`, which
`freeze-all.sh` ships as `.py`) and the Dustbound entry of `apps_unfrozen/manifest.json` with the
new version and `file_structure`. Write the PR body to `docs/handoff/prs/dustbound-v1.1.2.md`:
what changed for players (the rebalance numbers, exiting now returns the heap), and a question to
the maintainer on which version string triggers a store update, since no app uses three parts.

### Stage C: upstream fixes (parallel, one fork worktree each)

Each WP ends with a branch in `~/Claude/picoware-wt/<name>` and a PR body in
`docs/handoff/prs/<name>.md`. Order is by value.

| WP | Branch | Findings | Change | Testing to put in the PR body |
|---|---|---|---|---|
| **C1** | `fix/fat32-lfn-bounds-cp-sdk` | `upstream:U1` (high) | The CircuitPython and SDK copies of `fat32.c` still index a 256-byte stack buffer with an unchecked long-name ordinal. Cherry-pick fork commit `f86bf9a6` (branch `fix/fat32-lfn-ordinal-bounds`) onto `upstream/dev`, limited to the four non-MicroPython copies. Reference #430 and #441 | Host harness with ASan: 247, 248 and 255-character names, and images with ordinals 0, 21 and 63, before and after, as a table |
| **C2** | `fix/app-cleanup-packages` | `runtime:RT-1` (high; same defect as `runtime:R1` in the other review) | `AppLoader.cleanup_modules()` skips a package that has no `__file__`, so a multi-file app without `__init__.py` is never unloaded: about 100 KB stays held after exit. Match on `__path__` as well. Add `dust/__init__.py` if Dustline has the same gap; check first | Desktop simulator: free memory after exiting Dustbound and Dustline, before and after |
| **C3** | `feat/ftp-server-login` | `upstream:U2` | `ftp-server.py` accepts every command with no login. Require `PASS` before anything but `USER`, `PASS`, `QUIT`, `SYST`, `FEAT`; optional password from a settings file; when none is set, keep today's behaviour and draw a clear on-screen warning. Bump its manifest version | Simulator plus a host `ftplib` script: commands before login get 530, a store-and-retrieve round trip works after |
| **C4** | `feat/picocalc-southbridge-wrappers` | `hardware:HW-05`, `HW-07`, `HW-06` = `upstream:U4` | Expose what the board already reports: the charging flag (bit 7 of the battery register) on `vm.battery`, the STM32 firmware version (register 0x01), and a keyboard-backlight level 0-7 mapped to `level * 32`. Use the skeptic's correction on `HW-06`: a raw 255 gives the maximum, only 1-31 turn it off. Gate on the PicoCalc board | Simulator import check; the device check goes on the owner's list |
| **C5** | `test/fat32-regression` | `upstream:U3` | Add the #430 reproduction as an on-device script under `tests/`: make a folder, write 8 files, list and read them back | Run on the owner's device after Stage D; expected to pass on `dev`, fail on v2.6.0 |

**Raise as issues, not PRs.** Draft the text into `docs/handoff/prs/` and leave the posting to the owner:
- `hardware:HW-01`: Picoware passes brightness 0-100 straight into a register whose range is
  16-240 in steps of 16, so today's 100% is raw 96. Fixing it makes every PicoCalc brighter, which
  is the maintainer's call.
- `hardware:HW-02`: a sound effect starts up to 0.19 s late over music because the 2048-frame ring
  is kept full. A fill cap needs an underrun test on a slow card.
- A request for a release containing #389 and #441, since v2.6.0 store installs create folders on
  the device (`upstream:F3`). Whether the live store serves Dustbound to v2.6.0 is not known.

### Stage D: the owner's PicoCalc on `dev` (serial, with the owner)

1. **Build.** Run `sh ~/Claude/picoware-build/build-pico2w.sh` in the background; it is Picoware's
   own Pico 2 W script with its two path variables pointed at the build tree. Before asking the
   owner to flash, run `strings` on the UF2 and check the MicroPython version line matches the
   prebuilt one's commit. Record the Picoware commit it was built from. If the device shows a blank
   screen again, flash the prebuilt back, then ask the owner whether to ask the maintainer what
   their MicroPython tree changes; do not guess at patches.
2. **Flash.** The owner does this by hand: hold BOOT on the Pico, plug in USB, drag the UF2 to the
   `RP2350` drive. Picoware's guide warns to update the STM32 keyboard firmware first if it is old;
   ask the owner whether theirs is current rather than assuming.
3. **Card.** Already done on 2026-12-04 as described above; repeat only after a newer `dev` pull, and ask the owner before writing. To repeat: copy `apps`, `scripts`, `mmbasic` and `c` from
   `~/Claude/picoware-build/Picoware/builds/MicroPython/` into `picoware/` on the card, from the
   Mac. First remove the card's sideloaded `apps/Dustbound.py` and `apps/dbound/*.py`, because a
   `.py` beside the new `.mpy` wins the import and would keep v1.1.0 running. Leave
   `picoware/dustbound/` (the save) and the owner's own apps (`Delve.py`, `SongPad.py`,
   `OpenVitals.py`, `dlv/`, `spad/`, `ovitals/`) alone. Do not touch `picoware/cache/` without
   asking; the junk entries there are evidence for C5.
4. **Playtest.** Give the owner a checklist in `docs/PLAYTEST-3-CHECKLIST.md`, merged with the one
   HANDOFF.md asks for: Settings > LCD Mode value; continue the existing save; exit and relaunch
   in one power-on and compare the log's title heap lines; the 8-file FAT32 script from C5; the
   keyboard-backlight and charging readings from C4 if built in.
5. **Fixture.** Copy `save.json`, `save.bak`, `options.json` and `log.txt` from the SD backup's
   `picoware/dustbound/` to `tests/fixtures/playtest3-pre/` and add a load test, so the owner's
   live save is covered before any new build reads it.

## Design defaults (the owner can overrule; nothing is blocked)

| | Question | Default |
|---|---|---|
| `runtime:RT-9` | Keep heap probes in the log for every Picoware user? | Keep `== start`, errors, `saved` and `exit`; write heap lines only when `options.json` has a debug flag |
| `upstream:F1` | Manifest version string | `"1.1.2"`, and ask the maintainer in the PR body |
| `upstream:F6` | Reset the fork's `dev` to upstream? | No. It is a force-push. Branch from `upstream/dev` and leave the fork's `dev` alone |
| `hardware:HW-02` | Regenerate the sound pack at 22050 Hz to halve the effect lag? | No, not in this pass: it doubles the pack to about 1.2 MB and needs the owner's ears |
| C3 | FTP password on by default? | No. Off by default with a visible warning, so existing use keeps working |

## Out of scope

New game content, roadmap Phase 2, the map loader, WiFi play, STM32 firmware changes (headphone
detect and battery voltage would need them), and anything for boards other than the PicoCalc
beyond the screen-size guard.

## Final report

End with: branches staged (path, base commit, files changed), the PR body file for each, test
output for each, issue drafts written, the firmware build's source commit and UF2 path, what was
and was not written to the card, findings left undone with the reason, and the list of steps only
the owner can take: push each branch, open each PR, post each issue, flash, and playtest.
