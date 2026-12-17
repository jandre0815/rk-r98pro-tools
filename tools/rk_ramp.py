# SPDX-License-Identifier: GPL-2.0-or-later
"""Brightness test: whole keyboard one colour, stepping 0% -> 100% (live cmd 0x08, not saved).
usage: python rk_ramp.py [--rgb 0,255,0] [--step 10] [--hold 1.0]"""
import argparse
import time

import hid

from rk_test import COLOR_LEN, LEDS, find_path, packet, transact

ap = argparse.ArgumentParser()
ap.add_argument("--rgb", default="0,255,0")
ap.add_argument("--step", type=int, default=10, help="percent per step")
ap.add_argument("--hold", type=float, default=1.0, help="seconds per step")
a = ap.parse_args()
r, g, b = (int(x) for x in a.rgb.split(","))

dev = hid.device()
dev.open_path(find_path())
transact(dev, packet(130, sub=1, length=10), 0.5)
try:
    for pct in range(0, 101, a.step):
        k = pct / 100
        frame = bytes([int(g * k), int(r * k), int(b * k)] * LEDS)   # cmd 0x08: G, R, B per LED
        print(f"{pct:3d}%  (green byte {int(g * k)})", flush=True)
        t_end = time.time() + a.hold
        while time.time() < t_end:   # keep streaming, the keyboard drops back to its saved effect without frames
            dev.send_feature_report(packet(8, length=COLOR_LEN, payload=frame))
            time.sleep(1 / 30)
finally:
    dev.close()
