"""HALYS beat grid -> work/audio/grid.json. Segments and bar anchors are set in tools/audio/grid_cfg.json.

Why anchors: an onset-driven 8th-note tracker (the holdfire method: comb tempo -> DP -> spline; it was tried first) slips
by an 8th note on this track in the break (16th-note ticks equally strong on every 16th) and in the drum drop-out under
the riser. So the bar COUNT is pinned by hand, the TIMING is measured:
  1. bar anchors: bar-line events identified by inspection (verse booms, chorus entry, break hit, drums-in, riser peak,
     final-chorus drum hits, final hit), each refined to the strongest onset of the envelope O within +-60 ms;
  2. initial quarter grid: equal beats between consecutive anchors (4 per bar), extrapolated past the ends;
  3. soft anchors: every strong onset peak of O (> 4x its median) within +-TOL of a quarter or 8th position; weighted
     smoothing spline of time over beat index (bar anchors weight 10), outlier rejection, TOL 70 -> 50 -> 35 ms;
  4. zone per beat: anchored (a real onset within 35 ms of the beat or its 8th), interpolated, extrapolated, or
     not_meaningful (config: stretches with no audible pulse).
O = drums-stem + 0.5 (instrumental + bass-stem + mix low-band flux) onset envelopes, each median-normalised (5 ms frames).
The intro segment (harp + drone, too few onsets) uses the beat_this tracker's beats (tools/audio/beat_this_run.py).

    .venv/bin/python tools/audio/beatgrid.py
"""
import json, os
import numpy as np, scipy.signal as ss
from scipy.interpolate import UnivariateSpline

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, 'work')
E = np.load(os.path.join(W, 'audio/env.npz')); BF = np.load(os.path.join(W, 'audio/bandflux.npz'))
n = min(len(E['T']), len(BF['T'])); T = E['T'][:n]
def nrm(x): x = x[:n]; return x / (np.median(x[x > 0]) + 1e-9)
O = nrm(E['onset_drums']) + 0.5 * nrm(E['onset_instrumental']) + 0.5 * nrm(E['onset_bass']) + 0.5 * nrm(BF['low'])
PK = ss.find_peaks(O, height=4, distance=16)[0]; PT, PH = T[PK], O[PK]
CFG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'grid_cfg.json')))
BT = json.load(open(os.path.join(W, 'audio/beat_this.json')))


def refine(t, w=0.06):
    m = (T >= t - w) & (T <= t + w)
    return float(T[m][np.argmax(O[m])])


def anchored_segment(seg):
    a, b = seg['start'], seg['end']
    A = sorted((int(bar), refine(t)) for bar, t in seg['bar_anchors'])
    bar0 = A[0][0]
    # 2. initial grid over beat index i (i = 4 * (bar - bar0) + beat - 1)
    ai = np.array([4 * (bar - bar0) for bar, _ in A], float); at = np.array([t for _, t in A])
    p0 = (at[1] - at[0]) / (ai[1] - ai[0]); p1 = (at[-1] - at[-2]) / (ai[-1] - ai[-2])
    i_lo = -int(np.floor((at[0] - a) / p0)); i_hi = int(ai[-1] + np.floor((b - at[-1]) / p1))
    idx = np.arange(i_lo, i_hi + 1)
    g = np.interp(idx, ai, at)
    g[idx < ai[0]] = at[0] + (idx[idx < ai[0]] - ai[0]) * p0; g[idx > ai[-1]] = at[-1] + (idx[idx > ai[-1]] - ai[-1]) * p1
    # 3. soft anchors + spline
    for tol in (0.07, 0.05, 0.035):
        S_i, S_t, S_w = list(ai), list(at), [10.0] * len(ai)
        for t0, h in zip(PT, PH):
            if not (a <= t0 < b): continue
            j = np.searchsorted(g, t0) - 1
            if j < 0 or j + 1 >= len(g): continue
            frac = (t0 - g[j]) / (g[j + 1] - g[j]); q = round(frac * 2) / 2
            if abs(t0 - (g[j] + q * (g[j + 1] - g[j]))) < tol:
                S_i.append(idx[j] + q); S_t.append(t0); S_w.append((1.0 if q in (0, 1) else 0.5) * np.sqrt(min(h, 40) / 40))
        S_i, S_t, S_w = map(np.array, (S_i, S_t, S_w))
        o = np.lexsort((-S_w, S_i)); S_i, S_t, S_w = S_i[o], S_t[o], S_w[o]
        u = np.r_[True, np.diff(S_i) > 1e-9]; S_i, S_t, S_w = S_i[u], S_t[u], S_w[u]
        m = np.ones(len(S_i), bool)
        for _ in range(4):
            sp = UnivariateSpline(S_i[m], S_t[m], w=S_w[m], k=3, s=float((S_w[m] ** 2).sum()) * 0.008 ** 2)
            r = S_t - sp(S_i); m = np.abs(r) < 0.03
        lo_i, hi_i = S_i[m].min(), S_i[m].max()
        g = sp(idx)
        g[idx < lo_i] = sp(lo_i) + (idx[idx < lo_i] - lo_i) * p0; g[idx > hi_i] = sp(hi_i) + (idx[idx > hi_i] - hi_i) * p1
    soft = S_i[m]                                   # bar anchors and soft anchors
    keep = (g >= a - 1e-3) & (g < b); g, idx = g[keep], idx[keep]
    t_lo, t_hi = sp(lo_i), sp(hi_i)
    zones = []
    for i, t in zip(idx, g):
        if t < t_lo - 0.05 or t > t_hi + 0.05: zones.append('extrapolated')
        elif np.any(np.abs(soft - i) < 1e-6) or np.any(np.abs(soft - (i + 0.5)) < 1e-6): zones.append('anchored')
        else: zones.append('interpolated')
    beats = [dict(t=round(float(t), 4), bar=int(bar0 + i // 4), beat=int(i % 4 + 1), zone=z) for i, t, z in zip(idx, g, zones)]
    info = dict(method='bar anchors + onset-anchored smoothing spline', bar_anchors=[[bar, round(t, 3)] for bar, t in A],
                bar_anchor_fit_err_ms=[int(round((float(sp(4 * (bar - bar0))) - t) * 1000)) for bar, t in A],
                n_soft_anchors=int((S_w[m] < 10).sum()), soft_anchor_resid_rms_ms=round(float(r[m & (S_w < 10)].std() * 1000), 1),
                soft_anchor_resid_p95_ms=round(float(np.percentile(np.abs(r[m & (S_w < 10)]), 95) * 1000), 1))
    return beats, info


def beat_this_segment(seg):
    bt = np.array([x for x in BT['beats'] if seg['start'] <= x < seg['end']])
    per = np.median(np.diff(bt)); q = [bt[0]]
    for x in bt[1:]:
        if x - q[-1] > 0.6 * per: q.append(x)                   # drop spurious beats (< 0.6 x median period)
    q = np.array(q); d0 = int(np.argmin(np.abs(q - seg['first_downbeat'])))
    beats = []
    for k, t in enumerate(q):
        rel = k - d0
        on = np.abs(PT - t).min() < 0.035 if len(PT) else False
        beats.append(dict(t=round(float(t), 4), bar=int(seg['first_bar'] + rel // 4), beat=int(rel % 4 + 1),
                          zone='anchored' if on else 'interpolated'))
    return beats, dict(method='beat_this (CPJKU, final0) beats; spurious beats dropped')


out = dict(segments=[], beats=[])
for seg in CFG['segments']:
    beats, info = beat_this_segment(seg) if seg.get('method') == 'beat_this' else anchored_segment(seg)
    for bt in beats:
        bt['segment'] = seg['name']
        for nm in seg.get('not_meaningful', []):
            if nm[0] <= bt['t'] < nm[1]: bt['zone'] = 'not_meaningful'
    q = np.array([x['t'] for x in beats])
    info = dict(name=seg['name'], start=seg['start'], end=seg['end'], note=seg.get('note', ''),
                first_bar=beats[0]['bar'], last_bar=beats[-1]['bar'], mean_bpm=round(float(60 * (len(q) - 1) / (q[-1] - q[0])), 2), **info)
    out['segments'].append(info); out['beats'] += beats
    print({k: v for k, v in info.items() if k != 'note'})
json.dump(out, open(os.path.join(W, 'audio/grid.json'), 'w'), indent=0)
B = out['beats']
for i, x in enumerate(B):
    if x['beat'] == 1:
        nb = next((y for y in B[i + 1:] if y['beat'] == 1), None)
        bpm = 240 / (nb['t'] - x['t']) if nb and nb['segment'] == x['segment'] else float('nan')
        print(f"{x['segment']:6s} bar {x['bar']:3d} {x['t']:8.3f}  bpm {bpm:6.2f} {x['zone']}")
