# Picoware-focused review findings (2026-12-04)

Source: a five-reviewer, two-skeptic review of Dustbound v1.1.1 (`e7c0ae0`), Picoware `dev` (`00bbd7bc`), Picoware v2.6.0 and clockworkpi/PicoCalc. Every finding below was re-traced by a skeptic; the verdict line says what survived. 57 findings: 50 confirmed, 7 confirmed in part, none refuted. [HANDOFF-PICOWARE.md](HANDOFF-PICOWARE.md) refers to them as `area:ID` (for example `upstream:U1`). This is a separate review from [REVIEW-FINDINGS.md](REVIEW-FINDINGS.md), whose IDs differ.

## PicoCalc hardware vs Picoware drivers

Picoware's PicoCalc pin assignments all match the ClockworkPi mainboard schematic, and the FAT32 bugs Dustbound works around are fixed on dev but not in the v2.6.0 release. The real gaps are in semantics: Picoware sends a 0-100 brightness straight into a 16..240 raw PWM register, and the charging flag, keyboard backlight and power-off exist in the C module but not in the picoware.system wrappers. On the Dustbound side, HARDWARE.md has four stale or wrong claims (FAT32 status, keyboard backlight, battery resampling, framebuffer location), SFX lag up to about 0.19 s behind music at 11025 Hz, and the game leaves the system volume changed on exit. I read the single-page schematic as 600 dpi crops, the STM32 firmware in full, and the dev and v2.6.0 drivers; nothing was run on hardware and I did not run the Dustbound test suite.

### HW-01: PicoCalc LCD brightness: Picoware passes 0-100 straight into a raw 16..240 PWM register

- **Severity:** medium · **Lands in:** picoware-upstream · **Skeptic:** confirmed
- **Where:** picoware-dev/src/MicroPython/lcd/lcd_config.h:29; lcd/lcd_mp.c:1446-1457; picoware/applications/settings.py:352; picoware/system/view_manager.py:815

**Evidence.** lcd_config.h:29 defines LCD_MP_SET_BRIGHTNESS as sb_write_lcd_backlight, and lcd_mp_set_brightness passes the Python value through unscaled (draw.py:41 documents it as 0-100). The STM32 treats REG_ID_BKL as a raw 8-bit PWM duty on PA8: lcd_backlight_update() in picocalc_keyboard/backlight.ino does val=(val/16)*16, forces val<16 up to 16 and val>240 down to 240 (LCD_BACKLIGHT_STEP 16, conf_app.h). So Picoware's 100 becomes raw 96 (about 38% duty), the Settings choices 10/20/30 all become 16, 50/60 both become 48, 80/90 both become 80, and low-power mode's set_brightness(10) is the same as 20 or 30. Raw 112..240 is unreachable. v2.6.0 has the same define (picoware/src/MicroPython/lcd/lcd_config.h:29).

**Fix.** Add a PicoCalc-only percent wrapper, e.g. sb_write_lcd_backlight_percent(pct) in PicoCalc/picoware_keyboard/southbridge.c/.h that maps 0-100 onto the firmware's 16..240 range in multiples of 16 (raw = 16 + 16*round(pct*14/100)), and point LCD_MP_SET_BRIGHTNESS at it in lcd/lcd_config.h:29. Leave picoware_southbridge.write_lcd_backlight raw. This makes '100' much brighter than today (raw 240 vs 96), so raise it as an issue with the maintainer first; a compatible alternative is to map 0-100 onto 16..96 in seven distinct steps and add a separate 'boost' range.

### HW-02: Sound effects start up to about 0.19 s late while music plays, because the 2048-frame PWM ring is kept full at 11025 Hz

- **Severity:** medium · **Lands in:** both · **Skeptic:** confirmed
- **Where:** picoware-dev/src/MicroPython/audio/audio.c:722 (AUDIO_STREAM_RING_SIZE 2048), :764 (WAV_MIX_CHUNK 256), audio_wav_core1_entry wait loop; dustbound/tools/make_audio.py:15 (RATE = 11025); dustbound/apps/dbound/snd.py:6

**Evidence.** On RP2 the first active WAV sets the output rate (audio_play_wav: 'First stream: configure PWM at this file's sample rate') and DMA drains one ring entry per source sample (stream_dma_schedule_next, paced by stream_get_dma_rate). Core 1 mixes 256-frame chunks and only waits when used + 256 > 2048, so with music running the ring holds 1792-2048 frames. A newly triggered stream is mixed behind that backlog: 1792..2048 / 11025 Hz = 163..186 ms. All 22 Dustbound WAVs are 8-bit mono 11025 Hz (checked with Python's wave module); blip.wav is only 330 frames (30 ms), so it sounds well after the key press. The format itself is fine: the driver accepts 8/16/24-bit PCM, and the sndinfo.py lengths match the files (battle 132300 frames = 12000 ms, route 160352 = 14544 ms, town 220496 = 19999 ms).

**Fix.** Dustbound: generate the pack at 22050 Hz (RATE in tools/make_audio.py; sndinfo.py's millisecond values do not change), which halves the lag to about 81-93 ms and doubles the pack from roughly 0.6 MB to 1.2 MB; 44100 Hz would give about 41-46 ms. Upstream alternative (one line in audio/audio.c, audio_wav_core1_entry): cap the fill target for WAV mixing, e.g. wait while used > 2*WAV_MIX_CHUNK instead of filling the whole ring. That needs an underrun test on a slow SD card, so do the Dustbound change regardless.

### HW-03: HARDWARE.md's FAT32 section is stale: both bugs are fixed on dev (#389, #441) but still present in the v2.6.0 release

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** dustbound/docs/HARDWARE.md:28-68; README.md:51,71; docs/ROADMAP.md:38-39; tools/push.py; tools/fix_picoware_dirs.py

**Evidence.** dev: fat32_dir_create_unlocked() now calls clear_cluster(file.start_cluster) on the new folder (picoware-dev/src/MicroPython/sd/fat32.c, just after line 2501), and fat32_dir_read_unlocked() range-checks the sequence number ('ord >= 1 && ord <= MAX_LFN_PART && ord == lfn_next', fat32.c:2422-2433). v2.6.0: fat32.c:2378 still computes ((lfn_entry->seq & 0x3F) - 1) * FAT32_DIR_LFN_PART_SIZE with no check, and clear_cluster appears only on the directory-growth path (:1349), not in fat32_dir_create_unlocked (:2436). Timeline from gh: v2.6.0 released 2026-11-04, #389 merged 2026-11-15, #441 merged 2026-11-30, issue #430 closed. HARDWARE.md:67 still says 'The upstream fix would be...' and presents the 7-file limit and 'never add a fifth file' as current facts.

**Fix.** Rewrite the section as version-gated: 'Picoware v2.6.0 and earlier' (bugs present, keep install-to-sd.sh first, push.py's no-mkdir rule, fix_picoware_dirs.py and the four-file save-folder rule) versus 'dev after 2026-11-30 / the first release after v2.6.0' (fixed by jblanked/Picoware#389 and #441, issue #430 closed). Keep every workaround in the tools until a release containing #441 ships, then relax push.py. Update README.md:51 and ROADMAP.md:38 to match.

### HW-04: HARDWARE.md says Picoware has no Python call for the keyboard backlight; it does, in both v2.6.0 and dev

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** partly
- **Where:** dustbound/docs/HARDWARE.md:146; docs/ROADMAP.md:114 (item 4.2)

**Evidence.** picoware_southbridge.read_keyboard_backlight() and write_keyboard_backlight() are registered in picoware-dev/src/MicroPython/PicoCalc/picoware_keyboard/picoware_southbridge.c:97-106 and in the module table; v2.6.0 has them at picoware_southbridge.c:92-106. The same module also has is_battery_charging, is_power_off_supported, write_power_off_delay and reset. What is missing is only a vm-level wrapper. Firmware semantics (backlight.ino kbd_backlight_update): the value is rounded down to a multiple of 32, anything below 32 becomes 0, and anything above 240 becomes 0, so writing 255 turns the backlight off; the usable values are 0 and 32..224. Reset default is 0 (reg.ino).

**Fix.** Correct HARDWARE.md:146 and mark ROADMAP 4.2 as unblocked. If Dustbound uses it, call 'from picoware_southbridge import read_keyboard_backlight, write_keyboard_backlight' inside try/except (the module is absent on the desktop simulator and other boards), write only 0 or 32..224, save the read-back value at start and restore it in App.stop() as is done for screen brightness.

**Skeptic's correction.** The doc error is real: read/write_keyboard_backlight are exported on dev (picoware_southbridge.c:97-111,150-151) and v2.6.0 (:92), while HARDWARE.md:146 says no Python call exists. But the firmware semantics are misread. kbd_backlight_update does val=(val/32)*32 before the >240 test (backlight.ino:34-45), so 255 becomes 224 and stays on; the >240 branch is unreachable from a single-byte write. Values 1-31 turn it off; 32-255 map to 32..224. Drop the 'writing 255 turns it off' rule from the fix.

### HW-05: Battery charging flag is decoded in C but not exposed on vm.battery

- **Severity:** low · **Lands in:** picoware-upstream · **Skeptic:** confirmed
- **Where:** picoware-dev/src/MicroPython/picoware/system/battery.py:86-131; PicoCalc/picoware_keyboard/picoware_southbridge.c:73-79

**Evidence.** The STM32 sets bit 7 of REG_ID_BAT (0x0B) when PMU.isCharging() is true (picocalc_keyboard.ino sync_bat() and check_pmu_int(), refreshed every 20 s). picoware_southbridge.is_battery_charging() tests raw & 0x80, and get_battery_percentage() correctly masks with 0x7F. But Battery in battery.py only has percentage, voltage, time_remaining and has_voltage, and no .py file under picoware/ references is_battery_charging. Battery.voltage also returns a constant 4200 on PicoCalc (battery.py fall-through), so sample() never produces time_remaining there.

**Fix.** Add an is_charging property to Battery in picoware/system/battery.py that returns picoware_southbridge.is_battery_charging() on PicoCalc and False elsewhere, and show it in the system battery indicator. Caveat for the docstring: the firmware also sets bit 7 on the charge-done and battery-insert interrupts until the next 20 s sync, and reports 0 with bit 7 clear when no cell is fitted. Real voltage is not reachable from the Pico: the AXP2101 is on the STM32's second I2C bus (PB10/PB11) and no register carries it.

### HW-06: Keyboard backlight has no setting or wrapper in Picoware, and a raw write of 255 switches it off

- **Severity:** low · **Lands in:** picoware-upstream · **Skeptic:** partly
- **Where:** picoware-dev/src/MicroPython/PicoCalc/picoware_keyboard/southbridge.c:232-240; picoware/system/settings.py:31-63; picoware/applications/settings.py:132-142

**Evidence.** sb_write_keyboard_backlight() forwards the byte unchanged. In backlight.ino, kbd_backlight_update() does val=(val/32)*32; if(val<32) val=0; if(val>240) val=0, so 241-255 turn the LEDs off rather than to maximum. No .py file under picoware/ calls write_keyboard_backlight, and Settings has screen_brightness but no keyboard-backlight entry. The hardware is present: KEY_BL on STM32 PC8 drives a TPS6116x boost from BLDO2 with R601 20 ohm (schematic page 1, KEY block).

**Fix.** Add a keyboard_backlight setting (levels 0-7) to picoware/system/settings.py and a row in picoware/applications/settings.py, apply it at boot in view_manager.py beside draw.set_brightness (line 178), and add a helper in southbridge.c that maps level to level*32 so the value can never exceed 224. Gate it on the PicoCalc board id.

**Skeptic's correction.** The missing setting/wrapper is real (no keyboard_backlight reference anywhere under picoware/). The headline hazard is wrong: (255/32)*32 = 224, which is not >240, so a raw 255 gives the maximum level, not off (backlight.ino:38-41). Only 1-31 turn it off. The level*32 helper is still reasonable but is not guarding against a real fault. Schematic details (PC8, TPS6116x, R601) were not checked; firmware does drive PC8.

### HW-07: Southbridge firmware version register (0x01) is not readable from Picoware

- **Severity:** low · **Lands in:** picoware-upstream · **Skeptic:** confirmed
- **Where:** picoware-dev/src/MicroPython/PicoCalc/picoware_keyboard/southbridge.h:35-42

**Evidence.** southbridge.h defines registers 0x04, 0x05, 0x08, 0x09, 0x0A, 0x0B and 0x0E only. The STM32 answers REG_ID_VER (0x01) with [0x00, BIOSVERSION] where BIOSVERSION is 0x16 (conf_app.h; picocalc_keyboard.ino receiveEvent). Unknown registers return [0,0], which is how sb_is_power_off_supported() detects old firmware (southbridge.c:242-250), so several features already depend on the firmware revision with no way to display it.

**Fix.** Add '#define SB_REG_VER (0x01)' and sb_read_firmware_version() (return buffer[1]) to southbridge.h/.c, register firmware_version() in picoware_southbridge.c, and show it in the Settings/About view as major.minor (high nibble.low nibble, so 0x16 = 1.6).

### HW-08: Dustbound battery handling: doc says 5-minute resampling, no-battery shows as 0%, and charging is ignored

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** dustbound/docs/HARDWARE.md:12; apps/dbound/app.py:38,214-248; apps/dbound/scene.py:108-114

**Evidence.** (a) HARDWARE.md:12 says Picoware resamples every 5 min. On dev, Battery.percentage does a live I2C read on every access (battery.py:129-131); the 5-minute timer only feeds the voltage estimate. The actual staleness is the STM32's 20 s refresh (check_pmu_int). (b) The firmware reports 0 when no cell is fitted (sync_bat: pcnt < 0 becomes 0) and sb_read_battery() also returns 0 on an I2C failure (southbridge.c:188-196); scene.py:108-114 draws that as a red '0%'. (c) app.py:244 autosaves when 0 < batt <= 6 with the charging bit already masked off, so 'Battery low!' fires while plugged in and charging. The 6% threshold itself is sound: the firmware powers off only after four consecutive 20 s readings of 0% (battery.ino low_bat) and sets the AXP gauge shutdown threshold to 1%; its own notes put 5% at about 3.5 V. The '0 <' guard does mean no autosave happens during the final 60-80 s at a true 0% if the 1-6% window was spent in a battle or menu.

**Fix.** Fix the wording at HARDWARE.md:12 (live read; STM32 updates every 20 s; 0 means no battery or a read failure). In read_battery(), also try picoware_southbridge.is_battery_charging() inside try/except and keep self.charging; skip the low-battery message while charging, show a charging mark in the HUD, and hide the gauge when the reading is 0 and not charging. Consider running the low-battery check when a battle ends as well as on the 30 s world idle.

### HW-09: Dustbound changes the global audio volume and never restores it on exit

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** dustbound/apps/dbound/snd.py:35,60-66; apps/dbound/app.py:260-266

**Evidence.** Sound.__init__ calls set_volume(60) (snd.py:35), which sets the static audio_volume in Picoware's audio.c through audio_mp_set_volume. vm.audio is one object kept for the whole session (view_manager.py:234-240), and neither settings.py nor view_manager.py has a volume setting that would reset it (no 'volume' match in either). App.stop() restores brightness (app.py:263-265) but not volume, so every app run afterwards plays at Dustbound's level until reboot. The old value is readable: audio_mp_attr returns audio_get_volume() for the 'volume' attribute on dev (audio_mp.c:64-66) and v2.6.0 (audio_mp.c:64-65).

**Fix.** In Sound.__init__ record self.sys_vol = getattr(vm.audio, 'volume', None) before the first set_volume, and in Sound.stop() (or App.stop()) call self.a.set_volume(self.sys_vol) when it is not None, guarded like the other audio calls.

### HW-10: Dustbound's SCREEN option collapses to identical levels when system brightness is 50 or lower

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** dustbound/apps/dbound/app.py:251-259; docs/HARDWARE.md:11

**Evidence.** set_brightness() sends v * sys_bright // 100 with v in 100/80/60/40. The STM32 rounds down to multiples of 16 with a floor of 16 (backlight.ino lcd_backlight_update). With system brightness 100 the four options give raw 96/80/48/32 (distinct). At 50 they give 48/32/16/16, and at 30 or below all four give 16, so the option does nothing. HARDWARE.md:11 describes the result as a percentage of system brightness and cites only the register, not its range.

**Fix.** Until HW-01 lands upstream, pick the four levels so they land on distinct multiples of 16: compute the raw target as max(16, (v * sys_bright // 100) // 16 * 16) and, if two neighbouring options collide, step the lower one down by 16 while it stays at or above 16; grey out options that cannot differ. Document in HARDWARE.md that the register is a raw PWM duty in steps of 16 (16..240) and that Picoware currently passes 0-100 unscaled. Re-check when HW-01 is merged, because the mapping will change.

### HW-11: Memory section assumes the framebuffer is on the MicroPython heap, but Picoware's default LCD mode keeps it in PSRAM

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** dustbound/docs/HARDWARE.md:72,88,108-109; docs/ROADMAP.md:134

**Evidence.** Picoware's default is lcd_mode 0 = PSRAM in both dev and v2.6.0 (picoware/system/settings.py:31; PicoCalc/picoware_lcd/picoware_lcd.c:49 on dev, :25 on v2.6.0). Only HEAP mode allocates the 320x320 RGB332 buffer with m_tracked_calloc (dev picoware_lcd.c:340; v2.6.0 :146). In PSRAM mode picocalc_lcd_blit writes spans to the ESP-PSRAM64H (picoware_lcd.c psram_write_span branch). HARDWARE.md:72 and :108 state the 100 KB framebuffer is in the heap, and :88 says PSRAM 'is not needed'. Which mode the playtest device used is not recorded anywhere I could find (no settings file in sd-backups/).

**Fix.** Check Settings > LCD Mode on the device and record it next to the measurements. If it was HEAP, say so and note that default-mode users have about 100 KB more heap; if it was PSRAM, remove the framebuffer from the '256 KB in use' breakdown and drop the 'PSRAM is not needed' sentence. Optionally have blackbox.begin() log the mode (Settings(storage).lcd_mode) on the '== start' line so future logs are self-describing.

### Worth preserving

- Every PicoCalc pin and bus in Picoware dev matches the schematic: LCD on SPI1 GP10-15, SD on SPI0 GP16-19 with active-low detect on GP22, southbridge on I2C1 GP6/GP7 at 0x1F, PSRAM on GP2-5/20/21, audio on GP26/27. No wrong-pin or wrong-register bugs were found.
- Picoware's southbridge module already decodes the battery register correctly (percentage masked with 0x7F, charging on bit 7) and already has keyboard backlight, power-off and reset calls, so the upstream gaps are thin Python wrappers rather than new drivers.
- Dustbound guards every hardware call and restores system screen brightness on exit (app.py:260-266); the same pattern is what the volume fix in HW-09 needs.
- Dustbound's sound pack matches the PWM driver exactly: all 22 files are plain PCM, 8-bit mono, one sample rate, with no extra chunks, and the loop lengths in sndinfo.py equal the real file lengths to the millisecond.
- The 6% autosave threshold sits safely above the firmware's behaviour (hard power-off only after four consecutive 0% readings, gauge shutdown at 1%), and savefile.py's save.bak scheme covers the unannounced power-off paths the firmware has.
- The user's FAT32 analysis in HARDWARE.md was accurate for v2.6.0 down to the function names, and the merged fixes on dev implement exactly the two changes that document proposed.
- The upstream apps_unfrozen copy of Dustbound is byte-identical to the local source tree, so the two repositories are currently in step.

## Dustbound as a Picoware app

Upstream dev and apps are byte-identical (Dustbound.py, 16 dbound/*.py, notes.txt, 22 wavs; data.py VERSION = "v1.1.1"). The maintainer has not touched the app since merge commit 12ca742, so nothing upstream is missing locally. Every Picoware API Dustbound calls has the same signature on v2.6.0 and dev; nothing breaks on either.

The real problems are around the app, not in the copy:
- **Version:** both manifests say "1.0" while the code is v1.1.1, and nothing checks this.
- **Balance:** the shipped v1.1.1 fails its own balance targets (tests/test_balance.py is untracked and failing; Gilla and Burrowl parties win 0% against the boss).
- **App Store on v2.6.0:** the store creates dbound/ and wav/ on the device with storage.mkdir, which is exactly the path that hits FAT32 bug #430 on the released firmware. The clear_cluster fix and #441 are on dev only.
- **Docs:** README, HARDWARE.md and ROADMAP.md still describe the pre-merge world.
- **Fork:** its dev branch has diverged from upstream and has no upstream remote.
- **Test gate:** the simulator smoke run only targets v2.6.0.

Upstream candidates, in order of readiness: the CircuitPython/SDK LFN-ordinal fix (patch already exists as fork commit f86bf9a6), ftp-server login and on-screen warning, an on-device FAT32 regression script, and a keyboard-backlight wrapper.

Not done: I did not build or run the dev simulator, did not read the PicoCalc schematic, and could not see the jblanked.com App Store backend, so how manifest.json reaches the store is unconfirmed.

### F1: Manifest version is "1.0" while the shipped app is v1.1.1; no rule ties the two together

- **Severity:** medium · **Lands in:** both · **Skeptic:** confirmed
- **Where:** picoware-dev/builds/MicroPython/apps_unfrozen/manifest.json (Dustbound entry, "version": "1.0"); picoware-dev/builds/MicroPython/apps/manifest.json:534; apps/dbound/data.py:5

**Evidence.** data.py:5 is VERSION = "v1.1.1" in both trees, and strings on builds/MicroPython/apps/dbound/data.mpy shows v1.1.1. Both manifests list Dustbound with "version": "1.0". The App Store compares the cached app version with the server's (app_store.py:278 posts current_version to /api/apps/check_updates/; line 373 does the per-app check), so the version string is what tells installed users an update exists. Across all 93 manifest entries the versions are 89 x "1.0", 2 x "1.1", "3.0" and "1.13"; there is no three-part precedent. Manifest keys are exactly title, description, file_structure, version.

**Fix.** Dustbound: make data.VERSION the single source and derive the manifest version from it in the sync tool (strip the "v"). The check must fail when the manifest version differs from data.VERSION. Upstream: the next Dustbound PR bumps the entry's version. Because no entry uses three parts and the server-side comparison is not in the repo, say in the PR body which string was chosen ("1.1.1", or two-part such as "1.2") and ask the maintainer to confirm it triggers an update.

### F2: Upstream ships v1.1.1, which fails Dustbound's own balance targets; the test that shows it is untracked

- **Severity:** medium · **Lands in:** both · **Skeptic:** partly
- **Where:** tests/test_balance.py (untracked: git status shows ?? tests/test_balance.py); docs/ROADMAP.md item 1.3; upstream dbound/ at v1.1.1

**Evidence.** python3 tests/test_balance.py raises AssertionError "1.3 balance targets missed": Gilla Lv9-10 party wins 0%, Burrowl 0%, Tinker 18% (target 60-75%); solo Lv14 spread 83 points (target <= 15); Burrowl vs moe 40% (target >= 70%). ROADMAP 1.2 records that the smarter trainer AI cut the Tinker party's win rate against Vex from 90% to 19%, and 1.3 (rebalance) is still listed as next. The upstream copy is byte-identical to this tree, so this is the build App Store users get. The script prints the traceback but exits 0, and README.md already cites tests/test_balance.py as holding the targets although it is not committed. These are AI-vs-AI numbers with no items; a human with items does better.

**Fix.** Dustbound: finish roadmap 1.3 until test_balance.py passes, commit the test, and make it exit non-zero on failure (tools/check.sh relies on set -e). Release that as v1.1.2 and make it the first sync PR to jblanked/Picoware dev (one app, topic branch, manifest version bumped). The sync tool must refuse to stage a PR unless tools/check.sh passes.

**Skeptic's correction.** The numbers reproduce exactly (0/0/18% party, spread 25/36/71/83, Moe 40%), the test is untracked, and the upstream copy is byte-identical (diff -rq). One claim is false: python3 tests/test_balance.py exits 1, not 0 (the AssertionError is uncaught), so no exit-code fix is needed and tools/check.sh is already blocked by it. Severity is medium: these are AI-vs-AI results with no items, and E5 rates the same issue medium.

### F3: App Store install on released firmware v2.6.0 creates dbound/ and wav/ on the device, the exact case that triggers FAT32 bug #430

- **Severity:** medium · **Lands in:** both · **Skeptic:** partly
- **Where:** picoware-dev/src/MicroPython/picoware/applications/applications/app_store.py:773-776 (same function in v2.6.0); /Users/home/Claude/picoware/src/MicroPython/sd/fat32.c:2378; README.md Install section

**Evidence.** __download_next_file does: dir_path = parent of file_path; if not storage.exists(dir_path): storage.mkdir(dir_path). So the store creates picoware/apps/dbound (17 files plus the wav dir) and dbound/wav (22 files) on the device. In v2.6.0 fat32.c the only clear_cluster call is at line 1349 (directory extension), not in directory creation, and line 2378 still has the unchecked offset = ((lfn_entry->seq & 0x3F) - 1) * FAT32_DIR_LFN_PART_SIZE. On dev, directory creation clears the cluster (fat32.c:2515) and the ordinal is range-checked (2433). gh release list shows v2.6.0 (2026-11-04) is the latest, so neither fix is released. Issue #430 documents failure at the 8th file in such folders on a card with stale data. Separately, snd.py:31 silently disables all sound if town.wav is missing, so a partial install looks like a working but silent game.

**Fix.** Upstream: nothing new to code for MicroPython; ask the maintainer (in the next PR body) for a release containing #389 and #441, since that is what makes the store install safe. Dustbound: (1) README Install gains an 'App Store' path that states the minimum firmware (first release after v2.6.0) and keeps the Mac install for v2.6.0. (2) Add a cheap startup self-check in Dustbound.py/blackbox: after begin(), check storage.exists for each expected dbound module and wav (list generated by the sync tool into sndinfo.py or a small files table) and write one 'install incomplete: <n> files missing' line to log.txt; show it on the title screen. (3) tools/fix_picoware_dirs.py already repairs such folders; link it from the new README section.

**Skeptic's correction.** The code path is real: app_store.py:773-776 (dev and v2.6.0) creates missing folders on the device; v2.6.0 fat32_dir_create_unlocked (:2436) does not clear the cluster and :2378 is unchecked; v2.6.0 is the latest release. snd.py:31 goes silent without town.wav. But failure needs stale data in the newly allocated cluster, so it is card-dependent, not certain, and whether a v2.6.0 store install fails for Dustbound was not reproduced. Whether the live store serves Dustbound to v2.6.0 devices is server-side and unknown.

### F4: Sideloaded .py and App Store .mpy can coexist on the card: duplicate menu entry, and the stale .py wins the import

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** picoware-dev/src/MicroPython/picoware/system/app_loader.py:114-124; picoware-dev/tools/freeze-all.sh:22-44; picoware-dev/builds/MicroPython/apps/manifest.json:537; tools/install-to-sd.sh:11; tools/push.py collect()

**Evidence.** freeze-all.sh copies apps_unfrozen to apps, compiles every .py (except __init__.py and files using @micropython.native/viper) to .mpy and deletes the .py; the frozen manifest lists picoware/apps/Dustbound.mpy and dbound/*.mpy. install-to-sd.sh and push.py copy .py files into the same picoware/apps/ folder. list_available_apps appends a name for every .py and every .mpy, so a card holding both shows Dustbound twice. ROADMAP 0.3 already records that a .py beside a .mpy wins the import, so a store update would be shadowed by the older sideloaded source. Neither tool mentions .mpy.

**Fix.** In install-to-sd.sh and push.py, before copying, detect Dustbound.mpy or dbound/*.mpy at the destination and remove them (push.py: FTP DELE; install: rm) with a printed note; never leave both forms. Document in README that the store build is .mpy and the dev tools install .py. Update ROADMAP 0.3: upstream already ships .mpy, so the '.mpy deferred' decision now applies only to the sideload path, and the v1.1.0 heap numbers were measured on .py.

### F5: Dustbound docs predate the merge: no App Store install, fixes described as hypothetical, and a wrong claim about the keyboard backlight

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** docs/HARDWARE.md:67-68 and 'Not used yet' section; README.md Install section; docs/ROADMAP.md:39, 140 and Phase 4.2

**Evidence.** grep for 'app store', '#439', 'upstream', 'jblanked' in README.md and docs/ finds only HARDWARE.md:67 ("The upstream fix would be to clear_cluster()..."), ROADMAP.md:39 (issue #430) and the licence line. PR #441 merged 2026-11-30 and #430 is closed. HARDWARE.md says of the keyboard backlight "Picoware exposes no Python call for it", but picoware_southbridge.c:150-151 exports read_keyboard_backlight and write_keyboard_backlight (present in v2.6.0 too: 5 matches in that file). ROADMAP 'Picoware changes upstream' risk says nothing about Dustbound itself living upstream.

**Fix.** README: state that Dustbound ships in Picoware (PR #439, apps_unfrozen/Dustbound.py + dbound/) and add the App Store install path. HARDWARE.md: rewrite the SD section by firmware version (v2.6.0 has both bugs; dev has #389 and #441; unreleased as of 2026-12-04), and correct the backlight line to 'available as picoware_southbridge.write_keyboard_backlight (PicoCalc only), no vm-level wrapper'. ROADMAP: add an 'Upstream sync' rule to 'Rules for every phase' (each tagged release goes to jblanked/Picoware dev via the sync tool) and unblock 4.2.

### F6: The fork's dev branch has diverged from upstream dev and the fork clone has no upstream remote

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** /Users/home/Claude/picoware-fork (git remote -v, origin/dev)

**Evidence.** git remote -v lists only origin = ArdChoille637/Picoware. origin/dev tip is 3bac04a8 'Add Dustline: isometric wasteland crawl', the user's own commit from closed PR #438 (head branch 'dev'). git merge-base --is-ancestor 12ca742 origin/dev fails, so the fork's dev does not contain the commit upstream actually merged. Upstream dev is at 00bbd7b (2026-12-03) with later work (#446, #449, subtree merges). PR #438 (two apps from the fork's dev) was closed one minute after #439 merged; the accepted PRs were one app each from topic branches (add-dustbound, add-dustline, fix/fat32-lfn-bounds). CONTRIBUTING.md says to branch off, not use main, and target dev.

**Fix.** In the sync tool and a short workflow note in dustbound docs: add remote 'upstream' = https://github.com/jblanked/Picoware.git, always fetch upstream dev and cut the PR branch from upstream/dev (never from the fork's dev or main). Reset the fork's dev to upstream/dev once, with the user's go-ahead since it is a force-push. One topic branch per PR, one app or one fix per PR.

### F7: Simulator smoke gate only runs against v2.6.0; dev restructured the view manager and nothing exercises Dustbound there

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/sim_smoke.py:24-26; tools/check.sh:15; picoware-dev/src/MicroPython/picoware/system/view_manager.py:3-6

**Evidence.** sim_smoke.py takes one PICOWARE path (default ~/Claude/picoware, v2.6.0) and uses its builds/MicroPython/desktop/micropython and simulator/sdcard. On dev, ViewManager is now 'class ViewManager(view_manager.ViewManager)' over a native module (src/MicroPython/view_manager/view_manager_mp.c, plus a Desktop variant) with a __setattr__ router, AppLoader gained locks and app tasks, and Time/Battery got __deinit. By reading, the properties Dustbound uses (draw, storage, button, audio, has_audio, battery, time, back) exist on both and run() still resets input after each frame, but no dev simulator is built, so this was not run.

**Fix.** Make sim_smoke.py accept a list (for example PICOWARE_TARGETS=path1:path2 or --picoware repeated) and have check.sh run every scenario against each built simulator, naming the target in the output. Build a dev simulator in a separate writable clone (tools/micropython-desktop.sh, then run-micropython-desktop.sh --headless) and make 'passes on both v2.6.0 and dev' a precondition of the sync tool.

### F8: Dustbound has no board or screen-size guard although dev's store serves many non-320x320 boards

- **Severity:** low · **Lands in:** both · **Skeptic:** confirmed
- **Where:** apps/Dustbound.py:19-34; apps/dbound/ui.py:53 (fr(0, 0, 320, 320, c)), TEXT_Y = 224; picoware-dev/src/MicroPython/audio/audio_config.h

**Evidence.** start() builds the app unconditionally and ui.py hard-codes a 320x320 layout. Dev builds firmware for Cardputer, Waveshare 1.28/1.43/2.06/3.49, CrowPanel, Flipper Zero, Poom and others (builds/MicroPython/*.bin, audio_config.h board blocks). Other upstream apps branch on board (lathecalc/ui.py:54-63, eggtimer.py:810, Nostromo.py:96). The manifest has no board field (keys are only title, description, file_structure, version), so the description text is the only filter. Audio paths are fine on ESP32 boards: audio.c:2670-2674 prepends AUDIO_SD_ROOT.

**Fix.** In Dustbound.start(), read view_manager.draw.size; if it is not at least 320x320, show a one-line alert ('Dustbound needs a 320x320 screen') via view_manager.alert and return False. Keep 'for the PicoCalc' at the front of the manifest description. No upstream code change needed.

### U1: CircuitPython and SDK FAT32 driver copies still have the unchecked LFN ordinal stack overflow

- **Severity:** high · **Lands in:** picoware-upstream · **Skeptic:** confirmed
- **Where:** picoware-dev/src/SDK/Picoware/src/system/drivers/fat32.c:1936,1982,1992; src/CircuitPython/PicoCalc/shared-module/picoware_vfs/fat32.c:1991,2037; src/CircuitPython/PicoCalc/shared-bindings/picoware_sd/fat32.c:1990,2036; src/CircuitPython/PicoCalc/shared-bindings/picoware_vfs/fat32.c:1990,2036

**Evidence.** All four copies on dev still declare char filename[FAT32_MAX_FILENAME_LEN + 1] (256 bytes) and compute int offset = ((lfn_entry->seq & 0x3F) - 1) * FAT32_DIR_LFN_PART_SIZE; lfn_to_str(lfn_entry, filename + offset) with no range check, then strcpy into dir_entry->filename. This is bug 2 of #430, fixed only in src/MicroPython/sd/fat32.c by #441 (dev lines 2375, 2422-2444, 2452-2453). PR #441's body says the copies were left out, and its third commit is 'Limit this PR to the MicroPython driver'. These copies do clear the cluster on directory create (CircuitPython :2100/:2099, SDK :2045), so bug 1 does not apply to them, but they lack sector_looks_initialised entirely.

**Fix.** Open a follow-up PR to dev from a new topic branch off upstream/dev (for example fix/fat32-lfn-bounds-cp-sdk) by cherry-picking fork commit f86bf9a6 from branch fix/fat32-lfn-ordinal-bounds (4 files, +64/-20) and rebasing. Keep the PR to those four files and reference #430 and #441. Test: the harness already keeps these copies in /Users/home/Claude/picoware-issues/fat32-host-harness/devcopies/; build each with build.sh-style clang + ASan against shim_sd.c, run test_longname.c (247/248/255-char names) and mkimg.py lfn:SEQ images with ordinals 0, 21 and 63, and put the before/after table in the PR body as #441 did.

### U2: ftp-server accepts every command with no login at all and gives no on-screen warning

- **Severity:** medium · **Lands in:** picoware-upstream · **Skeptic:** confirmed
- **Where:** picoware-dev/builds/MicroPython/apps_unfrozen/ftp-server.py:79-89, 211-215, 281-309, 387-391

**Evidence.** _process_command answers USER with 331 and PASS with 230 unconditionally and keeps no logged-in state; STOR, DELE, MKD and RMD run for any client whether or not it sent USER/PASS. _resolve_path roots at '/', the whole VFS, not just the SD card. The status screen draws only 'FTP SERVER', IP, PORT, HW and 'BACK = STOP'. Dustbound's README and push.py docstring already have to warn that anyone on the LAN can write the card while the app is open.

**Fix.** One small PR to builds/MicroPython/apps_unfrozen/ftp-server.py (bump its manifest version): (1) add self.authed, set by PASS; reject every command except USER, PASS, QUIT, SYST and FEAT with '530 Not logged in' until then. (2) Optional password read from a settings file (for example picoware/settings/ftp.json); when none is set, keep today's behaviour but draw 'NO PASSWORD - anyone on this WiFi can write files' on the status screen. (3) Leave path rooting alone, or as a separate PR. Test: desktop simulator with a host ftplib script (commands before login get 530; STOR/RETR round trip after login), and tools/push.py against the patched app on the device.

### U3: No FAT32 regression test exists upstream; contribute the #430 reproduction as an on-device script

- **Severity:** low · **Lands in:** picoware-upstream · **Skeptic:** confirmed
- **Where:** picoware-dev/tests/ (sd.py exists; no CI: no .github directory); /Users/home/Claude/picoware-issues/fat32-host-harness

**Evidence.** The repo has no .github directory and tests/ holds on-device scripts (tests/sd.py, tests/audio_wav.py and others) run by hand. The only reproduction of #430 is the user's private host harness (test.c, test2.c, test3.c, test_longname.c, test_regress.c with stubs/ and shim_sd.c). PR #441's evidence table came from it.

**Fix.** Offer tests/sd_dirs.py in the existing style: mkdir a fresh folder, create 20 files with 13-character names, listdir and assert all 20 are present and readable, create one 255-character name, then remove everything and rmdir. Mention in the PR body that the host ASan harness exists and offer it as tools/fat32-host-test/ only if the maintainer wants it; a build system addition is a bigger ask than a script.

### U4: Keyboard backlight has a native binding but no board-neutral Python API

- **Severity:** low · **Lands in:** picoware-upstream · **Skeptic:** confirmed
- **Where:** picoware-dev/src/MicroPython/PicoCalc/picoware_keyboard/picoware_southbridge.c:97-111,150-151; picoware-dev/src/MicroPython/picoware/system/input.py

**Evidence.** picoware_southbridge exports read_keyboard_backlight and write_keyboard_backlight (register SB_REG_BK2 0x0A, southbridge.h:39). grep for keyboard_backlight, kbd_backlight or set_keyboard_brightness across src/MicroPython/picoware/*.py returns nothing, so apps must import the PicoCalc-only module directly. Dustbound roadmap 4.2 is waiting on this.

**Fix.** Small PR: add a keyboard_brightness property (getter and setter) on picoware/system/input.py's Input, guarded by board ID, calling picoware_southbridge.read/write_keyboard_backlight on PicoCalc and doing nothing elsewhere; make it a no-op in the Desktop simulator module. Add tests/keyboard_backlight.py in the style of tests/brightness.py. Dustbound can meanwhile call picoware_southbridge directly inside try/except, like its other hardware hooks.

### S1: Specification for tools/upstream_sync.py (stage a Picoware PR branch and check for drift)

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/ (new file upstream_sync.py; hook into tools/check.sh)

**Evidence.** Today the copy is manual; upstream and local are identical only because nothing has changed since 12ca742. The moving parts are confirmed: source builds/MicroPython/apps_unfrozen/Dustbound.py and dbound/ (no __init__.py, includes notes.txt and wav/*.wav); manifest builds/MicroPython/apps_unfrozen/manifest.json, a JSON list with 4-space indent where each entry has title, description, file_structure (paths prefixed picoware/apps_unfrozen/), version; the .mpy mirror builds/MicroPython/apps/ and its manifest are regenerated by the maintainer's tools/freeze-all.sh (hard-coded /Users/user/... paths, rm -rf apps, sed rewrite) and were not part of PR #439's 41 files.

**Fix.** Implement two subcommands.

check [--picoware PATH] [--ref upstream/dev]: read-only. (a) Compare apps/Dustbound.py and every file under apps/dbound (excluding __pycache__, .DS_Store, ._*) byte-for-byte with PATH/builds/MicroPython/apps_unfrozen (via git show REF:path so no checkout is needed). (b) Load the manifest at REF, find title == 'Dustbound', and assert file_structure equals the sorted local file set with the picoware/apps_unfrozen/ prefix. (c) Assert the entry's version equals data.VERSION without the 'v'. (d) Print the upstream VERSION parsed from data.py. Exit 0 in sync, 1 on drift with a per-file list (only-local, only-upstream, differs), 2 if the clone is missing. With --expect-ahead, drift is allowed only if local VERSION is greater than upstream's, so check.sh can run it between releases.

stage --fork ~/Claude/picoware-fork [--branch dustbound-vX.Y.Z]: refuse unless tools/check.sh passed, the dustbound tree is clean and tagged at data.VERSION, and the fork worktree is clean. Ensure remote 'upstream' exists, fetch upstream dev, create the branch from upstream/dev in a git worktree (never switch the user's checked-out branch). Mirror apps/ into builds/MicroPython/apps_unfrozen/ (delete upstream files that no longer exist locally, only under Dustbound.py and dbound/). Rewrite only the Dustbound manifest entry (file_structure regenerated in the existing order: entry file, then sorted paths; version bumped; description from a constant in the tool) and keep the rest of the file byte-identical (edit the text span of that entry; do not re-dump the whole JSON). Do not touch builds/MicroPython/apps/. Make one commit titled 'Dustbound vX.Y.Z: <summary>', print the diff stat and a ready PR body (what changed, device and simulator testing, manifest version), then stop. No push and no PR creation without the user.

Per release, bump: data.VERSION, the manifest 'version', and file_structure whenever a file is added, removed or renamed. Change description only if the pitch changes. title must stay 'Dustbound' (it is the lookup key and the menu name).

### Worth preserving

- Upstream and local copies are exactly in step today, including the sound pack and notes.txt, and the manifest file_structure matches the local file set one-for-one (40 entries).
- Dustbound touches Picoware through a very small surface (five native draw calls, three audio calls, eight storage methods, button constants, battery, time, Settings), and every one is unchanged between v2.6.0 and dev. Keep the Gfx and Sound wrappers as the only contact points.
- Every hardware call is guarded with try/except and a fallback, so the game degrades instead of crashing on a missing feature; worth keeping as boards multiply upstream.
- The package name dbound/ (not dustbound/) avoids the FAT case-insensitive collision with the entry module, and the save folder picoware/dustbound/ is outside picoware/apps/, so App Store deletes and updates never touch saves.
- The save folder is deliberately held to four files to stay inside the first directory sector on unfixed firmware; keep that rule until a release with #389 and #441 is the documented minimum.
- The black-box log (picoware/dustbound/log.txt) gives real device heap numbers and tracebacks; it is the right place to add the install self-check.
- The FAT32 host harness with ASan and stale-data images produced the evidence table that got #441 merged without review questions; reuse the same Problem / Change / Testing PR format for the CircuitPython/SDK follow-up.
- The accepted PR shape (one app or one fix, topic branch, base dev, manifest updated in the same commit) is proven by #439, #440 and #441; the sync tool should reproduce it exactly.
- tools/push.py never creates folders and verifies sizes after upload, which is the correct behaviour against unfixed firmware and should stay even after a fixed release.

## Rules engine and the 1.3 rebalance

The rules engine (battle.py, mon.py, fight.py) is sound: I found no crash, dead-end state or MicroPython/CPython divergence, only three low-severity edge cases. The real problem is 1.3: main's data misses 8 balance targets, so the untracked tests/test_balance.py fails and blocks tools/check.sh.

- **The targets are reachable.** All three leftover proposals meet every target on seeds 1-8 once hand-ported onto main; the 60-75% party band is achievable despite 1.2's smarter AI.
- **None of the three applies cleanly.** They were cut before 1.4/1.5, so the Boss Vex hunk is rejected by git apply and must be ported by hand, keeping reward 25 and the new "after" text.
- **Recommended path:** proposal 4 (7 lines, keeps 1.2's boss moves and heal), optionally with Burrowl learning Zap@7 and Rend@10 instead of Rend@7.
- **The test is fit for check.sh.** It is deterministic (seeded random.Random) and takes about 2.6 s. It has no upper bounds, though, so a trivial boss passes.
- **Upstream is affected.** Picoware dev ships these same rules files byte-for-byte (v1.1.1), so the Gilla/Burrowl 0% boss is live there and the 1.3 result needs a sync PR.

data.py integrity is clean: the type chart matches the README table, wild weights sum to 100, every species is obtainable, and Gamma Burst is the only unused move.

### E1: 1.3 targets fail on main and block tools/check.sh

- **Severity:** high · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tests/test_balance.py:11-13; apps/dbound/data.py:54-62,81-83,246-250; tools/check.sh:8-10

**Evidence.** python3 tests/test_balance.py (n=2400, seed=1) raises AssertionError with 8 misses: party Gilla 0% / Burrowl 0% / Tinker 18% (band 60-75%); solo spread Lv11 25, Lv12 36, Lv13 71, Lv14 83 points (limit 15); Burrowl vs Moe 40% (min 70%). check.sh globs tests/test_*.py under set -e, so the untracked file stops the gate. Cause, from the chart at data.py:14-21: Clawmaw is SCALE/FERAL, which halves both Gilla's and Burrowl's STAB while TECH hits it x2 and resists all four of its moves. Lever runs on a scratch copy show Rend and the heal are minor: dropping the heal moves Tinker's party 18->20, dropping Rend 18->26, and Gilla/Burrowl stay at 0-1% under every boss-only change at Lv11.

**Fix.** Hand-port proposal 4 (worktree-wf_6d99a677-2b6-4) onto main's data.py: Gilla base AGI 40->55 and Jawlock at Lv10; Burrowl learns Rend at Lv7; Clawmaw becomes (FERAL,) with base AGI 70->48; Vex's team becomes Rattler 8 / Hornback 9 / Clawmaw 9 with ["Rend","Jawlock","Gamma Burst","Lunge"]; keep "heals": ("Super Stim", 1), "reward": 25 and main's "after" text. Result, seed 1: party 69/68/71, solo spread 10/6/4/3, Moe 100/89/97, 0 misses on seeds 1-8. Tamer variant if Rend at Lv7 is too strong: Burrowl learnset [(1,Claw),(1,Snarl),(7,Zap),(8,Dust Cloud),(10,Rend)] gives party 66-69, Moe 80-82, spread 11-14, 0 misses on seeds 1-6. Then git add tests/test_balance.py and record before/after numbers in ROADMAP 1.3.

### E2: The three proposal branches are stale and do not apply to main

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** branches worktree-wf_6d99a677-2b6-1, -2, -4 (apps/dbound/data.py Vex hunk) vs apps/dbound/data.py:246-253

**Evidence.** git apply of each `git diff main...branch` fails with 'patch failed: apps/dbound/data.py:234'. The context lines in all three diffs still show "reward": 60 and the two-line "after" text, whereas main has "reward": 25 (1.4) and the five-line Clawmaw-slipped-its-chain text (1.5). Proposals 1 and 2 also edit the heals/reward line itself.

**Fix.** Do not merge or cherry-pick the branches. Re-type the chosen proposal's SPECIES and team lines onto main, keep "reward": 25 and main's "after" text, then delete the three worktree branches. Scratch copies with this done are in <scratch>/engine/p1, <scratch>/engine/p2 and <scratch>/engine/p4; all pass test_balance, test_battle, test_world, test_save and the economy targets.

### E3: Balance targets pass by saturation: no upper bounds, so a trivial boss is accepted

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/balance_sim.py:199-203,256-273

**Evidence.** misses() checks only max-min solo spread, the party band, and a route minimum. Proposal 1 passes with solo rates of 79-81% at Lv11 and 98-100% at Lv13-14 (spread 1-2 points only because every starter is near 100%), i.e. a lone Lv11 starter beats the boss 4 times in 5. Three starters all at 0% would pass the same way. The route guardrail has no ceiling, so Burrowl's Lv7 solo win rate vs Moe going 0% -> 60% (proposal 4) or 99% (proposal 1) is invisible. The playtest-1 party is computed (targets()['fixture']) but never judged.

**Fix.** In misses(): require the Lv11 solo rate to be <= about 50% for every starter; require at least one SOLO_LEVELS entry where all three rates sit in 20-80% so the spread is measured off the floor and ceiling; optionally add a floor for t['fixture'] (about 25%, since proposals 2 and 4 give 29-35%). Proposals 2 and 4 already satisfy the first two; proposal 1 does not.

### E4: Burrowl loses to Prospector Moe 60% of the time on main

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/data.py:57-58 (Burrowl learnset), 214-215 (Moe's team), 18-19 (chart)

**Evidence.** Route guardrail on main: Burrowl Lv7 + two Lv5 companions vs Moe wins 40% (Gilla 99%, Tinker 97%); a lone Lv7 Burrowl wins 0% of 600. Both of Moe's critters hit FERAL x2 (GRIT Sandkick, RAD Irradiate), and Burrowl has only neutral Claw into Hornback's END 58 until Lunge at Lv12. Changing the boss does not move this number (40% in every boss-only lever run).

**Fix.** Give Burrowl an answer before Moe. Measured on main's boss: Zap at Lv7 -> 82%; Tailsweep at Lv5 -> 71% (borderline, drops to 70% on seed 2); Sandkick at Lv6 -> 41% (no help). Proposal 4's Rend at Lv7 gives 89-91%. Fix it in the same data.py edit as E1.

### E5: Shipped Picoware copy has the pre-1.3 balance: Gilla and Burrowl cannot beat Boss Vex

- **Severity:** medium · **Lands in:** both · **Skeptic:** confirmed
- **Where:** <scratch>/picoware-dev/builds/MicroPython/apps_unfrozen/dbound/data.py (VERSION v1.1.1) vs apps/dbound/data.py

**Evidence.** diff -q reports battle.py, mon.py, fight.py and data.py identical between dustbound main and Picoware dev. So upstream users get the same numbers: a Lv10 starter with three Lv9 companions beats Vex 0% (Gilla), 0% (Burrowl), 18-21% (Tinker), which matches PLAYTEST-2's note that Vex beat a Gilla party twice.

**Fix.** After 1.3 lands in dustbound, bump data.VERSION and open one PR to jblanked/Picoware dev replacing apps_unfrozen/dbound/data.py (plus any engine files changed for E6-E8). The manifest.json file list does not change for a data-only edit. Do not remove or rename any move or species in that PR (see E7).

### E6: Struggle double knockout on the last enemy counts as a win with the whole party fainted

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/battle.py:395-398,517-529; apps/dbound/world.py:104

**Evidence.** Reproduced: Burrowl with all AP at 0 and 1 HP uses Struggle on a 1-HP wild Glowrat -> result 'win', player hp 0, caps paid. check_faints skips the lose branch when result == 'win' (line 523). The overworld then walks an all-fainted party; walk() only checks `self.party`, not lead_alive(). The next battle opens with "You're up, Burrowl!" for a fainted critter and ends as 'lose' on the first turn. Not a dead end, but the blackout is deferred and the trainer flag and prize are kept.

**Fix.** In check_faints, when the player's critter is fainted and next_alive() < 0, set result = 'lose' even if the enemy also went down (Gen-1 treats the mutual KO as the player's loss); or keep the win and have leave_battle call w.blackout() when not w.lead_alive(). Add a test_battle case for it.

### E7: Mon.from_dict trusts saved HP and move names, which a data rebalance can invalidate

- **Severity:** low · **Lands in:** both · **Skeptic:** confirmed
- **Where:** apps/dbound/mon.py:34-35,98-106

**Evidence.** Reproduced: a saved 'h' of 999 loads as hp 999 with maxhp 29 (no clamp; stats are recomputed from data.SPECIES by calc() on load, so lowering a base HP leaves hp > maxhp). A saved move name missing from data.MOVES raises KeyError at mon.py:35, which savefile.py:47 treats as a damaged save; save.bak carries the same name and fails too. Saves from v1.1.1 already exist on upstream users' cards.

**Fix.** In from_dict: m.hp = max(0, min(int(d['h']), m.maxhp)); drop moves not in data.MOVES together with their pp entry (fall back to the level learnset if none remain). Add a test_save case. Until then, the 1.3 edit must not remove or rename moves or species; none of the three proposals does.

### E8: A secondary accuracy drop at the -6 floor prints "Nothing happened!" after a hit

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/battle.py:460-464

**Evidence.** The poison/stun/sleep branch stays silent when secondary=True (lines 446-453), but the atk_down/acc_down branch appends "Nothing happened!" without checking `secondary`. Sandkick (data.py:39, 30% acc_down) that lands its damage and rolls the effect against a target already at -6 therefore shows a failure line after a successful hit.

**Fix.** Change line 463 to `if not secondary: ev.append(("text", "Nothing happened!"))`.

### Worth preserving

- battle.py is pure Python with an injected rnd(n), so the simulator, the tests and the device all run the same engine; balance_sim.py imports Battle directly rather than re-implementing rules.
- The trainer AI (enemy_move/ai_score) caps damage scores at the foe's HP, scores status moves only when they can land, and has tests for the immune-foe and can-finish cases.
- test_balance.py turns roadmap targets into a 2.6-second deterministic check, averaging 20 companion mixes so no single team decides the party figure, and includes route guardrails that caught the Burrowl-vs-Moe gap.
- data.py integrity is already tested (test_data_integrity), the README type table matches CHART exactly, and DEX order is explicit rather than relying on dict order under MicroPython.
- Economy targets (1.4) hold under all three 1.3 proposals, because prize() and the engine both key the payout to the last critter's level.

## Device runtime

Device-facing runtime review of Dustbound v1.1.1 (source of truth is byte-identical to the copy on Picoware dev: all 17 .py files plus notes.txt compared equal, and the manifest entry lists every shipped file). All host tests in scope pass (17 save, 23 world, 9 notes). No crash was found on the normal PicoCalc path, and the no-sound-pack, RTC-unset, no-WiFi and no-SD paths are all guarded.

The biggest problem is at exit: the game never gives its heap back to Picoware. `dbound/` has no `__init__.py`, so the package object has no `__file__`, `AppLoader.cleanup_modules()` skips it, and it keeps every submodule alive. I confirmed this on the simulator's MicroPython: about 120 KB (64-bit) is still held after Picoware-style cleanup and about 102 KB is freed once the package is popped.

The other findings that matter:
- **Save rotation:** a failed backup write is ignored and `save.json` is then overwritten, so one SD error burst can destroy both saves (reproduced on a fake card).
- **Other boards:** Picoware has no per-board gating in the manifest, and Dustbound has no screen-size check, so it starts on 240x135, 240x240 and 128x64 boards with a hard-coded 320x320 layout.
- **Save loading:** there is no version dispatch and no position check. A newer save is silently downgraded, and a save standing in a tile that later became solid soft-locks.
- **Low-severity cleanup and robustness:** a failed start leaves music and brightness changed, the global volume is not restored, a missing track is retried forever, NEW GAME and the low-battery autosave overwrite an existing save without asking, and heap probes run for every user.

For Phase 2: `.mpy` is already how Picoware ships apps (`tools/freeze-all.sh` compiles `apps_unfrozen` to `apps/*.mpy` and rewrites the manifest; dev already contains `dbound/*.mpy`), so roadmap 0.3 is done upstream and only the author's own tooling still pushes `.py`. Maps-as-files (0.5) needs the specific refactors in RT-10 to RT-12.

"PSRAM default on dev" (commit 00bbd7b) only changes the mjs Sprite3D default and does not touch Dustbound.

### RT-1: Exiting Dustbound never frees its code, data and picture caches: the dbound package survives Picoware's module cleanup

- **Severity:** high · **Lands in:** both · **Skeptic:** confirmed
- **Where:** apps/Dustbound.py:49-60; apps/dbound/app.py:261-267; <scratch>/picoware-dev/src/MicroPython/picoware/system/app_loader.py:61-79

**Evidence.** Dustbound's stop() only stops audio, restores brightness and sets _app = None. It does not call art.drop_caches() and does not touch sys.modules. Picoware's AppLoader.cleanup_modules() deletes only modules whose __file__ contains '/picoware/apps/' (app_loader.py:73-76). apps/dbound/ has no __init__.py, and on MicroPython such a package has __path__ but no __file__, so it is skipped and keeps every submodule alive as an attribute. Confirmed on /Users/home/Claude/picoware/builds/MicroPython/desktop/micropython: a package without __init__.py reports hasattr(__file__) False, and after deleting 'pkg.sub' from sys.modules, pkg.sub is still reachable. Measured with the real game modules (data, art, world, mon, battle, savefile, notes, blackbox, ui, scene): 120,192 bytes after import, 120,416 still held after a cleanup_modules-style delete of the 10 submodules (only 'dbound' left in sys.modules), 18,272 after also popping 'dbound'. That is about 102 KB on the 64-bit simulator, roughly half on the device, before counting app/menus/fight/box/snd and the caches (art._tile_cache about 17 KB and _spr_cache about 7 KB per HARDWARE.md, plus Overworld.crops). The next app the user opens starts with that much less of the 357 KB heap, until a reboot or a Dustbound relaunch. Every other multi-file app upstream has an __init__.py (lathecalc, grocery_lib, vibesmp_lib, micro_browser, sprite3d_editor, games/chess_game, games/flip_world); only dbound/ and dust/ (Dustline) do not.

**Fix.** Dustbound: (1) add an empty apps/dbound/__init__.py and list picoware/apps_unfrozen/dbound/__init__.py in the manifest (tools/freeze-all.sh excludes __init__.py from compilation, so it ships as .py like the other packages). (2) In Dustbound.stop(), after _app.stop() and the 'exit' log line, call art.drop_caches() and then pop 'dbound' and every 'dbound.*' key from sys.modules before collect(), the way games/chess_game/app.py:147-153 does, so the heap is returned even on firmware without the upstream fix. Picoware upstream (PR to dev): in cleanup_modules() also match packages by __path__, e.g. f = getattr(mod, '__file__', None) or getattr(mod, '__path__', None), and delete when it is a str containing the apps path. That also fixes dust/ and any future namespace-package app. The same PR can add dust/__init__.py.

### RT-2: Save rotation ignores a failed backup write and then overwrites save.json: one SD error burst can destroy both saves

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/savefile.py:19-29

**Evidence.** write() does `if whole(old): st.write(BAK, old)` and discards the result, then unconditionally runs `st.write(SAVE, s)`. Picoware's Storage.write returns False on any error (storage.py write(): `except ... return False`), and an overwrite is delete, create, then write (sd_mp.c:1084-1110), so a failed write leaves a missing or truncated file. Reproduced on a fake card with Picoware's semantics (<scratch>/runtime-review/run/h.py): after two good saves, one save attempt in which writes fail returned False and afterwards savefile.read() returned (None, False). save.bak had been truncated first, then save.json. The module header's promise that one complete save is on the card at every moment does not hold in this case. The existing tests do not cover a failing backup write.

**Fix.** Check the backup before touching save.json: `if whole(old) and not (st.write(BAK, old) and st.size(BAK) == len(old)): return False`. save.json is still the intact previous save at that point and the player sees 'Save failed!'. Also skip the rotation when the current session was loaded from save.bak (load() already knows `bak`), so a save.json that was just found unloadable but still starts with '{' and ends with '}' is not copied over the good backup. Add both cases to tests/test_save.py.

### RT-3: No screen-size or board check: Dustbound starts on every Picoware board and draws a fixed 320x320 layout

- **Severity:** medium · **Lands in:** both · **Skeptic:** confirmed
- **Where:** apps/Dustbound.py:19-35; apps/dbound/ui.py:52-53; apps/dbound/scene.py:10-11

**Evidence.** Picoware does not gate apps per board. All 93 manifest entries carry only title, description, file_structure and version, and builds/MicroPython/apps_unfrozen/manifest.json is the single app list for every firmware build. Apps gate themselves in start() with view_manager.alert(...) and return False (wikireader.py:464, screensavers/big-buck-bunny.py:25, applications/utilities/serial.py:145). Dustbound.start() has no such check. Gfx.clear fills (0,0,320,320), scene.py fixes the player at PX,PY = 128,160 with TOP = 32, and every menu uses absolute 320-wide coordinates. picoware_boards.c:233-289 lists boards at 240x240, 240x280, 240x296, 240x135, 172x640 and 128x64 as well as 320x320. Because _fill_rectangle, _text and _bytearray live in the shared lcd_mp.c, start() succeeds on those boards and the player gets a cropped screen (the title menu at y=228 is off-screen on a 240x135 Cardputer). On touch-only boards only BACK is mapped.

**Fix.** In Dustbound.start(), before importing dbound.app: `s = view_manager.draw.size; if s.x < 320 or s.y < 320: view_manager.alert('Dustbound needs a 320x320 screen (PicoCalc).', False); return False`. This lands in dustbound and goes upstream with the next sync PR. Optionally also require view_manager.has_keyboard. A per-board field in the manifest would be a separate upstream feature request, not something to add unilaterally.

### RT-4: The save 'migration hook' has no version dispatch: newer saves are accepted and silently downgraded, and a position that is now solid soft-locks

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/world.py:345-362

**Evidence.** from_dict never reads d['v']. Host check (same h.py script): a save with v=9 and an extra key 'canteen' loads without complaint and the next to_dict() writes v=2 without the key, so data is dropped with no warning. This matters now that two copies exist (the author's repo and the copy bundled in Picoware, which lags), so a newer save can meet an older build. If a newer save names a species or map the older build lacks, Mon.from_dict or load_map raises KeyError, both files fail, the title shows 'The save file could not be read.' and hides CONTINUE (app.py:345-350), and the next SAVE rotates the unreadable file into save.bak and then out. Separately, load_map(d['map'], d['x'], d['y'], d['f']) at world.py:361 trusts the stored position. A save at Dry Wells (0,0) loads onto a 'T' tile with all four neighbours blocked, a soft-lock with no escape. Roadmap Drop A restructures the existing maps (Vex becomes the first boss), so playtest-era saves will meet this.

**Fix.** In World.from_dict: (1) read v = d.get('v', 1); if v > SAVE_V raise a dedicated error that savefile.read reports separately, so the title can say 'This save is from a newer Dustbound' and the save path refuses to rotate it away. (2) Add an explicit MIGRATE = {1: fn, 2: fn, ...} table applied in order up to SAVE_V, in place of the scattered .get defaults. (3) After load_map, if the tile at (px,py) is not passable or is occupied (self.blocked(px,py)), or the map name is unknown, fall back to HEAL_SPOT. Add tests for all three next to test_playtest_save_loads_and_upgrades.

### RT-5: A failed start() leaves music playing and brightness changed

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** partly
- **Where:** apps/Dustbound.py:26-35; apps/dbound/app.py:78-80

**Evidence.** App.__init__ calls load_opts(), which may call set_brightness(b) (app.py:298-300), and then self.snd.music('town') (app.py:80). If anything after that raises (blackbox.mark, or _app.redraw() failing twice with MemoryError), start()'s except branch sets _app = None without calling _app.stop() and returns False. Picoware then calls back(), which calls Dustbound.stop() with _app already None. So town.wav plays to its end over the launcher and the dimmed backlight is never restored.

**Fix.** In the except branch of start(): `if _app is not None: try: _app.stop() except Exception: pass` before `_app = None`. For full coverage, wrap the tail of App.__init__ so a partly built App stops its Sound and restores sys_bright before re-raising.

**Skeptic's correction.** Real but narrower than stated. blackbox.mark() swallows every exception (blackbox.py:66-70), so it cannot raise, and it is the only statement after snd.music('town') in App.__init__. If App.__init__ itself raises, _app was never assigned, so the proposed `if _app is not None: _app.stop()` would not help there. The only reachable path is _app.redraw() raising (MemoryError twice in _draw, app.py:189-198, or any non-MemoryError draw error): then start() sets _app = None without stop(), leaving music and brightness as set. The first half of the fix covers exactly that case; the __init__ wrapper is only needed for failures between load_opts and the end of __init__, none of which I could find.

### RT-6: Dustbound overwrites the global mixer volume and never restores it

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/snd.py:35,60-66,121-124

**Evidence.** Sound.__init__ always calls set_volume(60), or the options.json value, on vm.audio. The volume is one global in the native mixer (audio_mp.c:64-65 reads it back as the `volume` attribute through audio_get_volume(); 176-193 sets it), and vm.audio is a single shared instance (view_manager.py:233-240). Sound.stop() only stops playback. Brightness is saved and restored (app.py:251-267) but volume is not, so after Dustbound every other audio app plays at Dustbound's volume until it sets its own.

**Fix.** In Sound.__init__, before the first set_volume, record `self.sys_vol = self.a.volume` (guarded). In Sound.stop(), after _stop(), call `self.a.set_volume(self.sys_vol)` when it was captured. This mirrors the brightness handling.

### RT-7: A missing or unreadable music track is retried every 120 ms for the whole session

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/snd.py:30-32,88-101

**Evidence.** Audio is enabled when only wav/town.wav exists (snd.py:31). update() runs every frame; when _play(self.cur) returns False it schedules another attempt RETRY_MS = 120 ms later with no limit (snd.py:100-101). audio_play_wav returns false for any open failure (audio.c:2598 onward, audio_mp.c:172). The retry was meant for 'mixer full', but a partial sound pack has the same effect: the manifest lists 22 separate WAV downloads, so an interrupted App Store install can leave town.wav present and route.wav or battle.wav absent. The game then attempts an SD open about 8 times a second for as long as that track is current.

**Fix.** Count consecutive failures per track: after about 5 failed starts set self._at(1 << 29) for that track (reset the counter in music() when the track changes), or check vm.storage.exists(STORE + name + '.wav') once per track in music() and treat a missing file as silence.

### RT-8: NEW GAME and the low-battery autosave can replace an existing save with no warning

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/app.py:234-249,343-361; apps/dbound/menus.py:87-88

**Evidence.** With a save present, the title offers CONTINUE and NEW GAME, and NEW GAME starts at once (app.py:356-361). SAVE asks only 'Save your progress?' (menus.py:88), with no mention that another game will be overwritten. idle() autosaves whenever the battery is at or below 6% after 30 s in the overworld (app.py:244-248) and does not check whether this session's world came from the save on the card. A NEW GAME started by mistake on a low battery is therefore written over save.json by itself, with the real save pushed to save.bak. savefile keeps one generation, so the second save of the new game (manual or autosave in a later session) erases the old game for good, and the title never offers save.bak while save.json loads.

**Fix.** Track self.from_save (True after CONTINUE, or after the first confirmed SAVE of a new game). When has_save is True and from_save is False: (1) NEW GAME asks 'Start over? Your saved game stays until you SAVE.' (2) SAVE asks 'Overwrite your old saved game?' (3) idle() skips the low-battery autosave.

### RT-9: Heap probes built for playtests run for every Picoware user at every door and battle

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/blackbox.py:45-71; apps/dbound/app.py:81,372,431; apps/dbound/fight.py:29,126,135

**Evidence.** blackbox.mark() runs at the title, every map entry (enter_world, on_warp), every battle start and end, and after a blackout. Each call does gc.collect() twice, largest() (a binary search that allocates and zero-fills about 10 bytearrays of up to 196,608 bytes, blackbox.py:47-56), builds a formatted line, and appends to picoware/dustbound/log.txt with an open, seek, write and close on the SD card (sd_mp.c:1112-1123). This was added for the author's own measurements (roadmap 0.1 and 0.3) and now ships unchanged to every user. The device cost was not measured in this review. The work it does is as listed and runs on the main thread between the door sound and the fade.

**Fix.** Keep begin(), error() and the saved / loaded / exit lines always on, since they are cheap and are the crash trace. Gate the heap probe in mark() behind a flag, for example a key 'log' in options.json read in App.load_opts and set by tools or a hidden option; when off, mark() writes the event name only, or nothing. Also add the board name, Picoware LCD mode (vm.draw.mode) and the game version to the '== start' line so logs sent in from other setups can be interpreted.

### RT-10: Phase 2 (0.5): refactors needed before maps can load from files

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/world.py:8,34,40-49,63,88-101,197-200,332,345-362; apps/dbound/data.py:116-260; apps/dbound/scene.py:65,84

**Evidence.** Read from the code:
- World.load_map reads data.MAPS[name] directly (world.py:42) and World has no storage handle. It is constructed as World(seed) in app.py:357, savefile.py:46 and the tests.
- __init__ loads data.START (world.py:34) and from_dict then loads the saved map (world.py:361), so CONTINUE would read two map files.
- walk() commits px,py and steps before load_map(*warp) (world.py:95-99). Today load_map cannot fail; a file read can, because Storage.read returns '' on error.
- warps, signs, notes and items are dicts keyed by (x, y) tuples (world.py:63, 90, 197, 200; scene.py:84), which JSON cannot express.
- Map names are hard-coded in logic: the Route 1 / Dry Wells gate at world.py:91 and HEAL_SPOT at world.py:8.
- Item flags embed map name and coordinates ('item:%s:%d:%d', world.py:64 and 206), so moving an item in an update respawns it for existing saves.
- The save folder comment and HARDWARE.md still assume device-made folders break at 7 files, which is true on v2.6.0 firmware.

**Fix.** In order:
1. Add a loader seam: World(seed, maps=None), where maps is an object with get(name) returning today's dict shape. The default wraps data.MAPS so host tests are unchanged; the app passes a file-backed loader built on vm.storage.
2. Make __init__ lazy (do not load START until needed) so from_dict loads one map.
3. In walk(), fetch the target map first and only then commit position, steps and the 'warp' event. On failure return a ('text', ['The door is stuck.', 'Try again.']) event.
4. Store maps in one packed file with an offset index, exactly like notes.txt and notes._scan (notes.py:13-33), rather than 12 files. That means one manifest entry and one App Store download, and it stays safe on pre-#441 firmware.
5. Encode coordinate keys as 'x,y' strings and convert on load, or keep parallel lists.
6. Move the 'needs a critter' gate and the heal spot into map data ('gate': 'party', 'heal': true).
7. Give ground items stable ids ('item:<id>') and add a migration (see RT-4) for the three Route 1 and two Cactus Flats items.
8. Keep data.TILES and the species and move tables as modules; maps are the part that grows fastest.

### RT-11: Phase 2 (0.5): per-map tile cache must also clear Overworld.crops; art tables stay resident

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/art.py:23-96,147-156,274-312,367-391; apps/dbound/scene.py:19-29; apps/dbound/app.py:202-205,367-372,427-431; apps/dbound/fight.py:133-135

**Evidence.** art._tile_cache keeps every tile ever drawn and is emptied only by drop_caches() after a MemoryError (art.py:147-156, 387-391). Overworld.crops is a second cache, not mentioned in HARDWARE.md's accounting: one 512-byte half-tile per tile type that has appeared at the left edge mid-step (scene.py:22-29). That is up to 17 x 512 = 8.7 KB today, also cleared only in free_memory() (app.py:204). TILE_ART (art.py:23-96) and CREATURES (art.py:274-312) are module-level tables holding every tile and every species at once, so they grow in step with the roadmap's 30 critters and new tilesets. Each portrait is rasterised in Python on demand (creature_grid, art.py:327-364: per-pixel ellipse and triangle tests over a 40x40 grid plus an outline pass), and _mon_cache is cleared wholesale at 6 entries (art.py:376-377), so scrolling a 30-entry dex rebuilds portraits constantly.

**Fix.** 1. Add art.drop_tiles() and call it together with self.ow.crops.clear() at the three map-change points: enter_world (app.py:367), on_warp (app.py:427) and the blackout branch of leave_battle (fight.py:134). This caps both caches at the busiest map's tile count, as HARDWARE.md already proposes.
2. Update HARDWARE.md's cache table to include crops.
3. For Drops A to C, pre-bake portraits at build time into packed-rectangle blobs (the existing 385-760 byte _rects format) in one indexed file read per species like notes.txt, with a tools/ generator and a test that the blob equals _rects(creature_grid(sp)). That removes CREATURES and the rasteriser from the heap and the per-portrait CPU time.
4. Move TILE_ART rows for tiles not on the current map out of RAM the same way, if the heap log after Drop A shows it is needed.

### RT-12: Phase 2: list screens are fixed-capacity and overflow at the roadmap's content sizes

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** apps/dbound/menus.py:277-278,376-384,446-454,558-567,605-612; apps/dbound/box.py:27-35,50-69

**Evidence.** Layouts are sized for today's counts with no scrolling:
- Dex: rows at y = 12 + i*20 inside box(0,0,196,224) (menus.py:558-567). 10 entries fit; the roadmap targets about 30.
- Field Notes: rows at y = 38 + i*22 inside a 224-high box (menus.py:605-612). 8 fit, and S.4/S.5 add more.
- Shop and sell: rows at y = 98 + i*22 inside box(12,86,308,136) (menus.py:376-384, 446-454). 5 rows plus the next would run into the text box at TEXT_Y = 224 from the 7th row; the roadmap targets about 10 items.
- Bag: g.menu(72,36,...) is 24 + 24*n high (menus.py:277-278), so 7 rows hit the text box.
Only the storage box scrolls (box.py:27-35 box_cursor with btop and ROWS, arrows at box.py:64-69).

**Fix.** Lift box.py's scrolling (cursor clamp, top index, up/down arrows) into one helper on Menus, for example list_view(name, n, rows) returning (top, sel), plus a draw helper. Use it in d_dex/k_dex, d_notes/k_notes, d_shop/k_shop, d_sell/k_sell and d_bag/k_bag. bag_rows() and sell_rows() (menus.py:260-261, 436-437) are identical and iterate data.SHOP, so items not sold in shops (roadmap go-bag kit items) would never appear in the bag; iterate data.ITEMS order instead.

### Worth preserving

- Every hardware touchpoint is guarded and degrades cleanly on a PicoCalc: no sound pack or no audio gives a silent Sound (snd.py:30-34), RTC unset hides the clock (app.py:221-229, Time.is_set), a missing battery gauge hides the icon, and no SD gives no CONTINUE, 'Save failed!' and smudged notes instead of a crash.
- The script-queue engine (app.py:84-159) keeps every flow linear. Each input handler that queues text ends in run_q(), no path was found that leaves q non-empty with nothing to advance it, and no dead-end was found in the box, shop, sell, bag, party, yes/no or starter flows (cursor clamps in box_cursor, d_bag and d_sell handle lists that shrink).
- Draw-time MemoryError recovery (app.py:186-200): drawing never mutates game state, so dropping caches and redrawing once is safe, and it is logged.
- Portraits and sprites as packed rectangles drawn with native fills (art._rects, Gfx.rects): no large contiguous buffers, and the largest transient is the 1.6 KB grid.
- notes.py reads one note at a time through an offset index, treats empty, short or stale reads as failure, and never caches a failed scan. This is the right template for maps-as-files.
- Save design: one generation of backup, size check after write, fallback load with a message to the player, counters and version in the file, and the playtest-1 fixture locked in by a test. A full party plus full box serialises to about 4.6 KB.
- Tick-wrap-safe timing throughout (ticks_diff on start plus length, never ticks_add), and input held across animations so presses are not dropped.
- The thin entry point with lazy imports (Dustbound.py) means Picoware's load_app only compiles a 60-line file, and a failed import of the game is caught, logged and reported as a failed start instead of an exception.
- The black-box log appends and closes per line, trims at session start, and swallows all of its own failures. It is the only crash trace on a device without debug mode.
- Brightness is scaled relative to the system setting and restored on every exit path that reaches stop() (title Back, HOME, run error).

## Tooling, tests and docs

Tooling/tests/docs review of Dustbound (read-only; nothing in the repo was changed). Test results run individually: test_art 5 pass, test_battle 23 pass, test_notes 9 pass, test_save 17 pass, test_world 23 pass, test_balance FAILS (exit 1, the 1.3 starter/boss targets; its economy half passes). Because tools/check.sh uses set -e and the untracked tests/test_balance.py sorts second, `tools/check.sh --quick` exits 1 after test_art and never runs test_battle, test_notes, test_save, test_world, the playtest-save evaluation, py_compile or the simulator smoke - all of which pass when run by hand. Simulator smoke on the v2.6.0 simulator: every one of the 14 scenarios passes when run alone or in a small group, but two full runs gave 10/14 (wild, trainer, boss, bossend failed) and 13/14 (lose failed), with different failures each time, all of the form 'expected line missing from the shared log.txt / wrong scenario shown'. That is consistent with other processes using the same simulated SD card during this review (not proven); the smoke has no isolation. I verified that the simulator's --sd and --apps-source flags give full isolation on v2.6.0. Biggest items: (1) the 1.3 balance targets fail badly in the v1.1.1 that was merged into Picoware (#439): the sim player wins 0% with Gilla or Burrowl parties and about 20% with Tinker; (2) fix_picoware_dirs.py reports a healthy computer-made dbound/ folder as BROKEN and --apply would wipe its directory entries (confirmed on a synthetic FAT32 image, dry run only), and --restore writes backup bytes to absolute sectors with no validation; (3) docs say nothing about #439/#441 and still describe the FAT bug as unfixed upstream; (4) no test touches app/fight/menus/box/scene/snd/blackbox on the host. push.py, install-to-sd.sh and fix_picoware_dirs.py were not run against any device or disk.

### T1: Quality gate is red and masks every later check; the failing test is untracked while committed docs cite it

- **Severity:** high · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/check.sh:6-10; tests/test_balance.py (untracked); README.md:142; docs/ROADMAP.md:62

**Evidence.** `sh tools/check.sh --quick` prints '5 art tests passed', then the test_balance AssertionError, exit 1. set -e plus the `for t in tests/test_*.py` glob stops there, so test_battle (23), test_notes (9), test_save (17), test_world (23), evaluate_save on the playtest fixture, py_compile and sim_smoke never run; run by hand they all pass (exit 0). `git status` shows `?? tests/test_balance.py`, yet README.md:142 and ROADMAP.md:62 (item 1.4 'Done') say tests/test_balance.py holds the targets. A fresh clone therefore has a green gate with no balance or economy test at all, and the working tree has a red gate that hides four suites.

**Fix.** Make check.sh run every suite and report all failures (collect a fail flag instead of dying on the first, exit non-zero at the end). Commit tests/test_balance.py; until 1.3 lands, split it so test_economy_targets is enforced and test_starter_and_boss_targets is an explicit, printed expected-failure (e.g. skipped unless DUSTBOUND_STRICT_BALANCE=1), then remove the skip in the 1.3 commit.

### T2: Roadmap 1.3 unfinished: the v1.1.1 shipped in Picoware misses every boss target by a wide margin

- **Severity:** high · **Lands in:** both · **Skeptic:** confirmed
- **Where:** tools/balance_sim.py:235-256 (targets/misses); apps/dbound/data.py:250 (Vex); upstream builds/MicroPython/apps_unfrozen/dbound/data.py (identical, VERSION v1.1.1)

**Evidence.** `python3 tools/balance_sim.py --targets` (n=1000) and tests/test_balance.py (n=2400) both report: Gilla Lv9-10 party wins 0%, Burrowl 0%, Tinker 18-21% (target 60-75%); solo spread 25-83 points at Lv11-14 (target <= 15); Burrowl vs Moe 40% (target >= 70%). `diff -rq` of apps/dbound against the dev clone's apps_unfrozen/dbound is empty, so this is exactly what #439 distributes. ROADMAP.md:60 itself records that 1.2 dropped Tinker's rate from 90% to 19%. Three stale branches (worktree-wf_6d99a677-2b6-1/-2/-4, each one commit 'proposal' touching only apps/dbound/data.py) hold competing 1.3 retunes that were never merged. Caveat: the simulated player uses no items.

**Fix.** Finish 1.3 in dustbound: pick one of the three data.py proposals (or a new one), iterate with `python3 tools/balance_sim.py --targets` until MISSED is empty, commit with tests/test_balance.py enforced, bump data.VERSION, then open a follow-up PR to jblanked/Picoware dev replacing builds/MicroPython/apps_unfrozen/Dustbound.py + dbound/ and bumping the Dustbound manifest entry's version.

### T3: fix_picoware_dirs.py classifies a healthy computer-made folder as BROKEN; --apply would erase its directory entries

- **Severity:** high · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/fix_picoware_dirs.py:187-223 (inspect), 334-336 (zeroing)

**Evidence.** inspect() decides 'fix' when the first sector has no end marker, bytes after it are non-zero, and no post-first-sector entry with data has a non-Dustbound name (line 214). A correctly installed dbound/ (17 files + wav/, two slots each) always has a full first sector and real entries after it, all with Dustbound names, so it matches. Confirmed with a synthetic FAT32 image (32 KB clusters, LFN+SFN entries generated from apps/dbound) and a dry run only: `python3 tools/fix_picoware_dirs.py --no-fsck healthy.img` printed 'picoware/apps/dbound: BROKEN: first sector full, stale data after it (1 cluster(s), 31 KB to clear)' listing menus, mon, notes, savefile, scene, snd, ui, world and the `wav` directory entry itself as 'leftover entries', and the same for dbound/wav (16 wavs). With --apply, lines 335-336 zero those sectors: the files and the whole wav folder become orphaned clusters. The README chain (`--apply && tools/install-to-sd.sh`) hides this by reinstalling, but a standalone run deletes the game from the card and the report-only mode misdiagnoses any good card.

**Fix.** Require positive evidence of the bug before setting fix=True: walk the slots after the first sector and call the folder healthy when every slot up to the first 0x00 is a well-formed entry (LFN run with valid ordinals and a checksum matching its SFN, start cluster >= 2 and inside the volume, size > 0 or a directory) and everything after the end marker is zero. Only offer the fix when there is garbage (bad LFN ordinals/checksums, implausible SFNs) or only 0-byte leftovers. Never drop an entry with attr 0x10. Add a host test that builds a healthy and a broken image and asserts 'ok' vs 'fix' (the image builder I used is ~50 lines). Also print a banner that the tool is only for cards written by firmware without jblanked/Picoware#441.

### T4: fix_picoware_dirs.py --restore writes backup bytes to absolute sectors with no check that the card, geometry or folder still match

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** partly
- **Where:** tools/fix_picoware_dirs.py:284-293

**Evidence.** The restore branch opens the volume for writing and, for each part in the JSON, does `vol.write(part["first_sector"], blob[...])` using meta["sectors_per_cluster"]. It never compares meta["device"] (recorded at line 331) with the current device, never checks vol.spc against the backup's, never calls find_dir to confirm the cluster is still picoware/apps/dbound, and never looks at what is currently in those sectors. The default target is whatever FAT32 volume is mounted as PICOCALC (resolve(), line 231). Consequences by reading the code: (a) restoring onto a different or reformatted card overwrites up to a whole cluster chain of arbitrary data with old directory bytes; (b) restoring after the documented `--apply && install-to-sd.sh` puts the stale sectors back over the entries the install created after the first sector, losing those files and re-breaking the folder. The backup also includes the first sector, so entries rewritten since are reverted too.

**Fix.** Before writing: require vol.spc == meta sectors_per_cluster; re-resolve meta["path"] with find_dir and require the same start cluster and chain as the backup; require the current first sector to equal the backup's first sector and the rest of the region to be all zero (exactly the state the fix leaves). Refuse otherwise unless an explicit --force is given, and print what differs. Store and compare the volume serial (boot sector offset 67) in the backup JSON. fsync the backup .bin/.json before the destructive write at line 335.

**Skeptic's correction.** The code is as described: the restore branch (lines 284-293) writes blob slices to part['first_sector'] with no comparison of device, sectors-per-cluster, folder cluster or current contents, and no confirmation. It only runs when the user deliberately passes --restore with a backup JSON, and the tool still refuses internal disks and non-FAT volumes when resolving by volume name. Wrong-card or restore-after-reinstall damage is real but needs that explicit misuse, so medium rather than high.

### T5: sim_smoke.py shares one simulated SD card and one scenario.txt: full runs are flaky and it writes into the Picoware checkout

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** partly
- **Where:** tools/sim_smoke.py:24-28, 87-93, 100-105, 112-114

**Evidence.** SD is fixed at $PICOWARE/simulator/sdcard/picoware; run() writes scenario.txt and deletes log.txt there for every scenario. Full run 1: 10 of 14 (wild, trainer, boss, bossend FAILED with 'log.txt lacks: ...' / 'never showed: Drifter Sal squares up!'). Full run 2: 13 of 14 (only lose FAILED, 'log.txt lacks: battle end lose |'). Every failing scenario passed immediately when rerun alone (`sim_smoke.py --show wild`, `trainer`, `lose boss bossend` all ok). Different failures per run with the same code means shared state, most likely other sessions using the same sdcard directory at the time (not proven). I verified isolation works on the v2.6.0 simulator: running `micropython simulator/run.py --headless --board picocalc-pico2w --app DbScene --sd <scratch>/sd --apps-source <scratch>/apps ...` with a scratch apps dir holding only the three symlinks loaded DbScene, showed 'Clerk: Welcome!' and wrote log.txt inside the scratch SD only.

**Fix.** In sim_smoke.py create a per-run temp directory (tempfile.mkdtemp), put the three LINKS symlinks in <tmp>/apps and scenario.txt in <tmp>/sd/picoware/dustbound, and pass `--sd <tmp>/sd --apps-source <tmp>/apps` to run.py; read log.txt from there and remove the directory afterwards. This removes link_game(), makes parallel runs safe, stops leaving save.json/save.bak/options.json from one scenario in the next, and stops writing inside the Picoware tree.

**Skeptic's correction.** Confirmed by reading: SD is fixed at $PICOWARE/simulator/sdcard/picoware and run() writes scenario.txt and deletes log.txt there for every scenario (sim_smoke.py:24-28, 100-105), so concurrent runs collide and state carries between scenarios; --sd and --apps-source exist in the v2.6.0 run.py. Not reproduced: the flaky full runs. The finding itself says the cause is unproven, and several review agents were sharing that directory at the time, which is the likely source. A single user running one smoke at a time has no demonstrated failure.

### T6: sim_smoke.py cannot be pointed at a fresh dev-branch simulator as written, and may silently test the upstream copy of the game

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/sim_smoke.py:87-93; picoware-dev simulator/hardware/sim_runtime.py:506-512, 537-565

**Evidence.** PICOWARE=<checkout> is honoured (line 24), and dev's run.py still has every flag the smoke uses (--headless --board --app --audio --network --script --frames --screenshot) and still uses delayed_loops = 180 with --app (dev run.py:3090), so LAUNCH=180 stays right. But link_game() does os.symlink into $PICOWARE/simulator/sdcard/picoware/apps without creating it, and a fresh dev checkout has no simulator/sdcard (ls: No such file), so the first run dies with FileNotFoundError. Once the simulator has seeded its SD, dev's _link_app_files() links builds/MicroPython/apps_unfrozen (which now contains Dustbound.py and dbound/) into the same apps folder, and link_game() skips any name that already exists (line 91), so the smoke would exercise the merged upstream copy rather than the working tree. Today the two are byte-identical, so it would pass and prove nothing once they diverge.

**Fix.** Same change as T5 (--sd/--apps-source to a temp dir) fixes both. Add a `--picoware PATH` option and print the simulator path and the Picoware git describe at the start of each run so a log says which firmware line was tested. Run the smoke against both the release (v2.6.0) and dev builds before any upstream PR.

### T7: Docs never mention that Dustbound ships in Picoware (#439) or that the FAT32 fix merged (#441); install and SD guidance is stale

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** README.md:38-79; docs/HARDWARE.md:28-68; docs/ROADMAP.md:3, 37-39, 49, 140-141, 157; tools/push.py:4-7; tools/install-to-sd.sh:5-6

**Evidence.** grep for 439, 441, manifest or app store across README.md and docs/ finds only ROADMAP.md:39 ('upstream issue jblanked/Picoware#430'). `gh pr view` shows #439 and #441 MERGED into dev on 2026-11-30 and issue #430 CLOSED; dev's fat32.c now has `RETURN_ON_ERROR(clear_cluster(file.start_cluster))` in directory creation (line 2515). HARDWARE.md:67 still says 'The upstream fix would be to clear_cluster()...'. README.md:50-52 states as a permanent fact that the first install must come from the Mac; that is only true for firmware up to v2.6.0 (latest release, 2026-11-04, predates the fix). ROADMAP.md:3 opens with 'Where we are: v1.0.1' although data.VERSION is v1.1.1; ROADMAP.md:49 says 0.1's second half 'needs the next device session' although PLAYTEST-2 and tests/fixtures/playtest2/log.txt are that session; ROADMAP.md:140-141 says Dustbound touches Picoware 'only through Gfx and Sound' while HARDWARE.md:8-18 lists vm.storage, vm.battery, vm.time, vm.button and vm.audio. Save-folder limit disagrees: HARDWARE.md:60-65 'exactly four files ... Never add a fifth', ROADMAP.md:37 '5 files or fewer' (code writes four: save.json, save.bak, options.json, log.txt). HARDWARE.md:73 says 'about 120 KB of .py source'; the shipped .py files total 156,518 bytes.

**Fix.** README: add a 'Get it' section first - Dustbound is bundled with Picoware from the release after v2.6.0 (PR #439), and this repo is the development source; keep install-to-sd.sh/push.py as the developer path. HARDWARE.md: retitle the SD section as 'fixed upstream in #441 (issue #430); applies to firmware v2.6.0 and older', replace the 'would be' sentence, and say the Mac-first rule and fix_picoware_dirs.py are for old firmware only. ROADMAP: update the opening line to v1.1.1, mark 0.1 fully done, correct the Risks bullet, settle on one save-folder rule (four files; the limit is moot on fixed firmware), add a Progress entry for the upstream merge and a standing rule 'after each release, PR the same files to Picoware dev'. Update the 120 KB figure.

### T8: No host test covers the controller, drawing, sound or log modules; several 'done when' claims rest on the flaky simulator smoke alone

- **Severity:** medium · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tests/ (imports); apps/dbound/app.py (518 lines), menus.py (677), fight.py (218), box.py (126), scene.py (199), snd.py (124), blackbox.py (85)

**Evidence.** grep of tests/test_*.py imports: only data, mon, battle, world, savefile, notes, art (plus ui indirectly) are imported; app, fight, menus, box, scene, snd and blackbox are imported by no test (about 1,950 of 3,894 lines). They run only inside tests/sim/DbScene.py scenarios. UI modes that no scenario reaches: title -> NEW GAME, starter (the first pick), dex, options, bag outside battle, summary, psub (party reorder), qty (the shop scenario stops at 'Clerk: Welcome!' and never buys), SAVE from the start menu, the low-battery autosave (app.py:38 LOW_BATT), running from a wild fight and switching in battle. blackbox.begin()'s trim (cut a >16 KB log to its last 6 KB, blackbox.py:23-26) has no test anywhere. Roadmap claims without a host test: 0.1 'a simulated MemoryError leaves a readable line' (sim oom only), 0.4 (the gate itself, currently red), 1.6 default volume 60 reaching the mixer with no options.json (snd.py:23, untested), 1.3 (test exists but untracked and failing).

**Fix.** Add tests/test_app.py with a fake vm (draw calls recorded, storage = the fake card already in test_save.py, button queue, battery, audio stub) and stubs for utime/gc.mem_free so app, menus, fight, box, snd and blackbox import on CPython; drive new game -> starter -> wild battle -> catch -> save -> continue, shop buy with quantity, options volume, low-battery autosave, and the box flows headlessly. Add a blackbox test for the trim and for error() writing a traceback. Add sim scenarios 'newgame', 'buy' and 'save'.

### T9: No process or tool keeps the Picoware copy in step with this repo; manifest version does not track the game version

- **Severity:** medium · **Lands in:** both · **Skeptic:** confirmed
- **Where:** picoware-dev builds/MicroPython/apps_unfrozen/manifest.json:533-582; apps/dbound/data.py:5; tools/

**Evidence.** The upstream copy currently matches (`diff -rq` of apps/dbound and Dustbound.py against the dev clone: no differences; both data.py say VERSION = "v1.1.1"), but the manifest entry says "version": "1.0" and lists all 39 files by hand (17 code/text files + 22 wavs). Nothing in tools/ exports the game to a Picoware checkout, regenerates that file list, or checks for drift, and no doc describes the step. The next change (1.3, any new module or wav) needs a manual copy plus a hand-edited file_structure list.

**Fix.** dustbound: add tools/sync_upstream.py with `--check <picoware checkout>` (diff apps/ against builds/MicroPython/apps_unfrozen and compare the manifest's Dustbound file_structure with the files actually present; exit 1 on drift) and `--write` (copy files, rewrite the entry's file_structure and set version from data.VERSION). Run --check in check.sh when a Picoware checkout is present. picoware-upstream: in the next Dustbound PR to dev, set the manifest version to the game version (e.g. 1.1.2) alongside the file update.

### T10: push.py skips a changed .wav whenever its size is unchanged, and neither installer removes files deleted from the repo

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/push.py:164-168; tools/install-to-sd.sh:11

**Evidence.** push.py:165 `known = done.get(rel) == digest or rel.endswith(".wav")` makes every wav 'known' regardless of its hash, so line 166 skips it when SIZE on the card equals the local size. make_audio.py writes fixed-length 8-bit PCM, so retuning a volume or a note of equal duration produces different bytes at the same size and is never pushed without --all. Separately, push.py has no DELE and install-to-sd.sh's rsync has no --delete, so a module or wav removed or renamed in the repo stays on the card (ROADMAP 0.3 itself notes a leftover .py would shadow a future .mpy).

**Fix.** Record wav digests in the manifest like any other file and skip only on digest + size match (first push after the change re-sends wavs once). Add an explicit `--prune` to push.py (DELE for card files in dbound/ and dbound/wav/ that are not in collect()) and `--delete` scoped to apps/dbound in install-to-sd.sh.

### T11: tools/preview_art.py crashes: it still expects the pre-v1.0.1 sprite format

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/preview_art.py:22-27, 36; README.md:148

**Evidence.** `python3 tools/preview_art.py <scratch>/art` -> TypeError at line 24 'cannot unpack non-iterable int object' in runs(), called from line 36 with art.sprite_runs(...). art.py now returns packed 5-byte rectangles (HARDWARE.md:77-81), and the tool's last commit is the v1.0 commit bb70512. README.md:148 still advertises it and no test or check.sh step runs it.

**Fix.** Update runs() to iterate the packed rectangles (x, y, w, h, shade in steps of 5 bytes), render portraits through the same rect path the game uses, and add a one-line smoke of the tool to tests/test_art.py (render to a temp path, assert a non-empty file) so it cannot rot again.

### T12: balance_sim.py --targets exits 0 when targets are missed; evaluate_save.py tracebacks on non-object JSON and non-integer caps

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** tools/balance_sim.py:381-407; tools/evaluate_save.py:97-100, 337-339, 346-356

**Evidence.** `python3 tools/balance_sim.py --targets` prints a MISSED list of 8 lines and exits 0 (main() returns nothing and is not wrapped in sys.exit). evaluate_save.py on a file containing `[1,2]`: AttributeError: 'list' object has no attribute 'get' (documented exit codes are 0/1/2; this is an uncaught traceback). On a real v2 save with caps set to the string "lots": the finding 'FAIL caps 'lots'' is printed, then describe() raises TypeError: %d format at the WHERE/MONEY lines, so the report is cut short.

**Fix.** balance_sim.main(): return 1 when misses(...) or econ_misses() is non-empty and call sys.exit(main()). evaluate_save.main(): treat non-dict JSON as 'not a save file' (exit 2), and skip describe() (or guard it with try/except that prints 'summary unavailable') when check_save reported errors.

### T13: Repo hygiene: three stale proposal worktrees and branches, .claude/ not ignored, no CLAUDE.md, no CI

- **Severity:** low · **Lands in:** dustbound · **Skeptic:** confirmed
- **Where:** .claude/worktrees/wf_6d99a677-2b6-{1,2,4}; .gitignore; repo root

**Evidence.** `git worktree list` shows three extra worktrees on branches worktree-wf_6d99a677-2b6-1/-2/-4, each one commit ('proposal', 2026-11-29) ahead of and one behind main, each changing only apps/dbound/data.py (competing 1.3 retunes); their working trees are clean. `.claude/` shows as untracked (`?? .claude/`) and is not in .gitignore, so `git add .` (the command Picoware's CONTRIBUTING.md teaches) would try to add the worktree directories. There is no CLAUDE.md and no .github/. sd-backups/ and .DS_Store are correctly ignored and untracked (sd-backups holds four raw-directory backups from 2026-11-27). A GitHub Actions run of `tools/check.sh --quick` would work as-is on ubuntu-latest with only python3 (the host tests and tools use the standard library only; sips is used only by the simulator path) once T1 is fixed. Upstream jblanked/Picoware dev has no .github directory at all, so there is no upstream CI to mirror.

**Fix.** After 1.3 is decided, keep the chosen proposal and remove the other worktrees and branches (git worktree remove + git branch -D; ask the owner first). Add `.claude/` to .gitignore. Add a CLAUDE.md with the commands and invariants listed in the notes. Add .github/workflows/check.yml running `sh tools/check.sh --quick` on push and PR with actions/setup-python.

### Worth preserving

- Host tests are fast, dependency-free and meaningful: 77 passing tests that run the real engine, including hand-computed Gen-1 damage, AI behaviour, save fallback on a fake card, real device fixtures (playtest-1 save, playtest-2 save + log) and a check that every dex entry is obtainable.
- The simulator scenario design (DbScene jumps to a prepared state; sim_smoke asserts on text pages and black-box log lines, with an allow-list for intentional errors) is a good pattern, including a simulated MemoryError recovery and a truncated save.json falling back to save.bak.
- fix_picoware_dirs.py is careful on the fix path: refuses internal and non-FAT volumes, requires FAT32 with 512-byte sectors, checks '.'/'..' and that '.' points at the folder's own cluster, refuses on unknown names with data, dry-run by default, backs up the whole chain before writing, verifies after writing, never touches the FAT, remounts in a finally block, and returns exit 2 so a chained install does not run.
- push.py never issues MKD, verifies each upload by SIZE (and bytes with --verify), saves progress after every file, retries with reconnect, and stops early with a clear message when the device stops answering; install-to-sd.sh verifies with diff/cmp before ejecting and cleans macOS sidecar files.
- evaluate_save.py runs the game's own loader and cross-checks EXP/level windows, DVs, moves, AP, flags against maps and trainers, position against tiles, counters, the backup save and the device log - it correctly rejected 8 of 8 corrupted saves I fed it (two with a traceback, see T12).
- make_audio.py is fully deterministic (seeded noise), so the 22 shipped wavs and sndinfo.py can be reproduced exactly from source.
- The upstream copy in Picoware dev is byte-identical to this repo today, the FAT32 root cause was diagnosed precisely enough that the documented fix is what merged, and .gitignore already keeps sd-backups/, .DS_Store, screenshots and reference material out of the repo.
- Docs are unusually evidence-based: PLAYTEST-1/2 and HARDWARE.md record real device heap numbers, and the content counts in ROADMAP's 'Now' column and README's scenario list all match the code.
