#!/usr/bin/env python3
"""destutter: undo Seedance held frames (each picture shown twice, "2 new + 2 repeats", 1 new + 3 repeats) in a LIVE clip.

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python
    $PY tools/kf/destutter.py IN.mp4 OUT.mp4 [--big 40] [--scale 0.5]

Same length, same fps, same frame count as IN, so a TIMELINE row keeps its c0 / speed.
1. Per-frame change = the largest 16x9-tile mean |frame - previous| (480x270 gray; tools/kf/stutter_scan.py). A frame is a
   held copy when its change is < 30 % of the biggest change within +-3 frames and < 3.0 (0-255): everything else is a new
   picture.
2. The new pictures get even content times (centred moving average over 4 new pictures, only inside a regular cadence:
   tools/kf/closet_r22/vfi.py), so 1,3,1,3 spacing becomes 2,2,2.
3. Every output frame k is the picture at content time k: a real frame where one lands, otherwise a bidirectional DIS
   optical-flow in-between of the two real frames around it (vfi.interp, flow computed at --scale for speed).
   Where the step between the two real frames is big (99.5th percentile of the flow > --big px, full-res units), flow
   smears or tears the painted lines: the nearest real frame is shown instead (real frames at an even rate). The same when
   the flow fails on a small fast thing (poi ball, waving hand): the two half-way warps disagree by > --emax in some tile.
Writes OUT and OUT.json (held count, steps snapped, new-picture indices)."""
import argparse, json, os, subprocess, sys
import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "closet_r22"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vfi            # noqa: E402
import stutter_scan   # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--big", type=float, default=40.0)
ap.add_argument("--scale", type=float, default=0.5)
ap.add_argument("--emax", type=float, default=0.10)
a = ap.parse_args()

cap = cv2.VideoCapture(a.src)
fps = cap.get(cv2.CAP_PROP_FPS) or 24
F = []
while True:
    ok, f = cap.read()
    if not ok:
        break
    F.append(f)                      # uint8 BGR
n = len(F)
H, W = F[0].shape[:2]
_, d = stutter_scan.diffs(a.src)
d = d[:n]
held = set()
for i in range(1, n):
    loc = np.nanmax(d[max(1, i - 3): i + 4])
    if d[i] < stutter_scan.HELD_ABS and d[i] < 0.3 * loc:
        held.add(i)
U = [i for i in range(n) if i not in held]
if U[-1] != n - 1 and (n - 1) - U[-1] > 0:
    pass   # a held tail stays held (the last picture), as in the take
u = np.array(U, np.float64)
t = u.copy()
for j in range(len(u)):
    lo, hi = max(0, j - 2), min(len(u), j + 2)
    w = u[lo:hi]
    t[j] = w.mean() if (0 < j < len(u) - 1 and np.diff(w).max() <= 4) else u[j]
T = np.maximum.accumulate(t)


def f32(i):
    return cv2.cvtColor(F[i], cv2.COLOR_BGR2RGB).astype(np.float32) / 255


cache = {}
snapped = 0
interped = 0
out = []
for k in range(n):
    s = float(k)
    if s <= T[0]:
        out.append(F[U[0]] if k >= U[0] else F[k]); continue
    if s >= T[-1]:
        out.append(F[U[-1]] if k >= U[-1] else F[k]); continue
    j = int(np.searchsorted(T, s, side="right") - 1)
    al = (s - T[j]) / max(T[j + 1] - T[j], 1e-6)
    if al < 1e-3:
        out.append(F[U[j]]); continue
    if al > 1 - 1e-3:
        out.append(F[U[j + 1]]); continue
    if j not in cache:
        A, B = f32(U[j]), f32(U[j + 1])
        F01, F10 = vfi.flow(A, B, a.scale), vfi.flow(B, A, a.scale)
        big = float(np.percentile(np.linalg.norm(F01[::4, ::4], axis=2), 99.5))
        # flow failure on small fast things (a poi ball, a waving hand): the two half-way warps disagree. Largest 64x36-tile
        # mean |I0 - I1| at a = 0.5: <= 0.08 where flow follows, >= 0.11 where it ghosts (V3e poi, V3c wave; calibrated
        # 2026-12-01). Above --emax the step is treated as big.
        a5 = 0.5
        I0 = vfi._warp(A, -(1 - a5) * a5 * F01 + a5 * a5 * F10); I1 = vfi._warp(B, (1 - a5) * (1 - a5) * F01 - a5 * (1 - a5) * F10)
        emax = float(cv2.resize(np.abs(I0 - I1).mean(2), (64, 36), interpolation=cv2.INTER_AREA).max())
        if emax > a.emax:
            big = max(big, 1e9)
        cache = {j: (A, B, F01, F10, big)}
    A, B, F01, F10, big = cache[j]
    if big > a.big:
        out.append(F[U[j]] if al < 0.5 else F[U[j + 1]]); snapped += 1; continue
    im = vfi.interp(A, B, al, F01, F10)
    out.append(cv2.cvtColor((np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8), cv2.COLOR_RGB2BGR)); interped += 1

p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                      "-r", f"{fps:g}", "-i", "-", "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-pix_fmt", "yuv420p",
                      a.out], stdin=subprocess.PIPE)
for f in out:
    p.stdin.write(f.tobytes())
p.stdin.close(); p.wait()
info = dict(src=a.src, out=a.out, fps=fps, frames=n, held=len(held), new=len(U), interpolated=interped, snapped=snapped,
            big_px=a.big, new_idx=U)
json.dump(info, open(a.out + ".json", "w"))
print(json.dumps({k: v for k, v in info.items() if k != "new_idx"}))
