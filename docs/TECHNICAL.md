# How CalmBeast works

Notes from taking apart the stock East Beast firmware v1.5 (build V0.0.1.4_240619A).
Addresses are in the linked app image.

## The firmware file
- ARM Cortex-M3 with STM32F103-style peripherals (exact chip not confirmed). The code
  is not encrypted.
- The bootloader lives below 0x08003000 and is not in the file. The app starts at
  0x08003000, ends at 0x0800D308 and is padded to 0x0800D400.
- Settings and saved patterns are at 0x0800F000; the update flag page is at 0x0800FC00.
- A `.dfu` file is an ASCII header followed by hex lines. 1 KB of random bytes sits at
  payload offset 0x2400; removing it gives the linked image (`tools/pke.py`).
- `File1:0/xxxx` in the header is the 16-bit byte sum of the linked image.

## Flashing protocol
The vendor updater (a .NET app) talks USB HID feature reports; `tools/flash.py`
follows it. Report 0x60 carries 63-byte commands, report 0x70 a 63-byte header plus
1 KB of data. Byte 62 is a checksum. Replies come back on report 0x60, byte 2:
1 busy, 2 ok, 3 error.

1. The running app (PID 1A70) is asked to restart into the bootloader (PID 1A59).
2. Start: the number of 1 KB blocks.
3. Each block, then a verify command; the bootloader answers per block.
4. End: the image checksum; then restart into the app.

The bootloader accepts a 43-block image and survives an interrupted start (it stays in
update mode and takes the next attempt).

## Inputs the firmware reads
17 buttons (a 4 x 5 matrix on PB0-4 / PB6-9), the external clock input (PB12),
MIDI in (USART1) and USB. No ADC is used, so no knob or CV jack reaches the firmware.
Outputs include two DAC channels, MIDI out and LEDs.

## Sequencer map
| What | Where |
|---|---|
| Clock, swing, divisions | 0x08004B14 |
| Step player | 0x0800A29C |
| Key handlers | 0x080073A8 |
| Add note/rest to pattern | 0x08003300 |
| Load queued pattern | 0x08007040 |
| Button states, one byte each | 0x20001EB8 (0 Blue, 1 Oct+, 7 Green, 8 Oct-, notes 2-6 and 9-16) |
| Active pattern, 32 x u32 (0xFF empty, 0xFE rest) | 0x2000139C |
| Saved patterns, 13 x 32 x u32 | 0x2000141C |
| State struct | 0x20000018: +0x09 mode (0 off, 1 seq, 2 arp), +0x0B clock source, +0x10 step, +0x11 octave, +0x18 octave range, +0x1A direction, +0x25 gate length, +0x3D swing, +0x52 morph, +0x54 last note |
| Clock ms, last step time, step interval | 0x200000C4, 0x20000114, 0x200000D4 |

## How the patch is put in
- **Core** pieces live in the stock image: 244 bytes of padding, plus room freed by
  making four identical 40-byte blocks in the key handlers share one copy.
- **Extension**: one extra 1 KB block at 0x0800D400. Core enters it only through stubs
  that first check a marker word there. Without the block the firmware behaves like
  stock plus tap recording.
- **RAM**: 0x20002D9C-0x20002F17, above the app's stack top (0x20002D70). See
  `tools/ext.py` for the layout.
- Hooks: start of the key handlers (third layer), the player's step load (spice, note
  repeat), add-note (tap recording, undo), Green+C2 clear, Blue+F random, pattern load.
- `tools/build.py` checks every byte it replaces against the stock bytes it expects.

## Tests
`tests/sequencer.py` runs the firmware's own routines in the Unicorn emulator:
note entry and playback against stock, length, tap recording, undo/redo, randomize,
spice/dice and note repeat. `tests/buttons.py` presses every key with 11 modifier
combinations in every mode, twice, and compares RAM and hardware writes with stock,
with and without the extension block. Neither covers real timing, audio, LEDs, USB
flashing or boot.

## Risks
- The update mode is started by the running app. If a patched app crashed at boot,
  recovery could need an SWD programmer; no bootloader button combination is known.
- Patch RAM sits above the stack; it works on the author's unit.
