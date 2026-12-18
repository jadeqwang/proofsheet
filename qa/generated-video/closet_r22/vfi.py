#!/usr/bin/env python3
"""Free frame interpolation for the closet hold (OpenCV DIS optical flow; no model, no download).

Seedance clips here are not true 24 fps: AB repeats every other frame (12 fps content), the MT takes come as "2 new, 2 repeats"
(new frames at 4,5,8,9,... shown 1,3,1,3 frames apart). That cadence reads as stop-start motion at 24 fps.

  Src(path)            frames (float32 RGB 0..1) + the unique frames and their EVEN content times (in source frames)
  Src.at(s)            the picture at content time s (source-frame units), flow-interpolated between the two unique frames around s
  interp(A, B, a)      bidirectional flow interpolation, a in 0..1
"""
import cv2
import numpy as np

DIS = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST + 2)   # ULTRAFINE: the entering hand moves ~110 px per real frame; MEDIUM smeared it


BIG_STEP = 45.0   # px (99.5th percentile of the step's flow): above this, no in-between frames


def _g(im, s):
    return cv2.cvtColor((np.clip(cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)


def flow(A, B, s=1.0):
    f = DIS.calc(_g(A, s), _g(B, s), None)
    f = cv2.resize(f, (A.shape[1], A.shape[0]), interpolation=cv2.INTER_LINEAR) / s
    return f


def _warp(im, fl):
    h, w = fl.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    fl = fl.astype(np.float32)
    return cv2.remap(im.astype(np.float32), gx + fl[..., 0], gy + fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def interp(A, B, a, F01=None, F10=None):
    if a <= 1e-4:
        return A
    if a >= 1 - 1e-4:
        return B
    F01 = flow(A, B) if F01 is None else F01
    F10 = flow(B, A) if F10 is None else F10
    Ft0 = -(1 - a) * a * F01 + a * a * F10
    Ft1 = (1 - a) * (1 - a) * F01 - a * (1 - a) * F10
    I0, I1 = _warp(A, Ft0), _warp(B, Ft1)
    # occlusion-aware weights: a pixel whose two warps disagree takes more from the nearer frame in time
    e = np.abs(I0 - I1).mean(2, keepdims=True)
    w0 = (1 - a) * np.exp(-e / 0.08 * a)
    w1 = a * np.exp(-e / 0.08 * (1 - a))
    return (I0 * w0 + I1 * w1) / np.maximum(w0 + w1, 1e-6)


def read(path):
    cap = cv2.VideoCapture(path)
    fr = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        fr.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB).astype(np.float32) / 255)
    return fr


class Src:
    def __init__(self, path, eps=0.0035, frames=None):
        self.f = read(path) if frames is None else frames
        d = [1.0] + [float(np.abs(cv2.resize(self.f[i], (480, 270)) - cv2.resize(self.f[i - 1], (480, 270))).mean()) for i in range(1, len(self.f))]
        self.U = [i for i in range(len(self.f)) if d[i] > eps]          # first appearance of each new picture
        u = np.array(self.U, np.float64)
        # even content times: a centred moving average over 4 unique frames (turns 1,3,1,3 spacing into 2,2,2), ends pinned
        t = u.copy()
        for j in range(len(u)):
            lo, hi = max(0, j - 2), min(len(u), j + 2)
            w = u[lo:hi]
            t[j] = w.mean() if (0 < j < len(u) - 1 and np.diff(w).max() <= 4) else u[j]   # only inside a regular cadence
        self.T = np.maximum.accumulate(t)
        self.diffs = d
        self._fc = {}

    def at(self, s):
        T = self.T
        if s <= T[0]:
            return self.f[self.U[0]]
        if s >= T[-1]:
            return self.f[self.U[-1]]
        j = int(np.searchsorted(T, s, side="right") - 1)
        a = (s - T[j]) / max(T[j + 1] - T[j], 1e-6)
        A, B = self.f[self.U[j]], self.f[self.U[j + 1]]
        if j not in self._fc:
            self._fc = {j: (flow(A, B), flow(B, A))}
        F01, F10 = self._fc[j]
        big = getattr(self, "_big", {})
        if j not in big:
            big[j] = float(np.percentile(np.linalg.norm(F01[::4, ::4], axis=2), 99.5))
            self._big = big
        if big[j] > BIG_STEP:            # flow cannot follow this step (the entering hand jumps 100-200 px): real frames only
            self.snapped = getattr(self, "snapped", 0) + 1
            return A if a < 0.5 else B
        return interp(A, B, a, F01, F10)
