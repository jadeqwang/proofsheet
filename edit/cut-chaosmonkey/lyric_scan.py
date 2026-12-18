"""Legibility scan of the English lyric layer: for every shown line and every frame it is visible, the contrast between
the painted glyph pixels and the picture right around them (a ring 2..0.22 em outside the glyphs), measured on a lyrics-on cut.
    python tools/cut/lyric_scan.py --cut media/cut/preview_v5.mp4 [--out work/cut/preview_v6/lyric_scan_v5.json]
Honours LYRICS_VERSION like the layer (v5 default). Contrast = WCAG ratio (L1+.05)/(L2+.05) on linear luminance, median over
the glyph and ring pixels, per frame; a line's score is the median over its frames, 'low' the 10th percentile frame.
Also 'poor' (share of glyph pixels with local contrast < 3:1 against the ground around them, median / 90th percentile over frames) and 'ring_std' (busyness of the ground under the line, 0..1 luma)."""
import argparse, json, sys
from pathlib import Path
import numpy as np, cv2, av
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lyrics as LY
ROOT = Path(__file__).resolve().parents[2]


def lin(a):
    a = a.astype(np.float32) / 255.0
    a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return a @ np.float32([0.2126, 0.7152, 0.0722])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cut', default='media/cut/preview_v5.mp4')
    ap.add_argument('--out')
    A = ap.parse_args()
    W, H = 960, 540
    shots = json.load(open(ROOT / 'docs/shots.json'))['shots']
    layer = LY.LyricLayer(shots, W, H)
    # frame -> list of (line, setting, unit) visible
    vis = {}
    for sh in shots:
        plan = layer.plan(sh)
        if not plan:
            continue
        for l, s, a, b, u in plan['items']:
            for f in range(a, b):
                vis.setdefault(f, []).append((l, s, u['id']))
    res = {}
    with av.open(str(ROOT / A.cut)) as c:
        for f, fr in enumerate(c.decode(video=0)):
            if f not in vis:
                continue
            rgb = fr.to_ndarray(format='rgb24')
            L = lin(rgb)
            for l, s, uid in vis[f]:
                a = s.alpha(f)
                if a.max() < 0.5:
                    continue
                x0, y0 = s.x0, s.y0
                fx0, fy0, fx1, fy1 = max(0, x0), max(0, y0), min(W, x0 + s.bw), min(H, y0 + s.bh)
                sl = (slice(fy0 - y0, fy1 - y0), slice(fx0 - x0, fx1 - x0))
                a = a[sl]; reg = L[fy0:fy1, fx0:fx1]
                g = a > 0.7
                if g.sum() < 20:
                    continue
                k = max(2, int(round(s.px * 0.22)))
                big = cv2.dilate(g.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))) > 0
                small = cv2.dilate(g.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
                ring = big & ~small
                if ring.sum() < 20:
                    continue
                lg, lr = float(np.median(reg[g])), float(np.median(reg[ring]))
                ratio = (max(lg, lr) + .05) / (min(lg, lr) + .05)
                ys = reg[ring]
                rf = ring.astype(np.float32); sg = max(2.0, s.px * 0.5)     # local ground under each glyph pixel
                bgl = cv2.GaussianBlur(reg * rf, (0, 0), sg) / np.maximum(cv2.GaussianBlur(rf, (0, 0), sg), 1e-4)
                pr = (np.maximum(reg, bgl) + .05) / (np.minimum(reg, bgl) + .05)
                poor = float(np.mean(pr[g] < 3.0))
                res.setdefault(l.idx, {'text': l.text, 'unit': set(), 'r': [], 's': []})
                res[l.idx]['unit'].add(uid); res[l.idx]['r'].append(ratio); res[l.idx].setdefault('f', []).append(f); res[l.idx]['s'].append(float(np.std(ys ** (1 / 2.2)))); res[l.idx].setdefault('p', []).append(poor)
    out = {}
    for i, v in sorted(res.items()):
        r = np.array(v['r'])
        out[i] = dict(text=v['text'], units=sorted(v['unit']), frames=len(r), median=round(float(np.median(r)), 2),
                      low=round(float(np.percentile(r, 10)), 2), worst_frame=v['f'][int(np.argmin(r))], mid_frame=v['f'][len(r) // 2], ring_std=round(float(np.median(v['s'])), 3), poor=round(float(np.median(v['p'])), 3), poor90=round(float(np.percentile(v['p'], 90)), 3))
    if A.out:
        Path(ROOT / A.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for i, v in sorted(out.items(), key=lambda kv: -kv[1]['poor']):
        print(f"{i:3d} poor {v['poor']:.2f}/{v['poor90']:.2f} {v['median']:5.2f} low {v['low']:5.2f} std {v['ring_std']:.3f} {','.join(v['units']):10s} {v['text'][:50]}")


main()
