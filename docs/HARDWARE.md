# Dustbound on PicoCalc hardware

How Dustbound uses each piece of PicoCalc hardware, based on the ClockworkPi PicoCalc documentation
(github.com/clockworkpi/PicoCalc and its wiki) and the Picoware source (`src/MicroPython/...`).
Every hardware call is guarded: if a feature is missing (desktop simulator, a different board, no SD
sound pack), the game keeps running without it.

| Hardware | Source of truth | Picoware API | What Dustbound does with it |
|---|---|---|---|
| 320×320 LCD | Picoware `picocalc_lcd_blit` + `view_manager` draw | `vm.draw._bytearray / _fill_rectangle / _text / swap` | Tiles and creature portraits are RGB332 blits (1 byte/pixel); text and boxes are native fills. One `swap()` per frame |
| Backlight | Southbridge reg `SB_REG_BKL` 0x05 (`PicoCalc/picoware_keyboard/southbridge.h`) | `vm.draw.set_brightness(0-100)` | **Options → SCREEN** 100/80/60/40 % of your system brightness (saves battery). The system value is restored on exit |
| Battery gauge | Southbridge reg `SB_REG_BAT` 0x0B, I²C1 @ 0x1F (SDA 6 / SCL 7) | `vm.battery.percentage` (Picoware resamples every 5 min) | HUD battery icon + %, red at ≤15 %. At ≤6 % the game **autosaves once** in the overworld |
| Speakers / headphones | PWM audio on **GPIO 26 (L) / 27 (R)** (`audio/audio_config.h`) | `vm.audio.play_wav(path)`, `set_volume`, `stop` | Original chiptunes (3 looping tracks, 2 jingles) + 17 sound effects. The native mixer plays up to 4 WAV streams on core 1, so effects layer over music. Files are 8-bit mono 11025 Hz. Music loops by known length (`sndinfo.py`), the same pattern as Pico Bomber |
| microSD | `vm.storage` (FAT, paths without a leading `/`) | `serialize / deserialize / exists / mkdir / read` | Save file `picoware/dustbound/save.json`, settings `options.json`, sound pack `picoware/apps/dbound/wav/` |
| Real-time clock | `machine.RTC` via `picoware/system/time.py` | `vm.time.is_set`, `vm.time.time` | HUD clock (H:MM) once the RTC has been set by a WiFi NTP sync; hidden otherwise |
| Keyboard | Southbridge STM32 key FIFO (`SB_REG_FIF` 0x09) | `vm.button` (one press per frame) | Arrows **or** WASD = D-pad, Enter/Space/Z = A, Backspace/Esc/X = B, M/Tab = menu. A press made during an animation is held and used when it ends, not dropped |
| F1 screenshot | `view_manager.py` (`BUTTON_F1` → `screenshot<date>.bmp`) | built in | Works anywhere in the game, for sharing screens |
| WiFi | Pico 2 W CYW43 | Picoware `ftp-server` app | Wireless installs with `tools/push.py` (see README) |

## Display notes (learned the hard way)

- `_bytearray(x, y, w, h, buf)` is an 8-bit blit when `len(buf) == w*h`. It clips the right and bottom
  edges, but x/y are unsigned, so a tile hanging off the **left** edge is drawn from a pre-cropped
  16-px half instead (`scene.Overworld._half`).
- Never pass `invert` to the blit: it modifies the buffer in place.
- Text sizes: 0 = 5×8 (6 px advance), 1 = 7×12 (8), 2 = 11×16 (12), 4 = 17×24 (17).

## Memory

Creature portraits are built on demand from 40×40 pixel-art grids and scaled 2× or 3× into RGB332
buffers. At most 3 portraits and 24 walking-sprite run lists are cached; the portrait cache is dropped
when a battle starts or ends. PSRAM (`vm.has_psram`, `picoware/system/psram.py`) is not needed; a
future version could keep every portrait resident on boards that report it.

## Not used yet (and why)

- **Keyboard backlight** (`SB_REG_BK2` 0x0A): Picoware exposes no Python call for it.
- **LCD hardware scroll**: it conflicts with Picoware's full-frame `swap()`, so the map scrolls by redraw.
- **WiFi link battles / trades**: possible later over Picoware's socket APIs. Nothing in the save
  format blocks it.
