#!/usr/bin/env python3
"""contourfit: measure (and fix) how well a painting sits on its 3D guide's contour lines, per region.

Why (round 19, 2026-11-29, Jade on a man's hands: "the paint and guide are misaligned, leading to his finger having
weird forks/splits"): the H18 guides projected an OLD painting (V1b_r11_c05_L1_best.png) onto his right hand mesh, but the
painter of that layer had drifted from its guide (painted fingers wider/longer, finger gaps crossing the mesh fingers).
Projection pastes whatever colour the painting has at each mesh pixel, so the guide showed a painted finger gap running
down the middle of a mesh finger and painted fingertips cut off by the mesh silhouette: forked / doubled fingertips, which
the next painter copied. Nothing measured the fit before projecting, and the review overlays were eyeballed.

This tool is that measurement. Chamfer distance from the guide's contour lines (inside a region) to the painting's edges,
at the identity and over a grid of shift + scale; a region fits when the identity residual is small AND no shift/scale
does much better.

  contourfit.py check PAINT CONTOUR [--sidecar S.json --hands man.L,man.R | --roi x0,y0,x1,y1] [--out ov.jpg] [--json r.json]
  contourfit.py align PAINT CONTOUR OUT [same region args]      write PAINT warped by the best fit (uniform scale + shift)
  contourfit.py gate  PAINT CONTOUR [region args]               exit 1 unless every region PASSES (use before projecting a
                                                                painting onto a mesh, and before compositing a take)
Coordinates are in 1920x1080 units (sidecar `hands.<fig>.<side>.px`); any image size is resampled to that.
Thresholds (1080p px): PASS if identity residual <= --max (default 4.0) and the best shift/scale gains < --gain (1.5).
"""
import argparse, json, sys
import numpy as np
import cv2

W, H = 1920, 1080


def load(paint, contour):
    p = cv2.imread(paint, cv2.IMREAD_COLOR)
    p = cv2.resize(p, (W, H), interpolation=cv2.INTER_AREA)
    c = cv2.imread(contour, cv2.IMREAD_UNCHANGED)
    if c.ndim == 3 and c.shape[2] == 4:   # contour PNGs: black lines, white ground (alpha 255)
        c = cv2.cvtColor(c[:, :, :3], cv2.COLOR_BGR2GRAY)
    elif c.ndim == 3:
        c = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY)
    c = cv2.resize(c, (W, H), interpolation=cv2.INTER_AREA)
    return p, c < 140


def paint_edges(p):
    g = cv2.cvtColor(p, cv2.COLOR_BGR2GRAY)
    g = cv2.bilateralFilter(g, 9, 40, 7)            # keep outlines, drop paper grain / wash texture
    e = cv2.Canny(cv2.GaussianBlur(g, (5, 5), 1.4), 30, 80)
    return e > 0


def regions(a):
    if a.roi:
        return {'roi': [int(v) for v in a.roi.split(',')]}
    if not a.sidecar:
        return {'frame': [0, 0, W, H]}
    sc = json.load(open(a.sidecar)); out = {}
    for k in (a.hands.split(',') if a.hands else [k for k, v in sc['hands'].items() if v.get('visible')]):
        x, y = sc['hands'][k]['px']; r = a.pad
        out[k] = [max(0, int(x - r)), max(0, int(y - r)), min(W, int(x + r)), min(H, int(y + r))]
    return out


def fit(lines, dt, box, search, scales, trunc=25.0):
    x0, y0, x1, y1 = box
    ys, xs = np.nonzero(lines[y0:y1, x0:x1]); xs = xs + x0; ys = ys + y0
    if len(xs) < 50:
        return None
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def score(s, dx, dy):
        qx = np.clip(np.round(cx + s * (xs - cx) + dx).astype(int), 0, W - 1)
        qy = np.clip(np.round(cy + s * (ys - cy) + dy).astype(int), 0, H - 1)
        return float(np.mean(np.minimum(dt[qy, qx], trunc)))
    ident = score(1.0, 0, 0); best = (ident, 1.0, 0, 0)
    for s in scales:                                   # coarse grid, then refine round the best
        for dx in range(-search, search + 1, 6):
            for dy in range(-search, search + 1, 6):
                v = score(s, dx, dy)
                if v < best[0]: best = (v, s, dx, dy)
    _, s0, dx0, dy0 = best
    for s in np.arange(s0 - 0.01, s0 + 0.0101, 0.005):
        for dx in range(dx0 - 6, dx0 + 7, 2):
            for dy in range(dy0 - 6, dy0 + 7, 2):
                v = score(s, dx, dy)
                if v < best[0]: best = (v, float(s), dx, dy)
    return {'box': box, 'n_line_px': int(len(xs)), 'identity_px': round(ident, 2), 'best_px': round(best[0], 2),
            'best_scale': round(best[1], 3), 'best_shift': [best[2], best[3]], 'gain_px': round(ident - best[0], 2)}


def overlay(p, lines, box=None):
    o = p.copy(); o[lines] = (0.25 * o[lines] + 0.75 * np.array([0, 0, 255])).astype('uint8')
    return o if box is None else o[box[1]:box[3], box[0]:box[2]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['check', 'align', 'gate']); ap.add_argument('paint'); ap.add_argument('contour')
    ap.add_argument('outimg', nargs='?')
    ap.add_argument('--sidecar'); ap.add_argument('--hands'); ap.add_argument('--roi'); ap.add_argument('--pad', type=int, default=230)
    ap.add_argument('--search', type=int, default=90); ap.add_argument('--max', type=float, default=4.0); ap.add_argument('--gain', type=float, default=1.5)
    ap.add_argument('--out'); ap.add_argument('--json')
    a = ap.parse_args()
    p, lines = load(a.paint, a.contour)
    dt = cv2.distanceTransform((~paint_edges(p)).astype(np.uint8), cv2.DIST_L2, 5)
    scales = [0.92, 0.95, 0.98, 1.0, 1.02, 1.05, 1.08]
    res = {}
    for k, box in regions(a).items():
        r = fit(lines, dt, box, a.search, scales)
        if r is None: continue
        r['verdict'] = 'PASS' if r['identity_px'] <= a.max and r['gain_px'] < a.gain else 'FAIL'
        res[k] = r
    out = {'paint': a.paint, 'contour': a.contour, 'max_px': a.max, 'gain_px': a.gain, 'regions': res,
           'verdict': 'PASS' if res and all(r['verdict'] == 'PASS' for r in res.values()) else 'FAIL'}
    print(json.dumps(out, indent=1))
    if a.json: json.dump(out, open(a.json, 'w'), indent=1)
    if a.out:
        tiles = [overlay(p, lines, r['box']) for r in res.values()]
        h = max(t.shape[0] for t in tiles); tiles = [cv2.copyMakeBorder(t, 0, h - t.shape[0], 0, 8, cv2.BORDER_CONSTANT, value=(255, 255, 255)) for t in tiles]
        cv2.imwrite(a.out, np.hstack(tiles), [cv2.IMWRITE_JPEG_QUALITY, 90])
    if a.cmd == 'align':
        if len(res) != 1: sys.exit('align: give exactly one region')
        r = next(iter(res.values())); s = r['best_scale']; dx, dy = r['best_shift']; x0, y0, x1, y1 = r['box']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # guide point g sits at painting point cx + s (g - cx) + dx: the aligned painting A(g) = P(that point)
        full = cv2.imread(a.paint); sx, sy = full.shape[1] / W, full.shape[0] / H
        M = np.array([[s, 0, sx * (cx - s * cx + dx)], [0, s, sy * (cy - s * cy + dy)]], dtype=np.float64)
        A = cv2.warpAffine(full, M, (full.shape[1], full.shape[0]), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
        cv2.imwrite(a.outimg, A, [cv2.IMWRITE_JPEG_QUALITY, 95])
    if a.cmd == 'gate' and out['verdict'] != 'PASS':
        sys.exit(1)


if __name__ == '__main__':
    main()
