# Playtest 2: v1.1.0 on the PicoCalc

Played on 2026-11-28 with v1.1.0. This was the first version with the black-box log, so it is the
first run with the device's own record of what happened. The evidence is kept in this repo as
`tests/fixtures/playtest2/`, a copy of the card's `picoware/dustbound/` folder as it came back
(save, backup save, log, options). The whole report can be reproduced:

```bash
python3 tools/evaluate_save.py tests/fixtures/playtest2/save.json
```

## Verdict

**v1.1.0 works on the device, with room to spare.**
- Both sessions ended with a clean exit. There were no errors at all, not even a recovered redraw.
- The storage terminal, the backup save and the log all did their jobs.
- The lowest free memory in the whole run was 62.8 KB. The largest free block never fell below
  22.7 KB.
- So the `.mpy` switch isn't needed yet. The numbers are in [HARDWARE.md](HARDWARE.md#memory).

## What happened

| | |
|---|---|
| Session 1 | CONTINUE on the playtest-1 save (a v1 file), a walk to the clinic, a save, exit. 38 seconds. The log shows `loaded save.json`, then `saved`: the file was written again in the v2 format |
| Session 2 | NEW GAME with **Gilla**. 27 minutes, every map, 15 battles: 11 wild, 4 trainer |
| Trainers | Sal and Moe beaten. **Vex won both fights** |
| Wild | 6 catches, 3 run-aways, 2 wins |
| Dex | 7 of 10: every species that lives in the wild, done by minute 10 |
| Box | The 7th catch (Rattler) went to the box. At the clinic terminal Rattler came out and Glowrat went in |
| Healing | 9 heals from Doc, 2 blackouts, 3 Stims, 1 Super Stim |
| Money | 725 caps came in (500 to start, 225 in prizes). Each blackout took half. 16 left |
| Saves | 2 in the new game. `save.bak` holds the one before the last, as designed |

The new game's second save rotated the playtest-1 save out of `save.bak`. It is kept as
`tests/fixtures/save-playtest1.json`, and in the Mac's SD backups.

## What it confirms

### 1. The starter still decides the boss
Vex beat this party twice. Gilla led a Lv4-7 team against Vex's Lv9 Rattler. Playtest 1 predicted
this: with Gilla in Tinker's place, the same party at the same level wins 6% of the time instead of
96%.
- 1.3 (starter and boss rebalance) is the fix.
- It should come after 1.2, because smarter trainers make Vex harder.

### 2. Wild battles stop being worth it
You ran from 3 of the 11 wild battles, each a species you already had. A wild win pays experience
only. 1.4 gives wild fights small caps.

### 3. Money still drains
Trainer prizes are the only income, and blackouts halve the purse (1.4).

### 4. The dex runs out early
Every wild species was caught after about 10 minutes, with Rattler at 617 s. The other three can't
be caught in this playthrough: the two starters you didn't pick, and Clawmaw (1.5, decision D2).

### 5. A gap in the log
A lost battle moves you to the clinic without a `map Clinic` line, because `World.blackout` loads the
map directly. The `battle end lose` line still tells the story. The fix is one line in the next
build.

## Smaller signals

- One wild battle near the end (Scorpling Lv4) took 7 minutes. Since the last heal the party had
  used only about 5 moves' worth of AP, so it was most likely a pause rather than a slog.
- Session 1 began 5 minutes after power-on, so other apps ran first. The title still had the same
  101 KB free and a slightly bigger largest block (59.6 KB against 56.2 KB after a fresh restart).
  Running other apps first did no harm here.
- `options.json` is unchanged since playtest 1: volume 60, music and sound on.

## Next

Phase 1 continues with 1.2 to 1.6 ([ROADMAP.md](ROADMAP.md)).
