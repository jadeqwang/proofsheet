#!/usr/bin/env python3
"""regcomp: composite a region of one painting onto another ONLY after registering them (round 19, 2026-11-29).

Every "paste the new hands over the approved pixels" step so far either cropped by eye or did a small shift search; when a
take had drifted (H18_hold_t1 ~100 px, gpt-image-2 painting at 0.95 scale) the pasted part sat beside the base's own
outline and the seam drew a second finger edge: the doubled / forked tips. This tool:
  1. registers SRC to BASE with an ECC affine fit (cv2.findTransformECC, grey, blurred) computed OUTSIDE the paste mask
     (the part that should be identical), coarse-to-fine;
  2. warps SRC into BASE's frame and reports the residual (edge chamfer outside the mask, 1080p px, before / after);
  3. refuses (exit 1) when the fit is poor (residual after > --max-res, or the warp scales by more than --max-scale), or when
     the two paintings disagree inside the feather band (seam_px > --max-seam: something moved across the mask edge);
  4. pastes the warped SRC into BASE through a feathered mask.
  regcomp.py BASE SRC MASK OUT [--feather 25] [--max-res 6.5] [--max-scale 0.08] [--json report.json]
MASK: white = take SRC there (any size; resampled to BASE). Also: `--box x0,y0,x1,y1` (1920x1080 units) instead of a file
(write `-` for MASK).
"""
import argparse, json, sys
import numpy as np
import cv2


def grey(im, w):
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    s = w / g.shape[1]
    return cv2.GaussianBlur(cv2.resize(g, (w, int(round(g.shape[0] * s))), interpolation=cv2.INTER_AREA), (0, 0), 2.0), s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('base'); ap.add_argument('src'); ap.add_argument('mask'); ap.add_argument('out')
    ap.add_argument('--box'); ap.add_argument('--feather', type=int, default=25)
    ap.add_argument('--max-res', type=float, default=6.5); ap.add_argument('--max-scale', type=float, default=0.08)
    ap.add_argument('--max-seam', type=float, default=6.5); ap.add_argument('--json')
    a = ap.parse_args()
    B = cv2.imread(a.base); S = cv2.imread(a.src)
    h, w = B.shape[:2]
    S = cv2.resize(S, (w, h), interpolation=cv2.INTER_AREA) if S.shape[:2] != (h, w) else S
    if a.box:
        x0, y0, x1, y1 = [int(v) for v in a.box.split(',')]; k = w / 1920
        M = np.zeros((h, w), np.uint8); M[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)] = 255
    else:
        M = cv2.resize(cv2.imread(a.mask, cv2.IMREAD_GRAYSCALE), (w, h), interpolation=cv2.INTER_NEAREST)
    keep = (M < 128).astype(np.uint8)   # register on what should be the same in both
    warp = np.eye(2, 3, dtype=np.float32)
    for W in (480, 960, 1920):   # coarse to fine; translation carried up the pyramid
        gb, s = grey(B, W); gs, _ = grey(S, W)
        km = cv2.resize(keep, (gb.shape[1], gb.shape[0]), interpolation=cv2.INTER_NEAREST)
        wl = warp.copy(); wl[:, 2] *= s
        try:
            _, wl = cv2.findTransformECC(gb, gs, wl, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), km, 5)
        except cv2.error as e:
            sys.exit(f'regcomp: ECC did not converge at {W}px ({e}); not compositing')
        warp = wl.copy(); warp[:, 2] /= s
    Sw = cv2.warpAffine(S, warp, (w, h), flags=cv2.INTER_LANCZOS4 + cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    # residual = edge chamfer outside the mask (1080p px): mean distance from the base's drawn edges to the nearest edge of the
    # (warped) source, truncated at 20. Two takes of one frame differ in paper grain and wash, so a pixel difference cannot tell
    # "repainted" from "shifted"; the ink lines can (an edit of the same painting ~3 px, an independent take of the same guide ~5 px, a drifted take 8+; FAIL above 6.5).
    def edges(im):
        g = cv2.cvtColor(cv2.resize(im, (1920, 1080), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        return cv2.Canny(cv2.GaussianBlur(cv2.bilateralFilter(g, 9, 40, 7), (5, 5), 1.4), 30, 80) > 0
    kb = cv2.resize(keep, (1920, 1080), interpolation=cv2.INTER_NEAREST).astype(bool)
    eb = edges(B) & kb
    def cham(X):
        dt = cv2.distanceTransform((~edges(X)).astype(np.uint8), cv2.DIST_L2, 5)
        return float(np.mean(np.minimum(dt[eb], 20.0)))
    res0, res1 = cham(S), cham(Sw)
    # seam check: inside the feather band both paintings show through; if they disagree there (something that moved, e.g. a
    # watch cut by the mask edge) the blend draws it twice (round 19: a doubled watch). Grow the mask until the band is quiet.
    m1 = cv2.resize(M, (1920, 1080), interpolation=cv2.INTER_NEAREST); r = max(4, int(a.feather * 1080 / h * 2))
    band = (cv2.dilate(m1, np.ones((r, r), np.uint8)) > 0) & ~(cv2.erode(m1, np.ones((r, r), np.uint8)) > 0)
    eb2 = edges(B) & band
    dts = cv2.distanceTransform((~edges(Sw)).astype(np.uint8), cv2.DIST_L2, 5)
    seam = float(np.mean(np.minimum(dts[eb2], 20.0))) if eb2.any() else 0.0
    sc = float(np.sqrt(abs(np.linalg.det(warp[:, :2]))))
    rep = {'base': a.base, 'src': a.src, 'warp': warp.round(5).tolist(), 'scale': round(sc, 4), 'shift_px_1080': [round(float(warp[0, 2]) * 1080 / h, 1), round(float(warp[1, 2]) * 1080 / h, 1)],
           'residual_before': round(res0, 2), 'residual_after': round(res1, 2), 'seam_px': round(seam, 2)}
    ok = res1 <= a.max_res and abs(sc - 1) <= a.max_scale and seam <= a.max_seam
    rep['verdict'] = 'PASS' if ok else 'FAIL'
    print(json.dumps(rep, indent=1))
    if a.json: json.dump(rep, open(a.json, 'w'), indent=1)
    if not ok:
        sys.exit('regcomp: registration too poor to composite (see residual / scale); repaint instead')
    f = cv2.GaussianBlur(M.astype(np.float32) / 255.0, (0, 0), a.feather)[..., None] if a.feather else (M[..., None] / 255.0)
    out = (Sw.astype(np.float32) * f + B.astype(np.float32) * (1 - f)).clip(0, 255).astype(np.uint8)
    cv2.imwrite(a.out, out, [cv2.IMWRITE_JPEG_QUALITY, 95])


if __name__ == '__main__':
    main()
