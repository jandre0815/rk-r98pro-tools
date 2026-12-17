# RK R98 Pro lighting protocol (USB HID)

Observed on a Royal Kludge RK R98 Pro, German ISO layout, wired, firmware 30.02,
on Windows. Everything here was determined by watching the USB HID traffic of the
keyboard and by testing on the device. Other RK models may use the same scheme with
a different product ID and LED map; verify before writing to another keyboard.

## Device

| | |
|---|---|
| USB VID:PID | `258A:0215` |
| Interface | 1 (`MI_01`) |
| HID collection | usage page `0xFF02`, usage `1` |
| Report | **feature report 9**, 520 bytes on the wire (report ID + 519 data bytes) |

Two collections of interface 1 match usage page `0xFF02` / usage `1` on Windows.
Only one of them accepts feature report 9; it is the one that answers the handshake
(see `0x82` below). A simple way to find it: the collection whose feature report
length is 520 bytes (`tools/rk_caps.py` prints this from the descriptor, without
sending anything).

## Packet layout

All commands use the same header. Offsets are into the 519 data bytes (add 1 when
the report ID is included in the buffer, as with hidapi):

| byte | meaning |
|---|---|
| 0 | command |
| 1 | sub-command / parameter |
| 2 | profile (0..3) |
| 3 | package count (1) |
| 4 | package index (0) |
| 5..6 | payload length, little endian |
| 7.. | payload, then zero padding |

Read commands (`0x8x`) are sent as a feature report, then the reply is fetched with
a get-feature-report on the same report ID. Reply payload starts at the same offset.

## Commands

| cmd | direction | purpose | flash |
|---|---|---|---|
| `0x82` | read | handshake / firmware info: sub `1`, length `10`. Wait ~500 ms, then get the reply. Reply data bytes 15–16 hold the firmware version (`30 02` = 30.02). | no |
| `0x04` | write | settings block, 128 bytes | **yes** |
| `0x84` | read | settings block, 128 bytes | no |
| `0x06` | write | saved per-key colours, 378 bytes, **planar** `R[126] G[126] B[126]` | **yes, every write** |
| `0x86` | read | saved per-key colours | no |
| `0x08` | write | **live frame**, 378 bytes, **interleaved `G,R,B` per LED** | **no** |
| `0x0A` / `0x8A` | write / read | effect parameter block, 420 bytes (20 effects × 21 bytes) | yes |

### Settings block (`0x04` / `0x84`)

- Byte 33 is the lighting mode. `0x13` = custom per-key colours (the colours stored
  with `0x06`). Other values select built-in effects (e.g. `0x0A` slow rainbow wave).
- Byte 9 changed together with the mode in observed traffic; its meaning is unknown.
- Always read the block, change single bytes and write it back. Never build it from
  scratch.

### Saved colours (`0x06`) — flash wear

Every `0x06` write is persisted immediately: after streaming alternating frames and
unplugging the keyboard, it came back with the last frame written. Use `0x06` only
for occasional saves, **never for animations**.

### Live frames (`0x08`) — for effects

- Same header and LED index map as `0x06`, but the colours are interleaved per LED
  in the order **G, R, B**. (Sending planar data here shows as white flashes.)
- Not saved: after streaming hundreds of frames, the saved colours read back with
  `0x86` were unchanged, and the keyboard returned to its saved effect afterwards.
- **Hold time:** a live frame stays on the keyboard for more than 1 s; the keyboard
  then falls back to its saved effect. Resending the last frame every 250 ms keeps
  static colours up.
- **All black is not held:** an all-black live frame makes the keyboard flicker
  between black and its saved effect. Treat all-black as "stop streaming".
- **Frame rate limit: ~30 fps.** A write takes about 6 ms over USB, but the keyboard
  only displays about 30 frames per second. At 60 fps the result looks erratic, like
  a few frames per second. Stream at 30 fps (one frame per ≥ 33 ms).

## LED index map

LED index = `column × 6 + row`, rows 0–5 from the F-key row down to the space-bar
row. 126 slots, 99 LEDs (98 keys + the volume knob). German key names:

| row | keys (index) |
|---|---|
| 0 | Esc 0, F1–F12 6…72 (step 6), Entf 78, Druck 90, Bild↑ 96, Bild↓ 102, **volume knob 108** |
| 1 | ^ 1, 1 … 0 ß ´ 7…73 (step 6), Backspace 79, Num 91, Num/ 97, Num* 103, Num− 109 |
| 2 | Tab 2, Q W E R T Z U I O P Ü + 8…74 (step 6), Enter 81, Num7 92, Num8 98, Num9 104, Num+ 110 |
| 3 | Caps 3, A S D F G H J K L Ö Ä # 9…75 (step 6), Num4 93, Num5 99, Num6 105 |
| 4 | LShift 4, < Y X C V B N M , . - 10…70 (step 6), RShift 82, ↑ 88, Num1 94, Num2 100, Num3 106, NumEnter 112 |
| 5 | LStrg 5, LWin 11, LAlt 17, Space 35, AltGr 53, Fn 59, ← 83, ↓ 89, → 95, Num0 101, Num, 107 |

Unused slots (no LED): 23 29 41 47 65 71 76 77 80 84–87 111 113–125.
The tall keys (Enter, Num+, NumEnter) have a single LED each.
