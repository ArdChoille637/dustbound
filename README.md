# Dustbound

> **Placeholder notice:** All writing (dialog, story, characters, names, signs and item text) and all
> art in this repository are placeholders for a proof-of-concept seed. They will be replaced.

A Game Boy-style critter-catching RPG set in the post-war Mojave, for the
[ClockworkPi PicoCalc](https://www.clockworkpi.com/picocalc) running Picoware (MicroPython).

You're a courier in the desert town of Peebles. Pick a partner critter from Doc, explore the scrub,
snare wild critters, beat the raiders on Route 41, take back Brush Creek from Boss Vex, then follow
Route 73 north to the town of Hillsboro and its mayor, and the roads east of it to a silent radio tower, a
thirsty caravan and a mine that won't stop shaking.

| | | |
|---|---|---|
| ![title](docs/title.png) | ![starter](docs/starter.png) | ![overworld](docs/overworld.png) |
| ![battle](docs/battle.png) | ![dex](docs/dex.png) | ![shop](docs/shop.png) |

## What it combines

- **Battles and catching, built on Gen-1 rules.** The rules come from studying the pokered disassembly:
  turn order by agility, the damage formula with its random 217-255 spread, crits tied to speed,
  high-crit moves, accuracy, ±6 stat stages, same-type bonus, the catch formula with its shake
  count, escape odds that grow with each try, shared EXP, and prize money of base × last critter's level.
- **Setting from New Vegas.** The fnv_decomp project set the tone: the Mojave, bottle caps, raiders,
  a courier on the road, Action Points (AP) as each move's uses.
- **Choices that stick, in the open-world RPG tradition.** Conversations branch, with visible checks
  (`[Lv7]`, `[Notes]`, `[Town]`). What you do moves your karma and your standing with Peebles and
  the raiders, trainers remember winning and losing, and the ending is a set of slides that reflect
  the run: what you did with Boss Vex, who you helped, what you learned, how often you fell. Finish
  it and NEW GAME+ walks the road again: tougher critters, and a world that remembers your last run.
- **Everything is original.** All the art, music, maps, creatures, moves and text are new.
  No graphics, audio, code or text from either game is included.

## Controls

| Key | Action |
|---|---|
| Arrows or W A S D | Move / move cursor |
| Enter, Space or Z | A: talk, confirm, next page |
| Backspace, Esc or X | B: cancel, back, open menu while walking |
| M or Tab | Start menu |
| J, K | A and B again, for the right hand |
| Left / Right in a move list | Aim the attack: HEAD, LEGS, ARMS (after Scout Wren's lesson) |
| F1 | Screenshot (Picoware) |

## Battles with a friend

START, then **LINK**, fights another person over WiFi. They play on a PicoCalc of their own or in a
phone's browser. A pocket server runs the battle: a phone, a computer or a small board such as a
Raspberry Pi Pico W. How to set it up is in [docs/LINK.md](docs/LINK.md).

## Install

**First install: from the Mac.** Put the PicoCalc's SD card in the Mac, then run:

```bash
tools/install-to-sd.sh
```

It copies the game, checks every file against `apps/`, and ejects the card. Or copy by hand:
`apps/Dustbound.py` and the whole `apps/dbound/` folder (including `wav/` and the `.txt` files) go into
`picoware/apps/games/`. On the PicoCalc the game is then under Library → Applications → **Games**.

Earlier versions lay in `picoware/apps/` itself, and Picoware's own apps folder shipped the game
there as `.mpy`. Picoware looks in that folder first, so a copy left there runs instead of the new
one. The script removes it. When you copy by hand, delete `picoware/apps/Dustbound.py` (or
`Dustbound.mpy`) and the folder `picoware/apps/dbound/` yourself. Saves are in `picoware/dustbound/`
and stay where they are.

The first install has to come from the Mac. Picoware's SD driver doesn't fully set up folders it
creates itself, and those folders break once they hold 7 files (details in
[docs/HARDWARE.md](docs/HARDWARE.md)). `push.py` therefore never creates folders, and it refuses
while an older copy is still in `picoware/apps/`.

**Updates: over WiFi.**
1. On the PicoCalc, open Library → Applications → **ftp-server** (WiFi must be connected).
2. On the Mac, run:

   ```bash
   python3 tools/push.py
   ```

   It finds the PicoCalc, sends only the files that changed since the last push, and checks each
   one's size on the card. Add `--verify` to read code files back byte-for-byte. An interrupted push
   carries on where it stopped next time.
3. Press **BACK** on the PicoCalc to close ftp-server; it has no password while open.

**Already tried a wireless first install?** Then the card has the broken folders. With the card in
the Mac, run:

```bash
sudo python3 tools/fix_picoware_dirs.py --apply && tools/install-to-sd.sh
```

The repair zeroes only the parts of the game's two folders that Picoware left uninitialised,
including any extra space the PicoCalc added to them while it retried. It looks in
`picoware/apps/games/` and in `picoware/apps/`, where installs from before the move put them; the
install then deletes those. It saves the original bytes to `sd-backups/` first, and
`--restore sd-backups/<file>.json` puts them back (only onto the card they came from, and it keeps
a copy of what it overwrites). If a folder holds
anything it doesn't recognise, it changes nothing and the install doesn't run. Afterwards a disk
check may report a few orphaned clusters. That is the space the failed uploads used, and it is
harmless.

Saves go to `picoware/dustbound/` on the SD card: save from the Start menu, into one of three slots
(`save.json`, `save2.json`, `save3.json`). SAVES on the title plays, copies or erases them. A new game
or NEW GAME+ takes an empty slot, and a save from another run is only replaced when you say so. v1.2's saves (format v3)
add karma, standing and the New Game+ legacy; older saves load and upgrade on the next save. The game also autosaves
once when the battery drops to 6 %. Each save keeps the one before it as `save.bak`. If the slot you
played last is ever damaged, for example because the battery died mid-save, CONTINUE loads `save.bak` and
tells you so. The same folder holds `log.txt`, a small diagnostic log (see
[docs/HARDWARE.md](docs/HARDWARE.md)).

## Playing

- Walking through **scrub** can start a wild battle. Weaken the critter, then use **BAG → Snare**.
- Your party holds 6 critters. Catch a 7th and it goes to the **box**. The terminals, in the
  corner of Doc's clinic, on Hillsboro's street and in Hillsboro's clinic, open on **Critter storage**:
  your party and the box (up to 20). There you can store critters, take them out, read their summaries and release the ones you
  don't need. Under it a terminal lists what its town has to say: notices, logs, a word from the office.
- Trainers **spot you** when you walk into their line of sight, and they won't let you run. They pick
  their moves with care, and Boss Vex carries a Stim, Mayor Volta a Super Stim.
- Wild fights you win pay a few caps, and trainers pay a prize.
- Critters that sit out a won fight but are still standing get half an EXP share.
- Scout Wren on Route 73 teaches **aimed shots**. After her lesson LEFT/RIGHT in the move list picks a
  part to aim an attack at: HEAD crits more, LEGS lowers the foe's AGI, ARMS lowers its STR (which
  only FERAL, SCALE and GRIT attacks use). An aimed shot costs 2 AP and misses a little more often.
- Mayor Volta in Hillsboro is built for a Lv15 lead with three Lv13 critters. Her Sparkjaw shrugs off
  FERAL, SCALE, TECH and VENOM hits and fears RAD and GRIT, so catch some of Route 73's critters first.
- **Critters change.** Nine kinds, the starters among them, take a new form after the battle that brings
  them to a certain level (19 to 22). They keep their moves and their wounds, and the dex counts both.
- **Open desert.** East of Hilltop Camp some roads have no shade. A thin gauge under the top bar shows your water: when it is gone
  your critters weaken as you walk. A rest spot, a town or any shaded road fills it, and a canteen makes
  it last three times as long.
- **Bad air.** In the old mine your critter stops before air it can't breathe. Trust it.
- **Patrols.** Some raiders in the west walk up and down. They take a step when you do and see only the way they
  are facing: count, and go when they turn.
- **Burns.** A burned critter hurts a little every turn and hits at half strength with FERAL, SCALE and GRIT moves. A
  Cool Wrap sees to it.
- **Three endings.** What becomes of Marshal Cinder's fort is the last question, and there are three answers (one of
  them has to be earned). A town is raised again along the way.
- **A road after the ending.** Beat the Marshal and the south gate opens: a crater of glass, the biggest critter in
  the desert (she can be fought, or left alone), two old bounties. On NEW GAME+ somebody waits by the gate with the
  party you ended your last run with.
- **Rest spots.** The lean-to beside Route 73 is a rest spot: face it and press A, and the critters
  with you are healed, as often as you like. It doesn't see to the box, and a blackout still wakes
  you at the last clinic.
- Doc's clinic heals your team for free, and so does the medic in Hillsboro's clinic (the door on the
  west side of the street). The Trading Post sells Snares, Stims, Super Stims and Antidotes, and buys
  items back at half price. Hillsboro's trader, in the store across the street, also sells Pick-Me-Ups
  (revive a downed critter) and Trail Mix (10 AP back for every move).
- **Doors.** Pip's house in Peebles and Hillsboro's clinic and store can be walked into, and both
  towns have people worth a word: some change what they say as the story moves. Route 73's trainers
  and Mayor Volta talk before they fight; Mechanic Bo can be talked out of his fight by a courier who
  has read enough Field Notes.
- **The dex** (Start → DEX) has four pages; Left and Right turn them. CRITTERS is what you've seen
  and caught. MESSAGES holds the people who want a word, a boss after the fight for one: the top
  bar counts the unread ones (`MSG 1`). JOBS is the work you've taken on. NOTES are your Field Notes.
- **Field Notes** (Start → DEX → NOTES) collect the survival know-how people, signs and lost pages
  share with you. A to turn a note's page.
- After you beat Boss Vex, Doc finds homes for the starters you didn't pick (one per visit), and Vex's
  Clawmaw roams the scrub of Brush Creek. Route 73's critters can be caught on the road north, so every
  critter can be caught.
- If your whole team goes down, you lose half your caps and wake up in the last clinic you healed at
  (Peebles or Hillsboro).
- **Talking.** A person with more to say than a line or two says one thing on the road, and the
  rest plays on a page of your dex: Up/Down and A to answer, **B to leave it for later**. They'll
  wait; a small speech bubble over someone's head means they have something to say. Some choices
  only appear for a courier with enough caps, karma or standing; checks in brackets can fail.
  Raiders may let you pay your way past, or back down from a strong enough critter. A raider who
  has stopped you wants an answer first.
- **COURIER** (Start menu) shows your karma, your standing with each faction and the road so far.
- **The ending** looks back on your run. Save it when asked, and the title screen offers
  **NEW GAME+**: a fresh start, somewhere else in each of the first five runs, with critters 2 levels tougher per run (your first one, too), your Field Notes and critter
  sightings kept, and people (some new) who remember what you did.

Type matchups (attacker → defender):

| Type | Strong against | Resisted by | No effect on |
|---|---|---|---|
| FERAL | VENOM | SCALE, TECH | |
| VENOM | SCALE | GRIT, VENOM | TECH |
| SCALE | GRIT | SCALE, TECH | |
| GRIT | FERAL, RAD | SCALE | |
| RAD | FERAL, TECH | GRIT, RAD | |
| TECH | SCALE, GRIT | RAD, TECH | |

"No effect" covers status moves too: a VENOM move can't poison or stun a TECH critter.

## Cheats for testing

Turn **CHEATS** on in START, OPTIONS. It then stands last in the START menu, and the choice is remembered.

| Row | What it does |
|---|---|
| GO TO CHAPTER | the start of one of 12 chapters: the bosses before it beaten, your critters raised to its level, a short party filled up to four. It works backwards too |
| GO TO A PLACE | any of the maps, beside one of its doors, with the story as it stands |
| ADD A CRITTER | any critter, at your first critter's level |
| BOSS TRIES | how many tries the bosses before the next GO TO CHAPTER took: that decides which roads are open |
| NO FIGHTS ON ROADS | nothing jumps out and nobody stops you. Talk to a trainer to fight |
| EASY WINS | whoever you fight starts with 1 HP |
| HEAL EVERYONE, LEVELS, CAPS, FILL THE BAG, ALL FIELD NOTES | at once. LEVELS goes by 5 and gives the form and moves of the new level |
| KARMA and the six standings | up or down by 1 |
| START NEW GAME+ | a second run with this party behind you |

The two ON/OFF rows last until you load a game. The first time you SAVE a cheated game over one of your own the game asks, and until
then it doesn't save by itself on a low battery. The save report (`tools/evaluate_save.py`) says when a save was cheated.
The chapters are lines in `apps/dbound/cheats.txt`.

## Communes

After a boss falls, a steward turns up at one of six places on the road (Brush Creek, East Fork, Hilltop Camp,
Felicity, Mill Fork and the Rust Road). A hundred caps founds a commune there. Its page has the bunks, garden, well,
workshop and watch to build (three levels each), the hands to put to work, and supply lines to the next places.

- A day is 400 of your steps. A pair of hands in the garden feeds three, one at the well gives four their water.
- With a free bed and enough of both, someone new moves in. When either runs out, someone leaves (never the last).
- A supply line takes one person. Everything it reaches shares food and water, and helps to keep raiders off.
- Every fourth day raiders look in. Full stores draw more of them, and what the watch can't hold off costs a third.
- The page rests your critters for one food and one water, and buys the scrap for 5 caps apiece.

The days are worked out when you open a page, up to 20 at a time. The places are lines in `apps/dbound/commune.txt`.

## Weak and strong

Walk in on a boss with nobody strong enough and word reaches you what they bring, and what level couriers who won had.
Wild critters ten levels below the one in front keep away, unless you don't have their kind yet. To meet them, put a
weaker one first.

## Drifters

Once Vex is beaten, every 500 to 1,000 steps a drifter picks up your trail in open country. They keep a few paces
behind, wait outside while you are in a town, and are still there after a save. Then they step out and ask for a fight.

- Name, look and words are made up on the spot, and so is their team: it is built when they step out, from the
  critters you have on their feet and the HP those have left. A player who only attacks wins about half to two thirds
  of these fights, whatever the party; items, aimed shots and switching tip it.
- The purse is half of what you carry, but at least 80 and at most 300 caps for each level of their best critter.
  Losing is a blackout as always: half your caps.
- You may say no. They leave, and another one comes sooner. Or turn around and talk to them first.

## Contracts

Every Courier Office terminal has a line "Contracts". The office reads one out: somebody wanted, a critter that got too
big, or a parcel, in a place where you have beaten somebody. Take it, and JOBS on the dex keeps the place. They stand
somewhere on that map. Somebody wanted tells you their side first: fight them, or let them go, for no pay and a better
name. Lose, and they are still there. Every fifth contract brings something extra, and from then on the fights are
closer and pay a tenth more. The places and the cards are lines in `apps/dbound/contract.txt`.

## Your box

Every terminal opens the same box at the Courier Office. A blackout costs half of the caps you carry, never what is
in the box. It costs nothing and pays nothing.

## Behind the rarely seen places

Seven places have a door nobody mentions at first: a path by the canal, and six rooms most couriers look into once. Each
leads to a puzzle (levers and gates, ice, ledges), something to decide at the end, and a corner of an old survey. The
people next door give a job that hints at the way in, and JOBS lists a riddle for each corner. All six corners fit the map in the seventh.

## Gambling

Four dealers keep tables: Hillsboro's store (bets up to 200 caps), the Caravan Ring (1,000), the Bunkhouse in
Middletown (5,000) and the fort's Mess Hall (20,000).

| Game | Pays | The house keeps |
|---|---|---|
| Twenty-One: hit, stand or double; the house draws to 17 | 1 to 1, a natural 3 to 2 | about 1 cap in 100, played well |
| River Dice: under seven, seven or over | 1 to 1, the seven 4 to 1 | 1 in 6 |
| Critter Derby: four runners, one lap | 2.2 to 5.9 times the stake | 1 in 8 |

## Hardware

Dustbound uses the PicoCalc's PWM stereo audio, battery gauge, backlight, microSD, real-time clock
and WiFi through Picoware's APIs. See [docs/HARDWARE.md](docs/HARDWARE.md) for the details.

## Development

Where the project stands and where it goes next:
- [docs/PLAYTEST-1.md](docs/PLAYTEST-1.md): what the first full run on a PicoCalc showed.
- [docs/PLAYTEST-2.md](docs/PLAYTEST-2.md): v1.1.0 on the PicoCalc, with the device's own log and memory numbers.
- [docs/PLAYTEST-4-CHECKLIST.md](docs/PLAYTEST-4-CHECKLIST.md): what to check on the PicoCalc for v1.3.
- [docs/PLAYTEST-5-CHECKLIST.md](docs/PLAYTEST-5-CHECKLIST.md): the same for v1.4, Storm season.
- [docs/PLAYTEST-6-CHECKLIST.md](docs/PLAYTEST-6-CHECKLIST.md): the same for v1.5, The underground.
- [docs/PLAYTEST-7-CHECKLIST.md](docs/PLAYTEST-7-CHECKLIST.md): the same for v1.6, Raider country.
- [docs/PLAYTEST-8-CHECKLIST.md](docs/PLAYTEST-8-CHECKLIST.md): the same for v1.7, the fort.
- [docs/PLAYTEST-9-CHECKLIST.md](docs/PLAYTEST-9-CHECKLIST.md): the same for v1.8, the crater.
- [docs/ROADMAP.md](docs/ROADMAP.md): the plan from v1.1.2 to a full game.
- [docs/LINK.md](docs/LINK.md): battles over WiFi: the pocket server on a phone, a computer or a board.
- [docs/SURVIVAL.md](docs/SURVIVAL.md): the hidden curriculum: the survival and disaster skills the game teaches, and their sources.
- [docs/WRITING.md](docs/WRITING.md): the guided outline for writing the game's dialogue, ending and other text.
- [docs/AUTHORING.md](docs/AUTHORING.md): the tools for drawing characters, renaming things and checking dialogue.

Run every test, the playtest save, a compile and the simulator scenarios before each commit:

```bash
tools/check.sh
```

- The tests run on desktop Python; no device is needed. `tools/check.sh --quick` skips the
  simulator, which takes a few minutes.
- `tools/evaluate_save.py` checks a save file (the card's by default) against the game's rules and
  summarises the run, the backup save and the black-box log beside it. Run it after every playtest.
  `tests/fixtures/save-playtest1.json` is a real save from the first full run, and every version must
  keep loading it; `tests/fixtures/playtest2/` and `playtest3/` are the card's whole folder (save,
  backup, options and log) after the second and third.
- `tools/balance_sim.py` plays the real battle engine thousands of times for win rates. Use it before and
  after every balance change. `--targets` checks the starter and boss balance targets (Boss Vex and
  Mayor Volta), `--economy` prints the caps ledger of an intended run and the road north, and `--aim`
  compares aiming policies; a missed target makes the exit status 1. `tests/test_balance.py` holds
  the targets, so content can't break them quietly.
- `tools/sim_smoke.py` plays every scenario in Picoware's desktop simulator and fails on any error,
  missing text page or missing log line. The game lies in the simulated card's games folder and is
  opened from Picoware's Games menu, as on the PicoCalc; the `launch` scenario opens the real
  `apps/Dustbound.py` that way. `--show NAME` prints the run's text pages and log, and `--keys`
  takes other key presses for a screenshot (saved in `tests/sim/shots/`).
- `tools/make_audio.py` regenerates the music and sound effects in `apps/dbound/wav/`. It keeps the
  bass above the speakers' cutoff and stops if music plus the loudest effect could clip.
- `tools/preview_art.py` renders a sheet of every tile, sprite and critter.
- `tools/map_check.py` checks every map in `maps.txt` (run by `check.sh`), lists them and draws one
  in text. `tools/map_painter.html` paints a map in the browser with the game's own tiles and
  writes its block ([docs/AUTHORING.md](docs/AUTHORING.md), "Painting a map").
- `tools/talk_check.py` checks every dialogue tree, the lists of the dex and the terminals, and the
  ending (run by `check.sh`), and plays one in the terminal with `--play NAME`.
- `tests/test_sim_scripts.py` replays the simulator's scenarios on the host, key for key, so a
  scenario that would fail in the simulator fails in the quick gate too.
- `tools/art_tool.py` and `tools/sprite_editor.html` make hand-drawn portraits and character looks;
  `tools/rename.py` renames anything everywhere and keeps old saves loading. See
  [docs/AUTHORING.md](docs/AUTHORING.md).
- `tests/sim/DbScene.py` is the simulator-only entry those scenarios use: it jumps straight to a game
  state (wild, trainer, boss, vexend, bossend, gate, north, volta, door, cole, wren, aim, medic, trader,
  lose, shop, party, oom, box, catch7, notes, sell, doc, talk, ngplus, msgs, term, jobs, continue, valve,
  brine, wash, post, pan, gas, dell, grow, patrol, ash, tag, pair, ruin, queen, shade, cheats, commune, and
  rest, ledge, lock, dark, flood, beast and back on a small map of its own). It reads the scenario name from
  `picoware/dustbound/scenario.txt` on the simulator's SD card and prints every text page, and
  every cell stood on, to the console.

Code layout: `apps/Dustbound.py` is the Picoware entry point (`start`/`run`/`stop`). The `apps/dbound/`
package holds the rest:

| Module | Role |
|---|---|
| `battle.py` | Gen-1 battle engine |
| `mon.py` | Critters, stats, EXP |
| `world.py` | Maps, movement (ledges, locks, dark floors, floods), trainers, wild critters on a tile and who comes back, the box, save format |
| `savefile.py` | Saving and loading, with the backup |
| `data.py` | Species, moves, items, version |
| `maps.txt` | The maps, their people and trainer teams, read from the card one map at a time ([docs/AUTHORING.md](docs/AUTHORING.md)) |
| `art.py` | Pixel art |
| `scene.py` | Overworld and battle drawing |
| `ui.py` | Boxes and text |
| `app.py`, `fight.py`, `menus.py`, `box.py` | Controller (`box.py` is the storage terminal) |
| `snd.py` | Audio |
| `blackbox.py` | The diagnostic log on the SD card |
| `notes.py`, `notes.txt` | Field Notes: the lesson text stays on the card and is read a note at a time |
| `talk.py`, `converse.py` | Dialogue trees, conditions and effects (`talk.py`, host-testable); the dex's conversation page, its MESSAGES and JOBS pages and the terminals (`converse.py`) |
| `book.py` | Reads `talk.txt`, `ending.txt`, `portraits.txt` and `maps.txt` from the card one block at a time |
| `talk.txt`, `ending.txt` | The dialogue trees and the ending slides ([docs/WRITING.md](docs/WRITING.md)) |
| `portraits.txt` | Hand-drawn critter portraits and character looks ([docs/AUTHORING.md](docs/AUTHORING.md)) |

The package is named `dbound` because a folder named `dustbound/` would clash with `Dustbound.py`
on the case-insensitive FAT card.

## License

Dustbound is free software under the [GNU General Public License v3.0](LICENSE), the same license as
[Picoware](https://github.com/jblanked/Picoware) that it runs on. Copyright (C) 2026 Michael Ray Gregory.
