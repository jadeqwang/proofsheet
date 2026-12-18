#!/usr/bin/env python3
"""trim_still_tail: stretch a clip's moving part over its whole length so a frozen tail drops out (free; flow in-betweens).

  trim_still_tail.py IN OUT [--last L]
Finds the last frame that still changes (largest 16x9-tile mean |diff| >= stutter_scan.STILL_ABS-ish threshold, or --last),
then writes OUT with the same frame count and fps: output frame k shows content time k * L / (n - 1), DIS-flow interpolated
(tools/kf/closet_r22/vfi.py). Same length, so the r5 row keeps its c0 / speed; motion runs a little slower (L / (n - 1)).
Written 2026-12-01 for V1d_8_end (Jade answers Q: trim its frozen end; the clip has no spare head frames to slide c0 into).
"""
import argparse, json, os, subprocess, sys
import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "closet_r22"))
sys.path.insert(0, os.path.dirname(__file__))
import vfi  # noqa: E402
import stutter_scan  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--last", type=int, default=None)
ap.add_argument("--still", type=float, default=0.6)
a = ap.parse_args()

fps, d = stutter_scan.diffs(a.src)
F = vfi.read(a.src)
n = len(F)
d = list(d[:n])
L = a.last
if L is None:
    L = max(i for i in range(1, n) if d[i] >= a.still)
out = []
cache = {}
for k in range(n):
    s = k * L / (n - 1)
    j = min(int(np.floor(s)), L - 1)
    al = s - j
    if al < 1e-3:
        im = F[j]
    elif al > 1 - 1e-3:
        im = F[j + 1]
    else:
        if j not in cache:
            cache = {j: (vfi.flow(F[j], F[j + 1]), vfi.flow(F[j + 1], F[j]))}
        F01, F10 = cache[j]
        im = vfi.interp(F[j], F[j + 1], al, F01, F10)
    out.append(cv2.cvtColor((np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8), cv2.COLOR_RGB2BGR))
H, W = out[0].shape[:2]
p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                      "-r", f"{fps:g}", "-i", "-", "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-pix_fmt", "yuv420p",
                      a.out], stdin=subprocess.PIPE)
for f in out:
    p.stdin.write(f.tobytes())
p.stdin.close(); p.wait()
info = dict(src=a.src, out=a.out, fps=fps, frames=n, last_moving=L, rate=L / (n - 1))
json.dump(info, open(a.out + ".json", "w"))
print(json.dumps(info))
