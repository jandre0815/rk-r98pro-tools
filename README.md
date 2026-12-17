# RK R98 Pro tools

Protocol notes and small Python tools for the lighting of the **Royal Kludge RK R98 Pro**
keyboard (USB `258A:0215`, German ISO layout), plus a fire effect.

Related:
- OpenRGB driver for the keyboard: [jandre0815/OpenRGB, branch `rk-r98pro-driver`](https://github.com/jandre0815/OpenRGB/tree/rk-r98pro-driver)
- Fire effect for the OpenRGB Effects Plugin: [jandre0815/OpenRGBEffectsPlugin, branch `fire-effect`](https://github.com/jandre0815/OpenRGBEffectsPlugin/tree/fire-effect)

This project is not affiliated with or endorsed by Royal Kludge.

## Contents

| File | What it does |
|---|---|
| [`PROTOCOL.md`](PROTOCOL.md) | The HID protocol: commands, packet layout, LED map, flash-wear and timing findings |
| `rk_fire.py` | Fire animation streamed as live frames (no flash writes). Styles `blaze` / `fireplace`, several palettes |
| `fire_greenblue.bat` | `rk_fire.py` with a tuned green-blue fireplace |
| `rk_static.py` | Saves a still fire picture as the keyboard's own custom lighting (backs up the previous state first; `restore` undoes it) |
| `tools/rk_test.py` | Basic read/write tests and shared helpers (find the device, build packets) |
| `tools/rk_timeout.py` | Measures how long the keyboard holds a live frame |
| `tools/rk_ramp.py` | Brightness ramp test |
| `tools/rk_caps.py` | Prints the HID report sizes of each collection (reads the descriptor only) |
| `tools/cdp_hid_logger.py` | Logs WebHID traffic of a browser tab via the Chrome DevTools Protocol |
| `tools/frida_hid_hook.js` | Frida script that logs HID traffic of a Windows application |
| `build/*.bat` | Windows build scripts for the OpenRGB fork and the Effects Plugin (Qt 6.8.3, VS 2022) |

## Requirements

- Windows, Python 3.11+, [`hidapi`](https://pypi.org/project/hidapi/) (`pip install hidapi`)
- Close OpenRGB and other lighting software while running the scripts: only one
  program should talk to the keyboard at a time.

## Usage

```
python rk_fire.py --style fireplace --palette greenblue --speed 1.3 --dim-share 0.3 --dim-level 0.25
python rk_static.py preview      # shows the still picture in the terminal, sends nothing
python rk_static.py apply        # writes it to the keyboard (2 flash writes)
python rk_static.py restore
```

## Safety

- The keyboard saves colours and settings to flash on every write (`0x06`, `0x04`).
  Never animate through those; use live frames (`0x08`) as `rk_fire.py` and the
  OpenRGB driver do.
- The scripts target `258A:0215` only. Check the protocol and LED map before using
  them with another model.
- Use at your own risk.

## License

GPL-2.0-or-later, the same as OpenRGB. See [`LICENSE`](LICENSE).
