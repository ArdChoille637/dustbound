# PicoCalc hardware fact sheet

Read from the ClockworkPi PicoCalc repo (github.com/clockworkpi/PicoCalc: `clockwork_Mainboard_V2.0_Schematic.pdf`, the STM32 keyboard firmware in `Code/picocalc_keyboard`) and the Picoware source at v2.6.0, on 2026-12-04. Nothing here was measured on a device.

`PC` = a clone of the PicoCalc repo, `PW` = `~/Claude/picoware/src/MicroPython`.

## Sources

PicoCalc repo shallow-cloned to <scratch>/picocalc/repo. Layout: Bin/ (prebuilt firmware, including STM32 BIOS 1.2/1.4/1.6/1.7 images), Code/ (picocalc_keyboard = STM32 firmware source, plus helloworld, lvgl demo, kbd tester, multi booter, MP3Player, patches), PCB/ (gerbers), wiki/ (setup guides only, no hardware reference), and PDFs: clockwork_Mainboard_V2.0_Schematic.pdf (1 page, 7 blocks: POWER, MCU, PICO, LCD, AUDIO, KEY, DEBUG), AXP2101 datasheet, ST7365P spec, assembly guide. The firmware source in the repo reports BIOSVERSION 0x16 (v1.6); a v1.7 binary ships without matching source, so v1.7 behaviour may differ. Picoware clone is at commit 8915fbe7.

## Pico socket pinout (schematic pico block; matches picoware)

GP0/GP1 UART0 TX/RX. GP2-GP5 PSRAM SIO0-3 (RAM_TX, RAM_RX, RAM_IO2, RAM_IO3). GP6 I2C1 SDA and GP7 I2C1 SCL with 4.7 K pull-ups to 3V3_OUT, to STM32 PB9/PB8. GP8/GP9 UART1 TX/RX to STM32 UART3. GP10 LCD SCK, GP11 LCD MOSI, GP12 LCD MISO, GP13 LCD CS, GP14 LCD DC, GP15 LCD RST (SPI1; Picoware lcd.h uses 13/14/15 and an 80 MHz baud define). GP16 SD MISO, GP17 SD CS, GP18 SD SCK, GP19 SD MOSI (SPI0; Picoware sd_config.h matches, 25 MHz). GP20 PSRAM CS, GP21 PSRAM SCK (Picoware psram_qspi.h matches). GP22 SD card-detect (10 K pull-up). GP26 PWM_L, GP27 PWM_R. GP28 is not used on the board.

## Lcd

40-pin FPC J401 with IM0-2 tied high (SPI mode) and the parallel data bus grounded; the controller per the repo's spec PDF is ST7365P. The panel's TE (tearing-effect) pin is not routed to the Pico, so there is no vsync signal and swap() cannot be synchronised to refresh. Backlight: TPS6116x boost from BLDO1 with CTRL = LCD_BL, driven by STM32 PA8 at 10 kHz PWM. The Pico has no direct backlight pin; all brightness goes through I2C register 0x05.

## Psram and expansion

U301 is an ESP-PSRAM64H (8 MB, powered from ALDO2) on GP2-5/20/21. Side header J703 carries 3V3_OUT, GP2, GP3, GP4, GP5, GP21, GP28, GND; GP2-5 and GP21 are shared with the PSRAM, so GP28 (ADC2) is the only fully free GPIO. Header J702 carries MCU_3V3, UART0 RX/TX, STM32 UART1 RX/TX, STM32 USB D+/D-, GND. Dustbound does not use PSRAM, and HARDWARE.md's statement that it is not needed still holds.

## Usb-c

The mainboard port's data lines go through a WAS7227 mux (SEL2) to either a CH340C USB-UART or the STM32's USB. The CH340C's serial goes through a second mux (SEL1, shared with STM32 BOOT0) to either Pico UART0 (GP0/GP1) or STM32 UART1. A 2-way DIP switch (SW701) sets SEL1/SEL2. The mainboard USB-C is therefore never the Pico's native USB; that is only on the Pico module's own connector. VBUS feeds the AXP2101.

## Power tree

AXP2101 PMIC with a KS18650X2 holder: two 18650 cells in parallel (1S2P). DCDC1 feeds MCU_3V3 (STM32, always on). IPS/VSYS goes through a WAS4603 load switch, enabled by PICO_EN (STM32 PA13), to PICO_VSYS, which supplies the Pico's VSYS pin and both speaker amps. ALDO1 = SD card, ALDO2 = PSRAM, ALDO3 = LCD logic, ALDO4 = audio buffer and headphone-detect pull-up, BLDO1 = LCD backlight boost, BLDO2 = keyboard backlight boost. TS pin is 10 K to ground with no thermistor (firmware disables TS measurement). VBACKUP/VRTC are unconnected, so there is no battery-backed RTC and the HUD clock needs NTP after every power-on, as HARDWARE.md says. Charge current is not set anywhere in the firmware source, so the AXP2101 default applies (value not verified). SW102 is the power key on PWRON; SW101 resets the STM32.

## Stm32 southbridge protocol

I2C slave 0x1F at 100 kHz. Write one byte (register, bit 7 = write flag) plus an optional value byte, then read 2 bytes. Registers (reg.h): 0x01 VER (returns 0x16); 0x02 CFG, 0x03 INT, 0x06 DEB, 0x07 FRQ exist in the enum but are not handled over I2C in this source (they return 0,0); 0x04 KEY (byte0 = FIFO count in bits 0-4, caps lock bit 5, num lock bit 6); 0x05 BKL LCD backlight (0-255, snapped to multiples of 16, clamped 16..240, power-on default 32); 0x08 RST (delays, then resets the STM32, which power-cycles the Pico via PICO_EN); 0x09 FIF (returns [state, key]; state 1 pressed, 2 hold, 3 released; FIFO depth 31; hold after 300 ms); 0x0A BK2 keyboard backlight (multiples of 32; below 32 or above 240 = off); 0x0B BAT (bits 0-6 percent, bit 7 charging, 0 = no battery; refreshed every 20 s and on PMU events); 0x0C C64 matrix (10-byte reply); 0x0D C64 joystick bits; 0x0E OFF (read returns 1; write = power-off delay in seconds, minimum 6).

## Firmware-level hotkeys and watchdog

keyboard.ino:162-182 handles modifier combos entirely in the STM32: ',' and '.' step the LCD backlight by 16, space cycles the keyboard backlight by 32, 'B' flashes the battery level on the LED. Those keys are swallowed and change registers behind Picoware's back. A short press of the power key enqueues key code 0x91; a long press shuts the PMU down immediately with no warning to the Pico, so no autosave is possible. The firmware re-initialises its I2C slave if it sees no I2C traffic for 2.5 s.

## Audio chain (schematic audio block)

GP26/GP27 go to an NC7WZ16 buffer (ALDO4), then 220R series with 100R to ground (x0.31 divider) and 100 nF, giving a first-order low-pass at about 23 kHz. Then 47 uF DC block with 1.8 K to ground, then SW501 (JC101GV01, drawn as a dual-gang variable resistor, i.e. an analog volume control) to nets PCM_AUDIO_L/R. Those nets go directly to the PJ-327C headphone jack and, through 15 nF + 47 K (about 226 Hz high-pass from the external parts), to two AW8010 mono amps on PICO_VSYS driving the two speakers. Headphone detect goes to STM32 PC12; the firmware polls it every ~10 ms and drives PA_EN low to mute the speaker amps when a plug is detected. The Pico is not told, and no Python API reports headphone state.

## Picoware audio facts (pw/audio/audio.c, rp2 path)

10-bit PWM (wrap 1023) fed by DMA at the WAV's sample rate. Up to 4 WAV streams (MAX_WAV_STREAMS) mixed on core 1 with a saturating add; volume (0-100) is applied after the mix. The first active stream sets the output rate and the RP2 mixer does not resample, so every WAV must share one sample rate (today 11025 Hz) or the others play at the wrong pitch. 8, 16 and 24-bit PCM, mono or stereo, are accepted; 16-bit files would use the full 10-bit PWM depth at twice the SD size and no heap cost. audio.stop() stops all streams, so Sound._stop() on a music change also cuts any effect still playing. play_wav returns False when all 4 slots are busy; snd.py already retries. SD access from core 1 and from vm.storage is serialised by a recursive mutex in sd/fat32.c:82-91.

## Api availability

Everything in picoware_southbridge is importable on the PicoCalc build but does not exist in the desktop simulator, and may not exist on the older Picoware version on the user's card (ROADMAP.md:140 notes the card and the dev branch differ). Any use must be inside try/except with a silent fallback, matching the project's existing rule that every hardware call is guarded.

## Not verified

Nothing was run on the device. The KEY block's switch matrix was read only at overview resolution (the row/column pin assignment was confirmed from the MCU block and pins.h instead). The AXP2101 and ST7365P datasheets and the assembly guide were not opened. The untracked tests/test_balance.py currently fails on balance targets (e.g. 'Burrowl vs moe wins 40%, target >= 70%'); this is unrelated to hardware.
