# SPDX-License-Identifier: GPL-2.0-or-later
"""Find how long the keyboard holds a live frame before falling back to its saved effect.
Sends solid red live frames (cmd 0x08) in 3-second segments with growing gaps between frames.
Watch the keyboard: the first segment that flickers tells the timeout."""
import time

import hid

from rk_test import COLOR_LEN, LEDS, find_path, packet, transact

GAPS_MS = [33, 100, 200, 300, 500, 1000]
RED = bytes([0, 255, 0] * LEDS)          # cmd 0x08 is G, R, B per LED

dev = hid.device()
dev.open_path(find_path())
transact(dev, packet(130, sub=1, length=10), 0.5)
try:
    for n, gap in enumerate(GAPS_MS, 1):
        print(f"segment {n}: one frame every {gap} ms", flush=True)
        t_end = time.time() + 3
        while time.time() < t_end:
            dev.send_feature_report(packet(8, length=COLOR_LEN, payload=RED))
            time.sleep(gap / 1000)
finally:
    dev.close()
print("done")
