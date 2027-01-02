# Dustbound on PicoCalc hardware

How Dustbound uses each piece of PicoCalc hardware, based on the ClockworkPi PicoCalc documentation
(github.com/clockworkpi/PicoCalc and its wiki) and the Picoware source (`src/MicroPython/...`).
Every hardware call is guarded: if a feature is missing (desktop simulator, a different board, no SD
sound pack), the game keeps running without it.

| Hardware | Source of truth | Picoware API | What Dustbound does with it |
|---|---|---|---|
| 320×320 LCD | Picoware `picocalc_lcd_blit` + `view_manager` draw | `vm.draw._bytearray / _fill_rectangle / _text / swap` | Map tiles are RGB332 blits (1 byte/pixel). Sprites, creature portraits, text and boxes are native fills. One `swap()` per frame |
| Backlight | Southbridge reg `SB_REG_BKL` 0x05 (`PicoCalc/picoware_keyboard/southbridge.h`) | `vm.draw.set_brightness(0-100)` | **Options → SCREEN** 100/80/60/40 % of the brightness the game found at start (saves battery), and that level is put back on exit. The level is read from the chip (`picoware_southbridge.read_lcd_backlight`, guarded) because the keyboard's brightness keys change it without telling Picoware. The chip only has steps of 16 and never goes under 16, so the four options land on its steps and each is at least one step under the one before: from 100 they are 100, 80, 64 and 48 |
| Battery gauge | Southbridge reg `SB_REG_BAT` 0x0B, I²C1 @ 0x1F (SDA 6 / SCL 7) | `vm.battery.percentage` (a live I²C read on each call; the keyboard chip refreshes its value every 20 s; bit 7 is the charging flag, which Picoware masks off; 0 means no cells or a failed read) | HUD battery icon + %, red at ≤15 %, hidden when the reading is 0. The game reads it every 30 s in every screen. At ≤6 % and not charging (`picoware_southbridge.is_battery_charging`, guarded) it **autosaves once**, at the next quiet moment on the map |
| Speakers / headphones | PWM audio on **GPIO 26 (L) / 27 (R)** (`audio/audio_config.h`) | `vm.audio.play_wav(path)`, `set_volume`, `stop` | Original chiptunes (3 looping tracks, 2 jingles) + 17 sound effects. The native mixer plays up to 4 WAV streams on core 1, so effects layer over music. Files are 8-bit mono 11025 Hz. Music loops by known length (`sndinfo.py`), the same pattern as Pico Bomber. The system volume is put back on exit. See [Sound](#sound) for the two limits the sound pack is built around |
| microSD | `vm.storage` (FAT, paths without a leading `/`) | `read / write / size / deserialize / exists / mkdir / remove` | In `picoware/dustbound/`: the save slots `save.json`, `save2.json` and `save3.json`, the save before the last one `save.bak`, settings `options.json`, and the black-box log `log.txt`. Sound pack in `picoware/apps/games/dbound/wav/` |
| Real-time clock | `machine.RTC` via `picoware/system/time.py` | `vm.time.is_set`, `vm.time.time` | HUD clock (H:MM) once the RTC has been set by a WiFi NTP sync; hidden otherwise |
| Keyboard | Southbridge STM32 key FIFO (`SB_REG_FIF` 0x09) | `vm.button` (one press per frame) | Arrows **or** WASD = D-pad, Enter/Space/Z/J = A, Backspace/Esc/X/K = B, M/Tab = menu (Picoware's own CENTER, BACK and START buttons work too). A press made during an animation is held and used when it ends, not dropped |
| F1 screenshot | `view_manager.py` (`BUTTON_F1` → `screenshot<date>.bmp`) | built in | Works anywhere in the game, for sharing screens |
| WiFi | Pico 2 W CYW43 | `vm.wifi.wlan`, plain sockets; Picoware's `ftp-server` app | Battles between two people: START, LINK ([LINK.md](LINK.md), and [WiFi](#wifi) below). Wireless updates with `tools/push.py`; the first install comes from the Mac (see below) |

## Display notes (learned the hard way)

- `_bytearray(x, y, w, h, buf)` is an 8-bit blit when `len(buf) == w*h`. It clips the right and bottom
  edges, but x/y are unsigned, so a tile hanging off the **left** edge is drawn from a pre-cropped
  16-px half instead (`scene.Overworld._half`).
- Never pass `invert` to the blit: it modifies the buffer in place.
- Text sizes: 0 = 5×8 (6 px advance), 1 = 7×12 (8), 2 = 11×16 (12), 4 = 17×24 (17).

## SD card: a Picoware driver bug to work around

Picoware reads and writes the card with its own FAT32 driver (`src/MicroPython/sd/fat32.c`), not
MicroPython's. Two bugs in it shape how Dustbound gets installed:

1. **New folders are only partly set up.** `fat32_dir_create_unlocked()` writes just the first
   512-byte sector of a new folder's cluster. On a card with 32 KB clusters, the other 63 sectors keep
   whatever deleted data was there. Picoware always writes a long-name entry, so each file uses two
   32-byte slots, and the first sector fills up at 7 files.
2. **Directory reads trust that stale data.** `fat32_dir_read_unlocked()` uses a long-name entry's
   sequence number as a buffer offset without checking its range. Once a lookup runs past the first
   sector into stale bytes, it can write past the end of a stack buffer.

Together they mean a folder **created on the device** (for example by FTP `MKD`) works for 7 files.
After that, creating a file fails (`550 Failed to open file` from ftp-server), and reads can crash the
device. Folders created by a computer are zeroed properly and are fine. This also explains why
Dustline's wireless pushes always worked: its folder was first made on the Mac.

What Dustbound does about it:
- **First install from the Mac** (`tools/install-to-sd.sh`). After that, updates go over WiFi.
- **The game lies in Picoware's games folder**, `picoware/apps/games/`, and is opened from Library →
  Applications → Games. Picoware's loader puts `picoware/apps` on the import path ahead of
  `picoware/apps/games` and never takes either off again, so a copy that an older install left in
  `picoware/apps` is the one that runs, from both menus. The install removes it and `push.py`
  refuses beside it. An emptied `picoware/apps/dbound/` folder is enough to hide the package (the
  App Store deletes files, never folders), so the entry imports the `dbound` that lies beside it.
- **`tools/push.py` never creates folders.** It refuses until `dbound/` and `dbound/wav/` exist.
- **`tools/fix_picoware_dirs.py` repairs a card that already has broken folders.** It keeps the
  first sector of `dbound/` and `dbound/wav/` and zeroes everything after it, in `picoware/apps/games/`
  and in `picoware/apps/`, where installs from before the move to the games folder put them (the
  Mac install deletes those, which is only safe once they are repaired). That includes any
  extra cluster the device chained on while retrying, where the failed uploads left 0-byte entries.
  It backs up the original bytes first and refuses if anything past the first sector holds data
  under a name that isn't Dustbound's (a size, a folder, or a start cluster all count as data). It
  needs sudo and the card in the Mac. `--restore` writes a backup back only to the card it came
  from (same volume ID and layout, the folder still in the same cluster) and first saves what it
  is about to overwrite. `tests/test_tools.py` runs all of this on a small FAT32 image.
  It was tested on FAT32 images shaped like a real broken card: 32 KB clusters, two-cluster
  folders, and the same leftover entries. The tests covered fix, undo (byte-identical), fix again,
  a no-op second run, the refusal case, and `install-to-sd.sh` afterwards. Before the fix,
  `fsck_msdos -n` reports garbage entries. After it, the only report is the failed uploads'
  orphaned clusters, which are harmless.
- **The save folder `picoware/dustbound/` stays safe even when the device created it.**
  `install-to-sd.sh` now makes it on the Mac, and on older cards the game made it. Either way it
  holds at most six files: the save slots `save.json`, `save2.json` and `save3.json` (v2.3),
  `save.bak`, `options.json` and `log.txt`. With `.` and `..` that is 14 of the first sector's 16
  entries; three slots with a backup each would need 18, which is why they share one. Rewriting a file doesn't use up slots: Picoware's
  `sd_mp.write()` overwrites by deleting the file and creating it again, and `new_entry()` in
  `fat32.c` takes the first run of free slots from the start of the folder, which is the run the
  delete just freed. Appending to `log.txt` only grows the file's data, not the folder. Never add
  another file there.

Upstream has fixed the first bug, but only on Picoware's `dev` branch: commit `7d80fff7`
(2026-11-15) clears the new folder's whole cluster in `fat32_dir_create_unlocked()`. It is not in
v2.6.0, so everything above stays until the PicoCalc runs a build with that commit. The second
bug still wants a range check on `seq & 0x3F` (1..20) before it is used.

## Memory

The MicroPython heap is tight. In the builds of November 2026 Picoware allocated the 320×320
framebuffer (100 KB) from it (playtest 3 had 178 KB in use at the title with everything loaded, which
leaves no room for it: the build on the card in December keeps it elsewhere), and
compiling the game's `.py` source on the device (about 120 KB in v1.0.1, 166 KB in v1.1.2, 171 KB at
HEAD before Drop A, 183 KB with it) leaves the rest fragmented. v1.0 built each battle portrait as a
14 KB RGB332 buffer, and that ran out of memory at the first battle on real hardware.

Since v1.0.1, portraits and walking sprites are stored as packed rectangles and drawn with native
fills:
- Each rectangle is 5 bytes: x, y, w, h, shade. Equal runs on consecutive rows merge into one
  rectangle.
- A portrait takes 380–760 bytes instead of 14,400, using 76–152 fills.
- The result is pixel-identical: checked against the old renderer for every species, facing
  direction and size.
- The biggest single allocation the game makes is now the 1.6 KB shade grid used while a portrait
  is built.

If a redraw still runs out of memory, the app drops its picture caches, collects garbage and draws
once more. Drawing never changes game state, so this is safe. PSRAM (`vm.has_psram`) is not needed.

Sizes measured on the desktop MicroPython build (64-bit, so roughly twice the PicoCalc's 32-bit
numbers): importing the whole game takes about 159 KB in v1.1.0 (147 KB in v1.0.1; the data tables
are 25 KB), a 6-critter world 5 KB, and each critter in the box about 520 bytes, so a full box of
20 adds about 10 KB. Drop A (two maps, six critters, aimed shots) adds 8.3 KB to importing the pure
modules and 8.9 KB to the whole game (158.7 to 167.5 KB). `data.py` grows from 30.2 to 44.3 KB, and
`art.py` shrinks from 39.6 to 32.7 KB: the portraits are kept as text since Drop A (an op was a
tuple before), and sixteen of them now take less memory than ten did. Compiling `data.py` needs a
heap of 80.9 KB (54.3 KB before) and importing every module one of 324.6 KB (315.4 KB before): the
lowest heap at which that size and the next two all import. The PicoCalc's own numbers are next.

### Measured on the PicoCalc (v1.1.0, 2026-11-28)

These are v1.1.0's numbers. v1.1.1 and v1.1.2 added code (Field Notes, the trainer AI, the sell
menu, save checks) and have not been measured on the device: the log from playtest 3 is the new
baseline.

From the black-box log of [playtest 2](PLAYTEST-2.md): a new game, 27 minutes, all 5 maps and
15 battles (two of them against Vex), a 7th critter sent to the box and a swap at the terminal.
There were no errors.

| Lowest seen (bytes) | Free | Largest block |
|---|---|---|
| Title | 101,456 | 56,232 |
| Map entry | 66,368 | 45,401 |
| Battle start | 65,344 | 45,378 |
| Battle end, portraits still loaded | 62,816 | 22,764 |

- **Total heap.** 357,440 bytes (free + used). At the title, 256 KB is already in use: the 100 KB
  framebuffer, Picoware itself, and the game's compiled code and data.
- **Free memory.** It drops the first time each map is drawn, then holds. For the last 17 minutes
  it stayed between 66.3 and 66.6 KB, through two boss fights and two wild ones. That is the
  picture caches filling, not a leak. The biggest cache is the tile cache (`art._tile_cache`):
  - It keeps every 32×32 tile it has drawn, 1 KB each. In v1.1.0 it emptied only after a
    MemoryError, and the 5 maps use 17 tile types, so it settled at about 17 KB.
  - Since the commit after v1.1.2 that made a warp drop the tiles the new map never draws, it holds
    one map's tiles and peaks at the busiest map: at most 10 tile types, about 10 KB (a test pins
    the 10). Drop A adds two tile types (19 in all) and no more than that to the peak.
  - The walking-sprite cache is capped at 24 sprites (about 7 KB), and portraits are dropped after
    every battle.
- **Largest block.** It is smallest at the end of a battle, down to 22.7 KB, and back to 45–50 KB
  on the map. The largest single requests leave a wide margin:
  - In battle, the 1.6 KB shade grid used while a portrait is built.
  - On the map, where saving happens, the save text: 1.6 KB now, about 5 KB with a full box.
- **Decision (roadmap 0.3): v1.x doesn't need precompiled `.mpy`.** When content grew, the first
  lever was a tile cache that holds only the current map's tiles, and a warp now does that. It caps
  the cache at the busiest map's tile count however many maps there are: 10 KB, for Peebles.

### Drop A device check (passed in playtest 3)

Drop A is built and tested on the desktop only. To check it on the PicoCalc, install it from the
Mac (`tools/install-to-sd.sh`; it puts the game in `picoware/apps/games/` and removes the copy in
`picoware/apps/`) and open it from Library → Applications → Games. Play a new game or a
save that has beaten Vex: walk Route 73, fight Scout Wren, heal at the medic in Hillsboro and fight
Mayor Volta, then read the `log.txt` heap table and compare it with the v1.1.0 table above. The
build label is still v1.1.2, so tell this log from a playtest 3 log by its `map Route 73` and
`battle volta` lines. The game has never been started from the Games menu on the device: the
`title` line is also the first measurement of what that menu leaves on the heap.

Pass line, in absolute numbers from the v1.1.0 table (playtest 3's log can tighten it later):
- no MemoryError at start (one means `data.py` no longer compiles in the largest free block);
- title: largest block at least 45,000 bytes (v1.1.0: 56,232);
- battle end, portraits still loaded: largest block at least 18,000 bytes (22,764) and free at
  least 50,800 bytes (within 12,000 of 62,816);
- no error line anywhere in the log.

If the title check fails, the levers in order are `.mpy` for `data.py` (roadmap 0.3; the `.py` must
not stay beside it), shorter dex texts, one Route 73 trainer less. Write the numbers into this
section.

Result, from the log of playtest 3 (2026-12-28, `tests/fixtures/playtest3/log.txt`: Route 73, all
three of its trainers, Hillsboro and Mayor Volta three times): it started every time, and there
is no error line in what the log still holds (the game had trimmed its oldest part). Title:
largest block 77,387 bytes at the lowest of three launches (119,578 at the highest), free
144,688. Battle end: largest block 77,199 at the lowest of 50, free 119,744. Every line of the
pass list holds with room to spare.

### Launch memory check (v1.3, to do)

Playtest 3's log has three launches with 178.6, 169.5 and 144.7 KB free at the title. That was
first read as memory lost from launch to launch in one power-on. It is not: each launch followed
its own power-on. The first logged no `exit` (the PicoCalc was switched off or reset at the
title), and the third began 447 s after power-on, before the second (begun at 430 s and left 26 s
later) had ended. What the numbers do show is that the heap the game finds depends on what the
PicoCalc did since it was switched on: about 34 KB less after seven minutes than after ten
seconds (free plus used also adds up to less: 357,440, 356,928 and 352,192 bytes). Whether a
relaunch itself loses memory has not been measured yet.

Since v1.3.0-alpha.5 the log can tell both: open the game three times without switching the
PicoCalc off (leave it with QUIT or BACK each time, and play a few minutes in between), then run
`tools/evaluate_save.py` on the card. Its report has a table of the launches:

```
  launches in one power-on (free bytes)   before loading   at the title   once unloaded   started
    launch 1                                  230000         178000          229000       40s
    launch 2                                  228000         169000          204000      200s
    (one power-on as far as the clock tells: ...)
    27.0 KB lost between launches before the game loads: over the 5 KB target (ROADMAP G7)
    the game left 1.0 KB behind in launch 1, 24.0 KB in launch 2
```

How to read it:
- **`started`** is when the launch began, in seconds after power-on. The table only compares
  launches of one power-on, and the clock is all it has to tell them apart: a launch counts as the
  same power-on when it began after the one before it had ended, and that one logged its `exit`
  (one without was cut off by the power switch or a reset, and the report names it under the
  `LOG:` line). The first launch after a power-on
  always has the cleanest heap, so if the PicoCalc was switched off between two rows (and left
  off for longer than the first launch lasted, which the clock can't show), ignore the comparison.
  "Lost" is how far a later launch fell below an earlier one; a launch with more free memory than
  the one before is not a loss.
- **`before loading` of launch 1** is what Picoware hands the game in that power-on. Playtest 3
  saw the title differ by 34 KB between power-ons, so note what ran on the PicoCalc before the
  game (other apps, Wi-Fi) when this number is low.
- **"the game left N KB behind"** is `before loading` minus `once unloaded` of the same launch.
  More than a kilobyte or two means something of the game survives its unload: look for what
  Picoware still holds (a view, a callback, a sound buffer).
- **`once unloaded` of one launch against `before loading` of the next** is what Picoware itself
  did in between (its Games menu, its app loader). The game can't fix that; report it upstream.
- **`before loading` steady but `at the title` falling** means the game loads more each time (a
  bigger save, a cache that isn't dropped), not a leak between launches.

The target is three launches within 5 KB of each other before loading. Write the table into this
section.

## Sound

Two things on the board shape `tools/make_audio.py`:

- **The speakers get nothing much below about 226 Hz.** Each speaker amp's input goes through
  15 nF in series with 47 K (schematic, AUDIO sheet), a high-pass at about 226 Hz, and the
  speakers are small. The bass lines were written at E2 to D3 (82-147 Hz); since v1.1.2 they play
  one octave up (E3 and above). Headphones are not affected: that path leaves before the amps.
- **Music and effects share one 8-bit range.** Picoware's mixer adds the streams and clips the
  sum before the volume is applied, so turning the volume down does not help. Music is capped
  at a peak of 56 and effects at 70 (of 127), and the generator stops if the two could exceed
  127 together. Before v1.1.2, battle music plus the `super` effect reached 196.

Neither change has been heard on the device yet (playtest 3).

## WiFi

What `dbound/link.py` goes by. Read in the source of Picoware and MicroPython 1.28; not tried on the
PicoCalc yet (2026-12-29):

- **Join with `vm.wifi.wlan.connect()`, not with Picoware's `connect_async()`.** That one starts a
  thread on core 1, where the audio mixer plays the music.
- **Nothing waits.** Every socket is non-blocking and looked after once a frame. While a connection
  is being made, `connect` raises EINPROGRESS and `send` EAGAIN; `recv` raises EAGAIN until there is
  data, and gives `b""` once the other side has hung up.
- **One request, one connection.** The board has room for five TCP connections, so none stays open.
- **Picoware remembers one network** (`Settings.wifi_settings`). Its access-point mode (`WiFi.connect`
  with `sta_mode=False`) sets up the station interface, so LINK doesn't host on the PicoCalc.
- **MicroPython keeps the value of a deleted attribute.** `del obj.x` frees the name but not what it
  held (`py/objtype.c`), so LINK sets its hooks on the app to None before it deletes them. Without
  that its 13 KB stayed in memory after it was closed.

## Power

What the keyboard chip's firmware does as the battery runs down, for reference next to the 6 %
autosave: at 20 % and under the charge LED is lit, at 1 % and under it blinks, and four 20-second
readings of 0 % in a row switch the PicoCalc off. The firmware's own notes put 5 % at about 3.5 V,
so 6 % leaves real time to write a save. The HOME key leaves the game without saving.

## Diagnostics: the black-box log

Picoware writes its own `picoware/log.txt` only in debug mode, so in normal use a crash left no
trace. Since v1.1.0 the game keeps `picoware/dustbound/log.txt` (`dbound/blackbox.py`):
- a `== start` line per session, with the seconds since power-on (a long time means other apps
  ran first and may have left the heap fragmented) and, since v1.3.0-alpha.5, the heap at that
  moment: only the log module is loaded then, so this is what Picoware hands the game;
- `unloaded` as the last line of a session that was left cleanly, with the heap once every game
  module is gone again. The next `== start` in the same power-on should find as much;
- heap numbers at the title, every map entry, and the start and end of every battle: `free` and
  `used` bytes after a collection, and `big`, the largest block the heap can still hand out. An
  allocation bigger than `big` fails even when `free` is large. The battle-end numbers are taken
  before the portraits are dropped, so they show the battle's peak;
- every caught error with its traceback and the heap at that moment, including a draw that ran out
  of memory and recovered;
- `saved` / `save FAILED`, which file a game was loaded from, and `exit` on a clean exit. A session
  without `exit` ended in a crash, a reset or a flat battery.

Each line is appended and the file closed at once, so lines survive a crash. When a session starts
and the file is over 16 KB, it is cut back to its newest 6 KB. `tools/evaluate_save.py` summarises
the log beside the save it checks.

## Not used yet (and why)

- **Keyboard backlight** (`SB_REG_BK2` 0x0A): reachable since Picoware added the
  `picoware_southbridge` module (`read_keyboard_backlight` / `write_keyboard_backlight`). The chip
  takes 0 (off) or 32 to 224 in steps of 32; 255 turns it off. Off by default because it costs
  battery; roadmap 4.2.
- **Power off** (`write_power_off_delay`, at least 6 s): would allow a "save and power off" menu
  entry; roadmap 4.2.
- **LCD hardware scroll**: it conflicts with Picoware's full-frame `swap()`, so the map scrolls by redraw.
- **WiFi trades**: the pocket server that LINK battles use could carry them. Nothing in the save
  format blocks it.
