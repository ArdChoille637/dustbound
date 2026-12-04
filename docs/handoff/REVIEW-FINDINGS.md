# Review findings (2026-12-04, main at e7c0ae0)

43 findings from four reviewers. Two skeptics then tried to refute each one: 33 were confirmed and 10 were confirmed in part (real, but overstated; the corrected severity is shown). None was refuted.
IDs are `area:id`, and [HANDOFF.md](HANDOFF.md) refers to them. Line numbers are for e7c0ae0 and will drift as fixes land.

## Hardware

### hardware:HW-1: Battery is only re-read after 30 s without input, so the HUD goes stale and the low-battery autosave can be missed

- **Severity:** high → medium. **Verdict:** partly.
- **Where:** apps/dbound/app.py:96-100, 234-249 (only other read is __init__, line 79)
- **Evidence:** tick() sets self.t_idle = now on every mapped key press (app.py:100). idle() calls read_battery() only when mode == 'world', the queue/page/anim are empty, and ticks_diff(now, t_idle) > 30000 (app.py:240-243). The only other read_battery() call is in __init__ (line 79). A player who presses a key more often than every 30 s, or who is in a battle or menu, never refreshes self.batt: the HUD shows the launch-time percentage and the `0 < batt <= LOW_BATT` autosave at line 244 never runs. The STM32 refreshes REG_BAT every 20 s (PC/Code/picocalc_keyboard/picocalc_keyboard.ino:310-322) and calls PMU.shutdown() once the gauge reads 0 % on 4 consecutive 20 s polls (battery.ino:46-56), so the unit can power off mid-play with no autosave. README.md:82 and HARDWARE.md:12 promise the autosave at 6 %.
- **Fix:** Give the battery its own timer (e.g. self.t_batt) that key presses do not reset. Read every 30-60 s from tick() in any mode; the read is one 3-byte I2C transaction and the firmware only updates every 20 s. Keep the autosave where it is safe (world mode, no queue/anim), but latch a 'low battery pending' flag when the threshold is crossed elsewhere and save on the next safe overworld frame. Add a host test with a fake vm.battery that drops to 5 % while keys are pressed every second, asserting a save happens.
- **Skeptic:** Traced in apps/dbound/app.py: read_battery() is called only at __init__ (line 79) and in idle() (line 243), which needs mode=='world', empty queue/page/anim and 30 s since t_idle; t_idle is reset on every mapped key (line 100). Firmware side confirmed in the PicoCalc clone: REG_BAT refreshed every 20 s (picocalc_keyboard.ino ~310-322) and PMU.shutdown() at 0% on 4 consecutive polls (battery.ino low_bat). So the stale HUD and missed 6% autosave are real. Overstated as 'high': the loss is bounded to progress since the last manual save and only when the player never pauses 30 s in the overworld. Same defect as runtime:R4; merge them.

### hardware:HW-2: SCREEN brightness: Picoware's 0-100 value goes raw into a 0-255 register quantised to steps of 16, so the four levels are uneven and can collapse

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** apps/dbound/app.py:251-259; apps/dbound/menus.py:10, 544-545; docs/HARDWARE.md:11
- **Evidence:** On PicoCalc, LCD_MP_SET_BRIGHTNESS is sb_write_lcd_backlight (PW/lcd/lcd_config.h:29) and lcd_mp_set_brightness passes the uint8 through unscaled (PW/lcd/lcd_mp.c:1429-1443) into REG_BKL. The STM32 then does val=(val/16)*16, clamps to 16..240, and analogWrite(PA8, val) at 10 kHz on an 8-bit scale (PC/Code/picocalc_keyboard/backlight.ino:20-31; conf_app.h LCD_BACKLIGHT_STEP 16). With system brightness 100, Dustbound's 100/80/60/40 write 100/80/60/40, which become 96/80/48/32: 100 %, 83 %, 50 %, 33 % of the system level. With system brightness 50 the writes 50/40/30/20 become 48/32/16/16, so two options are identical. At system brightness 10-30 every option except 100 % gives the minimum of 16. Picoware's '100' is only 96/255 duty, about 38 %; the top of the range (240) is unreachable through vm.draw.set_brightness. HARDWARE.md:11 documents the API as 0-100 % without this.
- **Fix:** In Dustbound: compute levels in register units and snap to multiples of 16 so each option is distinct. Read the live value once with picoware_southbridge.read_lcd_backlight() inside try/except, then offer base, 3/4, 1/2, 1/4 each rounded to a multiple of 16 with a floor of 16, de-duplicating equal steps. Label by step rather than by a percentage that is not true. Correct HARDWARE.md:11 to state the raw-register and step-16 behaviour. Optional upstream Picoware PR: scale 0-100 to 16-240 in the PicoCalc set_brightness path. If that lands, Dustbound's math must not double-scale, so key it off the value read back from the register.

### hardware:HW-3: Stale claim: keyboard backlight (and other southbridge functions) are reachable from Python today

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** docs/HARDWARE.md:146; docs/ROADMAP.md:114 (item 4.2)
- **Evidence:** HARDWARE.md:146 says of the keyboard backlight that 'Picoware exposes no Python call for it', and ROADMAP 4.2 waits 'once Picoware exposes Python calls'. PW/PicoCalc/picoware_keyboard/picoware_southbridge.c:128-153 registers module picoware_southbridge with read_keyboard_backlight, write_keyboard_backlight, read_lcd_backlight, write_lcd_backlight, read_battery, get_battery_percentage, is_battery_charging, is_power_off_supported, write_power_off_delay, reset and read_keyboard_state. It is built in by PicoCalc/picoware_keyboard/micropython.cmake, and the file was added 2025-11-16 (git log). Firmware semantics for REG_BK2 (backlight.ino:34-46): the value is snapped to a multiple of 32; below 32 means off; above 240 also means off. Valid levels are therefore 0, 32, 64, ... 224, and writing 255 turns it off.
- **Fix:** Update HARDWARE.md and ROADMAP 4.2 to say the call exists. If implemented, do `from picoware_southbridge import read_keyboard_backlight, write_keyboard_backlight` inside try/except, because the firmware on the user's card may be older and the desktop simulator has no such module. Use only 0 or multiples of 32 up to 224. Read the current value at start and restore it in App.stop(). Candidate uses: an Options toggle, or a brief pulse on encounter or level-up. Keep it off by default because it costs battery.

### hardware:HW-4: Music bass lines (82-147 Hz) sit below the speaker amps' input high-pass (about 226 Hz)

- **Severity:** medium → low. **Verdict:** partly.
- **Where:** tools/make_audio.py:111, 130, 145, 152-155
- **Evidence:** Schematic AUDIO block: each AW8010 speaker amp input is fed through 15 nF in series with 47 K (C507/R511 and C510/R513). From those external parts alone that is a first-order high-pass at 1/(2*pi*47k*15n), about 226 Hz; any internal amp input resistance would lower the corner, and I did not check the AW8010 datasheet. TOWN_BASS, ROUTE_BASS and BATTLE_BASS use E2 to D3 (82-147 Hz). Town and route bass are triangle waves at vol 0.45 (lines 152-153), whose harmonics fall off as 1/n^2. First-order attenuation at 82 Hz is about -9 dB and at 131 Hz about -6 dB, before the small speakers' own roll-off. The headphone path is not affected: it leaves before the amps through the 47 uF coupling caps.
- **Fix:** In make_audio.py, raise the bass voices one octave (C3-C4 region and up), or switch town/route bass to a pulse or square wave (as battle already uses) so harmonics above 226 Hz carry the line. Regenerate the WAVs and sndinfo.py; loop lengths are unchanged if tempo and beats are unchanged. Confirm by ear on the device speakers and on headphones. Record the 226 Hz corner in HARDWARE.md.
- **Skeptic:** Schematic values confirmed by reading the AUDIO sheet image: C507/C510 15nF in series with R511/R513 47K into AW8010 INN, giving 1/(2*pi*47k*15n) = 226 Hz (upper bound; internal amp input resistance would lower it). make_audio.py:111,130,145 bass lines are E2-E3 and 152-153 use 'tri' at 0.45 for town/route. The headphone path does branch before the amps via SW501/J501. So the electrical claim holds. Severity is overstated: it is a first-order roll-off, the audible effect was not measured or heard on the device, and the tiny speakers would not reproduce 82-147 Hz fundamentals regardless. The fix (octave up or pulse wave) is cheap and reasonable but needs an on-device listening check.

### hardware:HW-5: Battle effects over battle music exceed full scale in Picoware's saturating mixer

- **Severity:** medium → low. **Verdict:** partly.
- **Where:** tools/make_audio.py:99, 155, 186-189; apps/dbound/wav/*.wav
- **Evidence:** Picoware's RP2 WAV mixer sums streams with a saturating add before volume is applied (PW/audio/audio.c:1611-1615; volume is applied later in audio_push_samples, 1942-1944). Measured peaks in the shipped 8-bit files (deviation from 128, full scale 127): battle.wav 68, hit.wav 102, crit.wav 82, super.wav 128 (already at the rail on its own), town.wav 93, route.wav 90. Battle music plus hit is 170, plus crit 150, plus super 196, all above 127. Those effects hard-clip whenever they overlap music, and lowering VOLUME does not help because clipping happens before the volume scale.
- **Fix:** Budget headroom in make_audio.py so that music peak plus the loudest effect peak is at most 127: for example, normalise music to a peak of about 56 and effects to about 70, and clamp super below the rail. Compensate by raising the default volume (snd.py:23 and the 'vol' default at app.py:297); existing options.json files keep their saved value. Add a check to make_audio.py that asserts max(music peak) + max(effect peak) <= 127.
- **Skeptic:** Peaks re-measured from the shipped WAVs: battle 68, hit 102, crit 82, super 128, town 93, route 90 (deviation from 128). Picoware's SD/RP2 path converts 8-bit to int16 and saturating-adds streams (audio.c:1573-1615); master volume is applied later (audio.c:1942-1943). So sums above full scale do clip before volume. Overstated: clipping happens only on samples where peaks coincide with the same sign, not 'whenever they overlap', and the affected effects are short noise bursts where clipping is barely audible. super.wav touching the rail by itself (128 -> byte 0) is real. Worth a headroom assert in make_audio.py, but low priority.

### hardware:HW-6: HARDWARE.md battery row is wrong about sampling; charging flag and 'no battery' value are ignored

- **Severity:** low. **Verdict:** confirmed.
- **Where:** docs/HARDWARE.md:12; apps/dbound/app.py:214-219, 244; apps/dbound/scene.py:108-114
- **Evidence:** HARDWARE.md:12 says of vm.battery.percentage that 'Picoware resamples every 5 min'. On PicoCalc, Battery.percentage calls picoware_southbridge.get_battery_percentage() on every access, a live I2C read masked with 0x7F (PW/picoware/system/battery.py:138-140; picoware_southbridge.c:60-65). The 5-minute timer only calls Battery.sample(), which feeds voltage and time_remaining, and voltage is a constant 4200 on PicoCalc (battery.py:196), so time_remaining is always 0. The real refresh period is the STM32's 20 s (picocalc_keyboard.ino:310). Bit 7 of REG_BAT is the charging flag (ino:317-319) and the register is 0 when no battery is connected (ino:314-315, 394). Picoware already masks bit 7, so the percentage itself is correct. But Dustbound draws '0%' with an empty icon when running on USB with no cells or after an I2C read failure (scene.py:108-114 draws whenever batt is not None), and it shows the 'Battery low!' autosave message even while charging.
- **Fix:** Correct the HARDWARE.md row to: live read per call; STM32 refreshes every 20 s; bit 7 is charging (masked by Picoware); 0 means no battery or a failed read. In read_battery(), treat 0 as None so the gauge is hidden. Optionally read picoware_southbridge.is_battery_charging() in try/except to draw a charge mark and skip the low-battery message while charging.

### hardware:HW-7: Exit restores the Settings brightness, not the level the backlight actually had

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/app.py:254-257, 261-267
- **Evidence:** sys_bright is taken from Settings(...).screen_brightness (app.py:256) and written back in stop() (app.py:265). The STM32 also changes REG_BKL itself from keyboard hotkeys handled entirely in firmware (PC/Code/picocalc_keyboard/keyboard.ino:172-177 call lcd_backlight_update(+/-16)), so the live level can differ from the saved setting. On exit, Dustbound overwrites a level the user set by hotkey; in-game SCREEN steps likewise ignore it.
- **Fix:** When SCREEN is first changed, capture the live level with picoware_southbridge.read_lcd_backlight() (try/except, falling back to the Settings value) and restore that exact register value on exit. This combines naturally with the HW-2 fix.

### hardware:HW-8: Unused but reachable: power-off register; firmware cut-off behaviour is undocumented

- **Severity:** low. **Verdict:** confirmed.
- **Where:** docs/HARDWARE.md (no power section); apps/dbound/app.py:38
- **Evidence:** REG_ID_OFF 0x0E: a read returns 1; a write stores a delay with a minimum of 6 s, and the main loop then waits and calls PMU.shutdown() (picocalc_keyboard.ino:186-195, 303-307). Picoware exposes is_power_off_supported() and write_power_off_delay() (picoware_southbridge.c:108-121) and uses them in System.shutdown_device (PW/picoware/system/system.py:235-242). Firmware low-battery behaviour: at or below 20 % the charge LED is on; at or below 1 % it blinks at 4 Hz; 0 % on 4 consecutive 20 s polls triggers PMU.shutdown() (battery.ino:46-64; LOW_BAT_VAL 20 in conf_app.h). The system power-down voltage is 2.8 V (ino:552). The level-1/level-2 gauge IRQ handlers exist but those IRQs are not in the enableIRQ list (ino:564-574). Dustbound's LOW_BATT = 6 therefore leaves real margin; firmware comments put 5 % at about 3.5 V.
- **Fix:** Document the cut-off behaviour in HARDWARE.md next to the 6 % rule. Optional small feature: a 'Save & power off' menu entry that saves, calls App.stop(), then write_power_off_delay(0) guarded by is_power_off_supported() in try/except. The firmware enforces at least 6 s, which is ample for the SD write to finish.

## Rules engine

### engine:R1: 1.3 targets fail on main and the untracked test_balance.py breaks tools/check.sh

- **Severity:** high. **Verdict:** confirmed.
- **Where:** tests/test_balance.py:11-13; tools/check.sh:6-10; apps/dbound/data.py:246-250; docs/ROADMAP.md (row 1.4)
- **Evidence:** `python3 tests/test_balance.py` on main raises AssertionError with 8 misses: party Gilla 0%, Burrowl 0%, Tinker 18% (target 60-75%); solo spread Lv11 25, Lv12 36, Lv13 71, Lv14 83 points (target <= 15); Burrowl vs Moe 40% (target >= 70%). check.sh runs `for t in tests/test_*.py` under `set -e`, so by reading it the gate stops at test_balance.py (I did not run check.sh itself). The file is untracked (`git status`: `?? tests/test_balance.py`), yet ROADMAP row 1.4 (done in v1.1.1) says 'tests/test_balance.py holds the targets'. test_economy_targets in the same file passes; only test_starter_and_boss_targets fails.
- **Fix:** Land a 1.3 data change (see notes; recommended: proposal 4 rebased onto main) and commit tests/test_balance.py in the same commit, so check.sh is green and the 1.4 claim in the roadmap becomes true. Do not commit the test alone: it would leave the gate red.

### engine:R2: Proposal branches are based on cf78813, not main; taking their Vex block reverts 1.4 and 1.5 data

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** branches worktree-wf_6d99a677-2b6-1, -2, -4 (merge-base cf78813); apps/dbound/data.py:246-253
- **Evidence:** `git merge-base main worktree-wf_6d99a677-2b6-1` is cf78813 ('1.2: trainers that fight'). All three diffs carry `"reward": 60` and the short `"after": ["...Take the road.", "Flats are yours."]` in the Vex hunk. Main has `"reward": 25` (1.4 economy) and the longer 'My Clawmaw slipped its chain' after-text (1.5). `git merge-file` reports a conflict in that hunk for all three. Proposal 2 also deletes `"heals"`.
- **Fix:** Do not merge or cherry-pick blindly. Re-apply the chosen proposal's species and team edits by hand onto main's data.py, keeping `"reward": 25` and main's after-text. My scratch copies did exactly that (branch side with reward forced to 25) and the 1.4 economy targets still pass. With Clawmaw at Lv9 the Vex prize becomes 25 x 9 = 225 caps instead of 275, about 22% of income.

### engine:R3: High-crit moves are a guaranteed crit for any species with base AGI >= 64, and neither the trainer AI nor the simulator's player counts crits

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** apps/dbound/battle.py:404-408 (crit_roll), 123-144 (estimate); tools/balance_sim.py:54-70 (expected_damage)
- **Evidence:** crit_roll computes `b = base AGI // 2` and for high-crit moves `b = min(255, b * 8)`, so base AGI >= 64 gives 255/256. Measured per species: Burrowl 255/256, Yipper 255/256, Clawmaw 255/256, Glowrat 240, Rattler 224, Gilla 160. Rend is the only high_crit move (data.py:31) and Clawmaw learns it at Lv1 (data.py:82). A crit doubles level and ignores stat stages (battle.py:416-420), so Snarl and Hide Up do nothing against it. estimate() says 'before the random spread and crits' and expected_damage() has no crit term, so both undervalue Rend. Ablation on proposal 4: restoring Clawmaw's AGI from 48 to 70 drops the party win rate from 68-71% to 27-34%.
- **Fix:** Keep the Gen-1 formula (changing it re-rolls every balance number) but treat base AGI 64 as a design threshold: document it next to SPECIES and MOVES in data.py and add a test_battle case pinning the Rend crit chance per species. Optionally add an expected-crit term to both estimate() and expected_damage() so AI and simulator rank Rend correctly; if you do, re-run `tools/balance_sim.py --targets` before and after.

### engine:R4: A Struggle double KO is scored as a win with no critter standing, and the next battle starts with a fainted lead

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/battle.py:395-398, 495-530 (check_faints), 26-34 (Side.__init__); apps/dbound/world.py:111, 147, 334-335
- **Evidence:** Reproduced on main's engine: Yipper with all AP at 0 and 1 HP vs Glowrat at 1 HP, `fight(0)` gives result 'win', player hp 0, caps_won 15 (125 against a trainer's last critter). check_faints handles the enemy first and sets result='win'; the player branch then skips 'lose' because of `if self.result != "win"`. Afterwards the party is all fainted. world.py:111 rolls encounters on `self.party` only and spotted() checks `not self.party`; `lead_alive()` (world.py:334) is never called anywhere in apps/. The next Battle has `b.p.mon.fainted == True` (Side.__init__ falls back to index 0), the screen says 'You're up' for a fainted critter, the player's turn is skipped, and the first enemy hit ends in 'lose'. A Snare thrown in that battle still catches. Only reachable through Struggle recoil (the player's or the enemy's), so it is rare.
- **Fix:** In check_faints, when the player's active critter has fainted and `self.p.next_alive() < 0`, set result='lose' even if the enemy fainted in the same action, and skip the prize. Alternatively, in Fight.end_battle call `w.blackout()` whenever `not w.lead_alive()`. Add a test_battle case for the double KO.

### engine:R5: Balance targets can be met by degenerate tunings: no bound on a solo starter or on per-mix spread

- **Severity:** medium → low. **Verdict:** partly.
- **Where:** tools/balance_sim.py:198-203, 211-220, 235-273 (targets, misses)
- **Evidence:** (1) misses() checks only `max - min <= 0.15` per solo level, which passes vacuously near 0% or 100%. Proposal 1 passes with solo rates of 98-100% at Lv13-14 and 79-81% at Lv11. (2) Nothing limits how much one critter carries the fight: under proposal 1 a lone Lv10 starter beats Vex 56-59% of the time, against 66-69% for the full Lv9-10 party, which is roadmap finding 7 ('one critter does everything'). (3) party_rate averages 20 companion mixes; under proposal 2 individual mixes range from 20% (Yipper+Scorpling+Flyblow) to 96%, yet the mean of 64% passes. (4) Solo cells use n//4 = 600 trials, so each spread carries a few points of sampling noise. Proposal 2 shows spreads of 12-13 on seeds 1, 3, 4 and 5 against the limit of 15; its 5000-trial spread is 10.3 at Lv13.
- **Fix:** Add to targets()/misses(): a solo ceiling at party level (for example a Lv10 starter alone wins <= 25%: proposals 2 and 4 pass at 1% and 10-19%, proposal 1 fails); a per-mix floor (for example no mix under 40%: proposals 1 and 4 pass, proposal 2 fails); and judge solo spread only at levels where the mean is 15-85%. Raise solo trials to n (2400) per cell: the whole --targets run takes about 1 second at n=1000.
- **Skeptic:** The code facts hold: misses() (balance_sim.py:250-270) checks only max-min <= 0.15 per solo level with no floor/ceiling, party_rate() averages the 20 mixes with no per-mix bound, and solo cells use n//4 trials. So degenerate tunings can pass in principle. The specific per-proposal numbers (proposal 1 solo 98-100%, proposal 2 mix range 20-96%, seed sensitivity) were not re-run by me and belong to unmerged branches. This is a test-design improvement that matters only while choosing the 1.3 tuning, not a defect in shipped code.

### engine:R6: Status moves ignore the type chart: VENOM 'has no effect on TECH' but Neurotoxin still stuns TECH critters

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/battle.py:380-402 (use_move), 442-459 (apply_effect), 189-191 (immune); apps/dbound/data.py:16, 35, 247; README.md:109
- **Evidence:** use_move applies the type chart only inside `if power:`. Zero-power moves go straight to apply_effect, whose only type check is poison vs VENOM/TECH. Reproduced: a Rattler using Neurotoxin (VENOM, stun) on a Tinker leaves `status == 'stun'`, while a VENOM damage move on the same Tinker returns (0, 0) and 'shrugs it off'. Vex's Rattler carries Neurotoxin (data.py:247), so the boss can stun the one starter the README says VENOM cannot touch. ai_score's immune() matches the engine, so the AI does use it.
- **Fix:** Make a design call and encode it. If immunity should hold, add a check in the `elif eff:` branch of use_move for foe-targeting status moves: if any defender type has `data.CHART[mtype].get(tt, 10) == 0`, emit 'shrugs it off' and return, and mirror that in Battle.immune(). If the current behaviour is intended, pin it with a test and one README line. Either way re-run the 1.3 targets, because it changes Tinker's result against Vex.

### engine:R7: Mon.from_dict trusts saved hp and move names, so a rebalance can corrupt or crash old saves

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/mon.py:35, 98-106
- **Evidence:** from_dict recomputes stats from the current SPECIES table (calc() in __init__) and then sets `m.hp = d["h"]` unclamped; I confirmed a save with h=999 loads with hp 999 against maxhp 32. `self.pp = [data.MOVES[m][3] ...]` at mon.py:35 raises KeyError if a saved move name no longer exists. No current proposal lowers a starter's base HP or renames a move (proposal 1 raises Gilla and Tinker HP 45 to 47), and tests/test_save.py passes under all three, so this is latent. It will trigger the first time a rebalance lowers base HP or the Phase 2 'compact move tables' work renames a move.
- **Fix:** In from_dict clamp `m.hp = max(0, min(d["h"], m.maxhp))`. Drop or replace unknown move names before building pp (fall back to the level learnset if none remain) and make pp match the length of moves. Add a test_save case with an over-max hp and an unknown move.

### engine:R8: Player's poison does not tick on item, switch, failed-run or failed-catch turns; the enemy's does

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/battle.py:246-254 (enemy_only) vs 229-243 (turn)
- **Evidence:** turn() calls `self.residual(s, ev)` for each side after it acts. enemy_only(), used by switch(), use_item(), throw() and a failed run(), calls only `self.residual(ENEMY, ev)`. A poisoned player critter therefore takes no poison damage on any turn spent on an item, Snare, switch or failed escape, while a poisoned enemy still does.
- **Fix:** If unintended, add `self.residual(PLAYER, ev)` plus a check_faints call in enemy_only after the enemy's action (guarded by `not self.result and not self.need_switch`). If intended, say so in a comment and a test. No balance-target impact: the simulator's player never uses items or switches voluntarily.

### Notes for implementers

- BASELINE (main e7c0ae0, `python3 tests/test_balance.py`, n=2400 seed=1): party vs Vex Gilla 0% / Burrowl 0% / Tinker 18%; solo spread Lv11 25, Lv12 36, Lv13 71, Lv14 83; Moe guardrail Gilla 99 / Burrowl 40 / Tinker 97. `tools/balance_sim.py --targets` uses n=1000 by default and prints slightly different figures (Tinker party 20.9%, spreads 27/38/72/80). The test uses n=2400, so always quote `--targets -n 2400`. test_battle.py: 23 pass. Economy targets pass.
- HOW THE PROPOSALS WERE EVALUATED: each scratch copy is an rsync of main (no .git or .claude) with apps/dbound/data.py 3-way merged (base cf78813, theirs = branch) and the Vex conflict resolved to the branch side with `"reward"` forced back to 25. For all three, on seeds 1-8 at n=2400: every 1.3 target passes, test_balance passes 2/2, and test_battle (23), test_save (17), test_world (23), test_notes (9), test_art (5) and the economy targets all pass. tools/sim_smoke.py and device heap were not exercised.
- PROPOSAL 1 (-2b6-1) passes but is the most invasive. Seed 1: party G 68.9 / B 65.9 / T 68.5; solo Lv11 81/80/79, Lv12 93/92/92, Lv13 98/99/99, Lv14 100/100/100 (spread 0-6 on all seeds); Sal 99.5/99.7/100; Moe 99.9/100/95.3; playtest-1 fixture party 58-62%. Per-mix range 54-78%. A lone Lv10 starter wins 56-59%. Changes: two new moves (Hot Dirt RAD 90 power / 100 acc / high-crit, strictly better than Gamma Burst 90/85; Talon Rake SCALE 80/100 high-crit at Lv7); Gilla becomes SCALE/VENOM with new stats; Burrowl STR 56 to 69 and AGI 66 to 81; Tinker nerfed; boss stripped to Rattler [Barb, Snarl], Hornback [Sandkick, Dust Cloud], Clawmaw Lv11 [Jawlock, Snarl], heal downgraded to a Stim. It meets the targets by trivializing the boss and the route, and it grows the move table.
- PROPOSAL 2 (-2b6-2) passes with thin margins. Seed 1: party G 63.5 / B 64.0 / T 63.6 (12000-trial: 64.1/64.7/64.8); solo Lv11 8/3/8, Lv12 38/32/41, Lv13 83/71/74, Lv14 94/86/90; spreads up to 13 across seeds 1-8 (5000-trial: 7.7/5.8/10.3/6.6); Sal 100/95.8/100; Moe 99/82/97; fixture 29-35%; solo Lv10 1%. Per-mix range 20-96%. Changes: boss becomes Hornback Lv5 [Sandkick, Dust Cloud], Scorpling Lv9 [Barb, Claw], Glowrat Lv9 [Irradiate, Claw], Clawmaw Lv9 [Claw, Snarl, Hide Up]; `heals` removed (undoing the 1.2 boss heal); Burrowl learns Zap at Lv7; Gilla learns Lunge at Lv10. The final boss's signature critter attacks only with 40-power Claw, and the result swings on which wild critters you caught.
- PROPOSAL 4 (-2b6-4) passes with the smallest diff (7 lines). Seed 1: party G 69.5 / B 68.0 / T 70.8 (12000-trial: 67.6/67.0/69.9; 66-71 across seeds 1-8); solo Lv11 26/21/31, Lv12 44/50/48, Lv13 88/84/85, Lv14 95/96/93; spreads up to 13 across seeds (5000-trial: 9.6/8.6/3.6/2.1); Sal 100/95.8/100; Moe 100/89/97; fixture 30-31%; solo Lv10 10-19%. Per-mix range 46-90%. Changes: Gilla base AGI 40 to 55 and Jawlock at Lv10 instead of 12; Burrowl learns Rend at Lv7; Clawmaw becomes pure FERAL with base AGI 70 to 48 (Rend crit falls from 255/256 to 192/256); Vex's team is Rattler Lv8, Hornback Lv9, Clawmaw Lv9 [Rend, Jawlock, Gamma Burst, Lunge]. Keeps the Super Stim heal and the 1.2 move sets, and gives Gamma Burst its first user.
- LEVERS, ablating proposal 4 one change at a time (n=2400, seed 1; party G/B/T): Clawmaw kept SCALE/FERAL gives 67/64/78 and solo Lv11 21/3/60 (typing is the Tinker-vs-rest lever, because TECH is x2 on SCALE). Clawmaw AGI kept at 70 gives 28/32/34 (the Rend auto-crit is the biggest party lever). Boss levels kept at 9/10/11 gives 13/9/12. Clawmaw at Lv10 instead of 9 gives 39/44/35. Clawmaw default moves (Snarl instead of Gamma Burst) gives 68/66/73 but solo Lv11 spread 21, a miss: Gamma Burst is the anti-Tinker lever. Burrowl without Rend@7 gives Burrowl 20% party, 0-19% solo and Moe 40%. Burrowl with Lunge@7 and Rend@12 gives 35% party and Moe 59%. Gilla AGI kept at 40 gives Gilla 33% (it must outspeed Clawmaw's 48). Gilla Jawlock kept at Lv12 gives Gilla 28%. No boss heal gives 74/77/77 (over the band); the heal is worth about 5-9 points.
- LEVERS applied alone to main (none passes by itself): Clawmaw AGI 48 moves Tinker's party 18 to 32; pure-FERAL Clawmaw drops Tinker 18 to 6; boss levels 8/9/9 gives Tinker 54 with Gilla and Burrowl about 3; removing Rend from Clawmaw gives Tinker 27; removing the heal changes nothing meaningful; Burrowl Rend@7 fixes only Moe (40 to 89); Zap@7 gives Moe 82; Lunge@7 gives Moe 59. The Burrowl-vs-Moe miss is independent of the boss and needs a Lv7 Burrowl move that beats Hornback.
- RECOMMENDED PATH for 1.3: (1) hand-apply proposal 4's species and Vex-team edits to main's data.py, keeping `"reward": 25`, main's after-text and `"heals": ("Super Stim", 1)`. (2) Run `python3 tools/balance_sim.py --targets -n 2400` and `--economy` and record before/after numbers in the commit and the ROADMAP 1.3 row, as the roadmap rules require. (3) Tighten the targets as in R5 before committing; proposal 4 already satisfies the suggested extra guards. (4) Commit tests/test_balance.py with it and run tools/check.sh. (5) Update the Clawmaw typing wherever it is described, and note that the playtest-1 fixture party is only a reference (about 30%). (6) Delete the three worktree branches once 1.3 lands. Proposal 4 is tightly co-tuned, so re-run the targets after any change to Clawmaw, Gilla's AGI or Burrowl's learnset. Its Burrowl gets a 255/256-crit 85-power STAB move at Lv7 (Sal 96%, Moe 89%).
- DESIGN CONSEQUENCES of proposal 4 for the owner to accept: the boss team (Lv8/9/9) is weaker than the post-game wild table in Cactus Flats (Lv8-9, Clawmaw Lv12, data.py:242-243); the Vex prize falls to 225 caps; a caught Clawmaw is pure FERAL. No proposal keeps both the 9/10/11 levels and the boss's real moves: with the simulator's player policy that combination gives about 10% party wins.
- ARE THE TARGETS COHERENT? Yes, and achievable (three independent tunings hit them), but they are judged against a deliberately weak player. best_move() in balance_sim.py always picks the highest expected-damage attack, with no stat stages, no crit term and no status or stat moves, so Self-Repair, Overclock, Hide Up, Snarl, Dust Cloud and Neurotoxin are worthless to it. It never uses items and never switches voluntarily; replacement() picks by level then HP, ignoring type; the starter always leads at Lv10 with three Lv9 companions built from level-up learnsets. So 60-75% is a floor for a human, as the roadmap intends. The gaps are in R5.
- SIMULATOR MECHANICS: run() seeds one random.Random per call and draws both DVs and battle rolls from it. targets() gives every starter the same seed. party_rate uses n//20 trials per mix; solo and Sal cells use n//4; Moe uses n//2 over 15 two-critter mixes. MAX_TURNS=400 counts an unfinished battle as a loss. prize() and the engine both pay reward x the last critter's level, so lowering the last critter's level lowers the prize.
- DATA INTEGRITY (main): the README type table (lines 106-113) matches data.CHART exactly. DEX and SPECIES hold the same 10 names. Every species is obtainable: 3 starters; 6 wild species; Clawmaw in Cactus Flats wild_post at 10% Lv12, and wild_post weights sum to 100. Gamma Burst is the only move nobody learns and no trainer uses (proposal 4 gives it to Vex's Clawmaw; players still cannot learn it). Vex's Rattler Lv9 uses Venom Fang (learnset Lv13) and Neurotoxin (not in Rattler's learnset), and Hornback Lv10 uses Rockfall (Lv12); these are deliberate 1.2 trainer moves. No species has more than 4 learnset entries, so the forget-oldest branch in Mon.gain_exp (mon.py:84-90) never runs in today's game or tests. Proposal 1 would be the first to use it (Gilla 6 moves, Burrowl 6).
- ENGINE FACTS for an implementer: (a) turn() chooses the enemy action before the player's move resolves (battle.py:222), and a boss heal goes first. (b) Accuracy is `rnd(256) < acc*255//100`, so 100% moves miss 1 time in 256; self-targeting moves never miss. (c) The damage roll at battle.py:436-439 loops until rnd(256) >= 217, so a test rnd that only returns values below 217 hangs (see the comment at test_battle.py:259). (d) A sleeping critter loses the turn on which it wakes; sleep lasts 1-7 turns. (e) Stun never wears off in battle and no item cures it; only Doc does. (f) run() uses unmodified AGI, ignoring Overclock and stun. (g) Trainer prize and EXP use integer math only; there are no floats anywhere in apps/dbound/battle.py or mon.py. (h) use_item() spends an item of any kind other than heal, cure or catch with no effect, so a new kind such as a Revive needs a branch at battle.py:279-291.
- TEST GAPS in tests/test_battle.py (all 23 pass): nothing covers Struggle or AP exhaustion on either side, sleep and stun turn flow, accuracy-stage math, EXP split between participants, the forget-oldest-move path, a failed run, or the double KO in R4. test_data_integrity does not check that DEX matches SPECIES or that every move is reachable.
- MICROPYTHON: nothing in the four reviewed modules depends on CPython-only behaviour. data.py:86 already warns not to rely on SPECIES order, and the engine never iterates SPECIES or MOVES. This was checked by reading the code and on host CPython 3.14 only, not on the device or the Picoware desktop simulator.
- READ-ONLY CONFIRMATION: no file in /Users/home/Claude/dustbound or the picoware clone was edited or created by me; `git status` still shows only `?? .claude/` and `?? tests/test_balance.py`. Running tests on main may have refreshed the git-ignored __pycache__ directories. Probe scripts are in <scratch> (seeds.py, ablate.py, exp0.py, exp4.py, mix.py, big.py, probe.py, probe2.py, resolve.py).

## Device runtime

### runtime:R1: No __init__.py in apps/dbound: Picoware never unloads the game, and a relaunch runs on stale duplicate modules

- **Severity:** high. **Verdict:** confirmed.
- **Where:** apps/dbound/ (no __init__.py); apps/Dustbound.py:47-60; apps/dbound/app.py:18,202-205,368; /Users/home/Claude/picoware/src/MicroPython/picoware/system/app_loader.py:44-65; /Users/home/Claude/picoware/src/MicroPython/picoware/applications/applications/custom.py:88-131
- **Evidence:** AppLoader.cleanup_modules() only deletes sys.modules entries whose module has a __file__ containing "/picoware/apps/". A directory package without __init__.py has no __file__, so `dbound` stays in sys.modules and keeps every submodule alive through its attributes.

Reproduced with MicroPython 1.29 (64-bit) on the real modules, applying the same cleanup rule:
- Launch 1 holds 170,176 B; after exit and cleanup 169,184 B are still held, with sys.modules left as ['dbound']. On the device that is roughly half, about 85 KB, lost to every other app until reboot.
- Launches 2 to 5 each hold 220,960 B, about 51 KB more than launch 1 (roughly 25 KB on the device).
- On relaunch, `from dbound import data, art, blackbox, savefile, notes` (app.py:18) returns the stale modules, while `from dbound.X import ...` reloads fresh ones. Measured: app.art is stale, scene.art / menus.art / fight.art are new, and savefile.World is not app.World.
- Consequence: App.free_memory() (app.py:202-205) and enter_world's drop_portraits (app.py:368) act on the stale art module, so the out-of-memory recovery no longer frees the live tile and sprite caches.

Playtest 2's two sessions were separate boots (log.txt: "302s after power-on", then "29s after power-on"), and every sim_smoke scenario is a fresh process, so this path has never been exercised.

Separately, custom.py:90 imports the next app before custom.py:111/130 runs the cleanup, so any app opened after Dustbound is imported while Dustbound is still resident.
- **Fix:** 1. Add apps/dbound/__init__.py containing only a comment. In a scratch copy this made cleanup leave no dbound entries, dropped the held memory from 169 KB to 47 KB, and made app.art is scene.art on relaunch.
2. Belt and braces in Dustbound.stop(), and at the top of start(): call art.drop_caches(), then delete 'dbound' and every 'dbound.*' key from sys.modules before collect().
3. Make install-to-sd.sh and push.py ship the new file. The folder was created on the Mac, so a 19th entry is safe.
4. Add a relaunch test: start, stop, apply the cleanup rule, start again, then assert app.art is scene.art and that memory does not grow.
5. Check on the device by launching twice in one power-on and comparing the `title | free` lines in log.txt.

### runtime:R2: MemoryError recovery does not cover animation frames, where new tiles are first built

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** apps/dbound/app.py:109-115,142-149,186-200,473-517
- **Evidence:** _draw() (app.py:186-200) retries once after free_memory(), but only for d_<mode>() and frame(). a_step (app.py:475), a_spot (493, 499) and a_wipe (509, 513) call self.ow.draw() / self.d_world() directly. tick() and run_q() catch only StopIteration around next(self.anim).

The mid-step frame is where a newly scrolled-in column is first rendered: art.tile() allocates a 16x16 list grid plus a 1 KB bytearray, and _half() another 512 B. a_spot builds a new trainer sprite the same way.

Reproduced with a fake vm: making art.tile raise MemoryError once during a step gives "MemoryError escaped tick()". On the device, Dustbound.run logs it and re-raises, Picoware's View.run shows an alert and calls back(), and unsaved progress is lost.

The simulator's `oom` scenario (tests/sim/DbScene.py:108-120) patches only d_battle, so this path is untested.
- **Fix:** Add one guarded world-draw helper, for example App.draw_world(ox=0, oy=0, step=0, bang=None), that wraps ow.draw + swap in the same free_memory-and-retry-once logic as _draw, and use it in a_step, a_spot and a_wipe. Do not wrap next(self.anim) itself: a generator that raised is dead, and a_spot must still restore n["x"], n["y"]. Extend the oom scenario, or add a host test with the fake vm, so a MemoryError during a_step and a_spot must recover and log "(recovered)".

### runtime:R3: savefile.write ignores a failed save.bak write, so a failing card can destroy both saves

- **Severity:** medium → low. **Verdict:** partly.
- **Where:** apps/dbound/savefile.py:15-29; /Users/home/Claude/picoware/src/MicroPython/sd/sd_mp.c:1067-1105
- **Evidence:** savefile.py:24-29 calls st.write(BAK, old), discards the result, then always runs st.write(SAVE, s). Picoware's sd_mp_write overwrites by deleting the file, creating it again and then writing (sd_mp.c:1070-1090), so a failed write leaves the target missing or partial.

If the card or power is failing, which is the situation the low-battery autosave at app.py:244-248 runs in, the backup write destroys save.bak and the next call then destroys save.json. That contradicts the header comment that one complete save is on the card at every moment. test_a_failed_write_reports_failure checks only the return value.

Secondary: whole() (savefile.py:15-16) accepts any text that starts with '{' and ends with '}'. A save truncated right after a critter dict passes and can replace a good save.bak.
- **Fix:** Abort before touching save.json when the backup did not land: `if whole(old): if not (st.write(BAK, old) and st.size(BAK) == len(old.encode())): return False`. save.json is then still intact and the UI already shows "Save failed!". Optionally strengthen whole() by parsing with json.loads inside try, at about 10 KB transient cost. Add a FakeCard test that models delete-then-create and fails the nth write, asserting a loadable save always remains.
- **Skeptic:** savefile.py:24-29 does discard the result of st.write(BAK, old) and always goes on to write SAVE; sd_mp.c:1067-1105 overwrites by delete, create, write, and Storage.write turns the OSError into False. So if both writes fail without a power loss (card full, FAT error), both files can be lost, and whole() only checks first/last character. Overstated: for the power-loss case the header comment describes, the design holds (dying during the BAK write leaves save.json intact; dying during the SAVE write leaves the fresh BAK). It takes two consecutive failed writes on a live system. The proposed guard is cheap and worth doing.

### runtime:R4: Battery is only re-read after 30 s with no key press, so the HUD goes stale and the 6% autosave may never fire

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** apps/dbound/app.py:95-100,116-119,234-249
- **Evidence:** read_battery() is called only from idle() (app.py:243). idle() runs only when no key is pending, and only once ticks_diff(now, t_idle) > 30000, and t_idle is reset on every mapped key press (app.py:100).

Reproduced with a fake vm: three simulated minutes of walking with a key every 2.5 s while the battery reported 4% left the HUD at 80 and low_saved False. Only after 31 s with no key did it read 4 and autosave.

The README promises an autosave once the battery drops to 6%. A player in a long battle run or steady walking never gets it. The battery is also never read in battle or menus.
- **Fix:** Give the battery its own timer, independent of t_idle: in tick(), every 30 to 60 s, call read_battery() regardless of input. Run the autosave check whenever mode == "world" with q empty, no page and no animation (and once in leave_battle / enter_world), not only after idling. Keep the `0 < batt` guard, because sb_read_battery returns 0 on an I2C error (southbridge.c:97-115).

### runtime:R5: The save size check compares characters with bytes: any non-ASCII text in a save makes every save report failure

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/savefile.py:29; apps/dbound/blackbox.py:25-26; apps/dbound/notes.py:13-33
- **Evidence:** savefile.py:29 returns `st.size(SAVE) == len(s)`. Storage.write encodes to UTF-8 and size() returns bytes. MicroPython's json.dumps does not escape non-ASCII: `micropython -c "import json; s=json.dumps({'a':'Café'}); print(len(s), len(s.encode()))"` prints 13 14.

One accented or typographic character in a species, item or map name or a flag would make every save return False ("Save failed!", with the saves counter rolled back) even though the file is fine. CPython's dumps escapes to ASCII, so the host tests cannot see it.

Today's data is ASCII, so this is a trap for the Phase 2 rewrite of names and text. notes.py offsets and blackbox's tail slice assume ASCII in the same way. test_notes checks that for notes.txt only.
- **Fix:** Compare against len(s.encode()), or encode once and reuse the bytes. Add a host test asserting that every string in data.py (species, moves, items, map names, npc ids) is ASCII, alongside the existing notes.txt check.

### runtime:R6: The mixer volume is not restored on exit

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/snd.py:35,60-66,121-124; apps/dbound/app.py:261-267; /Users/home/Claude/picoware/src/MicroPython/audio/audio.c:76
- **Evidence:** Sound.__init__ always calls set_volume(60) (snd.py:35) and load_opts applies the saved value. Picoware's volume is one global (`static uint8_t audio_volume = 100`, audio.c:76) with no system setting that reapplies it. App.stop() restores brightness but not volume, and Sound.stop() only stops streams. After Dustbound exits, every other app plays at Dustbound's volume until reboot, and is silent if the player chose VOLUME 0. The previous value can be read from `audio.volume` (audio_mp.c:64).
- **Fix:** In Sound.__init__, read self.sys_vol = self.a.volume inside try before the first set_volume. In Sound.stop(), call self.a.set_volume(self.sys_vol) inside try.

### runtime:R7: A failed start leaves the music playing and the backlight dimmed

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/Dustbound.py:26-35,47-60; apps/dbound/app.py:78-80
- **Evidence:** App.__init__ starts the title music (app.py:80) and load_opts may already have dimmed the backlight (app.py:298-300). If _app.redraw() then raises (Dustbound.py:29, for example a MemoryError that survives the one retry), the except branch sets _app = None without calling _app.stop(). Picoware then calls stop(), which sees _app is None and does nothing, so the 20 s title track keeps playing over the menu and the brightness stays reduced.
- **Fix:** In start()'s except branch, call _app.stop() inside try before setting _app = None. Also run the R1 sys.modules purge there, so a failed start does not leave the package loaded.

### runtime:R8: Stepping left leaves the rightmost 16 px column undrawn for the mid-step frame

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/scene.py:71-74
- **Evidence:** The column loop is range(cx - 5, cx + 6). With ox = -16 (a step left, app.py:475) the last column drawn is tx = cx + 5 at X = 272, so pixels 304..319 keep the previous frame's content, which is the wrong half of that tile.

Measured by recording blits on Route 1: at rest 90 blits with nothing missing; "step left" leaves the x strip [304] undrawn; right, up and down are complete. It shows as a 60 ms flicker on cactus, rock or wall tiles at the right edge when walking left.
- **Fix:** Use range(cx - 5, cx + 7). The existing `X >= 320: continue` guard already skips the extra column in every other case.

### runtime:R9: A spotting trainer is drawn next to the player for one frame before the '!' animation

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/world.py:155-160; apps/dbound/app.py:393-395,400-405,489-495
- **Evidence:** World.spotted() moves the trainer to the tile beside the player immediately (world.py:157-158). world_events queues a_step for the "moved" event before a_spot, and a_step draws w.npcs at their current positions (app.py:475). So the 60 ms step frame shows the trainer already adjacent. a_spot then moves it back to fx/fy, shows the '!' and walks it up.
- **Fix:** In world_events, when the event list contains ("trainer", n) and talk is False, set n["x"], n["y"] back to n["fx"], n["fy"] before queueing a_step, remembering the target for a_spot. Alternatively have spotted() return the target tile and leave the npc in place until a_spot has run.

### runtime:R10: The save migration hook is only .get() defaults: no version branch, no content validation, no position check

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** apps/dbound/world.py:11,345-362; apps/dbound/mon.py:28-35,98-106; apps/dbound/savefile.py:36-50
- **Evidence:** from_dict never reads d["v"]. Its docstring is the only "hook". It indexes data.MAPS[d["map"]] through load_map (world.py:361 to 42), and Mon.from_dict indexes data.SPECIES[d["s"]] and data.MOVES[m] (mon.py:30, 35).

Any map, species or move that a later version renames or removes raises KeyError. savefile.read then fails for save.json and for save.bak, which holds the same names, and CONTINUE reports "The save file could not be read". Roadmap 1.3 changes move sets and Phase 2 moves maps into files.

The saved x, y is not checked either. If a map layout changes under a saved position, the player loads inside a solid tile.

Save-format contracts that are not written down anywhere: map names (also inside "item:<map>:x:y" flags), npc ids ("beat:<id>"), species, move and item names, and the "boss" flag.
- **Fix:** Add an explicit migrate(d) step called first in World.from_dict, keyed on d.get("v", 1), with alias tables for renamed maps, moves, species and items. Drop unknown moves instead of failing. After load_map, if the map is unknown or tile (x, y) is not walkable, relocate to HEAL_SPOT and log it. Add fixture tests: the playtest-1 and playtest-2 saves must load to a walkable tile, and a save with an unknown move or map must still load.

### runtime:R11: Phase 2 (roadmap 0.5): maps are bound to the in-RAM data.MAPS table and a warp is not atomic

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** apps/dbound/world.py:34,40-49,95-101,332,350,361; apps/dbound/data.py:116-259; apps/dbound/art.py:23-96,148-157,271-313; apps/dbound/scene.py:19-29; apps/dbound/app.py:427-431
- **Evidence:** - load_map does `self.m = data.MAPS[name]` (world.py:42). Every map is a module-level dict, and 17 call sites read w.m[...] or w.rows directly.
- load_map sets self.map before the lookup (world.py:41-42), and walk() moves px, py before calling it (world.py:95-99). A map that fails to load from the card would leave the world half-switched.
- World.__init__ always loads the START map (world.py:34) and from_dict then loads the saved map (361). With files that is two card reads per CONTINUE.
- Map dicts use tuple keys (warps, signs, items, notes), which JSON cannot hold.
- art._tile_cache (art.py:148-157) and Overworld.crops (scene.py:19-29) are uncapped and cleared only after a MemoryError. crops adds up to 512 B per tile type on top of the 1 KB tile, which the HARDWARE.md 17 KB figure does not count.
- art.TILE_ART and art.CREATURES are resident tables that grow with tile and species count.
- tools/evaluate_save.py, tools/balance_sim.py and four test files iterate data.MAPS directly.
- **Fix:** Refactors, in order:
1. Add a map provider (for example dbound/maps.py: get(name) returning a dict, holding one map) and make world.load_map fetch the new map first and commit map, m, rows, px, py only on success. On failure stay put and return a text event.
2. Choose a line-based text format read with storage.read, as notes.py does, rather than import or JSON. It avoids compile fragmentation and tuple-key conversion. Keep tools and tests working through a loader that can enumerate all maps on the host.
3. In on_warp (app.py:427), evict art._tile_cache and ow.crops down to the characters of the new map's rows plus its border.
4. Let from_dict construct without loading START.
5. Move CREATURES ops into a packed per-species record read on demand.
6. Add a content-lint test: every map character is in data.TILES (an unknown character raises KeyError in World.blocked, world.py:69), warp targets exist and are walkable, npc ids are unique, wild weights sum to 100.
7. Create apps/dbound/maps/ on the Mac and make push.py refuse until it exists.

### runtime:R12: Phase 2: single-town, single-boss and single-shop assumptions are hard-coded in the runtime

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** apps/dbound/world.py:8,91-92,126,171-172,262,328-332; apps/dbound/fight.py:139-143; apps/dbound/app.py:41-44,443-444,468; apps/dbound/menus.py:260-261,377,396,436-437
- **Evidence:** - HEAL_SPOT is a constant (world.py:8) and blackout always returns to the Dry Wells clinic (328-332). Drop A adds a second clinic.
- beat_trainer sets one global "boss" flag for any npc with boss: True (world.py:171-172). That flag gates wild_post (126) and Doc's gifts (262), and leave_battle plays the "With Boss Vex beaten... THE END" text for any boss (fight.py:139-143). Drop A makes Vex only the first of three bosses.
- The no-critter gate is hard-coded to the Dry Wells to Route 1 warp (world.py:91-92).
- bag_rows and sell_rows list only items in data.SHOP (menus.py:261, 437), so any item not sold in the shop (Revive, AP refill, go-bag kit) would be invisible in the bag. data.SHOP is also the one shop's stock (377, 396).
- DOC_SAYS[nid] (app.py:444) raises KeyError for a DOC_NOTES id without an entry. got_note's next(...) (app.py:468) raises StopIteration for an id missing from data.NOTES.
- **Fix:** - Save a last-heal-spot (new key, default HEAL_SPOT for old saves) and set it in doc_heal.
- Keep "boss" meaning "beat Vex" for old saves, but drive wild_post, gifts and the ending from per-boss data (for example npc["ending"] pages and a "post" flag name) checked through "beat:<id>".
- Make the gate a per-warp data field (for example "needs": "starter").
- Build bag rows from data.ITEMS order and give each shop npc its own "stock".
- Use DOC_SAYS.get(nid, default) and a safe title lookup.

### runtime:R13: Phase 2: list screens have no scrolling and are already full at today's counts

- **Severity:** low. **Verdict:** confirmed.
- **Where:** apps/dbound/menus.py:274-280,376-384,446-454,558-567,605-612
- **Evidence:** - d_dex draws every species at y = 12 + i*20 inside a 224 px box (menus.py:558-567). Ten entries end at 212, so an 11th overruns. The target is 30.
- d_notes draws at y = 38 + i*22 in a 224 px box (605-612). Eight notes end at 192. A 9th touches the frame and a 10th overruns.
- d_shop and d_sell use a fixed 136 px box with 22 px rows (376-384, 446-454). That fits 5 rows, or 6 at most.
- d_bag's menu is 24 + 24*n high from y = 36 (274-280) and overlaps the text box at 224 from 7 rows.

box.py already has a working windowed list (btop / ROWS, box.py:27-35, 51-69).
- **Fix:** Lift box.py's window logic into one helper in Menus (cursor plus top index, with up/down arrows) and use it for the dex, notes, bag, shop and sell lists before any content drop adds entries.

### runtime:R14: DbScene's stop() neither logs `exit` nor has start()'s error handling

- **Severity:** low. **Verdict:** confirmed.
- **Where:** tests/sim/DbScene.py:22-26,146-150
- **Evidence:** DbScene.stop() calls _app.stop() but never writes blackbox.line("exit") and does not collect, unlike apps/Dustbound.py:47-60. No scenario in sim_smoke can therefore assert the clean-exit line or exercise the exit and relaunch path where R1 lives. DbScene.start() also has no try/except around App(vm), so a failed start in a scenario is not logged to log.txt the way the real entry does it.
- **Fix:** Have DbScene delegate stop(), and the error logging, to the same helper the real entry uses. Add a `relaunch` scenario or host test that runs start, stop, Picoware's cleanup rule, then start again.

### Notes for implementers

- Picoware calls checked against the clone (main = v2.6.0, tagged 2026-11-04), all matching: Storage.read(path, mode, index, count), write(path, data, 'w'|'a'), size, exists, mkdir, deserialize(path), serialize(dict, path); draw._fill_rectangle(x, y, w, h, color), _text(x, y, text, color, font), _bytearray(x, y, w, h, buf[, invert]), swap, set_brightness; audio.play_wav / stop / set_volume(0..100); vm.button, vm.back(), vm.has_audio, vm.battery.percentage, vm.time.is_set / .time; Settings(storage).screen_brightness; every BUTTON_* constant in app.py.
- Failure modes of those calls: Storage.read returns "" on any error; deserialize returns {}; write and mkdir return False; size returns 0 for a missing file; exists returns False. None of them raise. audio.set_volume raises ValueError outside 0..100 (snd.py clamps). The blit treats a buffer as 8-bit when len == w*h, takes x and y as uint16 (negatives wrap), and mutates the buffer if invert is passed.
- Version drift to watch. Storage.serialize and deserialize had swapped meanings before commit c0a722cc (2026-09-05), so the game needs Picoware v2.4.0 or later. sd_mp.read returned None instead of b"" before 2026-09-04. origin/dev moves ViewManager and View onto native base classes and rewrites input.py, thread.py and app_loader.py (which gains cleanup_tasks); the calls Dustbound uses are unchanged there, and cleanup_modules still uses the same __file__ rule, so R1 applies on dev too.
- The folder bug (upstream #430) is fixed only on origin/dev: commit 7d80fff7 (2026-11-15) adds clear_cluster() in fat32_dir_create_unlocked. It is not in v2.6.0, so the Mac-first install and never-MKD rules stay until the device runs a build with that commit.
- Save folder slots, checked in fat32.c link_entry (1294-1330): Picoware always writes a long-name entry; a name of 13 characters or fewer costs 2 slots; an overwrite deletes the file and reuses the first free run. Four files plus '.' and '..' use 10 of the 16 slots in the first sector, and 7 files fill it. The code writes only save.json, save.bak, options.json and log.txt there. Keep any new name to 13 characters or fewer. ROADMAP says '5 files or fewer' and HARDWARE.md says 'never add a fifth'; settle on one. tests/sim/DbScene.py reads a fifth file, scenario.txt, but only on the simulator card.
- How Picoware hosts the app: custom.py imports the app (load_app), then switch_to() stops the list view, which runs cleanup_modules(), and only then calls start(). The lazy imports in Dustbound.py are what make that order work; never add a top-level `from dbound import ...` to the entry file. An exception from run() is caught by View.run, shown as a blocking alert, and followed by vm.back(), which calls stop(), so brightness is restored on a crash.
- The HOME key (button 80, view_manager.py:797-802) unwinds every view immediately. stop() runs but there is no save prompt or autosave, so unsaved progress is lost. Consider documenting it or autosaving in stop() when a world is loaded.
- F1 screenshots are Picoware's: view_manager.py:804 builds the name as "screenshot" + Time.date + ".bmp", and Time.date returns "m/d/yyyy" (time.py:50-56), so the path contains slashes. I did not trace storage_file_write_open, so I don't know whether this fails or creates nested folders at the card root. Worth checking on the device before the README promises F1 works.
- Audio and saves do not collide on the SD bus: WAV streaming reads on core 1, and fat32.c serialises all filesystem calls with a recursive mutex (fat32.c:82-84). Music loops by re-triggering 35 ms early from tick(), so any main-loop stall longer than 35 ms (a save, the gc and largest() probe in blackbox.mark, a portrait build) leaves an audible gap at a loop seam. a.stop() stops every stream, sound effects included.
- blackbox.mark() runs two gc.collect() calls plus a binary search of about ten large bytearray allocations (each failure triggers another collection), then an SD append. It runs at every map entry, battle start and battle end. That is acceptable behind the fade, but keep it off any per-frame path.
- Peak allocation while saving: the save dict, the dumps() string, the old save read back (native buffer, bytes and str) and its encoded copy for save.bak. That is roughly four times the save size, about 20 KB with a full box, against a 45 KB largest block on the map. Re-measure when Phase 2 grows the flags list.
- Not run: tools/sim_smoke.py (it writes symlinks into the Picoware clone and screenshots into the repo, which this read-only review excluded), tests/test_battle.py, tests/test_balance.py and tools/check.sh. Reproduction scripts and stubs are in <scratch> (harness.py, stub/, fixcopy/). The byte counts in R1 are 64-bit desktop numbers; the device figures are estimated at about half.

## Tooling, tests and docs

### tooling:F1: Commit gate is red: untracked tests/test_balance.py fails and blocks everything after it in check.sh

- **Severity:** high. **Verdict:** confirmed.
- **Where:** tools/check.sh:6-10; tests/test_balance.py:11-18,22-26
- **Evidence:** check.sh uses `set -e` and loops over `tests/test_*.py`, which picks up the untracked file. `python3 tests/test_balance.py` exits 1 with 8 misses: Gilla and Burrowl Lv9-10 parties win 0% and Tinker 18% against a 60-75% target; the solo spread is 25-83 points against a limit of 15; Burrowl beats Moe 40% against a 70% floor. Skipped as a result: test_battle, test_notes, test_save, test_world, the playtest-save evaluation, py_compile and sim_smoke. All of those pass when run by hand. The file's `__main__` runner stops at the first failing function, so `test_economy_targets` never runs either, although `bs.econ_misses()` returns `[]`. README.md and ROADMAP 1.4, both committed, already cite this file as holding the targets, but it is not in git.
- **Fix:** Split the file so the passing economy test can be committed and gate 1.4 now. Keep the 1.3 starter and boss test out of the gate until 1.3 lands: either leave it uncommitted or have check.sh report it as a known failure without stopping. Change check.sh to run every test file and report all failures instead of stopping at the first. Finishing 1.3 (data.py rebalance until `python3 tools/balance_sim.py --targets` prints ALL TARGETS MET) is the real fix.

### tooling:F2: sim_smoke.py is not safe for parallel agents or worktrees: one shared SD card, and symlinks pinned to the main checkout

- **Severity:** high. **Verdict:** confirmed.
- **Where:** tools/sim_smoke.py:24-30,87-92,98-120
- **Evidence:** The simulated card is fixed at `$PICOWARE/simulator/sdcard/picoware`, and each run rewrites `dustbound/scenario.txt` and deletes `log.txt` there. `link_game()` only creates a symlink `if not os.path.lexists(p)`. The existing links point at apps/dbound, apps/Dustbound.py and tests/sim/DbScene.py, so a run from `.claude/worktrees/*` executes the main checkout's game code, not the worktree's. The key script is written to the shared `tests/sim/shots/<name>.txt` and then removed. I observed the collision live: another session's sim_smoke overlapped mine, giving 5 false failures (lose, shop, oom, catch7, continue) and then a `FileNotFoundError` at line 120. The same 5 scenarios pass against a private copy of the simulator tree.
- **Fix:** Give each run its own card: copy `simulator/sdcard` to a temp directory and pass it to the simulator (run.py appears to accept an SD path; see run.py:277-281), or take a lock file. Always re-point the three symlinks at this checkout's ROOT, replacing them when the target differs. Write the script file to a temp path instead of `shots/`. Until that lands, the handoff rule is: one sim_smoke at a time, from the main checkout only. For an isolated run today, build a scratch directory with symlinks to picoware's `builds`, `src`, `app` and `tools` plus a copy of `simulator/`, and set `PICOWARE` to it. That worked for me, with one caveat: the copied card still holds the same absolute symlinks to the main checkout (the `lexists` guard keeps them), so it isolates the card but does not make the run test a worktree's code. Worktree code is only exercised once the links are re-pointed.

### tooling:F3: fix_picoware_dirs.py --restore writes raw sectors under sudo with no check that it is the same card or the same folder

- **Severity:** high → medium. **Verdict:** partly.
- **Where:** tools/fix_picoware_dirs.py:284-293 (restore); backup written at 325-333
- **Evidence:** Restore loads the JSON and calls `vol.write(part["first_sector"], ...)` for every backed-up cluster, at absolute sector numbers. The only validation is the `Volume()` check that the target is FAT32 with 512-byte sectors. It does not compare the volume serial, `sectors_per_cluster` or the recorded `device`, and it does not check that the sector still holds this folder's `.` entry, which `inspect()` does check at lines 179-183 before a fix. The backup contains whole clusters including sector 0; the real backup `sd-backups/20261127-202725-picoware_apps_dbound-cluster1531.json` holds `first_sector` 216742 and a second chained cluster. Two consequences. Restoring after `install-to-sd.sh` overwrites the directory with its pre-fix bytes, orphaning any entries written since and bringing the stale-data bug back. Restoring onto a different or reformatted card named PICOCALC overwrites 32 KB or more of whatever lives at those sectors.
- **Fix:** Record the volume serial (boot sector bytes 67-70), `spc`, the data-start sector and a hash of sector 0 in the backup JSON. On restore, refuse unless the serial and geometry match and the first sector of each target cluster still starts with `.` pointing at that cluster. Before writing, take a fresh backup of the current bytes. Require an explicit `--force` to override, and print exactly what will be overwritten.
- **Skeptic:** The code is as described: restore (fix_picoware_dirs.py:284-293) writes each backed-up cluster to its recorded absolute first_sector, and the backup JSON (331-332) stores only device, path, sectors_per_cluster and clusters, with no serial or geometry. sd-backups/...dbound-cluster1531.json holds first_sector 216742 and 217318. Overstated as high: restore runs only when the user passes --restore with sudo; without a positional device it still goes through resolve() (external, msdos, volume named PICOCALC); and Volume() must find FAT32. It is a stale-undo hazard, not something a normal workflow or an agent session reaches. The fix is right.

### tooling:F4: fix_picoware_dirs.py: the safety checks have two gaps (subfolder entries, and the positional device path)

- **Severity:** medium → low. **Verdict:** partly.
- **Where:** tools/fix_picoware_dirs.py:204-219 (unknown-entry check), 266, 273-280 (positional device)
- **Evidence:** (a) The refusal rule is `unknown = [d for d in dropped if d[1] > 0 and not ours(d[0])]`, where `d[1]` is the entry's size field. FAT directory entries always have size 0, and the attribute byte is not recorded in `dropped` (line 211). A foreign subfolder whose entry lies past the first sector would therefore be zeroed and its contents orphaned, not refused. (b) When a positional `device` is given, `resolve()` is skipped entirely: no internal-disk refusal, no msdos check, no unmount. `--apply` then opens that path O_RDWR. The docstring's claim that it refuses internal disks holds only for the default `--volume` path. Also, `ours()` accepts any `~N` short name whose stem is a prefix of a Dustbound filename (lines 62-65), which is loose.
- **Fix:** (a) Treat an entry as holding data when `attr & 0x10` is set or its start cluster is non-zero, not only when size > 0, and refuse on unknown names in that case. (b) For `/dev/*` arguments, run the same diskutil checks (external or removable, msdos) and unmount first. Allow unchecked access only for regular image files (`os.path.isfile`). Add host tests with a synthetic FAT32 image: HARDWARE.md says such tests were done, but no image or test is in the repo.
- **Skeptic:** (a) Real: dropped stores only (name, size) at line 211, and unknown requires size > 0 (214). plausible() (69-73) does not reject the directory attribute, so a foreign subfolder entry past the first sector (size 0) would be zeroed. It needs a foreign folder inside picoware/apps/dbound or its wav folder (the only TARGETS), and the first sector must hold only Dustbound names (184), so it is unlikely. (b) Real: a positional device skips resolve() (275-280). But Volume() must still be FAT32 and inspect() must find picoware/apps/dbound with a valid '.' entry and our names before any write. The positional form is also the documented image path. ours() ~N matching is loose as stated. No FAT32 image test exists in tests/.

### tooling:F5: push.py skips changed WAV files whenever the byte size is unchanged

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** tools/push.py:164-168
- **Evidence:** `known = done.get(rel) == digest or rel.endswith(".wav")`, followed by `if known and remote_size(ftp, remote) == len(data): skip`. For `.wav` the SHA-1 manifest is bypassed and only the size is compared. Changing a note pitch or volume in tools/make_audio.py keeps the sample count, and so the file size, identical. The regenerated sound would then never be pushed without `--all`, which contradicts the README's statement that it sends only the files that changed.
- **Fix:** Use the manifest digest for WAVs too. Fall back to size-only when the file has no manifest entry (first push after a Mac install), then record the digest. Related gaps worth a note in the same change: push.py never deletes remote files that were removed locally, and install-to-sd.sh's rsync has no `--delete`, so its `diff -rq` verify will fail on any stale file left on the card.

### tooling:F6: install-to-sd.sh does not create the save folder, so it is always the buggy device-created kind

- **Severity:** medium → low. **Verdict:** partly.
- **Where:** tools/install-to-sd.sh:11; apps/dbound/savefile.py:21-22; docs/HARDWARE.md:238-244
- **Evidence:** The installer only rsyncs `apps/Dustbound.py` and `apps/dbound` into `picoware/apps/`. `picoware/dustbound/` is created later on the device by `st.mkdir(DIR)` in savefile.write. That is the partly initialised folder described in HARDWARE.md, and it is why the 'exactly four files, never add a fifth' rule exists. Any future feature needing another file there (map files, learning counters) runs into that limit.
- **Fix:** Have install-to-sd.sh run `mkdir -p "$SD/picoware/dustbound"`, never touching existing files, so fresh installs get a properly zeroed folder. Keep the 4-file rule for cards already in the field, and optionally add `picoware/dustbound` as a repair target in fix_picoware_dirs.py with its own allow-list (save.json, save.bak, options.json, log.txt).
- **Skeptic:** True that install-to-sd.sh (line 11) only rsyncs into picoware/apps/, and picoware/dustbound is created on the device by st.mkdir (savefile.py:21-22, also app.py save_opts). Overstated: HARDWARE.md:59-65 documents this folder as safe at four files using 10 of 16 slots, so two more files fit before the first sector fills. Nothing breaks today, and the mkdir fix helps new cards only. The HARDWARE.md:238-244 citation does not exist; the relevant text is at 59-65. Still a cheap, worthwhile change.

### tooling:F7: Docs disagree on the save-folder file limit: 4 (README, HARDWARE, SURVIVAL) versus '5 or fewer' (ROADMAP)

- **Severity:** medium → low. **Verdict:** partly.
- **Where:** docs/ROADMAP.md:37 ('Keep picoware/dustbound/ to 5 files or fewer'); docs/HARDWARE.md:60-65 ('exactly four files ... Never add a fifth'); docs/SURVIVAL.md:200
- **Evidence:** The code writes exactly four files there: `savefile.SAVE` and `savefile.BAK` (savefile.py:11-12), `OPTS` options.json (app.py:36) and `blackbox.LOG` (blackbox.py:11). Notes live in `picoware/apps/dbound/notes.txt` (notes.py:7). By HARDWARE.md's arithmetic (2 slots per file plus `.` and `..` in a 16-slot sector), the sector is full at 7 files. An implementer reading only ROADMAP would believe a fifth file is allowed, while HARDWARE forbids it.
- **Fix:** Make ROADMAP say 4, matching HARDWARE, and state the invariant once, to go into CLAUDE.md: no new files in `picoware/dustbound/`; new persistent data goes inside save.json or under `picoware/apps/dbound/`. Add a host test that greps the game for `picoware/dustbound/` paths and asserts the set is exactly those four.
- **Skeptic:** The mismatch is real: ROADMAP.md:37 says '5 files or fewer', HARDWARE.md:60-65 says exactly four and 'Never add a fifth'. But by HARDWARE's own arithmetic (2 slots per file plus '.' and '..' in 16 slots) five files use 12 slots and the sector fills at 7, which ROADMAP:38 also states. ROADMAP's number is not unsafe, only looser than HARDWARE's rule. It is a wording conflict to settle, not a hazard. The code does write exactly four files there.

### tooling:F8: ROADMAP's header and 'where the game stands' section still describe v1.0.1

- **Severity:** low. **Verdict:** confirmed.
- **Where:** docs/ROADMAP.md:3,18-26; apps/dbound/data.py:5
- **Evidence:** ROADMAP opens with 'Where we are: v1.0.1 is a complete, small game', and the README link text says 'the plan from v1.0.1'. `data.VERSION` is 'v1.1.1'. The 'what playtest 1 found' list still presents items 2-6 as open (7th critter vanishes, dex can't be completed, weak trainers, money only drains, can't see the device), although 1.1, 1.2, 1.4, 1.5, 0.1 and 0.2 are done. The 'Now' table counts are still correct: 5 maps, 10 species, 21 moves with Gamma Burst unlearned and a top learn level of 15, 4 items. 'Trainers / bosses 3 / 1' is ambiguous: the code has 3 NPCs with teams (sal, moe, vex), one of them the boss. 1.3's row has no status text, and the Progress section says 'Next: 1.3'.
- **Fix:** Update the header to v1.1.1 and mark the fixed playtest findings as resolved. State trainers as '2 + 1 boss'. Add a status line to 1.3: test written, targets currently missed, and paste the 8 misses.

### tooling:F9: HARDWARE.md memory figures predate v1.1.1

- **Severity:** low. **Verdict:** confirmed.
- **Where:** docs/HARDWARE.md:72-73,90-93
- **Evidence:** HARDWARE says 'compiling about 120 KB of .py source on the device'. The shipped source is now 156,518 bytes (`cat apps/dbound/*.py apps/Dustbound.py | wc -c`), about 30% more. The desktop import size is quoted for v1.1.0 (159 KB) and the device table is from v1.1.0. v1.1.1 added notes.py, the trainer AI and the shop sell menu, and has no device measurement.
- **Fix:** Update the source-size figure. Add a line that v1.1.1 is unmeasured on the device and that the next playtest log is the new baseline. Since source size drives the on-device compile-heap risk, consider a check.sh line that prints total `.py` bytes.

### tooling:F10: Small README and ROADMAP inaccuracies: hidden J/K keys, and the note list names 7 of 8 notes

- **Severity:** low. **Verdict:** confirmed.
- **Where:** README.md:28-36; docs/HARDWARE.md:16; docs/ROADMAP.md:92; apps/dbound/app.py:29-33
- **Evidence:** The key map also binds J to A and K to B, plus Picoware's CENTER, BACK and START buttons. Neither the README controls table nor the HARDWARE keyboard row mentions them. ROADMAP S.1 says 'first 8 notes' and then lists 7 (heat, water, snakebite, getting lost, rodent droppings, safe water, bleeding); `data.NOTES` has 8, and 'heat exhaustion' is the missing one. Everything else I checked matches: the README scenario list equals the 14 SCENARIOS in sim_smoke.py, 3 looping tracks + 2 jingles + 17 effects equals the 22 WAVs and sndinfo.py, the brightness steps match menus.py:10, LOW_BATT is 6 (app.py:38), the red battery threshold is 15 (scene.py:113), and the default volume is 60 (snd.py:24, app.py:297).
- **Fix:** Add J/K to the controls table, or remove the bindings. Add 'heat exhaustion' to the S.1 list.

### tooling:F11: The controller layer has no host tests; only 14 scripted simulator scenarios cover it

- **Severity:** medium. **Verdict:** partly.
- **Where:** tests/ (imports); apps/dbound/app.py:11-13; apps/dbound/blackbox.py:8-9; apps/dbound/snd.py:9; tools/sim_smoke.py:98-101,113
- **Evidence:** The tests import only data, mon, battle, world, savefile, notes, art and `ui.pages`. app.py, menus.py (677 lines), fight.py, box.py, scene.py, snd.py and blackbox.py import `utime`, `gc.mem_free` or `picoware.system.buttons`, so CPython cannot load them; they are exercised only through sim_smoke. Paths with no coverage anywhere, confirmed by grep and by reading sim_smoke:
- the options menu and options.json save/load (app.py:297-310);
- the low-battery autosave (LOW_BATT);
- saving from the Start menu, including the `saves` counter rollback at app.py:272-281 — no scenario presses SAVE;
- title, NEW GAME and starter choice;
- the dex screen;
- blackbox log trimming (MAX/KEEP, blackbox.py:23-26) — sim_smoke deletes log.txt before every run, so it never executes;
- all of snd.py — the simulator runs with `--audio silent`, and the 1.6 'default volume 60' claim has no test;
- apps/Dustbound.py start/run/stop error handling — DbScene.py constructs App directly, so the real entry point is only py_compiled;
- fix_picoware_dirs.py, push.py and make_audio.py.
The roadmap claims that are tested: 0.1 (sim oom), 0.2, 1.1, 1.2, 1.4 (when not masked), 1.5 and S.1.
- **Fix:** Add a `tests/stubs/` directory with minimal `utime`, `gc` shim and `picoware.system.buttons` modules plus a fake vm (draw, storage, button, battery, audio), so App, Menus, Fight and Box can be driven headless under CPython. First tests to write: options round-trip and default volume reaching the mixer; low-battery autosave fires once; Start to SAVE writes save.json and save.bak and counts `saves`; blackbox.begin trims a file over 16 KB to about 6 KB; Sound loop re-trigger timing; Dustbound.start with a throwing App logs and returns False. Add sim scenarios 'title' (new game and starter), 'save' and 'options'. Add a synthetic FAT32 image test for fix_picoware_dirs covering fix, restore, refuse and no-op, and a mock-FTP test for push.py's skip logic.
- **Skeptic:** The coverage gap is real: no test imports app, menus, fight, box, scene, snd or blackbox; sim_smoke has no save, options, title or dex scenario; it deletes log.txt before each run and uses --audio silent; DbScene bypasses apps/Dustbound.py. The stated cause is wrong for four modules. I imported them under CPython 3.14: dbound.menus, box, scene, ui and art load with no stubs. Only app and snd fail (utime), and blackbox fails (gc.mem_free), which also takes down fight because it imports blackbox. So Menus, Box and Overworld can be host-tested today with a fake vm/draw; stubs are needed only for utime, gc.mem_free and picoware.system.buttons. The fix is cheaper than described.

### tooling:F12: Repo hygiene: stale worktrees and branches, .claude/ not ignored, no CLAUDE.md, no CI

- **Severity:** medium. **Verdict:** confirmed.
- **Where:** .claude/worktrees/wf_6d99a677-2b6-{1,2,4}; .gitignore
- **Evidence:** `git worktree list` shows three worktrees on branches `worktree-wf_6d99a677-2b6-1`, `-2` and `-4`. Each has one commit titled 'proposal' that touches only apps/dbound/data.py (+20/-9, +11/-6, +7/-7). They are branched from cf78813, one commit behind main, before v1.1.1 rewrote parts of data.py (prizes, NOTES, wild_post). They look like abandoned 1.3 rebalance proposals and are not merged. `.claude/` shows as untracked because .gitignore has no entry for it. There is no CLAUDE.md or AGENTS.md and no `.github/` workflow. sd-backups/ is correctly ignored (4 files from the 2026-11-27 repair). .DS_Store and __pycache__ are ignored and not tracked; .DS_Store exists at the repo root only. tests/sim/shots/ is ignored. main is level with origin/main.
- **Fix:** Before deleting the three proposals, diff them (`git diff main...worktree-wf_6d99a677-2b6-N -- apps/dbound/data.py`) and score each against `balance_sim.py --targets` as input to 1.3. Then run `git worktree remove` and `git branch -D` on them; this is a destructive step that needs the owner's OK. Add `.claude/worktrees/` to .gitignore, or all of `.claude/` if no shared settings are wanted. Add a CLAUDE.md with the commands and invariants listed in the notes. Add a GitHub Actions job running `tools/check.sh --quick` on macOS or Linux with python3; the host tests need no device, and the simulator can only join CI if Picoware's desktop build is fetched and built there.

### tooling:F13: check.sh's compile step uses CPython, so MicroPython-incompatible syntax can pass with --quick

- **Severity:** low. **Verdict:** confirmed.
- **Where:** tools/check.sh:12
- **Evidence:** `python3 -m py_compile apps/Dustbound.py apps/dbound/*.py tests/sim/DbScene.py` ran under Python 3.14.10 here. The device runs MicroPython 1.28 (ROADMAP 0.3). CPython accepts constructs MicroPython rejects, and only the simulator smoke, which `--quick` skips, would catch them. py_compile also writes `__pycache__` into apps/, where install-to-sd.sh has to exclude it.
- **Fix:** When the desktop micropython binary exists, also import every module with it, even under `--quick`; it takes seconds. One way is a small script run by the simulator binary with the stub path, or mpy-cross if it is built. Set `PYTHONDONTWRITEBYTECODE=1` or `PYTHONPYCACHEPREFIX` in check.sh.

### Notes for implementers

- ROADMAP STATUS, Phase 0 (verified against code at e7c0ae0, VERSION v1.1.1). 0.1 black-box log: DONE (apps/dbound/blackbox.py; sim 'oom' passes). 0.2 save hardening: DONE (savefile.py, SAVE_V 2, test_save.py 17/17). 0.3 memory headroom: measurement DONE for v1.1.0; the .mpy switch is DEFERRED, with no .mpy support in push.py or install-to-sd.sh. 0.4 quality gate: DONE, but currently red because of the untracked test_balance.py. 0.5 content-size spike: NOT STARTED; art._tile_cache is still a global keep-everything dict (art.py:147-155) and no decision is written.
- ROADMAP STATUS, Phase 1 and track S. 1.1 storage box: DONE and tested. 1.2 trainer AI: DONE and tested (5 AI tests in test_battle.py). 1.3 starter and boss rebalance: IN PROGRESS and failing. The target code is in tools/balance_sim.py (PARTY_BAND 0.60-0.75, SOLO_SPREAD 0.15, a 70% route guardrail), the test is written but untracked, and all 8 target lines miss. Three stale data.py proposals sit in worktree branches. 1.4 economy: DONE (econ_misses() returns []; the intended run ends with 1,052 caps, the boss prize is 26%). 1.5 dex path: DONE (test_every_dex_entry_can_be_obtained). 1.6 default volume 60: DONE in code (snd.py:24,35; app.py:297) with no test. S.1 Field Notes: DONE (8 notes, test_notes.py 9/9). S.2 to S.7: NOT STARTED (no canteen, kit, hazard or learning-counter code).
- ROADMAP STATUS, later phases: all NOT STARTED. Phase 2 drops A, B and C: data.py still has 5 maps, 10 species, 21 moves, 4 items. Phase 3 (evolution, aimed shots, AI tiers, time of day), Phase 4 (WiFi) and Phase 5 (release): no code.
- COMMANDS. All host tests: `for t in tests/test_*.py; do python3 $t; done` (seconds). Gate: `tools/check.sh --quick`, or without the flag to include the simulator at about 1 minute per scenario and 8-15 minutes in all. Balance: `python3 tools/balance_sim.py --targets | --economy | --curve 6 16 | --starters | --pacing`. Save check: `python3 tools/evaluate_save.py tests/fixtures/save-playtest1.json` and the playtest2 save. Simulator: `python3 tools/sim_smoke.py [names] [--show]`. test_balance.py takes about 3 seconds.
- The test files are plain scripts with a `__main__` runner that stops at the first failing function; there is no pytest config. To see every failure, call the functions individually or add a collecting runner.
- SIMULATOR GOTCHAS. Only one sim_smoke.py can run at a time per PICOWARE tree. It writes scenario.txt, log.txt, save.json and save.bak under /Users/home/Claude/picoware/simulator/sdcard/picoware/dustbound/ (gitignored in picoware) and screenshots plus temporary script files under tests/sim/shots/. Its symlinks in simulator/sdcard/picoware/apps point at the MAIN checkout, so a worktree agent's sim run does not test its own code. Fix F2 first, or run all sim checks serially from main after merging.
- SIMULATOR ISOLATION WORKAROUND. Create a scratch directory with symlinks to picoware's builds, src, app and tools plus a copy of simulator/, and run `PICOWARE=<scratch> python3 tools/sim_smoke.py`. This isolates the SD card only: the copied symlinks still point at main's code, and tests/sim/shots/ is still shared.
- The simulator has a 16 MiB heap and is 64-bit, so it proves flows, not memory. The device is the only judge of memory: about 357 KB heap, a 100 KB framebuffer, lowest free 62.8 KB and lowest largest block 22.7 KB on v1.1.0. Every new module adds to on-device compile memory; source is already 156.5 KB against the 120 KB HARDWARE.md quotes.
- INVARIANTS FOR IMPLEMENTERS. (1) tests/fixtures/save-playtest1.json (v1) and tests/fixtures/playtest2/save.json (v2) must keep loading. New save fields must be optional with defaults in World.from_dict, and unknown keys are dropped on re-save. evaluate_save.py's REQUIRED, V2_KEYS and COUNTERS must be updated with any new key or counter, or it will warn or error. (2) `picoware/dustbound/` holds exactly save.json, save.bak, options.json and log.txt; never add a file. (3) Never create folders on the device (no MKD in push.py, no new storage.mkdir beyond the existing save dir).
- INVARIANTS, continued. (4) Storage paths have no leading slash (`picoware/...`); the audio play_wav path does have one (`/picoware/apps/dbound/wav/`). (5) The package must stay named `dbound`, because `dustbound/` would clash with Dustbound.py on FAT. (6) The game code must run on MicroPython 1.28. The controller modules import utime, gc.mem_free and picoware.system.buttons and cannot be imported under CPython. The pure-logic modules (data, mon, battle, world, savefile, notes, art, ui.pages) must stay importable under CPython for the tests. (7) apps/dbound/sndinfo.py is generated by tools/make_audio.py; edit the generator, not the output. notes.txt must be ASCII with lines of 24 characters or fewer and a checked source in tools/note_sources.py (test_notes enforces this). (8) Balance changes need balance_sim numbers before and after. (9) Treat /Users/home/Claude/picoware as read-only, apart from the gitignored simulator/sdcard scratch area that sim_smoke uses.
- DO NOT RUN in an agent session: tools/push.py without --dry-run (it writes over unauthenticated FTP to a real device, scans the /24 LAN, and writes ~/.config/dustbound/), tools/install-to-sd.sh (it writes to /Volumes/PICOCALC and ejects it), and tools/fix_picoware_dirs.py (raw-disk access under sudo; --restore is the dangerous path, see F3). These need the human and the physical card. I did not run any of them.
- tools/make_audio.py and tools/preview_art.py write into the repo (apps/dbound/wav, sndinfo.py, a preview image). make_audio's output is currently byte-identical to what is committed, so a rerun produces no diff. Because push.py compares WAVs by size only (F5), a pitch or volume edit will not reach the device without `push.py --all`.
- check.sh's py_compile and any plain python3 run write __pycache__ under apps/, tools/ and tests/. These are ignored by git and excluded by the installer. Use PYTHONDONTWRITEBYTECODE=1 in agent runs to keep worktrees clean.
- GIT STATE: main equals origin/main at e7c0ae0 (remote ArdChoille637/dustbound). Untracked: .claude/ and tests/test_balance.py. Three worktree branches hold one 'proposal' commit each on data.py, based on cf78813; they will conflict with v1.1.1's data.py and should be mined for 1.3 ideas and then removed with the owner's consent. There is no CLAUDE.md and no CI. README and ROADMAP already reference tests/test_balance.py as if it were committed.
- SUGGESTED ORDER for the follow-on session. (a) Make the gate honest: F1 (split and commit the economy test, check.sh reports all failures) and F2 (sim isolation), then add CLAUDE.md, the .gitignore entry and CI with --quick. (b) Finish 1.3 in data.py only: a single-file change, so one agent, with iteration parallelised through `balance_sim.py --targets` under different seeds. (c) Add the stub-based controller tests (F11); these are independent files and safe to parallelise. (d) Harden the tools (F3-F6) with a synthetic FAT32 image test; the owner must review anything touching raw-disk code. (e) Sync the docs (F7-F10). Content work (0.5, Drop A) should wait for a device playtest of v1.1.1 plus 1.3.
- My simulator runs rewrote the gitignored scratch files in the picoware simulator SD card and tests/sim/shots/ (the tool's normal behaviour, as the task asked). I created or modified no tracked files in either repo; `git status` in dustbound is unchanged (`?? .claude/`, `?? tests/test_balance.py`). The isolated simulator copy is at <scratch>/pw and can be deleted.
