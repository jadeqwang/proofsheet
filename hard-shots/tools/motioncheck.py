#!/usr/bin/env python3
"""motioncheck: did a generated video clip move only what should move, the way it should?

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python      # OpenCV + MediaPipe + PyYAML
    $PY /home/jade/Documents/video-toolkit/hard-shots/tools/motioncheck.py CLIP.mp4 [--spec SHOT.motion.json|.yaml] [--start STILL.jpg] [--objid SET/SHOT]
                                [--out-dir D] [--no-vlm] [--vlm-runs N] [--model haiku] [--quiet]
                                [--camera auto|shift|homography]
    exit 0 PASS, 3 WARN, 2 FAIL, 1 error.  Writes D/<clip>_motioncheck.jpg (sheet) and .json (verdict, metrics, reasons).

Why (Jade, 2026-11-29, Chorus 1 alive clips): "the ducks should not be floating around on the character's chest, it's a
pattern that's part of her clothing. she can breathe though." / "her finger should be gently entering the
frame and then point to the face ... not cut in and then bounce around for no apparent reason" / "the ice does not grow like
a fern when she traces it with her finger ... the ice stays still. her finger moves. is there a way that an AI could have
checked for that instead of me?"  This is that check: run it on every video take before a person sees it.

What it measures (all free, local; only step 5 costs ~1-3 cents):
  1. Allowed movers: the 3D model's per-object id map (`node layout/render.mjs --set S --shots X --modes objid`), people by
     default ("person:*"), dilated, then carried frame to frame along the dense optical flow (OpenCV DIS) and unioned with
     the MediaPipe hand hulls. Without an id map: the spec's mover boxes, else the whole frame counts as static (WARN only).
  2. Static regions (everything that is not a mover, named by object): (a) appearance change against frame 0 (camera shake
     removed), per 16 px tile, by local SSIM; (b) NEW STROKES: net gradient energy gained against frame 0, the signature of
     "growth" (frost spreading, print redrawn; an untouched region goes slightly negative as the video softens the paint);
     (c) flow path length per tile (things sliding). Excluded: where a mover is now or was at frame 0, not its whole swept
     path, so frost growing right beside the tracing finger still counts. Reported per object; objects the spec names
     ("materials", "static_strict") are held to tight thresholds and can FAIL, the rest only WARN at 2x.
  3. Prints on moving cloth (spec "prints": box on the start frame): the print's motion against the fabric ring round it,
     accumulated over the clip (the motifs "floating" on the chest), plus the spread of motion inside the print (motifs
     moving separately), and the print's own redraw (SSIM after following the fabric).
     A print box that moves far with a limb over a ring that stays put (the box covers the whole sleeve, the ring is the
     floor) is judged against the limb's own tracked motion instead (affine follow of its moving points), WARN at most.
  4. Hands (MediaPipe HandLandmarker, index fingertip): tracks; POP-IN (a hand that appears mid-clip away from the frame
     edge, or that is already in frame when the spec says it enters); BOUNCE (direction reversals of the fingertip larger
     than 8 % of the hand's size; spec "max_reversals", default 1); JITTER (frame-to-frame noise against a smoothed path).
     A pop-in or "missing at the cut" needs corroboration (2026-11-30): the hand region MediaPipe first finds is followed
     back to frame 0 along the optical flow; only a broken trail (the flow cannot explain its pixels from the frame before,
     or the place looked different at the start) FAILs. An unbroken trail = MediaPipe missed a painted hand (a note); a
     trail that leaves the frame = it entered from an edge or the camera revealed it.
  5. Material / physics read (Claude Haiku via `claude -p`, as placecheck): frames at 0/25/50/75/100 % and zoomed crops of
     each spec'd material and print, with targeted yes/no questions generated from the spec (does the frost grow? does it
     look like window frost or like plants? does the printed pattern stay fixed on the fabric? ...) plus the spec's own.
  6. Camera moves (2026-11-30; --camera / spec "camera_motion": auto (default) | shift | homography). "shift" is the
     original: a locked-off camera, shake taken out as the median flow. auto switches to "homography" when the frame
     corners deviate from a pure shift by > 4 analysis px (a push-in, zoom, crane, rotation): a homography per frame pair,
     fitted (RANSAC) to the dense flow of the textured background with the movers masked, chained and re-registered
     against keyframes (sub-pixel on synthetic zooms). Then static regions are compared, after the camera is taken out,
     with the earliest frame within 1.3x zoom (detail matched across the zoom, the smooth parallax field removed, new
     strokes by hysteresis); spec boxes, masks, print boxes and judge crops follow the camera; fingertip paths are measured
     in the track's first frame; a hand that grows in from the frame edge is a reveal, not a pop. Where a big 3D move
     leaves parallax a homography cannot model (sample quality measured per comparison) or the object is mostly hidden
     behind the movers, static metrics only WARN; the judge can still raise them to FAIL. Static clips take the original
     path, unchanged.
Verdict: FAIL if any hard metric fails, or the judge fails a question AND a metric on the same region at least warns;
WARN for a lone judge failure or a soft metric; else PASS.

Spec (JSON or YAML; every key optional; boxes are [x0, y0, x1, y1] in percent of the frame):
  {"shot": "X_sw", "objid": "office91/X_sw",           # media/layout/<set>/<SHOT>_objid.png (rendered if missing)
   "start": "media/gen/refs/X_sw_v2_2048.jpg",         # the painted still (start-frame fidelity check)
   "movers": ["person:"],                             # objid keys or key prefixes that may move
   "mover_boxes": [[...]],                            # extra allowed regions (no id map, or a prop that moves)
   "static_ignore": ["winter sky"],                   # objid keys not to score (e.g. a light that may flicker)
   "prints": [{"name": "row of five geese printed on the sweatshirt", "box": [38, 27, 72.5, 49]}],
   "materials": [{"name": "frost on the window pane", "objid": "frost on the pane",   # or "box"
                  "look": "natural window frost: fine feathery ice crystals", "not_look": "plants, ferns, leaves, branches"}],
   "hands": [{"name": "woman's right index finger", "who": "person:woman", "enter": "top",   # or "in_frame" (default)
              "max_reversals": 0, "settle": true}],
   "action": "her finger enters from the top edge, travels down and stops on one printed face; nothing else moves",
   "camera_fixed": true,                              # false: a camera move is intended (no "camera moves" WARN)
   "camera_motion": "auto",                           # or "shift" (original) / "homography" (force)
   "questions": [{"q": "...?", "fail_if": "yes"}]}
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# the project root (Proof's layout is the reference): --root DIR, else HARDSHOTS_ROOT (or the tool's own *_ROOT env var),
# else the nearest folder at or above the current directory with layout/render.mjs or media/layout/, else the current
# directory. The 3D guide files are read from LAYOUT_OUT/<set>/<SHOT>_* (default ROOT/media/layout; HARDSHOTS_LAYOUT_OUT
# overrides) and made if missing with `node LAYOUT_RENDER --set S --shots X --modes objid --nojson` (default
# ROOT/layout/render.mjs; HARDSHOTS_LAYOUT_RENDER overrides).
def _find_root():
    for i, a in enumerate(sys.argv):
        if a == "--root" and i + 1 < len(sys.argv):
            return os.path.abspath(sys.argv[i + 1])
        if a.startswith("--root="):
            return os.path.abspath(a.split("=", 1)[1])
    r = os.environ.get("HARDSHOTS_ROOT") or os.environ.get("MOTIONCHECK_ROOT")
    if r:
        return os.path.abspath(r)
    d = os.getcwd()
    while True:
        if os.path.exists(os.path.join(d, "layout", "render.mjs")) or os.path.isdir(os.path.join(d, "media", "layout")):
            return d
        p = os.path.dirname(d)
        if p == d:
            return os.getcwd()
        d = p


ROOT = _find_root()
LAYOUT_OUT = os.environ.get("HARDSHOTS_LAYOUT_OUT") or os.path.join(ROOT, "media", "layout")
LAYOUT_RENDER = os.environ.get("HARDSHOTS_LAYOUT_RENDER") or os.path.join(ROOT, "layout", "render.mjs")
HAND_MODEL = os.path.expanduser(os.environ.get("HAND_LANDMARKER", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "hand_landmarker.task")))
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
AW, AH = 640, 360            # analysis resolution (16:9); other aspects are scaled to this width
TILE = 16

# thresholds, calibrated on the Chorus 1 takes (2026-11-29; see docs/HARD_SHOTS_PLAYBOOK.md section 6)
T = dict(
    tile_ssim=0.35,          # a tile "changed" when 1-SSIM against frame 0 exceeds this
    hot_warn=0.045, hot_fail=0.06,   # densest 32 px cluster of NEW strokes in a static object (growth is local)
    gain_warn=0.06, gain_fail=0.12,                # net NEW line work in a static object (gradient energy gained against
                                                   # frame 0, share of its frame-0 line work); untouched regions go slightly
                                                   # negative (video softens the paint), growth goes positive
    line_level=14,           # black-hat level (grey) of a thin dark stroke
    loose=2.0,               # objects the spec does not name: thresholds x this, and at most WARN
    changed_warn=0.04, changed_fail=0.10,          # share of a static object's tiles changed at the end
    flow_tile_px=6.0,        # flow path (analysis px) a static tile may travel over the clip
    flow_area_warn=0.03, flow_area_fail=0.08,     # share of a static object's tiles over that
    print_drift_warn=0.06, print_drift_fail=0.12,  # print motion against its fabric, share of the print box's height
    print_deform_warn=0.06, print_deform_fail=0.12,  # 90th-percentile motion inside the print against the fabric
    print_redraw_warn=0.25, print_redraw_fail=0.40,
    bounce_amp=0.08,         # a fingertip reversal counts when larger than this share of the hand's size
    jitter_warn=0.035,
    popin_edge=0.12,         # a hand first seen farther than this (share of frame) from every edge has popped in ...
    popin_diff=10.0,         # ... if its place looked different at frame 0 (mean grey difference; else MediaPipe was late)
    start_ssim_warn=0.55,    # frame 0 against the painted still (global SSIM at 160 px)
    camera_px=4.0,           # accumulated global shift (analysis px) before "camera moved"
    # camera moves (2026-11-30): push-in, zoom, crane, rotation. Estimated as a homography per frame pair (RANSAC on the dense
    # optical flow of the textured background, movers masked), chained frame 0 -> t.
    cam_nontrans_px=4.0,     # corner deviation from a pure shift (analysis px) before a clip counts as zoom/rotate/perspective
    cam_ref_scale=1.3,       # a static region is compared with the earliest frame within this zoom ratio of it (detail parity)
    cam_ref_overlap=0.5,     # ... that still shows at least this share of the frame
    cam_cell=40,             # parallax: residual flow after the homography, median per cell (analysis px), is a smooth warp
    cam_rough=0.25,          # share of background cells still > 1.5 px off after that (synthetic zooms <= 0.2) ...
    cam_parallax=12.0,       # ... or that smooth field's 90th percentile (analysis px; synthetic <= 7, r17d piano arc/crane
                             # 20-80): the move is only roughly compensated there, and static metrics from it only WARN
    cam_parallax_sum=60.0,   # frame-to-frame parallax (90th pct of the smooth residual field) summed over the clip, analysis
                             # px: synthetic zooms 5-13, the r17d piano moves 800-6000. Above it "moved (flow)" only WARNs
    # hand continuity (2026-11-30): a hand MediaPipe first finds mid-clip is followed back along the optical flow; it only
    # popped in (or was missing at the cut) if that trail breaks: the flow cannot explain the hand's pixels from the frame
    # before, or the region looked different (colour) at the start. A trail that leaves the frame = entered from an edge.
    cont_step=14.0,          # flow-warp residual (mean abs, 0-255) inside the hand region at one step: content appeared
    cont_colour=18.0,        # Lab distance between the region's mean colour at first detection and at the trail's start
    # prints on a moving limb (2026-11-30): when the print box moves far over a ring that stays put (the box covers the whole
    # sleeve and the ring is the floor), the ring is not the fabric: the print is judged against its own tracked motion
    limb_path=0.35,          # box path (share of its height) ...
    limb_ring=0.35,          # ... while the ring moved less than this share of the box's path
)


# ----------------------------------------------------------------------------- io
def load_spec(p):
    if not p:
        return {}
    with open(p) as f:
        txt = f.read()
    if p.endswith((".yaml", ".yml")):
        import yaml
        return yaml.safe_load(txt) or {}
    return json.loads(txt)


def rpath(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


def read_frames(clip):
    cap = cv2.VideoCapture(clip)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    full = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        full.append(f)
    if len(full) < 3:
        raise RuntimeError(f"could not read frames from {clip}")
    H, W = full[0].shape[:2]
    ah = int(round(AW * H / W / 2) * 2)
    small = [cv2.resize(f, (AW, ah), interpolation=cv2.INTER_AREA) for f in full]
    return full, small, fps


def box_mask(box, w, h):
    m = np.zeros((h, w), np.uint8)
    x0, y0, x1, y1 = box
    m[int(y0 * h / 100):int(np.ceil(y1 * h / 100)), int(x0 * w / 100):int(np.ceil(x1 * w / 100))] = 1
    return m


def disk(r):
    r = max(1, int(r))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


# ----------------------------------------------------------------------------- the 3D model's object map
def load_objid(ref, w, h, rerender=False):
    """ref 'SET/SHOT' -> (index map at w x h, {index: key}) or (None, {})."""
    if not ref:
        return None, {}
    set_, shot = ref.split("/", 1)
    base = os.path.join(LAYOUT_OUT, set_, f"{shot}_objid")
    if rerender or not os.path.exists(base + ".png"):
        if os.path.exists(LAYOUT_RENDER):
            subprocess.run(["node", LAYOUT_RENDER, "--set", set_, "--shots", shot, "--modes", "objid", "--nojson"],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.path.exists(base + ".png"):
        return None, {}
    im = cv2.imread(base + ".png")
    idx = im[..., 2].astype(np.int32) + 256 * im[..., 1].astype(np.int32)
    idx = cv2.resize(idx.astype(np.float32), (w, h), interpolation=cv2.INTER_NEAREST).astype(np.int32)
    leg = json.load(open(base + ".json")).get("legend", [])
    return idx, {l["index"]: l["key"] for l in leg}


def snap_to_painting(img, m):
    """The painter does not put people exactly where the 3D model does: GrabCut the frame, seeded by the model's mask
    (sure inside = eroded, maybe = the mask, maybe not = a band round it, sure not = beyond). Falls back to the model's mask."""
    h, w = m.shape
    gm = np.full((h, w), cv2.GC_BGD, np.uint8)
    gm[cv2.dilate(m, disk(0.05 * w)) > 0] = cv2.GC_PR_BGD
    gm[m > 0] = cv2.GC_PR_FGD
    gm[cv2.erode(m, disk(0.02 * w)) > 0] = cv2.GC_FGD
    try:
        cv2.grabCut(img, gm, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return m, False
    g = ((gm == cv2.GC_FGD) | (gm == cv2.GC_PR_FGD)).astype(np.uint8)
    r = g.sum() / max(1, m.sum())
    return (g, True) if 0.5 < r < 1.6 else (m, False)


def refine_movers(img, carried, hands, core):
    """The flow-carried mask lags a fast or textureless limb (a white sleeve), leaving a stale patch over the background.
    Re-cut it on this frame: only hands and the eroded body core are sure; the rest of the carried mask is a maybe."""
    h, w = carried.shape
    gm = np.full((h, w), cv2.GC_BGD, np.uint8)
    gm[cv2.dilate(carried, disk(0.03 * w)) > 0] = cv2.GC_PR_BGD
    gm[carried > 0] = cv2.GC_PR_FGD
    gm[(cv2.erode(hands, disk(3)) > 0) | ((core > 0) & (carried > 0))] = cv2.GC_FGD
    if not (gm == cv2.GC_FGD).any():
        return carried
    try:
        cv2.grabCut(img, gm, None, np.zeros((1, 65)), np.zeros((1, 65)), 3, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return carried
    return ((gm == cv2.GC_FGD) | (gm == cv2.GC_PR_FGD)).astype(np.uint8) | hands


def match_keys(keys, pats):
    return [k for k in keys if any(k == p or k.startswith(p) for p in pats)]


# ----------------------------------------------------------------------------- local SSIM
def ssim_map(a, b):
    a = a.astype(np.float32); b = b.astype(np.float32)
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    g = lambda x: cv2.GaussianBlur(x, (7, 7), 1.5)
    ma, mb = g(a), g(b)
    va, vb, cab = g(a * a) - ma * ma, g(b * b) - mb * mb, g(a * b) - ma * mb
    return ((2 * ma * mb + C1) * (2 * cab + C2)) / ((ma * ma + mb * mb + C1) * (va + vb + C2))


def tiles(x, t=TILE, fn=np.mean):
    h, w = x.shape[:2]
    hh, ww = h // t, w // t
    return fn(x[:hh * t, :ww * t].reshape(hh, t, ww, t), axis=(1, 3))


def up(tm, h, w):
    return cv2.resize(tm.astype(np.float32), (w, h), interpolation=cv2.INTER_NEAREST)


# ----------------------------------------------------------------------------- camera (homography)
def hscale(H, w, h):
    """local zoom of H at the frame centre."""
    p = cv2.perspectiveTransform(np.float32([[[w / 2, h / 2], [w / 2 + 1, h / 2], [w / 2, h / 2 + 1]]]), H)[0]
    a, b = p[1] - p[0], p[2] - p[0]
    return float(np.sqrt(abs(a[0] * b[1] - a[1] * b[0])))


def nontrans(H, w, h):
    """max corner deviation (px) of H from the pure shift it gives the centre."""
    c = np.float32([[[0, 0], [w, 0], [w, h], [0, h], [w / 2, h / 2]]])
    p = cv2.perspectiveTransform(c, H)[0]
    d = p - c[0]
    return float(np.max(np.linalg.norm(d[:4] - d[4], axis=1)))


def overlap(H, w, h):
    """share of frame b covered by frame a mapped through H (a -> b)."""
    m = cv2.warpPerspective(np.ones((h // 4, w // 4), np.uint8), np.diag([0.25, 0.25, 1]) @ H @ np.diag([4, 4, 1]), (w // 4, h // 4))
    return float(m.mean())


def flow_h(fwd, ok, step=6):
    """homography t-1 -> t from the dense forward flow on a grid of textured background pixels; (H or None, inliers)."""
    h, w = ok.shape
    ys, xs = np.mgrid[step // 2:h:step, step // 2:w:step]
    sel = ok[ys, xs] > 0
    if sel.sum() < 40:
        return None, 0
    p0 = np.float32(np.stack([xs[sel], ys[sel]], 1))
    p1 = p0 + fwd[ys[sel], xs[sel]]
    H, inl = cv2.findHomography(p0, p1, cv2.RANSAC, 1.0, maxIters=2000, confidence=0.995)
    if H is None or inl.sum() < 30:
        return None, int(0 if inl is None else inl.sum())
    return H / H[2, 2], int(inl.sum())


def estimate_camera(gray, excl, w, h, dis):
    """C[t]: homography frame 0 -> frame t (analysis px), chained from frame-to-frame homographies fitted (RANSAC) to the
    dense optical flow of the textured background, movers masked (excl(t, C_t) -> uint8). Dense flow is sub-pixel and
    copes with repeated patterns (lace, keys) where sparse features mismatch."""
    C, inl = [np.eye(3)], []
    for t in range(1, len(gray)):
        fwd = dis.calc(gray[t - 1], gray[t], None)
        g = gray[t - 1].astype(np.float32)
        tex = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)) > 20
        ok = tex & (excl(t - 1, C[-1]) == 0)
        if ok.sum() < 0.05 * w * h:                      # the movers fill the frame: use everything, RANSAC sorts it
            ok = tex
        H, ni = flow_h(fwd, ok.astype(np.uint8))
        if H is None:
            H = np.eye(3)
        Ct = H @ C[-1]
        C.append(Ct / Ct[2, 2]); inl.append(ni)
    # the chain drifts (a few px over a clip): re-register every frame directly against a keyframe (frame 0, re-keyed when
    # the zoom has changed by 25 % or the overlap falls under 60 %), so the error only builds up over the few key hops
    Cr, key = [np.eye(3)], 0
    for t in range(1, len(gray)):
        rel = C[t] @ np.linalg.inv(C[key])
        if not (1 / 1.25 < hscale(rel, w, h) < 1.25) or overlap(rel, w, h) < 0.6:
            key = t - 1
        Hkt = Cr[t - 1] @ np.linalg.inv(Cr[key]) if key == t - 1 else C[t] @ np.linalg.inv(C[key])
        if key == t - 1:
            Hkt = C[t] @ np.linalg.inv(C[t - 1])
        wk = cv2.warpPerspective(gray[key], Hkt, (w, h), borderMode=cv2.BORDER_REPLICATE)
        valid = cv2.erode(cv2.warpPerspective(np.ones((h, w), np.uint8), Hkt, (w, h), flags=cv2.INTER_NEAREST), disk(6))
        fl = dis.calc(wk, gray[t], None)
        g = gray[t].astype(np.float32)
        tex = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)) > 20
        ok = tex & (valid > 0) & (excl(t, C[t]) == 0)
        if ok.sum() < 0.05 * w * h:
            ok = tex & (valid > 0)
        Hr, _ = flow_h(fl, ok.astype(np.uint8))
        Hk = (Hr @ Hkt) if Hr is not None else Hkt
        Ct = Hk @ Cr[key]
        Cr.append(Ct / Ct[2, 2])
    return Cr, inl


def degrade(img, s):
    """blur an image as if it had been seen 1/s as large (s > 1): detail parity before comparing across a zoom."""
    if s <= 1.05:
        return img
    h, w = img.shape[:2]
    sm = cv2.resize(img, (max(8, int(w / s)), max(8, int(h / s))), interpolation=cv2.INTER_AREA)
    return cv2.resize(sm, (w, h), interpolation=cv2.INTER_LINEAR)


def smooth_field(f, valid, cell):
    """robust smooth version of a flow field: median per cell over valid pixels, bicubic up (parallax, not local motion)."""
    h, w = f.shape[:2]
    ch, cw = max(1, h // cell), max(1, w // cell)
    out = np.zeros((ch, cw, 2), np.float32)
    for i in range(ch):
        for j in range(cw):
            ys, ye, xs, xe = i * h // ch, (i + 1) * h // ch, j * w // cw, (j + 1) * w // cw
            v = valid[ys:ye, xs:xe] > 0
            if v.sum() > 0.2 * v.size:
                out[i, j] = np.median(f[ys:ye, xs:xe][v], axis=0)
            else:
                out[i, j] = np.nan
    for c in range(2):                                   # fill empty cells with the median of the filled ones
        o = out[..., c]
        o[np.isnan(o)] = np.nanmedian(o) if np.isfinite(o).any() else 0.0
    return cv2.resize(out, (w, h), interpolation=cv2.INTER_CUBIC)


def hand_continuity(small, gray, mask, f0, dis):
    """Follow a hand region found at frame f0 back to frame 0 along the optical flow. Returns
    dict(left_frame=bool, max_step=float, colour=float, steps=int). left_frame: the trail leaves the picture (entered from
    an edge, or the camera revealed it). max_step: worst flow-warp residual inside the region (new content appeared).
    colour: Lab distance between the region's mean colour at f0 and at the trail's start."""
    h, w = mask.shape
    lab = lambda i: cv2.cvtColor(small[i], cv2.COLOR_BGR2LAB).astype(np.float32)
    L0 = lab(f0)
    c0 = L0[mask > 0].mean(axis=0) if mask.any() else np.zeros(3)
    m, area0 = mask.copy(), max(1, int(mask.sum()))
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    worst, k = 0.0, f0
    for k in range(f0, 0, -1):
        fb = dis.calc(gray[k], gray[k - 1], None)            # pixel in k came from x + fb in k-1
        prev = cv2.remap(small[k - 1], gx + fb[..., 0], gy + fb[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        inside = m > 0
        if inside.sum() > 20:
            worst = max(worst, float(np.abs(small[k].astype(np.float32) - prev.astype(np.float32))[inside].mean()))
        ys, xs = np.nonzero(m)
        nx = np.round(xs + fb[ys, xs, 0]).astype(int); ny = np.round(ys + fb[ys, xs, 1]).astype(int)
        ok = (nx >= 0) & (nx < w) & (ny >= 0) & (ny < h)
        if ok.sum() < 0.5 * len(xs) or ok.sum() < 0.3 * area0:
            return dict(left_frame=True, max_step=round(worst, 1), colour=0.0, steps=f0 - k)
        nm = np.zeros((h, w), np.uint8); nm[ny[ok], nx[ok]] = 1
        m = cv2.morphologyEx(nm, cv2.MORPH_CLOSE, disk(2))
    c1 = lab(0)[m > 0].mean(axis=0) if m.any() else c0
    return dict(left_frame=False, max_step=round(worst, 1), colour=round(float(np.linalg.norm(c1 - c0)), 1), steps=f0)


# ----------------------------------------------------------------------------- hands
def hand_tracks(full, fps):
    """MediaPipe in VIDEO mode on every frame -> list of tracks {frames, tip[(x,y)], wrist, size, hull boxes} (pixel coords)."""
    if not os.path.exists(HAND_MODEL):
        return None
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    det = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=HAND_MODEL), num_hands=4, running_mode=vision.RunningMode.VIDEO,
        min_hand_detection_confidence=0.3, min_hand_presence_confidence=0.3, min_tracking_confidence=0.3))
    H, W = full[0].shape[:2]
    tracks = []
    for i, f in enumerate(full):
        r = det.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)), int(i * 1000 / fps))
        dets = []
        for lm, hd in zip(r.hand_landmarks, r.handedness):
            pts = np.array([[p.x * W, p.y * H] for p in lm])
            x0, y0, x1, y1 = pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max()
            if any(max(0, min(x1, q[0][2]) - max(x0, q[0][0])) * max(0, min(y1, q[0][3]) - max(y0, q[0][1]))
                   > 0.3 * min((x1 - x0) * (y1 - y0), (q[0][2] - q[0][0]) * (q[0][3] - q[0][1])) for q in dets):
                continue                                    # the same hand found twice (e.g. as left and right)
            dets.append(((x0, y0, x1, y1), pts, hd[0].category_name))
        # greedy assignment, nearest pairs first; a handedness flip costs half the gate
        pairs = []
        for di, (_, pts, lab) in enumerate(dets):
            for ti, tr in enumerate(tracks):
                if i - tr["frames"][-1] > 6:
                    continue
                d = float(np.linalg.norm(tr["tip"][-1] - pts[8])) + (0.075 * W if lab != tr["label"] else 0)
                if d < 0.15 * W:
                    pairs.append((d, di, ti))
        used_d, used_t = set(), set()
        for d, di, ti in sorted(pairs):
            if di in used_d or ti in used_t:
                continue
            used_d.add(di); used_t.add(ti)
            dets[di] = dets[di] + (tracks[ti],)
        for det_ in dets:
            _, pts, lab = det_[:3]
            tr = det_[3] if len(det_) > 3 else None
            if tr is None:
                tr = {"frames": [], "tip": [], "size": [], "pts": [], "label": lab}
                tracks.append(tr)
            tr["frames"].append(i); tr["tip"].append(pts[8]); tr["size"].append(float(np.linalg.norm(pts[0] - pts[9]) + 1e-3))
            tr["pts"].append(pts)
    det.close()
    return [t for t in tracks if len(t["frames"]) >= max(6, len(full) // 15)]


def zigzag(sig, amp):
    """reversals along the signal's dominant axis, counting the first swing only as a direction (not a reversal)."""
    s = np.asarray(sig, float)
    n, d, ext = 0, 0, s[0]
    for v in s[1:]:
        if d == 0:
            if v - ext > amp: d, ext = 1, v
            elif ext - v > amp: d, ext = -1, v
            else: continue
        elif d == 1:
            if v > ext: ext = v
            elif ext - v > amp: n += 1; d, ext = -1, v
        else:
            if v < ext: ext = v
            elif v - ext > amp: n += 1; d, ext = 1, v
    return n


def analyse_track(tr, nframes, W, H, small, fps, cams=None):
    """Fingertip path from MediaPipe's index tip, median-filtered (landmark jitter on painted hands), gaps interpolated.
    (Following the tip with optical flow alone was tried and fails: a thin fingertip's flow is swamped by the background.)
    cams: per-frame homographies frame 0 -> t (analysis px) when the camera moves: the path is then measured in the
    track's first frame, so a push-in or pan does not read as the finger travelling or bouncing."""
    fr = np.array(tr["frames"]); size = float(np.median(tr["size"]))
    tip = np.array(tr["tip"])
    if cams is not None:
        h_, w_ = small[0].shape[:2]
        Sc = np.diag([w_ / W, h_ / H, 1.0])
        tip2, sizes = [], []
        for f, p, sz in zip(fr, tip, tr["size"]):
            Hf = np.linalg.inv(Sc) @ cams[fr[0]] @ np.linalg.inv(cams[f]) @ Sc
            tip2.append(cv2.perspectiveTransform(np.float32([[p]]), Hf)[0, 0])
            sizes.append(sz * hscale(Hf, W, H))
        tip, size = np.array(tip2, float), float(np.median(sizes))
    t_ = np.arange(fr[0], fr[-1] + 1)
    x = np.interp(t_, fr, tip[:, 0]); y = np.interp(t_, fr, tip[:, 1])
    def med(s, n=5):
        if len(s) <= n:
            return s
        p = np.pad(s, n // 2, mode="edge")
        return np.array([np.median(p[i:i + n]) for i in range(len(s))])
    k = lambda s, n: np.convolve(np.pad(s, n // 2, mode="edge"), np.ones(n) / n, mode="valid") if len(s) > n else s
    xs, ys = k(med(x), 3), k(med(y), 3)
    xb, yb = k(xs, 13), k(ys, 13)
    amp = T["bounce_amp"] * size
    rev = max(zigzag(xs, amp), zigzag(ys, amp))
    jitter = float(np.sqrt(np.mean((xs - xb) ** 2 + (ys - yb) ** 2)) / size)
    path = float(np.sum(np.hypot(np.diff(xs), np.diff(ys))))
    net = float(np.hypot(xs[-1] - xs[0], ys[-1] - ys[0]))
    first_pts = tr["pts"][0]
    edge = float(min(first_pts[:, 0].min() / W, first_pts[:, 1].min() / H, 1 - first_pts[:, 0].max() / W, 1 - first_pts[:, 1].max() / H))
    # pop-in evidence: was the hand's place different at frame 0 (hand absent then), and did it change abruptly?
    h, w = small[0].shape[:2]
    hull = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(hull, cv2.convexHull((first_pts * [w / W, h / H]).astype(np.int32)), 1)
    g = lambda i: cv2.cvtColor(small[i], cv2.COLOR_BGR2GRAY).astype(np.float32)
    f0 = int(fr[0])
    absent0 = float(np.abs(g(f0) - g(0))[hull > 0].mean()) if hull.sum() else 0.0
    jump = float(np.abs(g(f0) - g(max(0, f0 - 3)))[hull > 0].mean()) if hull.sum() else 0.0
    return dict(first=f0, last=int(fr[-1]), size_px=round(size, 1), reversals=int(rev), jitter=round(jitter, 4),
                path_hand=round(path / size, 2), net_hand=round(net / size, 2), first_edge_dist=round(edge, 3),
                absent_at_0=round(absent0, 1), jump=round(jump, 1),
                start_tip=[round(float(tr["tip"][0][0])), round(float(tr["tip"][0][1]))], t=t_.tolist(), x=xs.tolist(), y=ys.tolist())


# ----------------------------------------------------------------------------- the judge (Claude Haiku, as placecheck)
def ask_claude(prompt, images, model="haiku", timeout=600, tries=3):
    last = None
    for _ in range(tries):
        try:
            paths = "\n".join(f"- {k}: {p}" for k, p in images)
            full = (f"Use the Read tool to look at each of these image files first:\n{paths}\n\n{prompt}\n\n"
                    "Answer with ONE JSON object only (no prose before or after), inside a ```json fence.")
            t0 = time.time()
            r = subprocess.run(["claude", "-p", full, "--model", model, "--allowedTools", "Read", "--output-format", "json"],
                               capture_output=True, text=True, timeout=timeout, cwd=os.path.dirname(images[0][1]))
            if r.returncode != 0:
                raise RuntimeError(f"claude -p failed: {r.stderr[-500:]}")
            env = json.loads(r.stdout)
            txt = env.get("result", "")
            m = re.search(r"```json\s*(\{.*\})\s*```", txt, re.S) or re.search(r"(\{.*\})", txt, re.S)
            if not m:
                raise ValueError(f"no JSON: {txt[:300]}")
            return json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(1))), {"cost_usd": env.get("total_cost_usd"), "secs": round(time.time() - t0, 1)}
        except (RuntimeError, ValueError, json.JSONDecodeError, subprocess.TimeoutExpired) as e:
            last = e
    raise RuntimeError(f"judge failed {tries}x: {last}")


def build_questions(spec):
    qs = []
    for p in spec.get("prints", []):
        qs.append(dict(id=f"print:{p['name']}", region=p["name"], fail_if="yes", q=(
            f"Look at the crops of '{p['name']}' across time (t0..t4). This is a pattern PRINTED on cloth, ink on fabric: it "
            "may only bend and shift together with the cloth (breathing, folds). A printed motif can never move by itself. "
            "Compare each motif crop by crop: does any motif move relative to the cloth or its neighbours, slide, float, bob, "
            "turn its head, change pose, shape, size, spacing or count, or get redrawn? Even a small change of one motif's own "
            "shape (a head that turns, a neck that bends, a bow that changes) counts as yes. If unsure, answer yes.")))
    for m in spec.get("materials", []):
        qs.append(dict(id=f"grow:{m['name']}", region=m["name"], fail_if="yes", q=(
            f"Look at the crops of '{m['name']}' across time (t0..t4). It must stay exactly as it is: only a hand or body may "
            "pass in front of it (hiding part of it is fine). Compare the parts that are visible in two crops: does it "
            "change shape, grow, spread, extend, gain new lines, branches, fronds or strokes, or lose some, anywhere between "
            "t0 and t4? Even one new branch or frond counts as yes. Do NOT count: parts hidden or uncovered by the hand, "
            "softening or video noise. Answer yes only for a change you can point to (say where and in which crops).")))
        if m.get("look"):
            qs.append(dict(id=f"look:{m['name']}", region=m["name"], fail_if="no", q=(
                f"In the LAST crop (t4), does '{m['name']}' read as {m['look']}" +
                (f", rather than as {m['not_look']}" if m.get("not_look") else "") + "?")))
    if spec.get("action"):
        qs.append(dict(id="action", region=None, fail_if="no", soft=True, q=(
            f"The intended action of this shot is: \"{spec['action']}\". Looking at the five frames in order, is that what "
            "happens (allowing for small living movement)? Answer no if something else moves, appears, or the action differs.")))
    for i, q in enumerate(spec.get("questions", [])):
        qs.append(dict(id=f"q{i}", region=q.get("region"), fail_if=q.get("fail_if", "yes"), q=q["q"], soft=q.get("soft", False)))
    return qs


def judge(spec, small, full, regions, out_base, model, runs, cams=None):
    qs = build_questions(spec)
    if not qs:
        return [], []
    for i, q in enumerate(qs):
        q["key"] = f"q{i + 1}"
    n = len(full)
    idx = [0, n // 4, n // 2, (3 * n) // 4, n - 1]
    tmp = out_base + "_judge" if out_base else tempfile.mkdtemp(prefix="motioncheck_")
    os.makedirs(tmp, exist_ok=True)
    # frames grid
    th = [cv2.resize(full[i], (640, int(640 * full[0].shape[0] / full[0].shape[1]))) for i in idx]
    for k, im in enumerate(th):
        cv2.putText(im, f"t{k} ({idx[k] / (n - 1) * 100:.0f}%)", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
    grid = np.vstack([np.hstack(th[:3]), np.hstack(th[3:] + [np.zeros_like(th[0])])])
    images = [("frames", os.path.join(tmp, "frames.jpg"))]
    cv2.imwrite(images[0][1], grid, [cv2.IMWRITE_JPEG_QUALITY, 88])
    H, W = full[0].shape[:2]
    for name, box in regions.items():
        crops = []
        for k, i in enumerate(idx):
            x0, y0, x1, y1 = [int(v) for v in (box[0] * W / 100, box[1] * H / 100, box[2] * W / 100, box[3] * H / 100)]
            if cams is not None:                       # the camera moves: crop where the region is now
                hh, ww = small[0].shape[:2]
                Sc = np.diag([ww / W, hh / H, 1.0])
                q = cv2.perspectiveTransform(np.float32([[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]), np.linalg.inv(Sc) @ cams[i] @ Sc)[0]
                x0, y0 = int(max(0, q[:, 0].min())), int(max(0, q[:, 1].min()))
                x1, y1 = int(min(W, q[:, 0].max())), int(min(H, q[:, 1].max()))
                if x1 - x0 < 8 or y1 - y0 < 8:
                    x0, y0, x1, y1 = 0, 0, W, H
            c = full[i][y0:y1, x0:x1]
            s = 380 / max(1, c.shape[0])
            c = cv2.resize(c, (max(1, int(c.shape[1] * s)), 380), interpolation=cv2.INTER_CUBIC)
            cv2.putText(c, f"t{k}", (8, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
            crops.append(c)
        if sum(c.shape[1] for c in crops) > 2400:
            crops = [cv2.resize(c, (int(c.shape[1] * 2400 / sum(cc.shape[1] for cc in crops)), int(380 * 2400 / sum(cc.shape[1] for cc in crops)))) for c in crops]
        p = os.path.join(tmp, re.sub(r"[^a-z0-9]+", "_", name.lower())[:40] + ".jpg")
        cv2.imwrite(p, np.hstack(crops), [cv2.IMWRITE_JPEG_QUALITY, 90])
        images.append((f"crops of '{name}' at t0..t4, left to right", p))
    prompt = ("You are a strict continuity checker on an animated film. `frames` shows five frames of ONE generated video clip "
              "(t0 = first frame ... t4 = last). The other images are zoomed crops of one region at the same five times. "
              "Compare carefully, crop by crop. Answer each question with yes or no, and a short reason naming what you saw.\n\n"
              + "\n".join(f"{q['key']}: {q['q']}" for q in qs)
              + "\n\nJSON: {\"answers\": {" + ", ".join(f'\"{q["key"]}\": {{\"answer\": \"yes\"|\"no\", \"why\": \"...\"}}' for q in qs) + "}}")
    calls, votes = [], {q["id"]: [] for q in qs}

    def one(_):
        try:
            return ask_claude(prompt, images, model=model)
        except RuntimeError as e:
            return None, {"error": str(e)[:300]}
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as ex:
        results = list(ex.map(one, range(max(1, runs))))
    for a, meta in results:
        calls.append(meta)
        if a is None:
            continue
        for q in qs:
            v = (a.get("answers", {}).get(q["key"]) or {})
            ans = str(v.get("answer", "")).strip().lower()[:3]
            if ans[:2] in ("ye", "no"):
                votes[q["id"]].append((ans, v.get("why", "")))
    out = []
    for q in qs:
        vs = votes[q["id"]]
        if not vs:
            out.append(dict(q, verdict="unknown", why="judge unavailable")); continue
        bad = sum(1 for a, _ in vs if a.startswith(q["fail_if"]))
        failed = bad * 2 > len(vs)
        why = next((w for a, w in vs if a.startswith(q["fail_if"]) == failed), vs[0][1])
        out.append(dict(q, verdict="fail" if failed else "pass", votes=f"{bad}/{len(vs)} {q['fail_if']}", why=why))
    return out, calls


# ----------------------------------------------------------------------------- main analysis
def run(clip, spec, start=None, objid_ref=None, out_dir=None, use_vlm=True, vlm_runs=3, model="haiku", quiet=False, cam_override=None):
    t_start = time.time()
    full, small, fps = read_frames(clip)
    n = len(small)
    h, w = small[0].shape[:2]
    H, W = full[0].shape[:2]
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in small]
    reasons, notes = [], []          # reasons: (level, region, text)

    # -- start-frame fidelity
    start = start or spec.get("start")
    start_ssim = None
    if start and os.path.exists(rpath(start)):
        st = cv2.imread(rpath(start))
        a = cv2.cvtColor(cv2.resize(st, (160, int(160 * H / W)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        b = cv2.cvtColor(cv2.resize(full[0], (160, int(160 * H / W)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        start_ssim = float(ssim_map(a, b).mean())
        if start_ssim < T["start_ssim_warn"]:
            reasons.append(("FAIL", "start", f"frame 0 is not the painted start still (SSIM {start_ssim:.2f}): the model redrew the picture"))

    # -- movers
    objid_ref = objid_ref or spec.get("objid")
    idx, legend = load_objid(objid_ref, w, h)
    mover0 = np.zeros((h, w), np.uint8)
    statics = {}
    if idx is not None:
        mk = match_keys(legend.values(), spec.get("movers", ["person:"]))
        ign = set(match_keys(legend.values(), spec.get("static_ignore", [])))
        for i, k in legend.items():
            if k in mk:
                mover0 |= (idx == i).astype(np.uint8)
            elif k not in ign:
                m = (idx == i).astype(np.uint8)
                if m.sum() > 0.003 * w * h:
                    statics[k] = m
    else:
        notes.append("no 3D object map: movers from spec boxes and hands only")
    for b in spec.get("mover_boxes", []):
        mover0 |= box_mask(b, w, h)
    if idx is None:
        statics["frame"] = np.ones((h, w), np.uint8)
    for m in spec.get("materials", []):
        if m.get("box"):
            statics[m["name"]] = box_mask(m["box"], w, h)
        elif m.get("objid") and idx is not None and not m.get("box"):
            for i, k in legend.items():
                if k == m["objid"] and k in statics:
                    statics[m["name"]] = statics.pop(k)
    if idx is not None and mover0.any():
        mover0, snapped = snap_to_painting(small[0], mover0)
        if snapped:
            notes.append("3D mover mask snapped to the painting (GrabCut)")
    mover_slack = cv2.dilate(mover0, disk(0.012 * w))  # painting vs 3D model slack: excluded at its frame-0 place only
    mover0 = cv2.dilate(mover0, disk(0.006 * w))        # what is carried along the flow stays tight, so growth beside
                                                         # a moving finger is not swallowed by the mask

    # -- hands
    tracks = hand_tracks(full, fps) or []
    hand_masks = [np.zeros((h, w), np.uint8) for _ in range(n)]
    for tr in tracks:
        k = disk(0.25 * np.median(tr["size"]) * w / W)   # landmarks sit inside the hand's outline
        for f, pts in zip(tr["frames"], tr["pts"]):
            m = np.zeros((h, w), np.uint8)
            cv2.fillConvexPoly(m, cv2.convexHull((pts * [w / W, h / H]).astype(np.int32)), 1)
            hand_masks[f] |= cv2.dilate(m, k)

    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    # -- camera. Locked off or shifted: the median flow of the static parts (the original check). Zoom, push-in, crane,
    # rotation (frame corners deviate from a pure shift, measured by direct ORB+RANSAC matches against frame 0), or forced by
    # spec "camera_motion": "homography" / --camera homography: a homography per frame, frame 0 -> t, on the background with
    # the movers masked; then static regions, prints and fingertips are all judged after taking the camera out.
    cam_mode = cam_override or spec.get("camera_motion") or "auto"
    C, cam_info = None, {"mode": "shift"}
    if cam_mode in ("auto", "homography"):
        def excl(t, Cg):
            m = cv2.warpPerspective(mover0, Cg, (w, h), flags=cv2.INTER_NEAREST) if t else mover0
            return cv2.dilate(np.maximum(m, hand_masks[t]), disk(0.01 * w))
        Cest, inl = estimate_camera(gray, excl, w, h, dis)
        dev = max(nontrans(c, w, h) for c in Cest)
        cam_info.update(nontrans_px=round(min(dev, 10 * w) * W / w, 1))      # capped: perspective can send a corner far
        if cam_mode == "homography" or dev > T["cam_nontrans_px"]:
            C = Cest
            zs = [hscale(c, w, h) for c in C]
            cam_info.update(mode="homography", zoom_min=round(min(zs), 3), zoom_max=round(max(zs), 3), zoom_end=round(zs[-1], 3),
                            inliers_min=int(min(inl)) if inl else 0)
    hm = C is not None
    Cinv = [np.linalg.inv(c) for c in C] if hm else None
    zoom = [hscale(c, w, h) for c in C] if hm else None
    pix = np.dstack([gx, gy]).reshape(-1, 1, 2)
    warpN = lambda m, M: cv2.warpPerspective(m, M, (w, h), flags=cv2.INTER_NEAREST)

    # -- flow, camera, mover propagation
    static_all = (sum(statics.values()) > 0).astype(np.uint8) if statics else np.ones((h, w), np.uint8)
    movers = [np.maximum(mover0, hand_masks[0])]
    swept = movers[0].copy()
    cam = np.zeros(2)
    cam_path = [cam.copy()]
    flow_path = np.zeros((h, w), np.float32)          # per-pixel path length outside the movers (frame-0 coordinates)
    flow_max = np.zeros((h, w), np.float32)
    acc_plx = 0.0                                     # parallax the homography leaves, summed over the clip (frame-0 px)
    texture = cv2.Laplacian(cv2.GaussianBlur(gray[0], (3, 3), 0), cv2.CV_32F)
    texture = tiles(np.abs(texture)) > 4.0            # flow is only trusted on textured tiles
    prints = spec.get("prints", [])
    pstate = []
    for p in prints:
        pb = box_mask(p["box"], w, h)
        ring = cv2.dilate(pb, disk(0.06 * w)) & (1 - pb)
        if idx is not None and p.get("on"):
            on = np.isin(idx, [i for i, k in legend.items() if k in match_keys(legend.values(), [p["on"]])]).astype(np.uint8)
            ring &= on
        ys, xs = np.nonzero(pb)
        gy_, gx_ = np.mgrid[ys.min():ys.max() + 1:3, xs.min():xs.max() + 1:3]
        pstate.append(dict(box=pb, ring=ring, rel=np.zeros(2), rel_path=[0.0], spread=[], bh=float(ys.max() - ys.min() + 1),
                           acc_ring=np.zeros(2), acc_hist=[np.zeros(2)], defo=np.zeros((h, w, 2), np.float32), defo_max=0.0,
                           box_path=0.0, ring_path=0.0,
                           # its own tracked motion (an affine follow of the print's points), for a print on a moving limb
                           pts=np.float32(np.stack([gx_.ravel(), gy_.ravel()], 1)), raw=[]))
    for t in range(1, n):
        fb = dis.calc(gray[t], gray[t - 1], None)       # backward flow: pixel in t came from x + fb in t-1
        ff = -fb
        if hm:                                          # take the camera's own motion out: residual flow
            P = C[t] @ Cinv[t - 1]
            src = cv2.perspectiveTransform(pix, np.linalg.inv(P)).reshape(h, w, 2)
            ff = ff - (np.dstack([gx, gy]) - src)
        st_now = static_all & (1 - swept)
        if hm:
            g = np.zeros(2)
            c_ = cv2.perspectiveTransform(np.float32([[[w / 2, h / 2]]]), C[t])[0, 0]
            cam = np.array([c_[0] - w / 2, c_[1] - h / 2])
        elif st_now.sum() > 500:
            g = np.median(ff[st_now > 0], axis=0)
            cam += g
        else:
            g = np.zeros(2)
            cam += g
        cam_path.append(cam.copy())
        # carry the mover mask along the flow
        # forward-splat (a backward warp would leave a ghost where the mover left: the uncovered background has no flow)
        fwd = dis.calc(gray[t - 1], gray[t], None)
        ys_, xs_ = np.nonzero(movers[-1])
        nx = np.clip(np.round(xs_ + fwd[ys_, xs_, 0]).astype(int), 0, w - 1)
        ny = np.clip(np.round(ys_ + fwd[ys_, xs_, 1]).astype(int), 0, h - 1)
        warped = np.zeros((h, w), np.uint8)
        warped[ny, nx] = 1
        warped = cv2.morphologyEx(warped, cv2.MORPH_CLOSE, disk(3))
        cur = np.maximum(warped, hand_masks[t])
        movers.append(cur)
        swept |= cv2.dilate(cur, disk(0.008 * w))
        if hm:
            # parallax (a real camera move is not a pure homography): take the smooth part of the residual out too
            off = 1 - cv2.dilate(cur, disk(0.01 * w))
            smf = smooth_field(ff, off, T["cam_cell"])
            res = ff - smf
            acc_plx += float(np.percentile(np.hypot(smf[..., 0], smf[..., 1])[off > 0], 90)) / max(zoom[t], 1e-3) if off.any() else 0.0
            mag = np.hypot(res[..., 0], res[..., 1]) * off / max(zoom[t], 1e-3)
            mag = cv2.warpPerspective(mag, Cinv[t], (w, h))     # into frame-0 coordinates
        else:
            mag = np.hypot(ff[..., 0] - g[0], ff[..., 1] - g[1]) * (1 - cv2.dilate(cur, disk(0.01 * w)))
        flow_path += mag
        flow_max = np.maximum(flow_max, mag)
        for ps in pstate:
            box_t = warpN(ps["box"], C[t]) if hm else ps["box"]
            ring_t = warpN(ps["ring"], C[t]) if hm else ps["ring"]
            # its points followed along the flow (for a print on a moving limb: see below)
            if not ps["raw"]:
                ps["raw"].append(ps["pts"].copy())
            q = ps["raw"][-1]
            qi = np.clip(np.round(q), 0, [w - 1, h - 1]).astype(int)
            ps["raw"].append((q + fwd[qi[:, 1], qi[:, 0]]).astype(np.float32))
            if ring_t.sum() < 50 or box_t.sum() < 20:
                continue
            fr = np.median(ff[ring_t > 0], axis=0)
            inside = ff[box_t > 0]
            fp = np.median(inside, axis=0)
            ps["box_path"] += float(np.linalg.norm(fp - g)); ps["ring_path"] += float(np.linalg.norm(fr - g))
            ps["rel"] += fp - fr
            ps["acc_ring"] += fr
            ps["rel_path"].append(float(np.linalg.norm(ps["rel"])))
            ps["acc_hist"].append(ps["acc_ring"].copy())
            if hm:
                ps["defo"] += cv2.warpPerspective(((ff - fr) * box_t[..., None]).astype(np.float32), Cinv[t], (w, h)) / max(zoom[t], 1e-3)
            else:
                ps["defo"] += (ff - fr) * ps["box"][..., None]                   # per-pixel motion against the fabric, summed
            ps["defo_max"] = max(ps["defo_max"], float(np.percentile(np.linalg.norm(ps["defo"][ps["box"] > 0], axis=1), 90)))

    camera_moved = float(np.max(np.linalg.norm(np.array(cam_path), axis=1)))
    if hm:
        zt = f"zoom x{cam_info['zoom_min']:.2f}-{cam_info['zoom_max']:.2f}"
        if spec.get("camera_fixed", True):
            reasons.append(("WARN", "camera", f"the camera moves ({zt}, centre drifts {camera_moved * W / w:.0f} px; camera should be locked off)"))
        cam_info["parallax_px"] = round(acc_plx * W / w, 1)
        notes.append(f"camera moves ({zt}): static regions, prints and fingertips judged after homography compensation; "
                     "what enters from the frame edges is a reveal, not a pop" +
                     (f"; parallax the homography cannot model sums to {acc_plx * W / w:.0f} px, so 'moved (flow)' only WARNs"
                      if acc_plx >= T["cam_parallax_sum"] else ""))
    elif camera_moved > T["camera_px"] and spec.get("camera_fixed", True):
        reasons.append(("WARN", "camera", f"the frame drifts {camera_moved * W / w:.0f} px (camera should be locked off)"))

    # -- static appearance change and new strokes, by object. Excluded: where a mover is NOW or was at frame 0 (it may
    # have uncovered something); not the whole swept path, so growth right beside a moving finger still counts.
    ref = gray[0]
    gfun = lambda x: np.hypot(cv2.Sobel(x, cv2.CV_32F, 1, 0), cv2.Sobel(x, cv2.CV_32F, 0, 1))
    G0 = gfun(cv2.GaussianBlur(ref, (3, 3), 0).astype(np.float32))
    BH = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    lines = lambda g: cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, BH) > T["line_level"]    # thin dark strokes (ink, frost, print)
    L0 = lines(ref)
    sample = sorted(set([n // 4, n // 2, (3 * n) // 4, n - 1]))
    if hm:      # each sample against the earliest frame within 1.3x zoom that still shows half the view: denser samples
        sample = sorted(set(np.linspace(max(1, n // 8), n - 1, 8).astype(int)))
    rough_obj = {}
    cam_refs, rough = [], []           # rough[i]: sample i's camera compensation is poor (big 3D move): it cannot FAIL alone

    def align(r, t, mov_t):
        """frame r brought onto frame t: homography, detail parity across the zoom, then the smooth parallax field."""
        Hrt = C[t] @ Cinv[r]
        sc = hscale(Hrt, w, h)
        a_, gt = gray[r], gray[t]
        if sc > 1:
            gt = degrade(gt, sc)            # r is enlarged onto t: blur t to the same detail
        else:
            a_ = degrade(a_, 1 / sc)        # r is shrunk onto t: blur r first (no aliasing, same detail)
        g0 = cv2.warpPerspective(a_, Hrt, (w, h), borderMode=cv2.BORDER_REPLICATE)
        valid = cv2.erode(cv2.warpPerspective(np.ones((h, w), np.uint8), Hrt, (w, h), flags=cv2.INTER_NEAREST), disk(4))
        # parallax: the smooth part of the remaining flow is a warp, not a change
        rf = dis.calc(gt, g0, None)
        sf = smooth_field(rf, valid & (1 - mov_t), T["cam_cell"])
        # how well the camera is compensated: share of background cells still off by > 1.5 px after the homography and
        # the smooth field (0 for a zoom or pan), and the size of that field (the parallax a homography cannot explain)
        bg = (valid & (1 - mov_t)) > 0
        bg &= np.hypot(cv2.Sobel(gt, cv2.CV_32F, 1, 0), cv2.Sobel(gt, cv2.CV_32F, 0, 1)) > 20
        off = (np.hypot(*(rf - sf).transpose(2, 0, 1)) > 1.5).astype(np.float32)
        cnt = tiles(bg.astype(np.float32), T["cam_cell"])
        bad = tiles(off * bg, T["cam_cell"])
        cells = cnt > 0.1
        mis = float((bad[cells] / cnt[cells] > 0.5).mean()) if cells.sum() >= 6 else 1.0
        plx = float(np.percentile(np.hypot(sf[..., 0], sf[..., 1])[bg], 90)) if bg.sum() > 200 else 0.0
        g0 = cv2.remap(g0, gx + sf[..., 0], gy + sf[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        # resampling softens g0: give both the same slight blur, so fine texture (blinds, wood grain) is not "new strokes"
        g0, gt = cv2.GaussianBlur(g0, (0, 0), 0.8), cv2.GaussianBlur(gt, (0, 0), 0.8)
        valid = cv2.remap(valid, gx + sf[..., 0], gy + sf[..., 1], cv2.INTER_NEAREST, borderValue=0)
        return dict(r=r, H=Hrt, sc=sc, g0=g0, gt=gt, valid=valid, mis=mis, plx=plx,
                    rough=mis > T["cam_rough"] or plx > T["cam_parallax"])
    change_end = None
    region_stats = {}
    timeline = {k: [] for k in statics}
    m0 = np.maximum(cv2.dilate(movers[0], disk(0.006 * w)), mover_slack)
    if os.environ.get("MOTIONCHECK_DEBUG"):
        dbg = np.dstack([mover_slack * 255, movers[0] * 255, hand_masks[0] * 255]).astype(np.uint8)
        cv2.imwrite(os.path.join(os.environ["MOTIONCHECK_DEBUG"], "m0.jpg"), np.hstack([small[0], dbg]))
    for t in sample:
        if not hm:
            M = np.float32([[1, 0, cam_path[t][0]], [0, 1, cam_path[t][1]]])
            g0 = cv2.warpAffine(ref, M, (w, h), borderMode=cv2.BORDER_REPLICATE)   # frame 0 moved with the camera
            G0t = cv2.warpAffine(G0, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
            gt = gray[t]
            L0t = cv2.warpAffine(L0.astype(np.uint8), M, (w, h)) > 0
            mt_now = refine_movers(small[t], movers[t], hand_masks[t], cv2.erode(mover0, disk(0.03 * w)))
            free = (1 - np.maximum(cv2.dilate(mt_now, disk(0.006 * w)), m0)).astype(np.uint8)
            stat_t = statics
        else:
            # reference r: the earliest frame within the zoom ratio that still covers enough of this view; if the move is
            # not well compensated from there (parallax), retry from a quarter second back and keep the better one
            r0 = t - 1
            for r_ in range(0, t):
                Hrt = C[t] @ Cinv[r_]
                if 1 / T["cam_ref_scale"] <= hscale(Hrt, w, h) <= T["cam_ref_scale"] and overlap(Hrt, w, h) >= T["cam_ref_overlap"]:
                    r0 = r_
                    break
            mt_now = refine_movers(small[t], movers[t], hand_masks[t], cv2.erode(warpN(mover0, C[t]), disk(0.03 * w)))
            mov_t = cv2.dilate(mt_now, disk(0.006 * w))
            A_ = align(r0, t, mov_t)
            if A_["rough"] and t - r0 > 6:
                A2 = align(max(r0, t - max(2, int(round(fps / 4)))), t, mov_t)
                if (A2["mis"], A2["plx"]) < (A_["mis"], A_["plx"]):
                    A_ = A2
            r, g0, gt, valid, sc, mis, plx = A_["r"], A_["g0"], A_["gt"], A_["valid"], A_["sc"], A_["mis"], A_["plx"]
            G0t = gfun(cv2.GaussianBlur(g0, (3, 3), 0).astype(np.float32))
            L0t = lines(g0)
            m0t = np.maximum(warpN(cv2.dilate(movers[r], disk(0.006 * w)), A_["H"]), warpN(mover_slack, C[t]))
            free = ((1 - np.maximum(mov_t, m0t)) & valid).astype(np.uint8)
            stat_t = {k: (np.ones((h, w), np.uint8) if k == "frame" else warpN(m, C[t])) for k, m in statics.items()}
            cam_refs.append([int(t), int(r), round(sc, 3), round(mis, 3), round(plx, 2)])
        rough.append(bool(hm and A_["rough"]))
        s = ssim_map(g0, gt)
        changed = tiles(1 - s) > T["tile_ssim"]
        Gt = gfun(cv2.GaussianBlur(gt, (3, 3), 0).astype(np.float32))
        dG = cv2.GaussianBlur(Gt - G0t, (5, 5), 1.5)
        Lt = lines(gt)
        if hm:      # hysteresis: a stroke is new only if not even faintly there before (resampling and re-rendering under a
                    # moving camera toggle faint strokes of fine texture: blinds, keys, wood grain)
            weak = lambda g: cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, BH) > 0.5 * T["line_level"]
            newl = Lt & ~(cv2.dilate(weak(g0).astype(np.uint8), disk(2)) > 0)
            lostl = L0t & ~(cv2.dilate(weak(gt).astype(np.uint8), disk(2)) > 0)
        else:
            newl = Lt & ~(cv2.dilate(L0t.astype(np.uint8), disk(2)) > 0)
            lostl = L0t & ~(cv2.dilate(Lt.astype(np.uint8), disk(2)) > 0)
        for k, m in stat_t.items():
            mm = (m & free) > 0
            mt = tiles(mm.astype(np.float32)) > 0.5
            ntiles = int(mt.sum())
            if ntiles < 4:
                timeline[k].append(None); continue
            if hm and mm.sum() < 0.3 * max(1, int(((m > 0) & (valid > 0)).sum())):
                rough_obj.setdefault(k, set()).add(len(timeline[k]))   # mostly hidden behind the movers here: too little to judge
            ch = float((changed & mt).sum() / ntiles)
            gain = float(dG[mm].sum() / (G0t[mm].sum() + 1e-3))     # net new structure (+ = strokes appeared)
            lb = float(L0t[mm].sum()) + 0.01 * mm.sum()
            # hotspot: the densest cluster of NEW strokes (growth is local: a frond beside the finger), share of a 32 px window
            num = cv2.boxFilter((newl & mm).astype(np.float32), -1, (33, 33), normalize=True)
            den = cv2.boxFilter(mm.astype(np.float32), -1, (33, 33), normalize=True)
            hot = float((num / np.maximum(den, 1e-3))[den > 0.5].max()) if (den > 0.5).any() else 0.0
            timeline[k].append((ch, gain, float(newl[mm].sum() / lb), float(lostl[mm].sum() / lb), hot))
        if t == n - 1:
            change_end = (changed, newl & (free > 0))
        if os.environ.get("MOTIONCHECK_DEBUG"):
            cv2.imwrite(os.path.join(os.environ["MOTIONCHECK_DEBUG"], f"mov_{t:03d}.jpg"), np.dstack([movers[t] * 255, hand_masks[t] * 255, m0 * 255]).astype(np.uint8))
            cv2.imwrite(os.path.join(os.environ["MOTIONCHECK_DEBUG"], f"cmp_{t:03d}.jpg"),
                        np.vstack([np.hstack([g0, gt]), np.hstack([cv2.absdiff(g0, gt) * 3, (free * 255).astype(np.uint8)])]))
            v = small[t].copy(); v[free == 0] = v[free == 0] // 3; v[newl & (free > 0)] = (0, 0, 255); v[lostl & (free > 0)] = (255, 0, 0)
            cv2.imwrite(os.path.join(os.environ["MOTIONCHECK_DEBUG"], f"free_{t:03d}.jpg"), v)
    flow_tiles = tiles(flow_path) > T["flow_tile_px"]
    strict = set(m["name"] for m in spec.get("materials", [])) | set(match_keys(statics.keys(), spec.get("static_strict", [])))
    for k, m in statics.items():
        tl = [x for x in timeline[k] if x is not None]
        if not tl:
            continue
        tl_ok = [x for i, (x, rg) in enumerate(zip(timeline[k], rough))   # well-compensated, well-visible samples only
                 if x is not None and not rg and i not in rough_obj.get(k, ())]
        mm = m & (1 - m0)
        mt = tiles(mm.astype(np.float32)) > 0.5
        fa = float((flow_tiles & mt & texture).sum() / max(1, (mt & texture).sum())) if (mt & texture).sum() >= 4 else 0.0
        ch, gain = max(x[0] for x in tl), max(x[1] for x in tl)
        newl_, lost_, hot = max(x[2] for x in tl), max(x[3] for x in tl), max(x[4] for x in tl)
        mx = lambda i: max([x[i] for x in tl_ok] or [0.0])
        fa_ok = fa if not (rough and np.mean(rough) > 0.5) and acc_plx < T["cam_parallax_sum"] else 0.0
        growing = len(tl) >= 3 and tl[-1][1] > tl[0][1] + 0.03 and gain > 0.03
        region_stats[k] = dict(changed=round(ch, 3), gain=round(gain, 3), new_lines=round(newl_, 3), lost_lines=round(lost_, 3), hotspot=round(hot, 3),
                               flow_area=round(fa, 3), growing=growing,
                               strict=k in strict, area=round(float(mm.sum()) / (w * h), 3),
                               timeline=[[round(v, 3) for v in x] for x in tl])
        f = 1.0 if k in strict else T["loose"]         # objects the spec names are held to the tight thresholds
        lvl = None
        if mx(4) >= T["hot_fail"] * f or mx(1) >= T["gain_fail"] * f or mx(0) >= T["changed_fail"] * f or fa_ok >= T["flow_area_fail"] * f:
            lvl = "FAIL" if k in strict else "WARN"
        elif hot >= T["hot_fail"] * f or gain >= T["gain_fail"] * f or ch >= T["changed_fail"] * f or fa >= T["flow_area_fail"] * f:
            lvl = "WARN"                               # only where the camera move is not well compensated: rough
        elif hot >= T["hot_warn"] * f or gain >= T["gain_warn"] * f or ch >= T["changed_warn"] * f or fa >= T["flow_area_warn"] * f:
            lvl = "WARN"
        if lvl:
            why = []
            if hot >= T["hot_warn"] * f:
                why.append(f"a cluster of new strokes appears ({hot * 100:.0f}% of a 32 px patch: growth / redraw)")
            if gain >= T["gain_warn"] * f:
                why.append(f"new strokes +{gain * 100:.0f}% of its line work" + (", growing through the clip" if growing else ""))
            if ch >= T["changed_warn"] * f:
                why.append(f"{ch * 100:.0f}% of it changed against frame 0")
            if fa >= T["flow_area_warn"] * f:
                why.append(f"{fa * 100:.0f}% of it moved (flow) where it should be still")
            if lvl == "WARN" and k in strict and (any(rough) or rough_obj.get(k)):
                why.append("measured where the camera move is only roughly compensated (parallax) or the object is mostly "
                           "hidden behind the movers: check by eye")
            reasons.append((lvl, k, f"static '{k}': " + ", ".join(why)))

    # -- prints: motion against the fabric (the box's median vs the ring's), deformation inside the print (motifs moving
    # on their own, summed per pixel), and redraw (1-SSIM against frame 0 moved with the fabric) at 8 times; worst time wins
    print_stats = {}
    for p, ps in zip(prints, pstate):
        if len(ps["rel_path"]) < 2:
            continue
        drift = max(ps["rel_path"]) / ps["bh"]
        defo = ps["defo_max"] / ps["bh"]
        # the box covers a whole limb that moves (a sleeve on a moving arm) and its ring is the background, not the fabric:
        # judge the print against its own tracked motion (affine follow) instead; drift against the ring is meaningless
        limb = (not p.get("on") and ps["box_path"] > T["limb_path"] * ps["bh"]
                and ps["ring_path"] < T["limb_ring"] * ps["box_path"])
        selfA = None
        if limb:
            # the points that travel with the limb (not the floor showing inside the box), and per frame the affine that best
            # carries them from frame 0: the cloth's own motion. The print deforms if its points stray from that affine.
            raw = np.array(ps["raw"])                                   # frames x points x 2
            disp = np.linalg.norm(raw - raw[0], axis=2).max(axis=0)
            mv = disp > max(0.1 * ps["bh"], 0.3 * np.percentile(disp, 90))
            lm = np.zeros((h, w), np.uint8)                              # keep the limb's interior (its edge drags floor)
            q0 = np.clip(np.round(raw[0]), 0, [w - 1, h - 1]).astype(int)
            lm[q0[mv, 1], q0[mv, 0]] = 1
            lm = cv2.erode(cv2.morphologyEx(lm, cv2.MORPH_CLOSE, disk(3)), disk(5))
            mv &= lm[q0[:, 1], q0[:, 0]] > 0
            selfA, devs, meds = [np.eye(3)], [], []
            for t in range(1, len(raw)):
                A, _ = cv2.estimateAffine2D(raw[0][mv], raw[t][mv], method=cv2.RANSAC, ransacReprojThreshold=2.0) if mv.sum() >= 12 else (None, None)
                A = np.eye(3) if A is None else np.vstack([A, [0, 0, 1]])
                selfA.append(A)
                e = raw[t][mv] - (raw[0][mv] @ A[:2, :2].T + A[:2, 2])
                devs.append(float(np.percentile(np.linalg.norm(e, axis=1), 90)) if len(e) else 0.0)
                meds.append(float(np.linalg.norm(np.median(e, axis=0))) if len(e) else 0.0)
            drift = max(meds) / ps["bh"] if meds else 0.0
            defo = max(devs) / ps["bh"] if devs else 0.0
            ps["limb_mask"] = lm
            notes.append(f"print '{p['name']}': its box moves with a limb ({ps['box_path'] / ps['bh'] * 100:.0f}% of its height) over a "
                         f"still ring ({ps['ring_path'] / ps['bh'] * 100:.0f}%): judged against the limb's own tracked motion "
                         f"({mv.mean() * 100:.0f}% of the box), not the ring (a tighter box or an 'on' fabric key measures sliding on the cloth)")
        redraws = []
        for t in sorted(set(np.linspace(1, n - 1, 8).astype(int))):
            gt = gray[t]
            if limb:
                M3 = selfA[min(t, len(selfA) - 1)]
            else:
                acc = ps["acc_hist"][min(t, len(ps["acc_hist"]) - 1)]
                M3 = np.array([[1, 0, acc[0]], [0, 1, acc[1]], [0, 0, 1.0]])
                if hm:
                    M3 = C[t]       # the camera only: the ring's residual flow, summed over a zoom, drifts (tested)
            src = gray[0]
            if hm:
                # across a zoom, warp at FULL resolution and only then bring both down to the analysis scale: fine prints
                # (gingham) sit near the analysis pixel pitch, and resampling them there makes moire, not redraw
                z = hscale(M3, w, h)
                if not (1 / 1.6 < z < 1.6):
                    continue                      # too far from frame 0 to compare detail
                Sc = np.diag([w / W, h / H, 1.0])
                Mf = np.linalg.inv(Sc) @ M3 @ Sc
                F0 = cv2.cvtColor(full[0], cv2.COLOR_BGR2GRAY); Ft = cv2.cvtColor(full[t], cv2.COLOR_BGR2GRAY)
                F0, Ft = (F0, cv2.GaussianBlur(Ft, (0, 0), 0.5 * np.sqrt(z * z - 1) + 1e-3)) if z > 1 else \
                         (cv2.GaussianBlur(F0, (0, 0), 0.5 * np.sqrt(1 / z / z - 1) + 1e-3), Ft)
                g0 = cv2.resize(cv2.warpPerspective(F0, Mf, (W, H), borderMode=cv2.BORDER_REPLICATE), (w, h), interpolation=cv2.INTER_AREA)
                gt = cv2.resize(Ft, (w, h), interpolation=cv2.INTER_AREA)
                pb = warpN(ps["limb_mask"] if limb else ps["box"], M3) > 0
            elif limb:
                g0 = cv2.warpPerspective(src, M3, (w, h), borderMode=cv2.BORDER_REPLICATE)
                pb = warpN(ps["limb_mask"], M3) > 0
            else:
                M = np.float32(M3[:2])
                g0 = cv2.warpAffine(gray[0], M, (w, h), borderMode=cv2.BORDER_REPLICATE)
                pb = cv2.warpAffine(ps["box"], M, (w, h)) > 0
            pb &= ~(cv2.dilate(hand_masks[t], disk(4)) > 0)
            if pb.sum() > 50:
                redraws.append((float(1 - ssim_map(g0, gt)[pb].mean()), t))
                if os.environ.get("MOTIONCHECK_DEBUG"):
                    ys_, xs_ = np.nonzero(pb)
                    y0_, y1_, x0_, x1_ = ys_.min(), ys_.max() + 1, xs_.min(), xs_.max() + 1
                    v1, v2 = g0[y0_:y1_, x0_:x1_].copy(), gt[y0_:y1_, x0_:x1_].copy()
                    v1[~pb[y0_:y1_, x0_:x1_]] //= 3; v2[~pb[y0_:y1_, x0_:x1_]] //= 3
                    cv2.imwrite(os.path.join(os.environ["MOTIONCHECK_DEBUG"], f"print{len(print_stats)}_{t:03d}.png"),
                                cv2.resize(np.hstack([v1, v2]), None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST))
        redraw, rt = max(redraws) if redraws else (0.0, 0)
        print_stats[p["name"]] = dict(drift=round(drift, 3), deform=round(defo, 3), redraw=round(redraw, 3), redraw_at_s=round(rt / fps, 2),
                                      judged_against="own tracked motion (moving limb)" if limb else "fabric ring",
                                      box_path=round(ps["box_path"] / ps["bh"], 3), ring_path=round(ps["ring_path"] / ps["bh"], 3),
                                      redraw_curve=[round(r, 3) for r, _ in redraws], drift_curve=[round(v / ps["bh"], 3) for v in ps["rel_path"]])
        bad = [("FAIL" if v >= T[k + "_fail"] else "WARN") for k, v in (("print_drift", drift), ("print_deform", defo), ("print_redraw", redraw))
               if v >= T[k + "_warn"]]
        if bad:
            lvl = "FAIL" if "FAIL" in bad and not limb else "WARN"     # a limb's own motion is a rougher reference: WARN only
            reasons.append((lvl, p["name"], f"print '{p['name']}' is not fixed to the cloth: slides {drift * 100:.0f}% and deforms "
                            f"{defo * 100:.0f}% of its height against " + ("the limb's own tracked motion" if limb else "the fabric") +
                            f"; up to {redraw * 100:.0f}% redrawn (at {rt / fps:.1f}s)"))

    # -- hands
    hstats = []
    for tr in tracks:
        a = analyse_track(tr, n, W, H, small, fps, cams=C if hm else None)
        a["_tr"] = tr
        hstats.append(a)

    def trail(a):
        """follow the hand MediaPipe first found at frame a['first'] back to frame 0 along the flow (see hand_continuity)."""
        if "trail" not in a:
            pts = a["_tr"]["pts"][0] * [w / W, h / H]
            hull = np.zeros((h, w), np.uint8)
            cv2.fillConvexPoly(hull, cv2.convexHull(pts.astype(np.int32)), 1)
            tc = hand_continuity(small, gray, cv2.dilate(hull, disk(2)), a["first"], dis)
            tc["broken"] = (not tc["left_frame"]) and (tc["max_step"] > T["cont_step"] or tc["colour"] > T["cont_colour"])
            tc["camera_reveal"] = False
            if hm:      # where was this place at frame 0? mostly outside frame 0's view = the camera revealed it
                q = cv2.perspectiveTransform(np.float32([pts]), Cinv[a["first"]])[0]
                inside = ((q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= 0) & (q[:, 1] < h)).mean()
                tc["camera_reveal"] = bool(inside < 0.5)
            a["trail"] = tc
        return a["trail"]

    def trail_txt(tc):
        return f"flow trail: worst step {tc['max_step']:.0f}/255, colour shift {tc['colour']:.0f}"
    spec_hands = spec.get("hands", [])
    if spec_hands and not tracks:
        notes.append("no hand detected by MediaPipe (hand checks skipped)")
    used = set()
    for sh in spec_hands:
        cand = list(range(len(hstats)))
        if sh.get("who") and idx is not None:
            pm = np.isin(idx, [i for i, k in legend.items() if k in match_keys(legend.values(), [sh["who"]])]).astype(np.uint8)
            pm = cv2.dilate(pm, disk(0.05 * w))
            def inside(a):
                x, y = a["start_tip"]
                return pm[min(h - 1, int(y * h / H)), min(w - 1, int(x * w / W))]
            cand = [i for i in cand if inside(hstats[i])] or cand
        cand = [i for i in cand if i not in used]
        if not cand:
            if sh.get("enter") and sh.get("enter") != "in_frame":
                notes.append(f"{sh['name']}: not detected")
            continue
        i = max(cand, key=lambda i: hstats[i]["path_hand"] + (hstats[i]["last"] - hstats[i]["first"]) / n)
        used.add(i)
        a = hstats[i]
        a["name"] = sh["name"]
        enter = sh.get("enter", "in_frame")
        if enter != "in_frame" and a["first"] <= 2 and a["first_edge_dist"] > 0.02:
            reasons.append(("FAIL", sh["name"], f"{sh['name']}: is already in the frame at the cut (spec: enters from the {enter})"))
        if enter == "in_frame" and a["first"] > 3 and (hm or a["absent_at_0"] > T["popin_diff"]):   # else MediaPipe was just late
            tc = trail(a)
            if tc["camera_reveal"] or (tc["left_frame"] and hm and a["first_edge_dist"] < T["popin_edge"]):
                notes.append(f"{sh['name']}: first found at {a['first'] / fps:.2f}s where the camera move reveals it (not missing at the cut)")
            elif tc["left_frame"] or tc["broken"]:
                reasons.append(("FAIL", sh["name"], f"{sh['name']}: missing at the cut, appears at {a['first'] / fps:.2f}s (spec: in frame from "
                                "the first frame; " + ("it came in from the edge)" if tc["left_frame"] else trail_txt(tc) + ")")))
            else:   # MediaPipe misses painted hands (two hands together over an object): the flow says it was there
                notes.append(f"{sh['name']}: MediaPipe first finds it at {a['first'] / fps:.2f}s, but the optical flow follows it back "
                             f"to the first frame unbroken ({trail_txt(tc)}): a detector miss, not a missing hand")
        maxr = sh.get("max_reversals", 0 if sh.get("settle") else 1)
        if a["reversals"] > maxr:
            reasons.append(("FAIL" if a["reversals"] >= maxr + 2 else "WARN", sh["name"],
                            f"{sh['name']}: fingertip bounces ({a['reversals']} direction reversals > {T['bounce_amp'] * 100:.0f}% of hand size; allowed {maxr})"))
    for a in hstats:
        nm = a.get("name", f"hand at {a['start_tip']}")
        if a["first"] > 2 and a["first_edge_dist"] > T["popin_edge"] and (hm or a["absent_at_0"] > T["popin_diff"]):
            tc = trail(a)
            if tc["broken"] and not tc["camera_reveal"]:
                reasons.append(("FAIL", nm, f"{nm}: pops in at {a['first'] / fps:.2f}s in mid-frame ({a['first_edge_dist'] * 100:.0f}% from the "
                                f"nearest edge), not entering from an edge ({trail_txt(tc)})"))
            elif tc["left_frame"] or tc["camera_reveal"]:
                notes.append(f"{nm}: first found at {a['first'] / fps:.2f}s mid-frame, but its flow trail leads out of the frame "
                             f"({'revealed by the camera move' if tc['camera_reveal'] else 'it entered from an edge'}): not a pop-in")
            else:
                notes.append(f"{nm}: first found at {a['first'] / fps:.2f}s mid-frame, but the optical flow follows it back to the first "
                             f"frame unbroken ({trail_txt(tc)}): a detector miss, not a pop-in")
        if a["jitter"] > T["jitter_warn"]:
            reasons.append(("WARN", nm, f"{nm}: jittery fingertip (noise {a['jitter'] * 100:.1f}% of hand size)"))

    # -- judge
    vlm, calls = [], []
    if use_vlm:
        regions = {}
        for p in prints:
            b = p["box"]; pad = 6
            regions[p["name"]] = [max(0, b[0] - pad), max(0, b[1] - pad), min(100, b[2] + pad), min(100, b[3] + pad)]
        for m in spec.get("materials", []):
            if m.get("box"):
                regions[m["name"]] = m["box"]
            elif m["name"] in statics:
                ys, xs = np.nonzero(statics[m["name"]])
                if len(xs):
                    regions[m["name"]] = [xs.min() / w * 100, ys.min() / h * 100, (xs.max() + 1) / w * 100, (ys.max() + 1) / h * 100]
        out_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(clip)), "_motioncheck")
        vlm, calls = judge(spec, small, full, regions, os.path.join(out_dir, os.path.splitext(os.path.basename(clip))[0]), model, vlm_runs,
                           cams=C if hm else None)
        metric_lvl = {}
        for lvl, reg, _ in reasons:
            metric_lvl[reg] = max(metric_lvl.get(reg, 0), {"WARN": 1, "FAIL": 2}[lvl])
        for q in vlm:
            if q["verdict"] != "fail":
                continue
            lvl = "WARN"
            if q.get("soft"):
                notes.append(f"judge on the action ({q['votes']}): {q['why']}")
                continue
            if q.get("region") and metric_lvl.get(q["region"], 0) >= 1:
                lvl = "FAIL"
            reasons.append((lvl, q.get("region") or "action", f"judge ({q['votes']}) on {q['id']}: {q['why']}"))

    verdict = "FAIL" if any(r[0] == "FAIL" for r in reasons) else "WARN" if any(r[0] == "WARN" for r in reasons) else "PASS"
    res = dict(clip=os.path.relpath(clip, ROOT) if clip.startswith(ROOT) else clip, verdict=verdict,
               reasons=[f"{l}: {t}" for l, _, t in sorted(reasons, key=lambda r: r[0] != "FAIL")], notes=notes,
               start_ssim=None if start_ssim is None else round(start_ssim, 3), camera_drift_px=round(camera_moved * W / w, 1),
               statics=region_stats, prints=print_stats,
               camera=cam_info, camera_refs=cam_refs,
               hands=[{k: v for k, v in a.items() if k not in ("t", "x", "y", "_tr")} for a in hstats],
               judge=vlm, judge_calls=calls, cost_usd=round(sum((c.get("cost_usd") or 0) for c in calls), 4),
               secs=round(time.time() - t_start, 1), thresholds=T, date=time.strftime("%Y-%m-%d %H:%M"))
    out_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(clip)), "_motioncheck")
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, os.path.splitext(os.path.basename(clip))[0] + "_motioncheck")
    sheet(full, small, movers, swept, flow_max, flow_path, change_end, hstats, res, fps, base + ".jpg")
    res["sheet"] = base + ".jpg"
    with open(base + ".json", "w") as f:
        json.dump(res, f, indent=1)
    if not quiet:
        print(report(res))
    return res


# ----------------------------------------------------------------------------- sheet
def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except OSError:
        return ImageFont.load_default()


def heat(v, vmax):
    x = np.clip(v / max(vmax, 1e-6) * 255, 0, 255).astype(np.uint8)
    return cv2.applyColorMap(x, cv2.COLORMAP_INFERNO)


def sheet(full, small, movers, swept, flow_max, flow_path, change_end, hstats, res, fps, path):
    n = len(small)
    h, w = small[0].shape[:2]
    TW = 384; th = int(TW * h / w)
    idx = [0, n // 4, n // 2, (3 * n) // 4, n - 1]
    row = []
    for i in idx:
        im = cv2.resize(full[i], (TW, th), interpolation=cv2.INTER_AREA)
        m = cv2.resize(movers[i], (TW, th), interpolation=cv2.INTER_NEAREST)
        cnt, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(im, cnt, -1, (80, 220, 80), 1)
        for a in hstats:
            if a["t"][0] <= i <= a["t"][-1]:
                k = i - a["t"][0]
                cv2.circle(im, (int(a["x"][k] * TW / full[0].shape[1]), int(a["y"][k] * th / full[0].shape[0])), 4, (0, 255, 255), -1)
        cv2.putText(im, f"{i / fps:.2f}s", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
        row.append(im)
    r1 = np.hstack(row)
    # flow outside the movers (path length, analysis px), end-frame change, new strokes
    base0 = cv2.cvtColor(cv2.cvtColor(small[0], cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    fh = cv2.addWeighted(base0, 0.35, heat(flow_path, T["flow_tile_px"] * 3), 0.65, 0)
    hm_ = res.get("camera", {}).get("mode") == "homography"     # then the end comparison is drawn in the last frame's view
    ch = (cv2.cvtColor(cv2.cvtColor(small[-1], cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR) if hm_ else base0.copy()) // 2
    if change_end is not None:
        changed, newe = change_end
        cm = up(changed, h, w) > 0
        ch[cm] = (0.5 * ch[cm] + [0, 0, 180]).astype(np.uint8)
        ch[newe] = (0, 255, 255)
    sw = cv2.resize(small[-1], (w, h)).copy()
    cnt, _ = cv2.findContours(swept, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(sw, cnt, -1, (80, 220, 80), 2)
    plot = np.full((h, w, 3), 30, np.uint8)
    H, W = full[0].shape[:2]
    cols = [(0, 255, 255), (255, 160, 0), (255, 0, 255), (0, 200, 0)]
    cv2.putText(plot, "fingertip x (solid) / y (dots) vs time, in hand sizes", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (220, 220, 220), 1)
    mid = (h + 10) // 2
    for g_ in (-0.5, 0.5):                          # grid: +-0.5 hand size
        cv2.line(plot, (10, int(mid - g_ * (h - 60) / 2)), (w - 10, int(mid - g_ * (h - 60) / 2)), (70, 70, 70), 1)
    cv2.line(plot, (10, mid), (w - 10, mid), (110, 110, 110), 1)
    for j, a in enumerate(hstats):
        c = cols[j % 4]
        size = a["size_px"]
        for arr, dot in ((a["x"], False), (a["y"], True)):
            m_ = float(np.mean(arr))
            pts = [(int(t / max(1, n - 1) * (w - 20) + 10), int(mid + np.clip((v - m_) / size, -1, 1) * (h - 60) / 2)) for t, v in zip(a["t"], arr)]
            for p0, p1 in zip(pts, pts[1:]):
                if dot:
                    cv2.circle(plot, p1, 1, c, -1)
                else:
                    cv2.line(plot, p0, p1, c, 1)
        cv2.putText(plot, f"{a.get('name', 'hand')[:30]}: rev {a['reversals']} jit {a['jitter']:.3f}", (6, h - 8 - 16 * j),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, c, 1)
    panels = [fh, ch, sw, plot]
    labels = ["flow outside movers (path)", "end vs frame 0: changed (red), new strokes (yellow)" if not hm_ else "end vs its reference: changed (red), new (yellow)", "region the movers swept (green)", ""]
    for p, l in zip(panels, labels):
        cv2.putText(p, l, (6, h - 8) if l else (0, 0), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    r2 = np.hstack([cv2.resize(p, (int(r1.shape[1] / 4), int(r1.shape[1] / 4 * h / w))) for p in panels])
    r2 = cv2.resize(r2, (r1.shape[1], r2.shape[0]))
    img = Image.fromarray(cv2.cvtColor(np.vstack([r1, r2]), cv2.COLOR_BGR2RGB))
    lines = [f"{res['verdict']}  {os.path.basename(res['clip'])}   start SSIM {res['start_ssim']}  camera drift {res['camera_drift_px']}px  "
             + (f"zoom x{res['camera']['zoom_min']:.2f}-{res['camera']['zoom_max']:.2f} (homography)  " if res.get('camera', {}).get('mode') == 'homography' else "")
             + f"judge ${res['cost_usd']}"] + [r[:170] for r in res["reasons"][:12]]
    txt_h = 22 * len(lines) + 10
    canvas = Image.new("RGB", (img.width, img.height + txt_h), (15, 15, 15))
    canvas.paste(img, (0, txt_h))
    d = ImageDraw.Draw(canvas)
    colour = {"PASS": (90, 220, 90), "WARN": (255, 170, 40), "FAIL": (255, 70, 70)}
    for k, l in enumerate(lines):
        c = colour[res["verdict"]] if k == 0 else colour.get(l.split(":")[0], (220, 220, 220))
        d.text((8, 5 + 22 * k), l, font=font(17 if k == 0 else 14), fill=c)
    canvas.save(path, quality=88)


def report(res):
    out = [f"motioncheck {res['verdict']}  {res['clip']}  ({res['secs']}s, judge ${res['cost_usd']})"]
    out += ["  " + r for r in res["reasons"]] or ["  no problems found"]
    out += ["  note: " + n for n in res["notes"]]
    out.append(f"  sheet: {res['sheet']}")
    return "\n".join(out)


def find_spec(clip):
    """media/gen/specs/<tag>.motion.(json|yaml) (media/gen is not in git), else tools/kf/motionspecs/ (tracked copies), for
    media/gen/<tag>_<id>.mp4; also tries the tag without a _tN suffix."""
    b = os.path.splitext(os.path.basename(clip))[0]
    tag = re.sub(r"_[0-9a-f]{10}$", "", b)
    cands = [tag, re.sub(r"_t\d+$", "", tag)]
    for d in (os.path.join(ROOT, "media", "gen", "specs"), os.path.join(ROOT, "tools", "kf", "motionspecs"), os.path.join(ROOT, "motionspecs")):
        for c in cands:
            for ext in (".motion.json", ".motion.yaml", ".motion.yml"):
                p = os.path.join(d, c + ext)
                if os.path.exists(p):
                    return p
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("clip")
    ap.add_argument("--spec", help="per-shot motion spec (.json/.yaml); default media/gen/specs/<tag>.motion.json if present")
    ap.add_argument("--start", help="the painted start still (overrides the spec)")
    ap.add_argument("--objid", help="SET/SHOT of the 3D object map (overrides the spec)")
    ap.add_argument("--out-dir")
    ap.add_argument("--no-vlm", action="store_true", help="skip the Haiku judge (free)")
    ap.add_argument("--vlm-runs", type=int, default=3, help="judge runs, majority vote (default 3, ~2 cents in all)")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--camera", choices=["auto", "shift", "homography"], help="camera compensation (default: spec "
                    "'camera_motion', else auto: homography when the frame zooms/rotates, else the original shift)")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--root", help="project root (default: see ROOT above)")
    a = ap.parse_args()
    try:
        sp = a.spec or find_spec(a.clip)
        res = run(a.clip, load_spec(sp), start=a.start, objid_ref=a.objid, out_dir=a.out_dir, use_vlm=not a.no_vlm,
                  vlm_runs=a.vlm_runs, model=a.model, quiet=a.quiet, cam_override=a.camera)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"motioncheck ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
    sys.exit({"PASS": 0, "WARN": 3}.get(res["verdict"], 2))


if __name__ == "__main__":
    main()
