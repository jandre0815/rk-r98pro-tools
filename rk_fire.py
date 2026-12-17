# SPDX-License-Identifier: GPL-2.0-or-later
"""Fire effect for the RK R98 Pro, streamed live with cmd 0x08 (not saved to flash).

usage: python rk_fire.py [--style blaze|fireplace] [--palette fire|wood|redgreen|greenblue]
                         [--speed 1.5] [--seconds N] [--brightness 0-1] [--intensity 0-1]
                         [--dim-share 0.3] [--dim-level 0.25]
Stop with Ctrl+C; the keyboard returns to its saved effect a moment later.
"""
import argparse
import os
import random
import sys
import time

import hid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
from rk_test import COLOR_LEN, LEDS, find_path, packet, transact  # noqa: E402

ROWS, COLS = 6, 21           # LED index = col * 6 + row, row 0 = F-key row, row 5 = Ctrl/Space row
FPS = 30


PALETTES = {
    # heat stops: (heat 0..1, (R, G, B))
    "fire": [(0.0, (0, 0, 0)), (0.2, (60, 0, 0)), (0.45, (200, 10, 0)),
             (0.7, (255, 70, 0)), (0.9, (255, 150, 0)), (1.0, (255, 210, 40))],
    "wood": [(0.0, (0, 0, 0)), (0.15, (35, 0, 0)), (0.35, (140, 6, 0)), (0.55, (230, 35, 0)),
             (0.75, (255, 85, 0)), (0.92, (255, 140, 10)), (1.0, (255, 190, 40))],
    "redgreen": [(0.0, (0, 0, 0)), (0.2, (70, 0, 0)), (0.45, (220, 0, 0)),
                 (0.65, (200, 90, 0)), (0.85, (60, 220, 0)), (1.0, (20, 255, 20))],
    "greenblue": [(0.0, (0, 0, 0)), (0.12, (0, 0, 50)), (0.25, (0, 15, 160)), (0.38, (0, 110, 210)),
                  (0.5, (0, 210, 120)), (0.65, (0, 255, 50)), (1.0, (0, 255, 110))],
    "greenblue_old": [(0.0, (0, 0, 0)), (0.15, (0, 0, 45)), (0.35, (0, 10, 170)), (0.55, (0, 90, 255)),
                      (0.75, (0, 200, 170)), (0.9, (0, 255, 70)), (1.0, (0, 255, 120))],
}
PALETTE = PALETTES["fire"]


def heat_to_rgb(h):
    """0..1 heat -> colour from the active palette."""
    h = max(0.0, min(1.0, h))
    stops = PALETTE
    for (h0, c0), (h1, c1) in zip(stops, stops[1:]):
        if h <= h1:
            t = (h - h0) / (h1 - h0)
            return tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))
    return stops[-1][1]


class Fire:
    def __init__(self, intensity):
        self.intensity = intensity
        self.heat = [[0.0] * COLS for _ in range(ROWS)]

    def step(self):
        h = self.heat
        # 1. bottom row: random flickering fuel
        for c in range(COLS):
            base = h[ROWS - 1][c] * 0.6
            spark = random.random() ** 2 * (0.6 + 0.5 * self.intensity)
            h[ROWS - 1][c] = min(1.0, base + spark)
        # 2. heat rises: each cell takes from the row below and its diagonal neighbours, then cools
        for r in range(ROWS - 1):
            for c in range(COLS):
                below = h[r + 1]
                avg = (below[c] * 2 + below[max(c - 1, 0)] + below[min(c + 1, COLS - 1)] + h[r][c]) / 5
                cooling = random.uniform(0.04, 0.16) * (1.25 - self.intensity) * (1 + (ROWS - 1 - r) * 0.18)
                h[r][c] = max(0.0, avg * 1.08 - cooling)

    def frame(self, brightness, dim=None):
        return render(self.heat, brightness, dim)


class Fireplace:
    """Wood fire: a dim glowing coal bed in the bottom row; flames burst out of the coals
    at random and visibly travel upward row by row, cooling as they rise."""

    def __init__(self, intensity, speed=1.0):
        self.intensity = intensity
        self.speed = speed
        self.heat = [[0.0] * COLS for _ in range(ROWS)]
        self.fuel = [random.uniform(0.3, 0.8) for _ in range(COLS)]      # per-column liveliness
        self.ember = [random.uniform(0.3, 0.42) for _ in range(COLS)]    # per-column coal glow
        self.burst = [0.0] * COLS                                        # flame bursting out of the coals

    def step(self):
        h, sp = self.heat, self.speed
        # coals and per-column liveliness wander slowly
        for c in range(COLS):
            self.fuel[c] = min(1.0, max(0.15, self.fuel[c] + random.uniform(-0.05, 0.05) * sp))
            self.ember[c] = min(0.45, max(0.25, self.ember[c] + random.uniform(-0.015, 0.015) * sp))
        # flames launch out of the coals: a burst of heat in the bottom row that fades quickly
        for c in range(COLS):
            p = 0.06 * sp * (0.5 + 0.9 * self.fuel[c]) * (0.6 + 0.8 * self.intensity)
            if random.random() < p:
                self.burst[c] = min(0.8, self.burst[c] + random.uniform(0.5, 0.8))
            self.burst[c] *= 0.82 ** sp
            h[ROWS - 1][c] = min(1.0, self.ember[c] + self.burst[c])
        # heat travels up one row at a time (top rows first, so each row reads last frame's row below);
        # a burst needs ~0.4 s / speed to reach the F-key row, cooling on the way
        move = min(0.95, 0.55 * sp)
        for r in range(ROWS - 1):
            for c in range(COLS):
                below = h[r + 1]
                src = below[c] * 0.8 + (below[max(c - 1, 0)] + below[min(c + 1, COLS - 1)]) * 0.1
                lift = (0.9 + 0.12 * self.fuel[c]) * (0.92 + 0.15 * self.intensity) * random.uniform(0.85, 1.08)
                target = max(0.0, src * lift - 0.02)
                h[r][c] += (target - h[r][c]) * move

    def frame(self, brightness, dim=None):
        return render(self.heat, brightness, dim)


class Dimmer:
    """A random share of keys shown at reduced brightness; a few keys swap every second,
    fading over ~0.3 s, so the texture slowly shifts."""

    def __init__(self, share, level=0.5, swaps_per_s=3.0):
        self.level, self.p_swap = level, swaps_per_s / FPS
        self.target = [level if random.random() < share else 1.0 for _ in range(LEDS)]
        self.cur = self.target[:]

    def step(self):
        if random.random() < self.p_swap:
            dimmed = [i for i, t in enumerate(self.target) if t < 1.0]
            bright = [i for i, t in enumerate(self.target) if t == 1.0]
            if dimmed and bright:
                a, b = random.choice(dimmed), random.choice(bright)
                self.target[a], self.target[b] = 1.0, self.level
        self.cur = [c + (t - c) * 0.12 for c, t in zip(self.cur, self.target)]
        return self.cur


def render(heat, brightness, dim=None):
    """Heat grid -> cmd 0x08 payload (interleaved G, R, B per LED). dim: optional per-LED factor."""
    out = bytearray(COLOR_LEN)
    for c in range(COLS):
        for r in range(ROWS):
            i = c * ROWS + r
            if i >= LEDS:
                continue
            red, green, blue = heat_to_rgb(heat[r][c])
            k = brightness * (dim[i] if dim else 1.0)
            out[3 * i] = int(green * k)
            out[3 * i + 1] = int(red * k)
            out[3 * i + 2] = int(blue * k)
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=0, help="run time, 0 = until Ctrl+C")
    ap.add_argument("--brightness", type=float, default=1.0)
    ap.add_argument("--intensity", type=float, default=0.6, help="flame height 0..1")
    ap.add_argument("--style", choices=["blaze", "fireplace"], default="blaze")
    ap.add_argument("--speed", type=float, default=1.0, help="fireplace motion speed, e.g. 1.5 = 50%% faster")
    ap.add_argument("--palette", choices=sorted(PALETTES), help="default: fire for blaze, wood for fireplace")
    ap.add_argument("--dim-share", type=float, default=0.0, help="share of keys at reduced brightness, e.g. 0.3")
    ap.add_argument("--dim-level", type=float, default=0.25, help="power of the dimmed keys, default 0.25 (looks ~half as bright)")
    a = ap.parse_args()
    global PALETTE
    PALETTE = PALETTES[a.palette or ("wood" if a.style == "fireplace" else "fire")]

    dev = hid.device()
    dev.open_path(find_path())
    transact(dev, packet(130, sub=1, length=10), 0.5)  # same handshake the official tools send on connect
    fire = Fireplace(a.intensity, a.speed) if a.style == "fireplace" else Fire(a.intensity)
    dimmer = Dimmer(a.dim_share, a.dim_level) if a.dim_share > 0 else None
    t0, n = time.time(), 0
    print("Fire running. Ctrl+C to stop.")
    try:
        while not a.seconds or time.time() - t0 < a.seconds:
            ts = time.time()
            fire.step()
            if dev.send_feature_report(packet(8, length=COLOR_LEN, payload=fire.frame(a.brightness, dimmer.step() if dimmer else None))) < 0:
                print("keyboard disconnected, stopping")
                break
            n += 1
            time.sleep(max(0.0, 1 / FPS - (time.time() - ts)))
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()
    print(f"{n} frames in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
