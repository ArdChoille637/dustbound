# Playtest 4 checklist (v1.3, the foundation release)

What only the PicoCalc can answer about v1.3.0. The host tests, the MicroPython compile and the
simulator cover the rest: they prove that every flow works, never that it fits in memory or
feels right in the hand. Tick each item, and afterwards put the card in the Mac and run
`python3 tools/evaluate_save.py <the card's picoware/dustbound/save.json>`: it reads the save,
the backup and `log.txt` together.

v1.3 adds no new area. It moves the maps onto the card, moves conversations onto the dex, adds
jobs, terminals, rooms and people in the two towns, and lays the ground for the maps of 1.4.

## Before you start

- [ ] Keep the copy of the 12-28 save (`~/Claude/dustbound-save-2026-12-28/` on the Mac). The
  first save under v1.3 upgrades the card's save to format v3, and v1.1.2 can't read that.
- [ ] Install from the Mac: `tools/install-to-sd.sh`. The game's folder now also holds
  `maps.txt`, `talk.txt` and `ending.txt`: without `maps.txt` the title says so and the game
  doesn't start (the save is left alone).
- [ ] The title screen says **v1.3.0** (with its alpha or release label).
- [ ] CONTINUE loads the 12-28 save on Route 2, where it was made.

## Memory (the main question)

v1.3 holds one map at a time and reads the rest from the card, but its code is bigger: `world.py`
and `converse.py` grew, and the dialogue code stays loaded.

- [ ] The game starts at all. A `start failed` or a MemoryError while it loads is the answer to
  "does the bigger code still compile on the device".
- [ ] Walk through every map once (ten of them: three are new rooms), fight three battles, open a
  terminal, talk to someone with a conversation, then exit.
- [ ] In the report, compare `title`, `map`, `battle start` and `battle end` with the 12-28 run
  (lowest free: title 144.7 KB, map 120.4 KB, battle 119.7 KB; largest block 77 KB).
- [ ] Note what the PicoCalc did before the game was opened (straight after power-on, or other
  apps and Wi-Fi first). On 12-28 the title had 178.6 KB free ten seconds after power-on and
  144.7 KB after seven minutes: the log's `== start` line now carries what Picoware left.
- [ ] The log's `maps read in N ms` line: how long the first read of `maps.txt` takes. Over a
  second at the title is worth fixing (one number in `book.py`).
- [ ] No `ERROR` lines. A `draw ... (recovered)` line is not a crash, but note when it happened.

## Launch memory (not measured yet)

The 12-28 log looked like memory lost from launch to launch. It was three power-ons, so whether
a relaunch loses anything is still unknown.

- [ ] Without switching the PicoCalc off: open the game, play a few minutes, leave with QUIT or
  BACK; do that three times. The report's "launches in one power-on" table then shows where the
  memory goes ([HARDWARE.md](HARDWARE.md#launch-memory-check-v13-to-do) says how to read it).
  The target is three launches within 5 KB of each other before the game loads.
- [ ] After leaving the game, another Picoware app still starts.

## Conversations on the dex

- [ ] Talk to Pip in Dry Wells: she says one line on the map, then the dex opens with her
  conversation. Does opening by itself feel right, or should it wait for a key?
- [ ] How long is the wait between pressing A and the first page? Try someone late in the file
  too: Pumphand Rusk beside Tinroof's tower. More than a second is worth fixing.
- [ ] B at a choice leaves the conversation, and the person still wants a word afterwards (the
  speech bubble over their head stays).
- [ ] Walk into Scout Wren's line of sight with a new game, or talk to her with the 12-28 save:
  on a new game B does nothing in her conversation before the fight, and the fight follows.
- [ ] Beat Boss Vex on a new game and press B at his question: it waits under START, DEX,
  MESSAGES, and the top bar shows `MSG 1` until it is answered there.
- [ ] Walking around Dry Wells and Tinroof, where people carry speech bubbles, feels as fast as
  Route 1.

## Terminals and jobs

- [ ] The terminal in Doc's clinic lists "Critter storage" first, then what the town keeps on
  it. Take Doc's census there, then read it under START, DEX, JOBS.
- [ ] Tinroof has two terminals now: the one on the street and one in its clinic.

## The towns

- [ ] Dry Wells: the house east of the path can be walked into (Pip's father and her pup). Help
  Pip, walk out and in again: the pup is beside her and her father has a word.
- [ ] Tinroof: the clinic is the door on the west side of the street, the store the one on the
  east. The medic heals and the trader sells from behind their counters.
- [ ] Heal at Tinroof's medic, then lose a fight on purpose: you wake inside that clinic.
- [ ] The 12-28 save last healed at the medic when he stood in the street. Lose a fight before
  healing anywhere: it should wake inside Tinroof's clinic too.

## The road

- [ ] Route 2 has a lean-to beside the road, between Scout Wren and Mechanic Bo. Face it and
  press A: the critters with you are healed.
- [ ] A new game with Burrowl: at Lv7 it learns Lunge and Rake instead of Rend (Rend comes at
  Lv12). Is Vex still a fight you can lose and then win?

## Two things to decide

- [ ] **Tries of the bosses in the 12-28 save.** v1.1.2 didn't count them per boss, so the save
  is treated as three tries for both (the log says two for Vex and three for Volta). Nothing in
  v1.3 reads it yet; the roads of 1.4 will. Say so if Vex should count as two.
- [ ] **Rake.** Moving Rend to Lv12 with Lunge alone made a Burrowl party beat Vex one time in
  three, so Burrowl also gets Rake at Lv7, a lighter move with the same sure crit. Keep it, or
  take Lunge alone and accept the harder start.

## One question about 12-28

- [ ] The second of that day's three launches started a new game and left it 26 seconds later;
  the PicoCalc was then restarted and CONTINUE worked. If the new game was started because
  CONTINUE was missing from the title, say so: the save was not found at that moment, and that
  would be a bug to chase.

## Not to do on this card yet

- `tools/fix_picoware_dirs.py --restore`: unchanged since playtest 3, still only tested on image
  files.
