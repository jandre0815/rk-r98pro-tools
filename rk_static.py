# SPDX-License-Identifier: GPL-2.0-or-later
"""Save a static green-blue fire picture to the keyboard and switch it to custom (per-key) mode.
This WRITES TO FLASH (2 writes: per-key colours cmd 0x06, settings cmd 0x04) - run it rarely.

usage: python rk_static.py preview          show the pattern in the terminal only, nothing sent
       python rk_static.py apply            back up, save pattern, switch to custom mode
       python rk_static.py restore          write the backed-up colours and settings back
"""
import json
import os
import random
import sys
import time

import hid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
from rk_test import COLOR_LEN, LEDS, find_path, packet, read_colors, transact  # noqa: E402
import rk_fire  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "static_backup.json")
PROFILE = 0
MODE_OFFSET = 33          # settings payload byte holding the lighting mode
MODE_CUSTOM = 0x13        # per-key custom mode
ROWS, COLS = rk_fire.ROWS, rk_fire.COLS


def pattern(seed=7, dim_share=0.3, dim_level=0.25):
    """Still image of the green-blue fireplace: hot coals at the bottom, tongues of different
    heights, cooling to blue and dark towards the F-keys, some keys dimmed. Returns RGB per LED."""
    rnd = random.Random(seed)
    row_heat = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8]          # row 0 = F-keys ... row 5 = Ctrl/Space
    tongue = [0.0] * COLS                                  # smooth column variation = flame tongues
    v = 0.0
    for c in range(COLS):
        v = v * 0.55 + rnd.uniform(-0.22, 0.22)
        tongue[c] = v
    rk_fire.PALETTE = rk_fire.PALETTES["greenblue"]
    rgb = [(0, 0, 0)] * LEDS
    for c in range(COLS):
        for r in range(ROWS):
            i = c * ROWS + r
            if i >= LEDS:
                continue
            up = (ROWS - 1 - r) / (ROWS - 1)               # 0 at the bottom, 1 at the top
            h = row_heat[r] + tongue[c] * (0.3 + 0.7 * up) + rnd.uniform(-0.05, 0.05)
            red, green, blue = rk_fire.heat_to_rgb(h)
            k = dim_level if rnd.random() < dim_share else 1.0
            rgb[i] = (int(red * k), int(green * k), int(blue * k))
    return rgb


def planar(rgb):
    """cmd 0x06 layout: R[126], G[126], B[126]."""
    return bytes([p[0] for p in rgb] + [p[1] for p in rgb] + [p[2] for p in rgb])


def read_settings(dev):
    resp = transact(dev, packet(0x84, profile=PROFILE, length=128), 0.2)
    if resp[1] != 0x84:
        sys.exit(f"Unexpected settings reply {resp[:8].hex(' ')}. Aborting, nothing written.")
    return bytearray(resp[8:8 + 128])


def write_settings(dev, settings):
    dev.send_feature_report(packet(0x04, profile=PROFILE, length=128, payload=bytes(settings)))
    time.sleep(0.2)


def write_colors(dev, colors):
    dev.send_feature_report(packet(0x06, profile=PROFILE, length=COLOR_LEN, payload=colors))
    time.sleep(0.2)


def preview(rgb):
    for r in range(ROWS):
        line = ""
        for c in range(COLS):
            i = c * ROWS + r
            red, green, blue = rgb[i] if i < LEDS else (0, 0, 0)
            line += f"\x1b[48;2;{red};{green};{blue}m  \x1b[0m"
        print(line)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "preview"
    rgb = pattern()
    if mode == "preview":
        preview(rgb)
        return
    dev = hid.device()
    dev.open_path(find_path())
    try:
        transact(dev, packet(130, sub=1, length=10), 0.5)
        if mode == "apply":
            settings = read_settings(dev)
            colors = read_colors(dev, PROFILE)
            if not os.path.exists(BACKUP):
                with open(BACKUP, "w") as f:
                    json.dump({"settings": list(settings), "colors": list(colors)}, f)
                print("backup saved:", BACKUP)
            print(f"current mode byte: {settings[MODE_OFFSET]:#04x}")
            write_colors(dev, planar(rgb))
            after = read_colors(dev, PROFILE)
            print("pattern saved:", after == planar(rgb))
            settings[MODE_OFFSET] = MODE_CUSTOM
            write_settings(dev, settings)
            now = read_settings(dev)
            print(f"mode byte now: {now[MODE_OFFSET]:#04x}; rest of settings unchanged: "
                  f"{all(now[i] == settings[i] for i in range(128) if i != MODE_OFFSET)}")
        elif mode == "restore":
            with open(BACKUP) as f:
                b = json.load(f)
            write_colors(dev, bytes(b["colors"]))
            write_settings(dev, bytearray(b["settings"]))
            print("restored colours and settings; mode byte:", hex(read_settings(dev)[MODE_OFFSET]))
    finally:
        dev.close()


if __name__ == "__main__":
    main()
