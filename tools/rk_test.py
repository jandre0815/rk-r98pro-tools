# SPDX-License-Identifier: GPL-2.0-or-later
"""RK R98 Pro (258A:0215) per-key colour test tool.

Usage:  python rk_test.py read      read firmware info + current per-key colours, save a backup
        python rk_test.py red       backup (if none yet), then set all 126 LED slots to red
        python rk_test.py restore   write the saved backup back
Option: --profile N  (0-3, default 0)

Protocol (see PROTOCOL.md): feature report ID 9, 519 data bytes
  [0]=cmd [1]=sub [2]=profile&3 [3]=packageNum(1) [4]=packageIndex(0) [5..6]=len LE [7..]=payload
  cmd 130 get firmware info, cmd 134 get colours, cmd 6 set colours; colours planar R[126] G[126] B[126]
"""
import argparse
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

import hid

VID, PID = 0x258A, 0x0215
REPORT_ID, DATA_LEN = 9, 519
LEDS = 126
COLOR_LEN = 3 * LEDS  # 378
BACKUP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "r98pro_colors_backup.json")


def find_path():
    """The vendor interface whose feature report is exactly 1 + 519 bytes."""
    hid_dll = ctypes.WinDLL("hid.dll")
    k32 = ctypes.WinDLL("kernel32")
    k32.CreateFileW.restype = wintypes.HANDLE

    class CAPS(ctypes.Structure):
        _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                    ("In", ctypes.c_ushort), ("Out", ctypes.c_ushort),
                    ("Feature", ctypes.c_ushort), ("Rest", ctypes.c_ushort * 27)]

    found = []
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] < 0xFF00:
            continue
        h = k32.CreateFileW(d["path"].decode(), 0, 3, None, 3, 0, None)
        pp, caps = ctypes.c_void_p(), CAPS()
        if hid_dll.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            hid_dll.HidP_GetCaps(pp, ctypes.byref(caps))
            hid_dll.HidD_FreePreparsedData(pp)
        k32.CloseHandle(h)
        if caps.Feature == 1 + DATA_LEN:
            found.append(d["path"])
    if len(found) != 1:
        sys.exit(f"Expected exactly one matching interface, found {len(found)}. Aborting, nothing sent.")
    return found[0]


def packet(cmd, sub=0, profile=0, length=0, payload=b""):
    data = bytearray(DATA_LEN)
    data[0], data[1], data[2], data[3], data[4] = cmd, sub, profile & 3, 1, 0
    data[5], data[6] = length & 0xFF, length >> 8
    data[7:7 + len(payload)] = payload
    return bytes([REPORT_ID]) + bytes(data)


def transact(dev, pkt, wait):
    dev.send_feature_report(pkt)
    time.sleep(wait)
    return bytes(dev.get_feature_report(REPORT_ID, 1 + DATA_LEN))


def read_colors(dev, profile):
    resp = transact(dev, packet(134, profile=profile, length=COLOR_LEN), 0.2)
    # response: [0]=report id, [1..7]=header, colours start at [8]
    if resp[1] != 134:
        sys.exit(f"Unexpected reply to colour read (first bytes {resp[:8].hex(' ')}). Aborting, nothing written.")
    return resp[8:8 + COLOR_LEN]


def write_colors(dev, profile, colors):
    assert len(colors) == COLOR_LEN
    dev.send_feature_report(packet(6, profile=profile, length=COLOR_LEN, payload=colors))
    time.sleep(0.2)  # the official tool waits ~180 ms between writes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["read", "red", "restore", "setkey", "blink", "live"])
    ap.add_argument("--profile", type=int, default=0, choices=range(4))
    ap.add_argument("--index", type=int, help="LED index for setkey (0-125)")
    ap.add_argument("--rgb", default="0,0,255", help="colour for setkey, e.g. 0,0,255")
    a = ap.parse_args()

    dev = hid.device()
    dev.open_path(find_path())
    try:
        fw = transact(dev, packet(130, sub=1, length=10), 0.5)  # handshake: firmware info
        print("handshake reply:", fw[:18].hex(" "))

        if a.mode == "blink":
            base = read_colors(dev, a.profile)
            pre = os.path.join(os.path.dirname(BACKUP), "pre_blink_colors.json")
            with open(pre, "w") as f:
                json.dump({"profile": a.profile, "colors": list(base)}, f)
            print("baseline saved:", pre)
            red = bytes([255] * LEDS + [0] * LEDS + [0] * LEDS)
            blue = bytes([0] * LEDS + [0] * LEDS + [255] * LEDS)
            t0 = time.time()
            n = 0
            while time.time() - t0 < 15:
                frame = red if n % 2 == 0 else blue
                ts = time.time()
                try:
                    r = dev.send_feature_report(packet(6, profile=a.profile, length=COLOR_LEN, payload=frame))
                except OSError as e:
                    print(f"{ts - t0:6.2f}s  write {n} FAILED ({e}) -> keyboard gone, stopping")
                    break
                dt = (time.time() - ts) * 1000
                print(f"{ts - t0:6.2f}s  write {n} {'RED ' if n % 2 == 0 else 'BLUE'} ret={r} took {dt:.0f} ms")
                if r < 0:
                    print("write returned an error -> keyboard gone, stopping")
                    break
                n += 1
                time.sleep(max(0, 0.2 - (time.time() - ts)))
            print(f"done: {n} writes in {time.time() - t0:.1f}s; last frame sent: {'RED' if (n - 1) % 2 == 0 else 'BLUE'}")

        if a.mode == "live":
            # cmd 0x08: live colour frame (not saved to flash), streamed at ~30 fps
            # NOTE: unlike cmd 0x06 (planar R..G..B), 0x08 is INTERLEAVED in G,R,B order per LED
            # same LED index map
            red = bytes([0, 255, 0] * LEDS)
            blue = bytes([0, 0, 255] * LEDS)
            t0 = time.time()
            n = 0
            while time.time() - t0 < 6:
                frame = red if (n // 6) % 2 == 0 else blue   # switch colour every 6 frames (~0.2 s)
                ts = time.time()
                try:
                    r = dev.send_feature_report(packet(8, profile=a.profile, length=COLOR_LEN, payload=frame))
                except OSError as e:
                    print(f"{ts - t0:6.2f}s  frame {n} FAILED ({e}) -> keyboard gone, stopping")
                    break
                if r < 0:
                    print(f"{ts - t0:6.2f}s  frame {n} returned an error -> keyboard gone, stopping")
                    break
                if n % 30 == 0:
                    print(f"{ts - t0:6.2f}s  frame {n} {'RED ' if (n // 6) % 2 == 0 else 'BLUE'} took {(time.time() - ts) * 1000:.0f} ms")
                n += 1
                time.sleep(max(0, 0.033 - (time.time() - ts)))
            print(f"done: {n} frames in {time.time() - t0:.1f}s; last frame: {'RED' if ((n - 1) // 6) % 2 == 0 else 'BLUE'}")

        if a.mode == "setkey":
            if a.index is None or not 0 <= a.index < LEDS:
                sys.exit("setkey needs --index 0-125")
            r, g, b = (int(x) for x in a.rgb.split(","))
            cur = bytearray(read_colors(dev, a.profile))
            old = (cur[a.index], cur[a.index + LEDS], cur[a.index + 2 * LEDS])
            cur[a.index], cur[a.index + LEDS], cur[a.index + 2 * LEDS] = r, g, b
            write_colors(dev, a.profile, bytes(cur))
            after = read_colors(dev, a.profile)
            print(f"LED {a.index}: {old} -> {(r, g, b)}; read back: "
                  f"{(after[a.index], after[a.index + LEDS], after[a.index + 2 * LEDS])}")
            others_same = all(after[i] == cur[i] for i in range(COLOR_LEN))
            print("all other LEDs unchanged:", others_same)

        if a.mode in ("read", "red"):
            cur = read_colors(dev, a.profile)
            print(f"profile {a.profile} colours, first 6 slots (R,G,B):",
                  [(cur[i], cur[i + LEDS], cur[i + 2 * LEDS]) for i in range(6)])
            if not os.path.exists(BACKUP):
                with open(BACKUP, "w") as f:
                    json.dump({"profile": a.profile, "colors": list(cur)}, f)
                print("backup saved:", BACKUP)

        if a.mode == "red":
            write_colors(dev, a.profile, bytes([255] * LEDS + [0] * LEDS + [0] * LEDS))
            print("wrote all-red to profile", a.profile)

        if a.mode == "restore":
            with open(BACKUP) as f:
                b = json.load(f)
            write_colors(dev, b["profile"], bytes(b["colors"]))
            print("restored backup to profile", b["profile"])
    finally:
        dev.close()


if __name__ == "__main__":
    main()
