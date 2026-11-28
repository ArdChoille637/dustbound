# Playtest 1: the first full run on the PicoCalc

Played on 2026-11-27/28 with v1.0.1. The evidence is the save file the game wrote
(`picoware/dustbound/save.json`, kept in this repo as `tests/fixtures/save-playtest1.json`) and
`options.json`. Everything below can be reproduced:

```bash
python3 tools/evaluate_save.py tests/fixtures/save-playtest1.json
python3 tools/balance_sim.py -n 1500          # also: --starters, --curve 6 16, --pacing
```

## Verdict

**The save is valid and the run reached the ending.** The game's own loader accepts it, saving it
again gives the identical file, and every check passes: each critter's experience against its level,
DVs, moves, AP, HP and status, plus the bag, flags and position. All three trainers are beaten,
including Boss Vex.

The run also shows that the v1.0.1 memory fix held for the whole campaign. v1.0 crashed at the first battle.

## What the save contains

| | |
|---|---|
| Where | Cactus Flats (5,3), facing up, 2,352 steps, 10 caps |
| Story | Drifter Sal, Prospector Moe and Boss Vex beaten. Ending reached |
| Dex | 6 of 10 caught, 8 of 10 seen |
| Party (saved order) | Yipper Lv6, Flyblow Lv6, Glowrat Lv6, Scorpling Lv7, **Tinker Lv10** (the starter), Hornback Lv7 |
| Health | Everyone at full HP and AP. AP only refills at the Doc's clinic, so you healed there after the last fight and walked back north |
| Bag | Snare ×6, Antidote ×1, Stim ×0, Super Stim ×0 |
| Items found | All four hidden items, so every corner of both maps was explored |
| Options | Music on, SFX on, volume 60 (the default is 70), brightness 100 |

## What the numbers say

The balance numbers come from `tools/balance_sim.py`. It plays the real battle engine with a simple
player that always uses the best damaging move, never uses items and never switches on purpose.
A careful human does better, so treat the win rates as a floor.

### 1. The boss is easy with the right starter and nearly impossible with the others

Boss Vex fields Rattler Lv9, Hornback Lv10 and Clawmaw Lv11. Win rate of your saved party,
1,500 trials each:

| Your side | Win rate |
|---|---|
| Whole party, strongest first | 96% |
| Whole party, saved order (Yipper leads) | 96% |
| Tinker Lv10 alone | 90% |
| **Same party, but Gilla Lv10 instead of Tinker** | **6%** |
| **Same party, but Burrowl Lv10 instead of Tinker** | **12%** |

One critter on its own against the boss, by level (600 trials each):

| Level | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---|---|---|---|---|---|---|---|---|
| Tinker | 22% | 36% | 76% | 89% | 94% | 98% | 100% | 100% | 99% |
| Gilla | 0% | 0% | 0% | 0% | 8% | 34% | 57% | 93% | 97% |
| Burrowl | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 1% | 2% |

**Why.** The boss's team is close to a perfect counter-team for Tinker (TECH type):
- VENOM moves do nothing to TECH, and Rattler only knows VENOM moves.
- Clawmaw's moves are FERAL and SCALE, and TECH resists both.
- Hornback Lv10 only knows Sandkick and Dust Cloud. Rockfall comes at Lv12, so it barely hurts anything.
- Tinker's Laser hits Hornback (GRIT) and Clawmaw (SCALE) for double damage.
- The only type that beats TECH is RAD, and the boss has none.

No other starter has anything like this edge. Which starter you pick decides whether the final boss is a
cakewalk or a wall, and the game doesn't tell you.

### 2. The boss is a level check, and the level is reached by grinding

A Lv8 Tinker wins 22%, a Lv10 Tinker 76%. The step is steep, so the level you arrive at matters a lot.
Getting a Lv5 starter to Lv10 needs 875 EXP:
- Route 1 gives about 26 EXP per fight, so that is about 34 fights (about 335 steps through scrub).
- Cactus Flats gives about 56 EXP per fight, about 16 fights. It has only 8 scrub tiles, so you pace
  back and forth on one strip.

Your 2,352 steps match this. You arrived at the boss with the starter at Lv10, as the data intends.

### 3. One critter does everything

Tinker holds 44% of the party's EXP and is Lv10. The other five are Lv6-7 and got there mostly
by being caught at that level. Helpers add only about 6 points to the win rate (90% → 96%). Nothing in the
game rewards training the rest of the team.

### 4. The dex can't be completed

Gilla and Burrowl only exist as starters, and Clawmaw only as the boss's critter. Whichever starter
you pick, the other two can never be obtained. The best possible dex is 7 of 10, and you have 6.
Rattler is the one still catchable: 5% on Route 1, 25% on Cactus Flats.

### 5. A seventh critter disappears

When the party is full, `add_caught` sends the critter to storage. There is **no menu for storage**
(the start menu has CRITTERS, BAG, DEX, SAVE, OPTIONS, QUIT). The dex counts it, but you can never
see, swap or use it. Your party is exactly 6 with an empty box and 6 Snares in the bag, so you may
have avoided catching more for this reason.

### 6. Money flows one way

You start with 500 caps. Trainer prizes are reward × the foe's last critter's level:
Sal 100, Moe 125, Vex **660**. Wild fights pay nothing, and nothing can be sold. Three quarters of
all prize money (660 of 885) comes from the very last fight. Your 10 caps and 6 Snares fit spending
the boss's prize on Snares (an inference, not something the save proves).

### 7. The trainers are weak

- Trainer teams use only what their species learns by level, with no custom moves.
  That is why Rattler and Hornback in the boss fight are harmless.
- Enemy moves are picked at random, including useless status moves.
- Sal and Moe lose almost every time, even to one Lv10 critter (100% and 99.7%).

### 8. We fly blind on the device

In normal mode Picoware logs to the console only and writes `log.txt` just in debug mode.
The `log.txt` and `log_old.txt` on your card are byte-identical and hold only older output (a Game Boy
emulator and a firmware flash). The v1.0 crash left no trace on the card.
The memory error is known only because you reported it. The save has no play time, battle counts,
blackout count or game version, so a run can't be reconstructed from it.

### 9. Smaller signals

- You turned the volume down from 70 to 60. The default mix may be a little loud.
- The files on the card are dated 2021, so the real-time clock was probably never set. The HUD clock
  only shows once it is.
- Code size for reference: about 3,100 lines of game code. Importing it takes about 147 KB on
  desktop MicroPython (64-bit; data tables 25 KB). The PicoCalc build should be smaller but this has
  not been measured there. See [HARDWARE.md](HARDWARE.md) for the memory budget.

## What the save can't tell us

How long the run took, whether anything crashed or glitched after the first battle, how the controls
felt, and what you wanted to do but couldn't. A few lines from you on these would sharpen the plan.

## Next

[ROADMAP.md](ROADMAP.md) turns these findings into a plan.
