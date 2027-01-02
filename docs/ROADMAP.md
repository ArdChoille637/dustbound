# Dustbound roadmap: from a finished prototype to a full game

Where we are: **v1.1.2 is a complete, small game** with Phase 0 and Phase 1 done. Playtest 1
reached the ending on the real PicoCalc with v1.0.1 ([PLAYTEST-1.md](PLAYTEST-1.md) has the
evidence), and playtest 2 ran v1.1.0. This plan takes it from there. It is ordered so that
every phase ends in a build you can play and every step can be checked with numbers.

## Where the game stands

| | Now | Target (proposed, see D1) |
|---|---|---|
| Maps | 31 (18 of them towns, rooms or underground) | about 60 |
| Critters | 21 (every type has at least two critters) | about 30, with evolutions |
| Moves | 32 | about 45 |
| Trainers / bosses | 23 + 4 bosses | about 60 / 12 |
| Items | 6 | about 10 |
| Length | one short campaign (2,352 steps before Drop A, not re-counted) | 3-4 hours |

What playtest 1 found, and where each stands:
1. **The final boss was decided by the starter you picked.** Same party and level: Tinker won 91%,
   Gilla 6%, Burrowl 12%. Fixed in v1.1.2 (1.3): 66%, 66% and 67%.
2. **A 7th critter vanished.** Fixed in v1.1.0 (1.1, the storage terminal).
3. **The dex couldn't be completed.** Fixed in v1.1.1 (1.5).
4. **Trainers were weak.** Fixed in v1.1.1 (1.2).
5. **Money only drained**, and 75% of all prize money arrived in the last fight. Fixed in v1.1.1
   (1.4); the boss prize is now 22% of the caps earned.
6. **We couldn't see the device.** Fixed in v1.1.0 (0.1, 0.2).
7. **One critter does everything**, and nothing rewards training the rest. Still open: a starter
   alone at Lv13 beats Vex about 86% of the time (1.3 judges the party and the spread, so that is
   accepted for the first boss). Drop A pushes back: critters on the bench get half an EXP share, and
   Mayor Volta (a lone Lv15 starter wins at most 25%, a Lv17 one at most 50%) is built to need a
   party. Phase 3 is where the rest gets answered.

## Rules for every phase

- **The device is the only judge of memory.** The simulator has far more RAM, so v1.0 passed every
  simulator test and then crashed at the first battle. Each phase ends with a real play session
  and `python3 tools/evaluate_save.py`.
- **Never break a playtest save.** `tests/fixtures/save-playtest1.json`, `playtest2/save.json` and
  `playtest3/save.json` must load in every future version.
- **Balance changes come with numbers** from `python3 tools/balance_sim.py`, before and after.
- **Run `tools/check.sh` before every commit.** Commit and push at each milestone.
- **Everything stays original.** No names, art, music or lines from the inspirations.
- **SD folders:** first installs come from the Mac. `picoware/dustbound/` holds at most 6 files
  (`save.json`, `save2.json`, `save3.json`, `save.bak`, `options.json`, `log.txt`) and never gets
  another: new data goes inside the save or under `picoware/apps/games/dbound/`. The device may have made that folder, and
  Picoware's folder bug bites at 7 files ([HARDWARE.md](HARDWARE.md), upstream issue
  jblanked/Picoware#430; fixed on Picoware's `dev` branch only, commit `7d80fff7`, not in v2.6.0).

Sizes: **S** is under an hour, **M** a focused session, **L** several sessions.

## Phase 0: safety net (before any new content)

Everything later depends on seeing what the device does and never losing a save.

| # | Work | Size | Done when |
|---|---|---|---|
| 0.1 | **Black-box log.** One small file on the SD holding the game version, free and used heap at title, map entry and battle start and end, and every caught error with where it happened | S-M | A simulated MemoryError leaves a readable line, and a real session's log can be read from the card. **Built in v1.1.0** (`dbound/blackbox.py`). Lines are appended and the file is cut back at session start, rather than rewritten, so each line survives a crash. The first half of "done when" is checked by `tools/sim_smoke.py oom`; the second needs the next device session |
| 0.2 | **Save hardening.** Game version, play time and counters (battles, wins, blackouts, catches, Snares and Stims used) in the save. Keep the last save as `save.bak` and fall back to it if `save.json` is damaged. Ignore unknown keys, and add a hook for migrating older formats | M | The playtest-1 fixture still loads, a damaged save falls back to the backup in a test, and `evaluate_save.py` reads the new fields. **Done in v1.1.0** (save format v2, `dbound/savefile.py`; tested on a fake card and in `sim_smoke.py continue`) |
| 0.3 | **Memory headroom.** Read the heap numbers from 0.1 on the device. Then ship precompiled `.mpy` files instead of `.py` (mpy-cross for Picoware's MicroPython 1.28; the `.py` must not stay beside it, because `.py` wins the import). `install-to-sd.sh` and `push.py` learn about `.mpy` | M | Heap numbers at battle start are written into HARDWARE.md and a 5-battle device run shows more free heap than v1.0.1. **Measured on the device 2026-11-28** ([HARDWARE.md](HARDWARE.md#memory), [PLAYTEST-2.md](PLAYTEST-2.md)): lowest free 62.8 KB, lowest largest block 22.7 KB, no errors in 15 battles. **`.mpy` deferred:** v1.x doesn't need it, so it becomes one of 0.5's levers. When it ships, these v1.1.0 numbers are the baseline to beat, since v1.0.1 had no log |
| 0.4 | **Quality gate.** `tools/check.sh` already runs every test, the playtest save and a compile. Add a simulator smoke run of every scenario that fails on any error | S | One command runs everything. **Done in v1.1.0** (`tools/sim_smoke.py`, run by `tools/check.sh`) |
| 0.5 | **Content-size spike.** Decide how content scales: maps as small files loaded on entry and dropped on exit, compact species and move tables. Measure on desktop, then on the device | M | A written decision with numbers: how many maps and critters fit with room for a battle. Measured so far: in v1.1.0 the tile cache kept every tile ever drawn, 17 KB for its 17 tile types. Since v1.1.2 a warp drops the tiles the new map never draws, so the cache holds one map's tiles: at most 10 (10 KB), with Drop A's 19 tile types too |

## Phase 1: v1.1, fix what the playtest found

| # | Work | Size | Done when |
|---|---|---|---|
| 1.1 | **Storage box menu:** see, withdraw, deposit and release stored critters | M | Tests: a 7th catch lands in the box, withdraw and deposit swap, and a save round trip keeps it. **Done in v1.1.0**: a storage terminal in Doc's clinic (Gen-1 style: the box is only reachable there), 20 places, and the party always keeps one critter that can fight. A catch with party and box both full is refused before the Snare is thrown |
| 1.2 | **Trainers that fight.** Optional `moves` per trainer critter, and smarter picks: prefer super-effective moves, use stat moves sometimes, bosses heal at low HP | M | Vex's Rattler and Hornback have real moves, and the simulator shows the effect. **Done in v1.1.1** (`battle.py` `enemy_move`/`ai_score`): the best-scored move 3 turns in 4, a weighted pick on the 4th, status and stat moves only when they'd do something, and `"heals"` for bosses (Vex: one Stim since Drop A, a Super Stim before; Volta: one Super Stim). With the same data, a Lv9-10 Tinker party's win rate vs Vex fell from 90% (random moves) to 19% |
| 1.3 | **Starter and boss rebalance.** Proposed targets: at the same level each starter's solo win rate vs the boss is within about 15 points of the others, and a Lv9-10 party with no items wins roughly 60-75% (a human with items does better). Levers: starter move sets and stats, boss moves and typing, type chart | M | The targets are written as a test, so later content can't silently break them. **Done in v1.1.2** (`tests/test_balance.py`, `balance_sim.py --targets -n 2400`). A Lv9-10 party with no items beats Vex 66% (Gilla), 66% (Burrowl) and 67% (Tinker); before, with v1.1.1's trainer AI, it was 0%, 0% and 53%. Alone, the starters stay inside the 15 points at Lv11-14 (26/20/27% at Lv11, 86/84/86% at Lv13). The widest gap is at Lv12 (44/53/48%): 9 points with that command and up to 14 over seeds 1 to 8. It was 8 in v1.1.2, before Drop A changed Vex's heal and the trainer AI. Two guards were added so the mean can't hide a bad case: the worst of the 20 companion mixes wins at least 30%, and a starter alone at Lv10 wins at most 25%. What changed: Gilla is faster (AGI 55) and learns Jawlock at Lv10; Burrowl learns Rend at Lv7; Clawmaw is pure FERAL with stats 75/95/70/48/57; Vex leads with a Lv8 Rattler (Venom Fang, Spit, Neurotoxin, Dust Cloud), then a Lv9 Hornback and a Lv9 Clawmaw (Rend, Jawlock, Gamma Burst, Lunge). A type that has no effect on another now blocks status moves too, so Vex's Rattler can't stun Tinker with Neurotoxin |
| 1.4 | **Economy.** Wild fights pay small caps, items can be sold, and the boss prize stops being a jackpot at the end | S | A simulated intended run ends with a purse that still means something. **Done in v1.1.1**: wild wins pay 3 caps per level, the shop buys at half price (BUY/SELL menu), prizes are Sal 30, Moe 35 and Vex 25 per level. `balance_sim.py --economy`: the intended run ends with about 1,000 caps (about 660 with a blackout), and the boss prize is 22% of the caps earned, down from 75%. `tests/test_balance.py` holds the targets |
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
  **Built (not yet played on the device):** Vex's win opens the gate north; Route 2 (Wren, Bo, Ines;
  Wren teaches aimed shots) leads to Tinroof (medic, trader, box terminal) and Mayor Volta, whose
  ending now says THE END. 2 maps, 6 critters with their portraits, 4 trainers, Pick-Me-Up and
  Trail Mix. The Prepare story and the track S items came with v1.4 (Progress, below).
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
| S.1 | **Field Notes**: a collection screen like the dex. The first 8 notes go on today's maps (heat, heat exhaustion, water, snakebite, getting lost, rodent droppings, safe water, bleeding) | S-M | v1.1 |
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
| 3.2 | **Aimed shots** (see D3): spend extra AP to aim at a weak point. Head raises crit chance, legs cut AGI, arms cut STR. This is the one feature that makes AP matter and gives Dustbound its own identity. **Built with Drop A**: 2 AP, accuracy x7/8, head crits x4, legs cut AGI and arms cut STR one stage (to -2; only FERAL, SCALE and GRIT attacks use STR); `balance_sim.py --aim` compares the policies | L |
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
| 4.1 | **WiFi trades and battles.** Battles are built in v1.3.1, between a PicoCalc and another or a phone's browser ([LINK.md](LINK.md)). Trades, which would close the dex gap for good, are open | L |
| 4.2 | Keyboard backlight (an option, or a pulse on an encounter) and a "save and power off" menu entry. Picoware has the calls (`picoware_southbridge`: `write_keyboard_backlight`, levels 0 and 32 to 224 in steps of 32; `write_power_off_delay`). Guard each one: older Picoware builds and the simulator lack the module | S |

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
- **v1.1.2** (2026-12-04): 1.3 is done, which finishes Phase 1. No new content. A review of the
  whole code base against the PicoCalc schematics and the Picoware source found the rest of this
  release ([handoff/REVIEW-FINDINGS.md](handoff/REVIEW-FINDINGS.md)): the game now unloads fully
  between launches, the battery is read during play (not only when idle), a save is not replaced
  unless its backup landed, saves from before a data change load, a double knock-out with nobody
  left standing is a loss, long lists scroll, and the Mac tools check more before they write.
  Host tests now drive the controller and menus, not just the rules. The sound pack was remade
  (bass an octave up, headroom for effects over music) and has not been heard on the device yet.
- **Drop A** (2026-12-04, built, not yet on the device): the road north, aimed shots and the bench EXP
  share. Vex now carries a Stim (re-centred after the crit-aware AI). The game installs into
  Picoware's games folder (`picoware/apps/games/`) and is opened from the Games menu; the install
  removes the copy older versions left in `picoware/apps/`. 235 test functions, 22 simulator
  scenarios.
- **v1.2.0** (2026-12-18, built on v1.1.1 beside Drop A): track R.1 to R.5. Save format v3 (karma, standing, NG+ legacy); v1
  and v2 saves still load. Host tests now drive the real screens (`tests/test_app.py`) through
  conversations, the boss, the ending and NEW GAME+. The new simulator scenarios (talk, ngplus, and
  the changed trainer, bossend and notes keys) were written without a simulator to run them on, so
  the next `tools/check.sh` with the simulator built is their first run. Needs a device session for
  memory: compiled with mpy-cross, the new code is about 10 KB of bytecode (talk, converse and
  book 6.7 KB, the rest in app, menus and world) against the 62.8 KB lowest free heap of playtest 2,
  while the text and pixel art stay on the card.
- **Playtest 3** (2026-12-28, v1.1.2 with Drop A on the PicoCalc; the card's folder is kept as
  `tests/fixtures/playtest3/`): 1 h 22 min, 60 battles, Vex beaten on the second try and Volta on
  the third, no errors. Lowest free heap in play about 120 KB. The log's three launches had 178.6,
  169.5 and 144.7 KB free at the title. That was first read as memory lost between launches of one
  power-on; they were three power-ons (see the test save's entry below), so what differs is the
  heap Picoware leaves the game. Burrowl Lv16 carried the run.
- **v1.3.0-alpha.1** (2026-12-29): Drop A and v1.2.0 joined into one build. Mayor Volta is the last
  boss: her tree (`volta_after`) ends in the ending, Vex's no longer does, and Tinroof is a third
  faction. The child in Dry Wells is now Pip (Scout Wren keeps her name).
- **v1.3.0-alpha.2** (2026-12-29, the foundation for the expansion): the maps, their people and the
  trainer teams left `data.py` for `apps/dbound/maps.txt`, read from the card one map at a time
  (0.5's "maps as small files loaded on entry"; format in [AUTHORING.md](AUTHORING.md#maps)).
  `data.py` is half as long, a map costs card space instead of heap, and a gate on a road can ask
  for any condition the dialogue knows. A card without `maps.txt` says so on the title screen and
  leaves the save alone. Not yet measured on the PicoCalc: the title logs how long the first read
  of the maps took. `tools/map_check.py` checks every map in the gate. Burrowl's Rend moved from
  Lv7 to Lv12 (decision 4 of the expansion plan); from Lv7 it has Lunge and Rake, a lighter move
  with the same sure crit (65 power, never misses). With Lunge alone a Burrowl party beat Vex 33%
  of the time against the 60-75% target; with Rake it stays at 66%, and a lone Lv11 Burrowl beats
  Vex 12% of the time instead of 20% (Gilla 26%, Tinker 27%).
- **v1.3.0-alpha.3** (2026-12-29): dialogue left the map. A tree plays on its own page of the dex,
  after a one-line bark on the road, and B at a choice leaves it for later (a trainer who stopped
  you and the ending want an answer). The dex has four pages, CRITTERS, MESSAGES, JOBS and NOTES
  (NOTES moved there from the Start menu). MESSAGES holds the people who want a word, a boss after
  the fight among them; a new one chimes on the map and the top bar counts the unread. A terminal
  lists what its town keeps on it under the critter storage. Both are lists in `talk.txt`
  ([WRITING.md](WRITING.md), "Lists"). A boss remembers how many tries the first win took
  (`tier.vex`), and a road can open by it ([AUTHORING.md](AUTHORING.md#maps), "Roads by tier"); a
  win from before this has only its count of losses to go by, so a v1.1.2 save reads as a first
  try. People with something to say carry a speech bubble. The simulator's scenarios are replayed key for key in the host tests
  (`tests/test_sim_scripts.py`), with two new ones: msgs and term. JOBS is an empty page until the
  job files land. The dialogue code is still loaded with the game rather than only while the dex
  is open: the PicoCalc's memory log decides whether that needs to change.
- **v1.3.0-alpha.4** (2026-12-29): jobs. A job is one line of the `@jobs` list in `talk.txt` and
  three effects, `job.<id>`, `done.<id>` and `fail.<id>`; everything else about it is ordinary
  dialogue ([WRITING.md](WRITING.md), "Jobs"). The dex says "New job:", "Job done:" or "Job
  failed:" once, and its JOBS page lists the jobs taken, what is open first; A reads a job's own
  tree. `talk_check.py` checks the ids and warns about a job nobody gives out or that can't be
  finished, and `evaluate_save.py` lists a save's jobs. Two small jobs prove it on the device
  before the real ones arrive with their maps: Doc's Census (taken and reported at the Clinic's
  terminal; Doc writes when the count reaches eight kinds) and Pup's Sting (Pip; refusing her
  fails it). New simulator scenario: jobs.
- **v1.3.0-alpha.5** (2026-12-29): the log can now say where memory goes between launches
  (playtest 3's open finding). A session's `== start` line carries the heap before the game is
  imported, and a clean exit ends with `unloaded` and the heap once the game is gone.
  `tools/evaluate_save.py` puts the launches of one power-on side by side and says whether they
  stay within 5 KB ([HARDWARE.md](HARDWARE.md#launch-memory-check-v13-to-do)). Nothing was changed
  to fix the drop yet: the numbers from the PicoCalc decide what to fix. (The drop itself turned
  out to be three power-ons: the playtest 3 entry above.)
- **v1.3.0-alpha.6** (2026-12-29): new ground, seven tiles with rules of their own
  ([AUTHORING.md](AUTHORING.md#maps), "Ground with rules of its own"). A rest spot (`z`) heals
  the critters with you; one-way ledges (`v`, `<`, `>`) are hopped the way they point; a lock
  (`L`) stays shut until what its `lock` line needs holds and is open for good after (the flag
  `open:<map>:<x>:<y>`); a dark floor (`:`) needs the flag `lamp`; low ground (`w`) is water
  while the map's `flood` condition holds, worked out when you walk in so nobody loads into
  water. All seven are drawn by code, not stored as pictures. `map_check.py` knows them: it
  refuses a ledge that drops you where nothing leads back out and a place that a flood cuts
  off. `evaluate_save.py` counts rests and checks opened locks. Route 2 has the first rest spot,
  beside the road between Scout Wren and Mechanic Bo (playtest 3: 36 visits to Doc in 60
  battles). The other kinds wait for their maps; the simulator plays all five on a small map of
  its own (new scenarios: rest, ledge, lock, dark, flood), and its transcript now says where a
  walk led. Wild critters are still met in scrub only: caves will need their own rule.
- **v1.3.0-alpha.7** (2026-12-29): fixed encounters and rematches
  ([AUTHORING.md](AUTHORING.md#maps), "A wild critter on a tile, and who comes back"). A
  `critter` line under an `npc` puts a wild critter on that tile: it waits to be faced, is fought
  by wild rules (snare it, run from it), and once beaten or snared it is gone, with `beat:<id>`
  set and its `won` or `caught` line run. A `back` line brings a beaten critter or trainer back
  for one more fight when you walk into the map while its condition holds, a trainer with the
  team written after it; one fight a visit, so nobody who is back can trap the courier. A boss's
  tier stays the tries its first win took. A `won`, `lost` or `caught` line can finish a job, and
  the screen says so. `map_check.py`, `talk_check.py` and `evaluate_save.py` know all of it; a
  critter in the way no longer counts as shutting the road behind it. One hand-drawn look,
  `critter`, stands for any species on the map. Nothing in the game's own maps uses these yet:
  the wild bosses, bounties and rematches come with their maps. New simulator scenarios: beast,
  back.
- **Map painter** (2026-12-29, a tool: the game is unchanged): `tools/map_painter.html`, a page
  for the browser beside the sprite editor ([AUTHORING.md](AUTHORING.md#maps), "Painting a map").
  It paints with the game's own tiles, opens `maps.txt` and lists its maps, marks where people,
  critters, ways out, items, signs and locks stand, writes a first line for a clicked cell,
  counts tile kinds and block size by the check's rules, and saves one block or the whole file,
  an untouched map exactly as it was written. `map_check.py --painter` keeps its copy of the
  tiles in step with the game. Its tests drive the page in a real browser where one can be had.
- **v1.3.0-alpha.8** (2026-12-29): towns and conversations, the last part of the foundation
  (playtest 3: Dry Wells had one person outdoors, and Tinroof's medic and trader stood in the
  street). Three buildings have insides: Tinroof's clinic (with a terminal of its own) and store,
  where the medic and the trader now work behind counters, and Pip's house in Dry Wells
  ([AUTHORING.md](AUTHORING.md#maps), "A room behind a door"). Seven people and a pup moved in: Digger Cole
  and the hurt pup in Pip's house, Hauler Hale in Doc's clinic, Trapper Nell in the Trading Post,
  Pumphand Rusk and Dot in Tinroof, Gran Tully in its clinic and Carter Brandt in its store. Some
  change with the story: the pup runs with Pip once it is helped, Hale is back on the street after
  Vex, and Dot's line follows what became of Volta. Scout Wren, Mechanic Bo, Hermit Ines and Mayor
  Volta have conversations before their fights, on the dex like every other, and the three
  trainers have one after. Wren and Bo raise Tinroof's standing; Bo can be talked out of his
  fight with four Field Notes; Ines minds manners and likes Trail Mix. Bo, Ines and Rusk each
  know a piece of how Volta prices water, which opens one more thing to say to her; the proof
  waits for a job in the next release ([WRITING.md](WRITING.md), "A thread left open on
  purpose"). Old saves: one that last healed at the medic in the street wakes inside the clinic
  after a blackout, and one made on a cell where somebody stands now loads with that person left
  out for a visit (`evaluate_save.py` reports both). Ten maps now; no new area, tile or picture.
  New simulator scenarios: door, cole, wren.
- **v1.3.0-alpha.9** (2026-12-29): fixes from a review of the whole foundation (alpha.1 to
  alpha.8), each with a test that failed first. The review found no crash, lost save or dead end
  in what 1.3 ships. Fixed: the title offered NEW GAME+ from a save where Mayor Volta was beaten
  and her question left for later with B, so the run could be replaced without its ending (only
  a save from v1.1.2, where beating her was the ending, is taken that way now). A courier on a
  dark floor without the lamp could not step off it: someone in the dark can now always walk on,
  and `map_check.py` refuses a way in that lands on dark floor. A boss beaten before v1.3 read
  as a first try whatever happened, against the plan's own example: such a win now counts as one
  try more than the fights that save lost to trainers (the most it can have been), so the 12-28
  save is offered every road out of Tinroof, and the save report says the tries are treated, not
  counted. In `evaluate_save.py`: the launch table no longer takes two power-ons for one (the
  first launch after a power-on has the cleanest heap, so that comparison could call the launch
  memory fine with nothing relaunched), shows when each launch started, calls only a fall a
  loss, and reads past lines a power loss cut short; and a trainer talked past (Sal's toll,
  Bo's wiring) is no longer listed as beaten or counted as a prize earned.
- **Playtest 3's card as a test save** (2026-12-29; tools, tests and docs only, the game is
  unchanged at alpha.9): `tests/fixtures/playtest3/` holds the save, backup, options and log of
  the 12-28 run byte for byte, and `tools/check.sh` evaluates it with the other two. Tests pin
  that it loads through the game's own loader with every value kept, wakes in Tinroof's clinic,
  counts as finished and has both bosses at three tries. Its log corrected a finding: the three
  launches were three power-ons (the first logged no exit, the third began before the second
  had ended on the power-on clock), so nothing in it shows memory lost between launches. For
  that, `evaluate_save.py` now counts a clean exit per session (the exit left over from a session
  the game trimmed away is not one), names the sessions that logged none, and compares no launch
  with one that logged no exit.
- **v1.3.1-alpha.1** (2026-12-29): battles between two people over WiFi ([LINK.md](LINK.md)). A
  pocket server runs the match with the game's own rules. It is one Python file for a phone or a
  computer, or a folder for a small board that opens its own WiFi (`tools/make_server.py` packs
  both). START has a new entry, LINK: a name from a list, up to three critters, everyone at level
  20 with the same talents (the bosses' own critters stay out), a match against the next person or
  against the server's trainer. The same server hands a page to any phone's browser, so the second
  player needs no PicoCalc. A lost connection picks up where it stopped; 90 seconds of silence lose
  the match. Nothing of a match reaches the save, and there is no text to type. `link.py` is loaded
  only while LINK is open: 14 KB on the 32-bit heap model, given back on closing. New simulator
  scenario: link. No real PicoCalc, phone or board has tried it yet.
- **Next:** playtest 4 on the PicoCalc, the foundation release
  ([PLAYTEST-4-CHECKLIST.md](PLAYTEST-4-CHECKLIST.md)): what only the device can answer about
  v1.3, the memory numbers first. Then the first new areas. (Playtest 3 was the 12-28 run of
  v1.1.2: both bosses beaten in 1 h 22 min, no errors.)
- **v1.4.0-alpha.1** (2026-12-29, "Storm season", chapters 3 and 4 of the expansion plan). 21 new
  maps, five critters, two bosses and ten jobs, all placeholders in text and art. East of Tinroof
  the road forks by how many tries Volta took (`tier.volta`): the long Old Flume for a first try,
  the Pipe Road too for a second, the sheltered Culvert as well after that. The Waterworks holds
  Old Brine, a wild boss whose shell hardens every turn while the tank is full; the valve puzzle
  drains it, and a drained tank can also be settled without a fight. After it storm season begins:
  the sky turns with the steps, low ground floods, the radio warns. The same three-way fork leads
  to Mesa Camp and Radio Mesa, where Operator Quill has stopped the storm warnings. The fight is
  under open sky (lightning stuns the quicker critter), and a packed go-bag talks Quill round.
  Quill's question about the tower is now what ends the story, not Volta's. The go-bag is five
  kept items (canteen, lamp, whistle, radio, med tin) that jobs hand out: three halve what a
  hazard costs, five finish the job. Seven new Field Notes (S.3, S.4 and S.7 for this part:
  [SURVIVAL.md](SURVIVAL.md)). `balance_sim.py --targets` holds the two bosses and all 18 road
  fights to numbers, `tests/test_season.py` plays both chapters and every job on the real maps,
  and four simulator scenes are new: valve, brine, wash, post. On the 32-bit heap model the title
  has 114 KB free and play about 91 KB (largest block 22 KB) with the least heap playtest 3 saw;
  the PicoCalc itself has not run it yet ([PLAYTEST-5-CHECKLIST.md](PLAYTEST-5-CHECKLIST.md)).
  A fresh review of the whole release found no crash, lost save or broken job. Fixed from it, each
  with a test that failed first: Rigger Lux could stop in the only gap to the Relay Room, a storm
  warning was lost when the sky turned on a map edge, Doc's second census message counted as read,
  Tam could be sent home again and again, and two lines gave poor advice in a storm and about
  fouled water.
- **v1.5.0-alpha.1** (2026-12-29, "The underground", chapters 5 to 7 of the expansion plan). 25 new maps (56 in
  all), thirteen critters (34 in all), three bosses, eight jobs and seven Field Notes, all placeholders in text
  and art. East of Mesa Camp lies open desert where the courier's water runs down, then the Caravan Ring and
  its master Sura, who sat two days in the sun on Quill's word; then Glasswater, a town after an
  earthquake, and the mine under it, where Shift Boss Dell swears the props are sound and Foreman Brack is
  pulling them out. Each road forks by the tries the last boss took, as before. Every boss has a rule of the
  ground (blowing sand, aftershocks, a loose roof) and a way round the fight that costs work: a letter and
  a runner brought home, four cracked props counted, three drillers rescued. Brack's question now ends the
  story, and the back of the mine opens onto Moe's Claim and Route 1. Nine critters change form at Lv19 to
  22. The courier post goes on to the Ring and Glasswater. `balance_sim.py --targets` holds the three
  bosses and all 21 road fights to numbers, `tests/test_under.py` pins the rules, `tests/test_mine.py` plays
  the chapters and every job on the real maps, and four simulator scenes are new: pan, gas, dell, grow.
  Portraits after the first sixteen moved to `portraits.txt` on the card, so 18 critters cost no memory. On the
  32-bit heap model the title has 108 KB free and play about 85 KB (largest block 22 KB) with the least heap
  playtest 3 saw; the PicoCalc itself has not run it yet ([PLAYTEST-6-CHECKLIST.md](PLAYTEST-6-CHECKLIST.md)).
- **v1.6.0-alpha.1** (2026-12-30, "Raider country", chapters 8 and 9 of the expansion plan). 21 new maps (77 in
  all), seven critters (41 in all), two bosses, five jobs and six Field Notes, all placeholders in text and art.
  West of Cactus Flats lies the burned country around Lastgreen, where Warden Embry burns whole hamlets to
  starve the next fire, and past the lookout the Scrapyard, whose Quartermaster Rook sends two thirds of
  everything north. Each road forks by the tries the last boss took, as before. New rules: burns, raiders who walk a
  patrol and see only the way they face, smoke that spoils any move that needs aim, and a fight where the enemy
  heals whenever you do. Embry steps down when three houses in Lastgreen are ready to leave; Rook opens the gate to a
  courier her own people speak for, or for 2000 caps. Drifter Sal from Route 1 is in debt there. Rook's question
  now ends the story. `balance_sim.py --targets` holds both bosses and all 19 road fights to numbers,
  `tests/test_raiders.py` plays the chapters, the jobs and every step of the patrols on the real maps, and three
  simulator scenes are new: patrol, ash, tag. On the 32-bit heap model the title has 101 KB free and play 77 to
  87 KB (largest block 19 KB) with the least heap playtest 3 saw; the PicoCalc itself has not run it yet
  ([PLAYTEST-7-CHECKLIST.md](PLAYTEST-7-CHECKLIST.md)).
- **v1.7.0-alpha.1** (2026-12-30, "The fort", chapters 10 and 11 of the expansion plan). 20 new maps (97 in
  all), two critters (43 in all), two bosses, five jobs (30 in all) and four Field Notes, all placeholders in text and art.
  North of the Crusher lies the Rust Road to Marshal Cinder's fort, whose walls were never built and whose stores
  nobody may open. Four lieutenants hold the yard, and two of them go home if the courier's earlier choices give them
  a reason. New rules: two captains who trade places every third turn, and a floor that burns whoever stands on it for
  three. Both bosses can be talked past. Cinder's question has three answers and is now the end of the story, and it
  waits while Dry Wells, burned by the Marshal's last order, is raised again with people from four towns. The
  critters' log entries moved from memory to the card (`dex.txt`). `balance_sim.py --targets` holds both
  bosses and all 23 road fights to numbers, `tests/test_fort.py` plays the chapters and the jobs on the real maps, and
  two simulator scenes are new: pair, ruin. On the 32-bit heap
  model the title has 102 KB free and play 78 to 87 KB (largest block 18 KB) with the least heap playtest 3 saw; the
  PicoCalc itself has not run it yet ([PLAYTEST-8-CHECKLIST.md](PLAYTEST-8-CHECKLIST.md)).
- **v1.8.0-alpha.1** (2026-12-30, "The crater", the last release of the expansion plan). 7 new maps (104 in all), one
  critter (44 in all), one optional boss, two jobs (32 in all) and the last two Field Notes (34 in all), all
  placeholders in text and art. Beating Marshal Cinder opens the south gate of Dry Wells and a road to a crater of
  glass, where the Glass Queen can be fought, snared, or left alone once a picture has been taken from far enough off.
  New rule: the glow, which wears down whatever doesn't glow itself. Two old bounties and a second fight with Mayor
  Volta are there for a strong party. On NEW GAME+ the last courier waits by the gate with the party the last run ended
  with (save key `crew`, optional), and the Stranger hands over four letters. After the ending a terminal says that
  the Field Notes are real, and plays the ending again as the save stands. `balance_sim.py --targets` holds the five
  big fights and all nine road fights to numbers, `tests/test_crater.py` plays it all on the real maps, and two
  simulator scenes are new: queen, shade. On the 32-bit heap model the title has 101 KB free and play 76 to 91 KB
  (largest block 16 KB) with the least heap playtest 3 saw; the PicoCalc itself has not run it yet
  ([PLAYTEST-9-CHECKLIST.md](PLAYTEST-9-CHECKLIST.md)).
- **v1.8.1-alpha.1** (2026-12-29): a CHEATS page for testers, turned on in OPTIONS: chapters, places, critters, levels,
  caps, items, notes, karma, standing, no fights on roads, easy wins and New Game+. A cheated game asks before it
  replaces a save of your own, and the save report says so (counter `cheats`). The page is a file of its own, loaded
  only while it is open (a second exception to the rule against new game files).
- **v1.9.0-alpha.1** (2026-12-30), from the owner's play report. Speech, notes and story have full pages of their own,
  never the small box; every choice says what it could lead to (`talk.hints`); the game saves itself after a clinic, a
  rest, a boss and every five minutes of road (OPTIONS, AUTOSAVE), but never over another run's save, and NEW GAME+ and
  QUIT offer to save. The Grey Coat keeps away on the road and now and then steps into a fight that goes badly: a
  Super Stim for every critter still standing, and nobody asleep or poisoned (never in link battles or the balance
  runs). The game's modules are compiled without line numbers, which gives about 5 KB back. On the 32-bit heap model
  the title has 97 KB free and play 73 to 88 KB (largest block 11 KB) with the least heap playtest 3 saw.
- **v2.0.0-alpha.1** (2026-12-30): the game moves from the Mojave to the Ohio, Kentucky and Indiana tri-state, from
  Peebles in Adams County to Union Terminal in Cincinnati. Same quests, bosses and map layouts; thirty places have new
  names, and old saves load through `data.ALIASES` (the place you wake up at is mapped too). The courier is a tragic
  hero: three calls home, and an ending that is always a fall ([WRITING.md](WRITING.md), "The courier"). Two Field
  Notes changed with the country: tornadoes for dust storms, trail water for desert water.
- **v2.1.0-alpha.1** (2026-12-30): people with their own hours. A day is 400 steps (morning, noon, evening, night, shown
  at the top right outdoors); townsfolk stand elsewhere at another hour, stroll near their spot, turn to a courier they
  like and away from one they don't, and Hauler Hale and Brandt work a road and a town by turns. Dialogue and maps read
  the hour as `hour` ([AUTHORING.md](AUTHORING.md), "People with their own hours"). No new save key: the hour comes from
  the steps already saved.
- **v2.2.0-alpha.1** (2026-12-30): communes ([README](../README.md#communes)): six places to found, build, staff and link
  with supply lines. The page (`commune.py`) is loaded only while it is open, and the days are worked out from the steps
  when it opens, so nothing runs in play. New optional save key `com`; the ending knows the flags `com:linked` and
  `com:strong`.
- **v2.2.1-alpha.1** (2026-12-30): Picoware turns the WiFi off after 30 seconds without a key; LINK now keeps it on
  while it is open (`App.doze`), so waiting for a rival or thinking about a turn no longer costs the match.
- **v2.3.0-alpha.1** (2026-12-31): three save slots. SAVES on the title plays, copies and erases them, SAVE asks where to
  (Enter keeps this run's slot), and a NEW GAME or NEW GAME+ goes to an empty slot, so the finished run stays. With every
  slot taken the game asks which one to replace. The save from before is slot 1. The slots share `save.bak`.
- **v2.3.1-alpha.1** (2026-12-31): `tools/playbot.py`, bots that play many games at once and show them in the browser, and
  the first three bugs they found: a fight that starts without a critter (CHEATS can bring you there) crashed the game,
  names of 19 letters or more ran off the speech page, and a save made where a
  beaten trainer first stood loaded with both on one tile while the creek was up. A click on a game opens that bot's stats, with one heat map
  of all places stitched together (time, fights, losses). File, Save and Close keep a run's numbers for later.
- **v2.4.0-alpha.1** (2026-12-31): drifters ([README](../README.md#drifters)) and gambling ([README](../README.md#gambling)).
  `drifter.py` and `gamble.py` are loaded only while they are needed. No new save key: the drifter on your trail and the
  bets are counters in `n`. On the heap model the two cost normal play 1 KB; a drifter takes 7 KB while one is about.
- **v2.5.0-alpha.1** (2027-01-01), from what the bots' runs showed: a box at the Courier Office that a blackout can't touch
  (counter `bank`, page in `gamble.py`), word of what level a boss takes (`level` under a boss in `maps.txt`), weak wild
  ones that keep away from a strong lead, and seven puzzle maps (111 maps in all) behind the least visited places, with
  seven jobs (39 in all). New tiles: gate, lever, ice; any wall can hide a door ([AUTHORING.md](AUTHORING.md), "Puzzles
  and hidden doors"). `map_check.py` solves each puzzle, `tests/test_puzzles.py` plays the solutions in the game. The
  levels come from simulated fights: a mixed party of four without items wins about six in ten.
- **v2.5.1-alpha.1** (2027-01-01), found by the bots on the first morning: a save made while standing in an open gate woke
  up at the clinic. It loads in the gate now (`standable` in `world.py`).
- **v2.5.2-alpha.1** (2027-01-01), from the log of 7,791 bot runs: the first critter of a NEW GAME+ starts as many levels
  up as the road does. At level 5 it won 57% of its fights in the first game, 36% in the second and 3 to 4% from the
  fourth on, and four playthroughs never got past Route 41.
- **v3.0.0-alpha.1** (2027-01-01), the first part of 40 more hours: each of the first five NEW GAME+ runs begins
  somewhere else, with an act of its own before Peebles (17 maps, 34 conversations, five bosses), and from the sixth on the
  player picks one. What critters learn moved from memory to the card (`learn.txt`), which freed the room for it. The
  rest comes in seven acts of about five hours each: The Ferry; Three Short, One Long; Powder; The South Bank; The
  Hollers; Below; The Last Circuit.
- **v3.1.0-alpha.1** (2027-01-01), Act 1, The Ferry: a path out of the top of Queen's Hollow, a boat, and Hamilton on
  its rooftops. 19 maps, 34 fighters, three bosses (Jute, Calder, Enoch), four bridges raised one by one, eight jobs, a
  seventh commune. Opens after Marshal Cinder. The books on the card (maps, talk, portraits) take three bytes a block in
  memory instead of five, and are looked through at the start.
- **v3.2.0-alpha.1** (2027-01-01), contracts ([README](../README.md#contracts)): one more line at every Courier Office
  terminal. They live in `drifter.py`, which is loaded for the board and on the map a contract leads to, and is out of
  memory again in the fight. `contract.txt` holds 42 places and 28 cards. No new save key: a flag `mark:<map>` and the
  counters `mark:seed`, `mark:pay`, `mark:done`, `mark:free` and `mark:won`.
- **v3.3.0-alpha.1** (2027-01-01), Act 2, Three Short, One Long: through the east gate along the wire to Liberty and its
  telephone exchange, the Quiet, the masts at Bethany and whoever sends the light. 23 maps, 46 fighters, three bosses
  (Hush, Bartram, Ione), nine jobs, a yard of levers, an eighth commune. Opens with the end of Act 1.
  **Late saves load again.** On the heap model a save with 250 to 400 flags or more no longer loaded (since 2.3.0 at the
  latest): the names were strings of their own, and the file was read and written in one piece. `world.Flags` keeps the
  names in 32 strings, and `savefile` reads and writes about 1 KB at a time. The file's format is the same.
  **Memory in one piece.** Garbage is collected after every 32 KB (`_often()` in `apps/Dustbound.py`; Picoware's own
  setting comes back when the game closes). On the heap model the largest free block in play is 17.5 KB instead of 3.5.
- **v3.4.0-alpha.1** (2027-01-01), Act 3, Powder: past the back gate of the Dairy Barn to Foster on the Little Miami, the
  train that never stops, the powder works at Kings Mills, the shot tower, and what was in the parcels. 28 maps, 44
  fighters, three bosses (Maxine, Ambrose, Crane), nine jobs, a floor of black lead to slide over, a room of levers, a
  hidden magazine, a hilltop where nobody fights, a ninth commune, and a way home that opens from the far side at Shard
  Ridge. It ends in a fall: the courier takes the Sender's chair. In the bots, a drifter in a narrow place is waited
  out instead of ending the round.
- **v3.5.0-alpha.1** (2027-01-01), Act 4, The South Bank: the bluff road out of Peebles, the light on the hill at
  Ripley, over the river in Della's canoe to Maysville, the unfinished bridge, the auction of debts, the barns and Old
  Washington. 27 maps, 38 fighters, three bosses (Cornelius, the Dabney Sisters, Prewitt), nine jobs, an ice house
  behind a cedar, a house of eight gates, a tenth commune, and a bridge that opens a way back to Ohio. It ends in a
  fall: the courier signs for everybody's debt. What signs and plates say about Ripley, Maysville and Washington is
  true (NPS, Ohio History Connection).
- **v3.6.0-alpha.1** (2027-01-02), Act 5, The Hollers: past the Ridge Gate to Laurel Fork and its three deeds, the
  company town of Black Gap, three shifts in Number Four, the tent colony, the ridge and the Big House. 31 maps, 43
  fighters, three bosses (Garrick, Strake, Lockwood), nine jobs, a tipple of levers, a wash plant behind a slate heap,
  an eleventh commune. The history is real and stands on plates, a lease, a calendar sheet and four torn-out school
  book pages: the broad form deed, scrip, Matewan, Harlan, Blair Mountain, Knott County. The people and the towns are
  made up. It ends in a fall: the strike is won, and twenty-three go back in for their tools.
  Sources: [broad form deed](https://en.wikipedia.org/wiki/Broad_form_deed),
  [John C. C. Mayo](https://nkytribune.com/?p=395918), [strip mining in Knott County](https://facingsouth.org/paradise-lost),
  [scrip at Stearns](https://nps.gov/biso/learn/historyculture/scrip.htm),
  [Harlan County](https://en.wikipedia.org/wiki/Harlan_County_War),
  [Matewan](https://www.nps.gov/articles/000/matewan-massacre.htm),
  [Blair Mountain](https://origins.osu.edu/index.php/read/battle-blair-mountain),
  [mine guards and leases](https://omekas.lib.wvu.edu/home/s/life-in-company-towns/page/legal-control),
  [Black miners in the camps](https://www.nps.gov/neri/planyourvisit/african-american-life-in-a-coal-camp-nuttallburg.htm),
  [who owns the land](https://facingsouth.org/1982/01/who-owns-appalachia).
- **v3.7.0-alpha.1** (2027-01-02), Act 6, Below: through Number Nine after the twenty-three, under the river, to
  Liberty Street, where people have waited since the war for the eight o'clock. 23 maps, 34 fighters, three bosses
  (Ozias, Clementine, Tobit), nine jobs, slick galleries, a signal room of levers, a twelfth commune, and a way out
  to the Rust Road. It tells who Courier No. 7 was. It ends in a fall: the courier holds the river door for three
  hundred and six people. The tunnel is Cincinnati's real unfinished subway; what the plate on its wall says is true
  ([Cincinnati Subway](https://en.wikipedia.org/wiki/Cincinnati_Subway)). The people in it are made up.
- **v3.8.0-alpha.1** (2027-01-02), Act 7, The Last Circuit: the courier is thought dead, and every champion of the game
  and of the acts fights once more, for a cup in the courier's name. The courier goes through it as Nobody. 20 maps, 32
  fighters (three bosses: Cinder, Vex and whoever wears the courier's coat), eight jobs, a hall of mirrors, an ice
  rink, Serpent Mound, and nine miles to supper with Doc. It leads into the game's ending, which has a slide for the
  acts now; the fall stays as it was, and the letter in it is the one Doc puts in the bag here. What the plate at
  Serpent Mound says is true ([Serpent Mound](https://en.wikipedia.org/wiki/Serpent_Mound),
  [Ohio History Connection](https://www.ohiohistory.org/visit/browse-historical-sites/serpent-mound/)).
- **v3.8.1-alpha.1** (2027-01-02): the courier never dies, the world only believes it. The last part of the ending is new:
  a coat in the snow, a funeral with a light box, and the courier asleep in a barn four miles off. It says why there is
  a NEW GAME+ and why nobody in it knows the courier; from the second run on a stone stands at Peebles' south gate
  ([WRITING.md](WRITING.md), "The courier").
- **v3.8.2-alpha.1** (2027-01-02): the game starts quickly again. On the PicoCalc 3.8.1 took 42 s to its title (2.2: 5 s),
  because it read all the maps, dialogue and portraits, 900 KB at 41 ms a KB, to note where each block starts. That list
  now comes with the game, as `apps/dbound/index.txt`; `python3 tools/make_index.py` writes it after every edit.
