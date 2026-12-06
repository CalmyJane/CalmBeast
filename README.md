<p align="center"><img src="docs/calm-beast.webp" alt="Calm Beast: a calm, smiling beast with closed eyes in front of a forest and the globe" width="760"></p>

# Calm Beast

**A gentler sequencer for the Cre8audio East Beast.** Calm Beast is an unofficial patch for
the stock East Beast firmware v1.5. The synth, the arpeggiator and every existing button
stay as they are. The sequencer gets the things that make it nice for bass lines:
fixed lengths, tap recording, undo, one-note grooves, MicroFreak-style spice & dice
and note repeat.

> Unofficial and not affiliated with Cre8audio or Pittsburgh Modular. Flashing modified
> firmware is at your own risk; see [Safety](#safety). The firmware itself is not in this
> repository: you build Calm Beast from Cre8audio's own download.

## What you get

Everything lives in **sequencer mode** (Green + E) on a third key layer:
**hold Green, then Blue, then press a key.** Hold Green first so Blue does not tap the tempo.

| Key | Function |
|---|---|
| **C** / **D** | Undo / redo, five steps each |
| **C#** | Length: snap to the nearest of 8, 16 or 32 steps; again: 8 → 16 → 32 → 8 |
| **E** | New one-note groove on the last note you entered |
| **F** / **G** | Dice: previous / next groove |
| **A** / **B** | Spice: less / more |
| **A#** | Spice on/off: compare the groove with your original |
| **G#** | Bake the groove into the pattern |
| **C2** (hold) | Note repeat: every 16th plays the current note |

**Length and tap recording.** Miscounted and entered nine notes? Green + Blue + C# cuts to
eight. Shorter patterns are padded with rests. Once the length is set, notes you play
land on the nearest step while it runs, so you can tap a groove into an empty bar:
clear (Green + C2), set the length, play. Green + B erases the step under the playhead.

**Spice & dice.** As on the MicroFreak, dice picks a variation and spice sets how far it
goes: notes drop out, jump up an octave (sometimes a fifth or two octaves), and rests
fill with the note before them. Step 1 always plays. Your pattern is never changed,
and each dice number always gives the same groove, so you can step back to one you
liked, switch it off to compare, or bake it in (and undo that too).

**One-note grooves.** Green + Blue + E writes a new syncopated pattern on the last note
you entered, about five hits per bar, keeping the length.

**Note repeat.** Hold Green + Blue + C2 and every step plays the current note; let go
and the sequence carries on where it would have been.

Spice, dice and undo reset at power-off. There is no LED feedback for the new functions.

**Key labels.** Small stick-on labels for the new functions (4 mm high, to go under the
existing labels), including a GREEN + BLUE label for the layer itself:
[docs/labels.svg](docs/labels.svg) prints on any printer at 100 % size,
[docs/labels.txt](docs/labels.txt) lists the texts for a label maker, and
`tools\print-labels-dymo.ps1 -Print` prints three sets on one 54 x 101 mm label
(99014) with a DYMO LabelWriter 450 on Windows; add `-Calm` for a "Calm" to stick
above the panel's "East Beast".

## Install

You need the East Beast, a micro-USB data cable, a Windows, macOS or Linux computer
with [Python 3.10+](https://www.python.org/downloads/), and about 15 minutes.
Commands are for Windows PowerShell; on macOS/Linux use `python3` and `.venv/bin/`.

1. **Get Calm Beast**
   ```powershell
   git clone https://github.com/CalmyJane/CalmBeast.git
   cd CalmBeast
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```
2. **Get the stock firmware.** Download *East Beast Firmware Update 1.5* (`PKE-Firmware-V15.zip`)
   from [cre8audio.com/firmware-and-software](https://www.cre8audio.com/firmware-and-software)
   and unzip it. You need the `.dfu` file inside (`PKE_UPSC_MM00_V0.0.1.4_240619A.dfu`).
   Keep it: it is also your way back.
3. **Build Calm Beast from it**
   ```powershell
   .venv\Scripts\python tools\build.py "path\to\PKE_UPSC_MM00_V0.0.1.4_240619A.dfu" calmbeast.dfu
   .venv\Scripts\python tests\sequencer.py "path\to\PKE_UPSC_MM00_V0.0.1.4_240619A.dfu"
   ```
   The build refuses any file other than the official 1.5 download. Note the
   `sha256` it prints.
4. **Connect the synth.** Follow Cre8audio's own update instructions (in the zip): power
   off, take the module out of its case, connect the micro-USB port on the back of the
   board, power on. Close the Pittsburgh Updater if it is open.
5. **Flash**
   ```powershell
   .venv\Scripts\python tools\flash.py info
   .venv\Scripts\python tools\flash.py flash calmbeast.dfu --sha256 <sha256 from step 3>
   ```
   `info` should show `Cre8audio | PKE`. The flash takes about a minute; every block is
   confirmed by the synth. Don't touch the cable or power until it says `app is back on USB`.

**Going back to stock:** flash the official `.dfu` the same way, with its sha256
(`9c06648a52530f3130c7e368c3db7411b693d8d7682b1d096fe405e0fd8d3b2b`).
On Linux, `flash.py` needs permission to open the USB HID device (a udev rule or `sudo`).

## Safety

- Calm Beast changes only the sequencer code paths and runs on the author's East Beast.
  It is tested in an emulator against the stock firmware (`tests/`), but not on many units.
- Update mode is started by the running firmware. If a broken image ever stopped the synth
  from booting, getting back would need an SWD programmer. Stock and Calm Beast images
  have flashed and booted fine so far, and an interrupted flash was retried successfully.
- Don't flash images built by others; build your own from the official download.

## Under the hood

How the firmware file, the update protocol and the patch work: [docs/TECHNICAL.md](docs/TECHNICAL.md).
The extension code is hand-written Thumb-2 assembly in [tools/ext.py](tools/ext.py).

Ideas welcome: D# and F# on the third layer are still free.

## License

MIT for the code in this repository (see [LICENSE](LICENSE)). East Beast and its firmware
belong to Cre8audio.

### Why is there no ready-made firmware download?
A Calm Beast `.dfu` is about 97% Cre8audio's own firmware code plus 1 KB of patch. Sharing
it would mean redistributing their firmware, which this project has no permission to do.
So the repository ships only the patch tools, and you build the file in one command from
the official download. `build.py` checks that file's sha256, so you always start from
Cre8audio's genuine 1.5 firmware.
