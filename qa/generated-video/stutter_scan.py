#!/usr/bin/env python3
"""Seedance stutter scan: per-frame change (95th-percentile tile of |frame - previous| on a 16x9 grid, 480x270 gray, 0-255),
held frames (change < 30 % of the local max over +-3 frames and < HELD_ABS), still start / still tail runs.

    stutter_scan.py CLIP [c0 dur speed]      -> prints a JSON summary (whole clip and the used span)
"""
import sys, json, cv2, numpy as np

HELD_ABS = 3.0   # 0-255 units (max tile); held frames are < 30 % of the local max and below this
import os
TILE_MAX = os.environ.get("TILE_MAX", "1") == "1"   # max tile: a small moving hand still counts
STILL = 0.6     # max-tile change below this: nothing moves anywhere in the frame


def diffs(path):
    cap = cv2.VideoCapture(path); fps = cap.get(cv2.CAP_PROP_FPS) or 24
    prev = None; d = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(f, (480, 270), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        if prev is None:
            d.append(float("nan"))
        else:
            t = np.abs(g - prev).reshape(9, 30, 16, 30).mean(axis=(1, 3))
            d.append(float(t.max() if TILE_MAX else np.percentile(t, 95)))
        prev = g
    return fps, np.array(d)


def analyse(d, lo=1, hi=None):
    hi = len(d) if hi is None else hi
    held = []
    for i in range(max(1, lo), hi):
        loc = np.nanmax(d[max(1, i - 3): i + 4])
        if d[i] < HELD_ABS and d[i] < 0.3 * loc:
            held.append(i)
    still = [i for i in range(max(1, lo), hi) if d[i] < STILL]   # nothing moves anywhere
    # runs of still at start / end
    s0 = 0
    for i in range(max(1, lo), hi):
        if d[i] < STILL: s0 += 1
        else: break
    s1 = 0
    for i in range(hi - 1, max(1, lo) - 1, -1):
        if d[i] < STILL: s1 += 1
        else: break
    pat = "".join("." if i in held else ("_" if d[i] < STILL else "#") for i in range(max(1, lo), hi))
    return dict(frames=hi - max(1, lo), held=len(held), still=len(still), still_start=s0, still_tail=s1,
                med_change=round(float(np.nanmedian(d[max(1, lo):hi])), 2), pattern=pat)


if __name__ == "__main__":
    p = sys.argv[1]
    fps, d = diffs(p)
    out = dict(clip=p, fps=fps, n=len(d), whole=analyse(d))
    if len(sys.argv) > 4:
        c0, dur, sp = map(float, sys.argv[2:5])
        lo = int(round(c0 * fps)); hi = min(len(d), int(round((c0 + dur * sp) * fps)) + 1)
        out["used"] = dict(lo=lo, hi=hi, **analyse(d, lo, hi))
    print(json.dumps(out))
