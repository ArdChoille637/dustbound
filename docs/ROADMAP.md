# Dustbound roadmap: from a finished prototype to a full game

Where we are: **v1.0.1 is a complete, small game.** Playtest 1 reached the ending on the real
PicoCalc ([PLAYTEST-1.md](PLAYTEST-1.md) has the evidence). This plan takes it from there. It is ordered so that
every phase ends in a build you can play and every step can be checked with numbers.

## Where the game stands

| | Now | Target (proposed, see D1) |
|---|---|---|
| Maps | 5 (3 outdoor) | about 12 |
| Critters | 10 (3 types have just one critter each) | about 30, with evolutions |
| Moves | 21 (Gamma Burst is learned by nobody; nothing is learned after Lv15) | about 45 |
| Trainers / bosses | 3 / 1 | about 12 / 3 |
| Items | 4 | about 10 |
| Length | one short campaign (2,352 steps) | 3-4 hours |

What playtest 1 found that the plan must fix:
1. **The final boss is decided by the starter you pick.** Same party and level: Tinker wins 91%,
   Gilla 6%, Burrowl 12%. The boss team is a near-perfect counter to TECH.
2. **A 7th critter vanishes.** The storage box has no menu.
3. **The dex can't be completed.** The other two starters and Clawmaw can never be obtained.
4. **Trainers are weak.** No custom moves and random move choice, so the boss's Rattler and Hornback are harmless.
5. **Money only drains**, and 75% of all prize money arrives in the last fight.
6. **We can't see the device.** A crash leaves nothing on the card, and the save has no play time or version.
7. **One critter does everything**, and nothing rewards training the rest.

## Rules for every phase

- **The device is the only judge of memory.** The simulator has far more RAM, so v1.0 passed every
  simulator test and then crashed at the first battle. Each phase ends with a real play session
  and `python3 tools/evaluate_save.py`.
- **Never break the playtest-1 save.** `tests/fixtures/save-playtest1.json` must load in every future version.
- **Balance changes come with numbers** from `python3 tools/balance_sim.py`, before and after.
- **Run `tools/check.sh` before every commit.** Commit and push at each milestone.
- **Everything stays original.** No names, art, music or lines from the inspirations.
- **SD folders:** first installs come from the Mac. Keep `picoware/dustbound/` to 5 files or fewer. The
  device made that folder, and Picoware's folder bug starts to bite past 7 files
  ([HARDWARE.md](HARDWARE.md), upstream issue jblanked/Picoware#430).

Sizes: **S** is under an hour, **M** a focused session, **L** several sessions.

## Phase 0: safety net (before any new content)

Everything later depends on seeing what the device does and never losing a save.

| # | Work | Size | Done when |
|---|---|---|---|
| 0.1 | **Black-box log.** One small file on the SD holding the game version, free and used heap at title, map entry and battle start and end, and every caught error with where it happened | S-M | A simulated MemoryError leaves a readable line, and a real session's log can be read from the card. **Built in v1.1.0** (`dbound/blackbox.py`). Lines are appended and the file is cut back at session start, rather than rewritten, so each line survives a crash. The first half of "done when" is checked by `tools/sim_smoke.py oom`; the second needs the next device session |
| 0.2 | **Save hardening.** Game version, play time and counters (battles, wins, blackouts, catches, Snares and Stims used) in the save. Keep the last save as `save.bak` and fall back to it if `save.json` is damaged. Ignore unknown keys, and add a hook for migrating older formats | M | The playtest-1 fixture still loads, a damaged save falls back to the backup in a test, and `evaluate_save.py` reads the new fields. **Done in v1.1.0** (save format v2, `dbound/savefile.py`; tested on a fake card and in `sim_smoke.py continue`) |
| 0.3 | **Memory headroom.** Read the heap numbers from 0.1 on the device. Then ship precompiled `.mpy` files instead of `.py` (mpy-cross for Picoware's MicroPython 1.28; the `.py` must not stay beside it, because `.py` wins the import). `install-to-sd.sh` and `push.py` learn about `.mpy` | M | Heap numbers at battle start are written into HARDWARE.md and a 5-battle device run shows more free heap than v1.0.1. **Measured on the device 2026-11-28** ([HARDWARE.md](HARDWARE.md#memory), [PLAYTEST-2.md](PLAYTEST-2.md)): lowest free 62.8 KB, lowest largest block 22.7 KB, no errors in 15 battles. **`.mpy` deferred:** v1.x doesn't need it, so it becomes one of 0.5's levers. When it ships, these v1.1.0 numbers are the baseline to beat, since v1.0.1 had no log |
| 0.4 | **Quality gate.** `tools/check.sh` already runs every test, the playtest save and a compile. Add a simulator smoke run of every scenario that fails on any error | S | One command runs everything. **Done in v1.1.0** (`tools/sim_smoke.py`, run by `tools/check.sh`) |
| 0.5 | **Content-size spike.** Decide how content scales: maps as small files loaded on entry and dropped on exit, compact species and move tables. Measure on desktop, then on the device | M | A written decision with numbers: how many maps and critters fit with room for a battle. Measured so far: the tile cache keeps every tile ever drawn, 17 KB for today's 17 tile types. Holding only the current map's tiles caps it at the busiest map's count (10 KB now) |

## Phase 1: v1.1, fix what the playtest found

| # | Work | Size | Done when |
|---|---|---|---|
| 1.1 | **Storage box menu:** see, withdraw, deposit and release stored critters | M | Tests: a 7th catch lands in the box, withdraw and deposit swap, and a save round trip keeps it. **Done in v1.1.0**: a storage terminal in Doc's clinic (Gen-1 style: the box is only reachable there), 20 places, and the party always keeps one critter that can fight. A catch with party and box both full is refused before the Snare is thrown |
| 1.2 | **Trainers that fight.** Optional `moves` per trainer critter, and smarter picks: prefer super-effective moves, use stat moves sometimes, bosses heal at low HP | M | Vex's Rattler and Hornback have real moves, and the simulator shows the effect. **Done in v1.1.1** (`battle.py` `enemy_move`/`ai_score`): the best-scored move 3 turns in 4, a weighted pick on the 4th, status and stat moves only when they'd do something, and `"heals"` for bosses (Vex: one Super Stim). With the same data, a Lv9-10 Tinker party's win rate vs Vex fell from 90% (random moves) to 19% |
| 1.3 | **Starter and boss rebalance.** Proposed targets: at the same level each starter's solo win rate vs the boss is within about 15 points of the others, and a Lv9-10 party with no items wins roughly 60-75% (a human with items does better). Levers: starter move sets and stats, boss moves and typing, type chart | M | The targets are written as a test, so later content can't silently break them |
| 1.4 | **Economy.** Wild fights pay small caps, items can be sold, and the boss prize stops being a jackpot at the end | S | A simulated intended run ends with a purse that still means something. **Done in v1.1.1**: wild wins pay 3 caps per level, the shop buys at half price (BUY/SELL menu), prizes are Sal 30, Moe 35 and Vex 25 per level. `balance_sim.py --economy`: the intended run ends with about 1,050 caps (about 710 with a blackout), and the boss prize is 26% of the caps earned, down from 75%. `tests/test_balance.py` holds the targets |
| 1.5 | **Dex path** (see D2) | S-M | Every critter can be obtained. **Done in v1.1.1, as a post-game stand-in for D2's Drop C routes**: after Vex, Doc gives the starters you didn't pick (one per visit, Lv5), and Vex's Clawmaw roams Cactus Flats (10%, Lv12). A test checks every dex entry has a path |
| 1.6 | Default volume 60 | S | **Done in v1.1.1**. The default now also reaches the mixer when there is no `options.json` yet (before, it never did) |

## Phase 2: content, in three drops (v1.2 to v2.0)

Each drop is a complete, playable build. A drop is done when it has: data, art (a portrait is a 40x40
grid), music or sound if needed, balance numbers inside the bands, a heap check on the device, and
a real play session with a saved game that passes `evaluate_save.py`.

- **Drop A, beyond Cactus Flats.** Vex becomes the first boss. A new route and a second town (clinic and
  shop), about 3 maps, 6 critters, 3 trainers, and new items such as a Revive and an AP refill.
  Its story is **Prepare** (track S): the town gets ready for storm season (go-bag, family plan, radio),
  then the monsoon hits (flash floods, dust storms, lightning).
- **Drop B, the underground.** A mine or ruin dungeon, about 3 maps, 6 critters, the first evolution lines
  and a second boss. Its story is **Respond**: an earthquake traps miners, with a gas leak, a radiation
  plume and bleeding control, and you run messages between the command post and the teams.
- **Drop C, the raider fort.** The final area and boss, post-game (rematches, rare wanderers, Clawmaw
  catchable), and the last critters. Its story is **Recover**: rebuild Dry Wells (safe water, food after
  the outage, generators), get ready for next season, and unlock the reveal.

## Track S: the hidden survival curriculum (alongside Phases 1 and 2)

The game secretly teaches real survival skills and disaster preparedness, response and recovery. Every
lesson is a mechanic in which the safe real-world move is also the winning move, and every lesson comes
from a checked public source (CDC, NWS, Ready.gov and others). The full design, lesson list and sources
are in [SURVIVAL.md](SURVIVAL.md).

| # | Work | Size | Lands in |
|---|---|---|---|
| S.1 | **Field Notes**: a collection screen like the dex. The first 8 notes go on today's maps (heat, water, snakebite, getting lost, rodent droppings, safe water, bleeding) | S-M | v1.1 |
| S.2 | **Desert conditions**: a canteen that drains in the open desert. Shade and wells restore it | M | Drop A |
| S.3 | **The go-bag**: kit items with a real use and a game use (a flashlight for dark mines, a whistle, a radio) | M | Drop A |
| S.4 | **Hazard events**, each warned about first and won by the safe move: flood, dust and lightning (A); quake, gas and radiation (B); outage aftermath (C) | L | A to C |
| S.5 | **Helping others**: bleeding control, a heatstroke rescue, a generator in a garage, a family plan | M | B, C |
| S.6 | **The reveal**: after the ending, a real-world page per note, with its source and the US help numbers | S | C |
| S.7 | **Learning counters** in the save (safe and unsafe choices per hazard), reported by `evaluate_save.py` | S | With S.4 |

## Phase 3: systems (can run alongside Phase 2)

| # | Work | Size |
|---|---|---|
| 3.1 | **Evolution**, level-based, about 8 lines, with new portraits and dex text | M |
| 3.2 | **Aimed shots** (see D3): spend extra AP to aim at a weak point. Head raises crit chance, legs cut AGI, arms cut STR. This is the one feature that makes AP matter and gives Dustbound its own identity | L |
| 3.3 | **Trainer AI tiers**, from random to type-aware to boss-smart | M |
| 3.4 | **Time of day** from the real-time clock when it is set, with night-only critters. Falls back to day when the clock was never set | S-M |

## Track R: role-playing systems and authoring (alongside Phases 2 and 3)

Choices with consequences in the open-world RPG tradition, and the tools that let people replace
every placeholder name, line and picture. Design and formats: [WRITING.md](WRITING.md) and
[AUTHORING.md](AUTHORING.md).

| # | Work | Size | State |
|---|---|---|---|
| R.1 | **Dialogue trees** read from the card (`talk.txt`), with choices, visible checks, conditions and effects | M | **Done in v1.2.0** |
| R.2 | **Karma and faction standing**, moved by choices and by trainer wins and losses; the COURIER screen | S-M | **Done in v1.2.0** |
| R.3 | **Consequence endings**: epilogue slides chosen by the run (`ending.txt`) | M | **Done in v1.2.0**, 6 slides |
| R.4 | **New Game+**: echoes recorded during the run, kept as `past:` flags and numbers, NG+-only people, tougher critters | M | **Done in v1.2.0** |
| R.5 | **Authoring tools**: sprite editor, art import/export, rename everywhere with save aliases, dialogue checker and player | M | **Done in v1.2.0** |
| R.6 | Real writing and art replace the placeholders (WRITING.md section 8) | L | Next, by people |
| R.7 | More arcs per drop: each of Drops A to C brings 2-3 choices that reach the ending, and NG+ echoes for them | M each | With A to C |
| R.8 | Doc, the shop and the intro move from code into `talk.txt`, so writers never edit Python | S | Open |

## Phase 4: more hardware

| # | Work | Size |
|---|---|---|
| 4.1 | **WiFi trades and battles** between two PicoCalcs. It closes the dex gap for good. The simulator can run two copies against each other on one machine, so most of it is testable without a second device | L |
| 4.2 | Keyboard backlight and other hardware, once Picoware exposes Python calls for them | S |

## Phase 5: release

A first-run tutorial and in-game help, a performance pass (frame times on the device), a player
guide, and the decision of whether to share it publicly (D4).

## Decisions I need from you (each has a default, so nothing is blocked)

| | Question | My default |
|---|---|---|
| **D1** | How big? | **A complete game of about 12 maps, 30 critters and 3-4 hours.** Alternatives: stay small (polish v1.x only) or go bigger |
| **D2** | How does the dex become completable? | **Give the other two starters and Clawmaw in-game routes in Drop C, plus WiFi trading in Phase 4** |
| **D3** | Add aimed shots as the signature mechanic? | **Yes.** The alternative is Gen-1 purity |
| **D4** | Share publicly someday? | **Decide later.** Nothing in the plan needs it |
| **D5** | How secret is the survival curriculum (track S)? | **In-world during play, and a credited real-world reveal after the ending** |
| **D6** | Use real safety slogans? | **The plain instructions in the world** (they already match official wording). Campaign names such as Turn Around Don't Drown® appear only in the credited reveal |
| **D7** | Whose safety rules? | **The United States** (911, Poison Help, Mojave hazards) |
| **D8** | Who plays? | **About age 10 and up.** No gore, and first aid only as far as the public is taught |

## Risks

- **Memory** is the biggest one. More content means more RAM, and the 100 KB screen buffer shares the
  same heap. Phases 0.3 and 0.5 exist to measure it early.
- **One device, one tester.** The black-box log (0.1) and the save counters (0.2) make each of your sessions
  yield much more information.
- **Picoware changes upstream.** The version on your card and the `dev` branch already differ.
  Dustbound touches Picoware only through `Gfx` and `Sound`, which keeps the exposure small.
- **Scope.** Every phase ends in a playable build, so the plan can be stopped after any of them.

## Progress

- **v1.1.0** (2026-11-28): 0.1, 0.2, 0.4 and 1.1 are done, as noted in the tables.
- **Playtest 2** (2026-11-28, [PLAYTEST-2.md](PLAYTEST-2.md)): v1.1.0 ran 27 minutes and 15 battles
  on the PicoCalc with no errors. The box, `save.bak` and the log all worked. 0.3's measurement is
  done and the `.mpy` switch is deferred (see 0.3). Vex beat a Gilla party twice, which 1.3 covers.
- **New direction** (2026-11-28): the game secretly teaches survival and disaster skills (track S,
  [SURVIVAL.md](SURVIVAL.md)). The design, the first lessons and their sources are written down and
  checked. The defaults for D5 to D8 stand until you change them.
- **v1.1.1** (2026-11-29): 1.2, 1.4, 1.5, 1.6 and S.1 are done, and a blackout now logs `map Clinic`
  (PLAYTEST-2, finding 5). A 20-agent review checked the changes, a skeptic tried to refute each
  finding, and the 14 confirmed ones were fixed. The worst was a crash on the NOTES screen if the
  card misread. New simulator scenarios: notes, sell, doc.
- **v1.2.0** (2026-12-18): track R.1 to R.5. Save format v3 (karma, standing, NG+ legacy); v1
  and v2 saves still load. Host tests now drive the real screens (`tests/test_app.py`) through
  conversations, the boss, the ending and NEW GAME+. The new simulator scenarios (talk, ngplus, and
  the changed trainer, bossend and notes keys) were written without a simulator to run them on, so
  the next `tools/check.sh` with the simulator built is their first run. Needs a device session for
  memory: compiled with mpy-cross, the new code is about 10 KB of bytecode (talk, converse and
  book 6.7 KB, the rest in app, menus and world) against the 62.8 KB lowest free heap of playtest 2,
  while the text and pixel art stay on the card.
- **Next:** 1.3 (rebalance) finishes v1.1, then the next device playtest.
