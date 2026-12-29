# Playtest 3 checklist (v1.1.2)

What only the PicoCalc can answer. Everything else in v1.1.2 is covered by the host tests and the
simulator. Tick each item, and afterwards run `python3 tools/evaluate_save.py` with the card in the
Mac: it reads the save, the backup and `log.txt` together.

## Before you start

- [ ] Read the two diffs that could not be tried for real:
  `git show cccfcf2` (the sound pack) and `git show 56a5f35` (the tools that write to the card).
- [ ] Install from the Mac: `tools/install-to-sd.sh`. It now also makes `picoware/dustbound/` if
  the card doesn't have it. Your saves are not touched. The game moves to Picoware's games folder
  (`picoware/apps/games/`): open it from Library → Applications → Games. The script removes the
  copy in `picoware/apps/`, which would otherwise be the one that runs. (`tools/push.py` cannot do
  this install: it never makes folders, and it refuses while the old copy is on the card.)
- [ ] The title screen says **v1.1.2**.
- [ ] CONTINUE loads your playtest-2 save.

## Memory (the main question)

- [ ] Play through at least one map change and three battles, then exit.
- [ ] Compare the log's `title`, `map`, `battle` and `battle end` lines with the v1.1.0 table in
  [HARDWARE.md](HARDWARE.md#memory) (lowest free 62.8 KB, lowest largest block 22.7 KB). v1.1.1
  and v1.1.2 added code and have never been measured: these numbers are the new baseline.
- [ ] No `ERROR` lines. A `draw ... (recovered)` line is not a crash, but note when it happened.

## Exit and relaunch

- [ ] Leave the game (BACK at the title), open it again without powering off, and play a battle.
- [ ] In `log.txt`, the first session ends with `exit` and the second session's `title` line shows
  about the same free heap as the first. A large drop means the game is not being unloaded.
- [ ] After leaving the game, another Picoware app sounds as loud as it did before (the system
  volume is put back) and the screen is as bright as before.

## Screen and battery

- [ ] Options, SCREEN: the four levels look different from each other, also after you have changed
  the brightness with the keyboard's own keys before starting the game.
- [ ] The battery figure changes during a long stretch of play without standing still.
- [ ] On USB with no cells in, the battery icon is hidden instead of showing 0 %.
- [ ] If you get the chance at 6 % or under: "Battery low!" appears once, on the map, and the save
  is on the card. It must not appear while charging.

## Sound (remade, never heard)

- [ ] On the speakers: the bass line in town, on the route and in battle can be heard.
- [ ] On headphones: the bass is not too loud or too high now. If it is, say so: one number
  (`BASS_UP` in `tools/make_audio.py`) undoes it.
- [ ] In battle, hits, critical hits and super-effective hits don't crackle over the music.
- [ ] Overall loudness at the default volume (60). Music is quieter than before (its peak went
  from 93 to 56 of 127). If it is too quiet, the default volume should go up; tell me the setting
  that sounds right.

## Play

- [ ] A trainer who spots you shows the "!" from where they stood and then walks up (before, they
  could flash beside you for one frame).
- [ ] Walking left: no blank strip at the right edge of the map.
- [ ] Vex with each starter if you have the time, or at least the one you play. The target is a
  fight that a Lv9-10 party wins about two times in three without items. Note party, levels and
  result for each try.
- [ ] Vex's Rattler against Tinker: Neurotoxin shows "... shrugs it off." (Dust Cloud still works.)
- [ ] Poison now also hurts your critter on a turn where you use an item, switch or fail to run.

## Two things to find out

- [ ] **F1 screenshot.** Press F1 in the game, then look for a `screenshot...bmp` on the card.
  Picoware builds the name from a date with slashes in it, so it may never have worked.
- [ ] **HOME key.** It leaves the game without saving (the log still gets `exit`). Decide: should
  leaving that way save the game first?

## Not to do on this card yet

- `tools/fix_picoware_dirs.py --restore`: it is new code that writes raw sectors, tested only on
  image files. Read the diff first; there is no reason to run it unless a repair went wrong.
