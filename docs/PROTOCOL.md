# Mad Catz R.A.T. DWS – configuration protocol

Status: verified on the device: reading, writing profiles, buttons, names and macros. Open points are listed at the end.

## Device

- USB `0738:0c09` (VID 1848 / PID 3081), 3 HID interfaces
- Configuration goes through **interface 1, collection 3**
  - On Linux: the hidraw node whose report descriptor contains `85 0c 95 08 b1 01`
    (feature report ID 0x0C, 8 data bytes). On the test machine this was `hidraw12`.
- All commands are **feature reports**, report ID `0x0C`, 9 bytes including the ID, padded with 0.

## Sequence of a command

1. `SetFeature` with `[0x0C, cmd, arg1, arg2, ...]` (rest 0), then wait 40 ms.
2. Up to 10 times (40 ms pause each): `GetFeature(0x0C)`, check the answer.
3. Repeat the whole procedure up to 3 times.

**Verified (2026-11-22, `tools/probe.py`):** on Linux (`HIDIOCGFEATURE`, 9 bytes) the answer starts with `0xB0`
at index 0 (the report ID is overwritten). Byte positions in the tables count from this answer
(e.g. byte 3 = firmware).

Measured answers:

| Query            | Answer                       | Meaning                                   |
|------------------|------------------------------|-------------------------------------------|
| Mouse firmware   | `b0 aa 55 19 00 ...`         | version `0x19` (byte 3)                   |
| Dongle firmware  | `b0 55 aa 09 00 ...`         | version `0x09` (byte 3)                   |
| Active profile   | `b0 c0 10 00 40 ff 81 ...`   | byte 4 = `0x40` → slot 1                  |
| Profile n, off. 0| `b0 c0 00 0n 08 02 00 41 00` | profile bytes 0–3 = `08 02 00 41`         |

## Commands (byte after the report ID)

| cmd    | Arguments              | Meaning                         | Answer                                   |
|--------|------------------------|---------------------------------|------------------------------------------|
| `0xC4` | `08`                   | read dongle firmware version    | `B0 .. .. ver`  (ver = byte 3)           |
| `0xC4` | `08 02`                | read mouse firmware version     | `B0 .. .. ver`  (ver = byte 3)           |
| `0xC4` | `00`                   | reload profile data             | `B0 ...`                                 |
| `0xC4` | `06 02`                | mode switch (sent after reload) | `B0 ...`                                 |
| `0xDD` | `10`                   | read active profile             | `B0 .. .. .. s`, slot = `(s & 0xF) + 1`  |
| `0xDE` | `10 00 (0x40+slot-1)`  | set active profile (1..4)       | `B0 ...`                                 |
| `0xDD` | `idx slot`             | read profile DWORD (4 bytes)    | `B0 C0 idx slot b0 b1 b2 b3`             |
| `0xDF` | `idx slot`             | read profile byte               | `B0 C0 idx slot b`                       |
| `0xDC` | `idx slot b0 b1 b2 b3` | write profile DWORD             | `B0 C1 idx slot`                         |
| `0xDE` | `idx slot b`           | write profile byte              | `B0 C1 idx slot`                         |

Note: `0xDD`/`0xDE` have two meanings depending on the arguments (profile selection or profile
DWORD). The difference is in the arguments (`0x10`). Always test new write functions on the device first.

Macros: see the section "Macros".

## Profile layout (per slot, 5 slots of 256 bytes, slots 1–4 usable)

| Offset  | Length | Content                                                                   |
|---------|--------|---------------------------------------------------------------------------|
| 0–114   | 115    | profile data                                                              |
| 2       | 1      | angle snapping (0/1)                                                      |
| 4       | 16     | DPI levels: 4 bytes each `Y_lo Y_hi X_lo X_hi`, value = `(dpi-100)/100`   |
| 28      | 6×14   | button mapping (14 buttons, 6 bytes each)                                 |
| 59–62   | 4      | precision aim (copy at 181–184)                                           |
| 114     | 1      | polling rate: bit 7 set (`0x80`), low nibble: 1=1000 Hz, 2=500, 4=250, 8=125 |
| 191–255 | 65     | profile name (byte 0 = length in bytes, then UTF-16)                      |

Writing is always done in 4-byte blocks (`0xDC`), followed by reload (`0xC4 00`) and the mode switch (`0xC4 06 02`).

### Button IDs

0 left, 1 right, 2 wheel click, 3 back, 4 forward, 5 precision, 6 DPI cycle,
7 profile, 8/9 thumb wheel L/R, 10/11 wheel up/down, 12/13 tilt wheel left/right.

### Function codes (button mapping)

1 = mouse, 2 = keyboard, 3 = consumer, 6 = macro, 0xFF = invalid.

## Measured profile (factory settings, all 4 slots identical, `docs/profile*.bin`)

Verified with `tools/dump_profile.py`; the button defaults match the factory settings.

- Offset 0–3: `08 02 00 41` (meaning unknown; byte 2 = angle snapping = 0)
- Offset 4–19: **4 DPI levels** of `Y_lo Y_hi X_lo X_hi`, value = `(dpi-100)/100`
  → 800 / 1600 / 6400 / 16000 DPI
- Offset 20–27: `f1 ff 00 00 f6 ff 00 00` (unknown, not DPI)
- Offset 28–111: 14 buttons × 6 bytes (see below)
- Offset 114: `0x88` → `0x80 | 8` → 125 Hz (low nibble: 1=1000, 2=500, 4=250, 8=125)
- Name from 191: length byte 14, then UTF-16LE → `"Default"` (slots 3/4: unused, all `0xFF`)

### Button entry (6 bytes) – all function codes

Byte 0 = function code, bytes 1–5 = parameters. Only codes confirmed on the device are listed.

| Code   | Function                    | Parameters                                                         |
|--------|-----------------------------|--------------------------------------------------------------------|
| `0x00` | wheel direction             | direction = `(byte2 << 1) + byte1`: 0 wheel up, 1 wheel down, 2 tilt left, 3 tilt right |
| `0x01` | mouse button                | byte 1 = bit mask: 1 left, 2 right, 4 middle, 8 back, 0x10 forward |
| `0x02` | keyboard                    | byte 1 = modifier bit mask (E0–E7), bytes 2–4 = up to 3 HID usages |
| `0x03` | consumer (media keys)       | bytes 1/2 = usage lo/hi                                            |
| `0x06` | macro                       | data via the macro commands                                        |
| `0x07` | tilt / thumb wheel left     | –                                                                  |
| `0x08` | tilt / thumb wheel right    | –                                                                  |
| `0x09` | DPI+                        | –                                                                  |
| `0x0A` | DPI−                        | –                                                                  |
| `0x0B` | DPI cycle +                 | –                                                                  |
| `0x10` | **precision aim**           | bytes 1/2 = Y, bytes 3/4 = X, each `(dpi-100)/100` lo/hi           |
| `0x18` | profile switch +            | –                                                                  |
| `0xFF` | disabled                    | –                                                                  |

**Are special functions limited to one button?** No, not in the protocol: all 14 entries have the same
layout (6 bytes). Precision aim, DPI+/DPI− and DPI cycle can be written into the entry of any button.
Confirmed on the device: precision aim on "wheel tilt right". The firmware has no limit of one button per function.

## Sensor settings (offsets 0 and 1)

- Offset 0: sensor angle (Rotax), signed byte, −30..+30 degrees (device: `0x08` = +8°)
- Offset 1: lift-off: 0 = off, 1 = calibrated, 2 = 2 mm, 3 = 3 mm (device: 2 mm)
- Start calibration: `0xC4 0x06 0x07`; the result arrives as an input report (see below)

The program leaves both bytes untouched. Their effect has not been measured and calibration is rejected
by the firmware (see below).

## Input events from the mouse (report ID 3, 6 data bytes, same hidraw node)

| Byte 1 | Byte 2     | Meaning                                     |
|--------|------------|---------------------------------------------|
| `0xA2` | slot−1     | profile changed on the mouse                |
| `0xA3` | level−1    | DPI level changed; bytes 3/4 = `(DPI−100)/100`, same as in the profile (confirmed on the device) |
| `0xAB` | 0/1/2      | calibration: started / succeeded / failed   |
| `0xAC` | 0xD2/0xD3  | wireless link lost / established            |

## Answer status byte and the wireless mouse

- The first answer byte is the status: `B0` = OK, `B2` = command rejected. The remaining bytes can be the data
  of the previous command, so always check that the address/slot in the answer matches.
- The wireless mouse sleeps after a pause. The first command afterwards stays unanswered for up to about 15 s.
- Calibration (`0xC4 0x06 0x07`): the mouse always answers `B2` (lying still, moving, with lift-off
  "calibrated", after the mode switch). This firmware (0x19) most likely does not support it.
- Polling rate (byte 114, low nibble 1/2/4/8 = 1000/500/250/125 Hz): 125 Hz and 1000 Hz measured on the device
  (interval between mouse reports 8 ms and 1.00 ms).
- Reading a 4-byte block takes about 0.17 s over the wireless link; shorter waits make it unreliable.

## Macros (confirmed on the device: write, read, trigger; tested up to 600 characters / 1248 bytes)

- A button with function code `0x06` refers to macro no. `button + (profile−1)·14` (0..55).
- Select a macro: `0xC4 0x0B <no> <1=write | 0=read>`.
- Reading/writing in 4-byte blocks from address 0, address as `lo, hi|0x80`:
  read `0xDD lo hi` → answer `B0 C1 lo hi d0 d1 d2 d3`; write `0xDC lo hi d0 d1 d2 d3`.
  When writing, pad to a multiple of 256 bytes with `0xFF`.
- Layout: a sequence of blocks `[type, 0, 1, length_lo, length_hi, namelen] + 42 bytes name (UTF-16LE) + actions`.
  Type `5` = on press, `7` = while held (repeat), `1` = on release. `0xFF` = end.
- Actions: `01 lo hi` pause (unit 7.5 ms) · key down = HID code (4..110), up = code|0x80 ·
  modifier down = `0x70+n`, up = `0xF0+n` (n = 0..7) · mouse button down = `0x78+n`, up = `0xF8+n` (n = 0..4) ·
  wheel up `0xFE`, down `0x7E` · media key `03 lo hi 00 03 00 00 00`.

## Not relevant for this mouse

- LED control: the mouse has no adjustable LEDs.

## Open questions

- Meaning of offsets 0–3 (`08 02 00 41`, apart from Rotax/lift-off) and 20–27
- Upper size limit of a macro (600 characters / 1248 bytes worked without errors)
- Whether macros trigger on wheel, tilt and thumb wheel entries (not observed on "wheel tilt left")
- Sensor: PMW3389
