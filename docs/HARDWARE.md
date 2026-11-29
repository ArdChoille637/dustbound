# Dustbound on PicoCalc hardware

How Dustbound uses each piece of PicoCalc hardware, based on the ClockworkPi PicoCalc documentation
(github.com/clockworkpi/PicoCalc and its wiki) and the Picoware source (`src/MicroPython/...`).
Every hardware call is guarded: if a feature is missing (desktop simulator, a different board, no SD
sound pack), the game keeps running without it.

| Hardware | Source of truth | Picoware API | What Dustbound does with it |
|---|---|---|---|
| 320×320 LCD | Picoware `picocalc_lcd_blit` + `view_manager` draw | `vm.draw._bytearray / _fill_rectangle / _text / swap` | Map tiles are RGB332 blits (1 byte/pixel). Sprites, creature portraits, text and boxes are native fills. One `swap()` per frame |
| Backlight | Southbridge reg `SB_REG_BKL` 0x05 (`PicoCalc/picoware_keyboard/southbridge.h`) | `vm.draw.set_brightness(0-100)` | **Options → SCREEN** 100/80/60/40 % of your system brightness (saves battery). The system value is restored on exit |
| Battery gauge | Southbridge reg `SB_REG_BAT` 0x0B, I²C1 @ 0x1F (SDA 6 / SCL 7) | `vm.battery.percentage` (Picoware resamples every 5 min) | HUD battery icon + %, red at ≤15 %. At ≤6 % the game **autosaves once** in the overworld |
| Speakers / headphones | PWM audio on **GPIO 26 (L) / 27 (R)** (`audio/audio_config.h`) | `vm.audio.play_wav(path)`, `set_volume`, `stop` | Original chiptunes (3 looping tracks, 2 jingles) + 17 sound effects. The native mixer plays up to 4 WAV streams on core 1, so effects layer over music. Files are 8-bit mono 11025 Hz. Music loops by known length (`sndinfo.py`), the same pattern as Pico Bomber |
| microSD | `vm.storage` (FAT, paths without a leading `/`) | `read / write / size / deserialize / exists / mkdir` | In `picoware/dustbound/`: the save `save.json`, the save before it `save.bak`, settings `options.json`, and the black-box log `log.txt`. Sound pack in `picoware/apps/dbound/wav/` |
| Real-time clock | `machine.RTC` via `picoware/system/time.py` | `vm.time.is_set`, `vm.time.time` | HUD clock (H:MM) once the RTC has been set by a WiFi NTP sync; hidden otherwise |
| Keyboard | Southbridge STM32 key FIFO (`SB_REG_FIF` 0x09) | `vm.button` (one press per frame) | Arrows **or** WASD = D-pad, Enter/Space/Z = A, Backspace/Esc/X = B, M/Tab = menu. A press made during an animation is held and used when it ends, not dropped |
| F1 screenshot | `view_manager.py` (`BUTTON_F1` → `screenshot<date>.bmp`) | built in | Works anywhere in the game, for sharing screens |
| WiFi | Pico 2 W CYW43 | Picoware `ftp-server` app | Wireless updates with `tools/push.py`. The first install comes from the Mac (see below) |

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
- **`tools/push.py` never creates folders.** It refuses until `dbound/` and `dbound/wav/` exist.
- **`tools/fix_picoware_dirs.py` repairs a card that already has broken folders.** It keeps the
  first sector of `dbound/` and `dbound/wav/` and zeroes everything after it. That includes any
  extra cluster the device chained on while retrying, where the failed uploads left 0-byte entries.
  It backs up the original bytes first and refuses if anything past the first sector holds data
  under a name that isn't Dustbound's. It needs sudo and the card in the Mac.
  It was tested on FAT32 images shaped like a real broken card: 32 KB clusters, two-cluster
  folders, and the same leftover entries. The tests covered fix, undo (byte-identical), fix again,
  a no-op second run, the refusal case, and `install-to-sd.sh` afterwards. Before the fix,
  `fsck_msdos -n` reports garbage entries. After it, the only report is the failed uploads'
  orphaned clusters, which are harmless.
- **The save folder `picoware/dustbound/` is created on the device but stays safe.** It holds
  exactly four files: `save.json`, `save.bak`, `options.json` and `log.txt`. With `.` and `..`
  that is 10 of the first sector's 16 slots. Rewriting a file doesn't use up slots: Picoware's
  `sd_mp.write()` overwrites by deleting the file and creating it again, and `new_entry()` in
  `fat32.c` takes the first run of free slots from the start of the folder, which is the run the
  delete just freed. Appending to `log.txt` only grows the file's data, not the folder. Never add a
  fifth file there.

The upstream fix would be to `clear_cluster()` the new folder's whole cluster in
`fat32_dir_create_unlocked()`, and to range-check `seq & 0x3F` (1..20) before using it.

## Memory

The MicroPython heap is tight. Picoware allocates the 320×320 framebuffer (100 KB) from it, and
compiling about 120 KB of `.py` source on the device leaves the rest fragmented. v1.0 built each
battle portrait as a 14 KB RGB332 buffer, and that ran out of memory at the first battle on real
hardware.

Since v1.0.1, portraits and walking sprites are stored as packed rectangles and drawn with native
fills:
- Each rectangle is 5 bytes: x, y, w, h, shade. Equal runs on consecutive rows merge into one
  rectangle.
- A portrait takes 385–760 bytes instead of 14,400, using 77–152 fills.
- The result is pixel-identical: checked against the old renderer for every species, facing
  direction and size.
- The biggest single allocation the game makes is now the 1.6 KB shade grid used while a portrait
  is built.

If a redraw still runs out of memory, the app drops its picture caches, collects garbage and draws
once more. Drawing never changes game state, so this is safe. PSRAM (`vm.has_psram`) is not needed.

Sizes measured on the desktop MicroPython build (64-bit, so roughly twice the PicoCalc's 32-bit
numbers): importing the whole game takes about 159 KB in v1.1.0 (147 KB in v1.0.1; the data tables
are 25 KB), a 6-critter world 5 KB, and each critter in the box about 520 bytes, so a full box of
20 adds about 10 KB. The PicoCalc's own numbers are next.

### Measured on the PicoCalc (v1.1.0, 2026-11-28)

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
  - It keeps every 32×32 tile it has drawn, 1 KB each, and empties only after a MemoryError.
  - The 5 maps use 17 tile types, so it settles at about 17 KB.
  - The walking-sprite cache is capped at 24 sprites (about 7 KB), and portraits are dropped after
    every battle.
- **Largest block.** It is smallest at the end of a battle, down to 22.7 KB, and back to 45–50 KB
  on the map. The largest single requests leave a wide margin:
  - In battle, the 1.6 KB shade grid used while a portrait is built.
  - On the map, where saving happens, the save text: 1.6 KB now, about 5 KB with a full box.
- **Decision (roadmap 0.3): v1.x doesn't need precompiled `.mpy`.** When content grows, the first
  lever is a tile cache that holds only the current map's tiles. That caps it at the busiest
  map's tile count however many maps there are: 10 KB today, for Dry Wells.

## Diagnostics: the black-box log

Picoware writes its own `picoware/log.txt` only in debug mode, so in normal use a crash left no
trace. Since v1.1.0 the game keeps `picoware/dustbound/log.txt` (`dbound/blackbox.py`):
- a `== start` line per session, with the seconds since power-on (a long time means other apps
  ran first and may have left the heap fragmented);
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

- **Keyboard backlight** (`SB_REG_BK2` 0x0A): Picoware exposes no Python call for it.
- **LCD hardware scroll**: it conflicts with Picoware's full-frame `swap()`, so the map scrolls by redraw.
- **WiFi link battles / trades**: possible later over Picoware's socket APIs. Nothing in the save
  format blocks it.
