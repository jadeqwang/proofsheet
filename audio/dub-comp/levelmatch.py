"""level_match: a reference-guided gain ride on the comped take audio, so its loudness contour follows the reference lead's.

decisions:  "level_match": {"strength": 0.5, "max_db": 6, "smooth_ms": 150, "units": "all" | [...], "skip": [...], "per_unit": {"L03": {"strength": 0.25}, "L20": false},
                            "mode": "word" | "line", "line_weight": 1.0, "shape_strength": 0.5, "min_shape_ms": 500, "trim_automation": true}

How: for every word the take sings, her level (200 Hz-6 kHz band RMS over the voiced frames of HER aligned word) is compared with
the reference's level for the SAME word (voiced frames of the reference's aligned word) - each relative to its own line's mean, so
the wet, compressed stem's absolute level never enters. A line term does the same one level up (line mean relative to the mean of
all matched lines). gain(word) = strength x clip(word term + line_weight x line term, +-max_db). The gain curve is interpolated
between word centres and smoothed. Inside long held words the reference's swell/decay is followed after time-normalising the
note, at shape_strength. Boosts apply only inside her aligned words (so breaths, gaps and the noise floor are never raised);
cuts hold across gaps. mode "line": only the line term - each line sits where the reference's did, her dynamics inside the line are untouched. The energy-weighted mean gain is removed, so overall loudness stays put. Reference units and extra_regions are untouched. Order in comp: tune -> level_match -> automation.
"""
import numpy as np
from common import SR, HOP_S

DEF = dict(strength=0.5, max_db=6.0, smooth_ms=150, units='all', skip=[], line_weight=1.0, shape_strength=0.5, min_shape_ms=500, trim_automation=True)


def band_env(y):
    """200 Hz-6 kHz band RMS in dB, 50 ms window, 10 ms hop."""
    from scipy.signal import butter, sosfilt
    z = sosfilt(butter(4, [200, 6000], btype='band', fs=SR, output='sos'), y.astype(np.float64)) ** 2
    h = int(HOP_S * SR); c = np.concatenate([[0], np.cumsum(z)]); n = len(z) // h
    i = np.arange(n) * h; a = np.clip(i - 2 * h, 0, len(z)); b = np.clip(i + 3 * h, 0, len(z))
    return 10 * np.log10((c[b] - c[a]) / np.maximum(b - a, 1) + 1e-12)


def _pm(x, w=None):
    x = np.asarray(x, float); w = np.ones(len(x)) if w is None else np.asarray(w, float)
    return float(10 * np.log10(np.sum(w * 10 ** (x / 10)) / np.sum(w) + 1e-12))


def build(cx, units, BAND, F0, P, nf):
    """-> (gain curve in dB per 10 ms song frame, report). cx: automation.Ctx (per-word sources and times)."""
    fa_ref = cx.fa['REF']; rows = []; anchors = []; PU = P.get('per_unit', {})

    def fr(key, t0, t1, shift):
        i = np.arange(int(round((t0 - shift) / HOP_S)), int(round((t1 - shift) / HOP_S))); i = i[(i >= 0) & (i < min(len(BAND[key]), len(F0[key])))]
        return i, ~np.isnan(F0[key][i])

    for u in units:
        uid = u['id']; P_ = cx.pieces.get(uid, [])
        if not any(p['kind'] == 'take' for p in P_) or not (P['units'] == 'all' or uid in P['units']) or uid in P['skip'] or u.get('whisper') or PU.get(uid) is False:
            if any(p['kind'] == 'take' for p in P_):   # bypassed line: pin the curve to 0 dB across it
                anchors += [(u['start'] - 0.25, 0.0), (max(P_[-1].get('hold_end', u['end']), u['end']) + 0.15, 0.0)]
            continue                                  # whispered units: no level matching (no voiced frames to compare)
        if u['words']:
            W = cx.words(uid); R = fa_ref.get(uid) or []
            spans = [(k, w[0], w[1], w[2], (R[k]['s'], R[k]['e']) if k < len(R) and R[k]['s'] is not None else None) for k, w in enumerate(W)]
        else:
            p = P_[-1]; spans = [(0, '(vocalise)', u['start'] - 0.1, max(p.get('hold_end', u['end']), u['end']), (u['start'] - 0.1, u['end'] + 0.3))]
        for k, w, hs, he, rs in spans:
            p = next((q for q in P_ if q['k0'] <= k <= q['k1']), P_[-1])
            if p['kind'] != 'take' or rs is None:
                continue
            ih, vh = fr(p['key'], hs, he, p['shift']); ir, vr = fr('REF', rs[0], rs[1], 0.0)
            if vh.sum() < 4 or vr.sum() < 4:
                continue
            th = (ih[vh] * HOP_S + p['shift'])
            rows.append(dict(unit=uid, k=k, word=w, piece=p['unit'], take=p['key'], t=round(float(th.mean()), 2), h0=float(th[0]), h1=float(th[-1]) + HOP_S, ws=float(hs), we=float(he),
                             Lh=_pm(BAND[p['key']][ih[vh]]) + p['gain'], Lr=_pm(BAND['REF'][ir[vr]]), n=int(min(vh.sum(), vr.sum())),
                             _h=(BAND[p['key']][ih[vh]] + p['gain']), _r=BAND['REF'][ir[vr]]))
    if not rows:
        return np.zeros(nf), dict(words=[], units={})
    by = {}
    for r in rows:
        by.setdefault(r['unit'], []).append(r)
    M = {uid: (_pm([r['Lh'] for r in rs], [r['n'] for r in rs]), _pm([r['Lr'] for r in rs], [r['n'] for r in rs]), sum(r['n'] for r in rs)) for uid, rs in by.items()}
    wsum = sum(m[2] for m in M.values()); Gh = sum(m[0] * m[2] for m in M.values()) / wsum; Gr = sum(m[1] * m[2] for m in M.values()) / wsum
    for r in rows:
        mh, mr, _ = M[r['unit']]
        r['rel_h'] = r['Lh'] - mh; r['rel_r'] = r['Lr'] - mr; r['line'] = (mr - Gr) - (mh - Gh)
        r['raw'] = (0.0 if P.get('mode', 'word') == 'line' else (r['rel_r'] - r['rel_h'])) + P['line_weight'] * r['line']
        r['capped'] = bool(abs(r['raw']) > P['max_db'])
        r['strength'] = float((PU.get(r['unit']) or {}).get('strength', P['strength']))
        r['gain'] = r['strength'] * float(np.clip(r['raw'], -P['max_db'], P['max_db']))
    # contour, not absolute level: remove the energy-weighted mean gain so the overall loudness of the vocal stays put
    pw = np.array([r['n'] * 10 ** (r['Lh'] / 10) for r in rows]); g0 = np.array([r['gain'] for r in rows])
    for _ in range(3):
        off = 10 * np.log10(np.sum(pw * 10 ** (g0 / 10)) / np.sum(pw)); g0 = g0 - off
    for r, g in zip(rows, g0):
        r['gain'] = float(g)
    rows.sort(key=lambda r: r['t'])
    t = np.arange(nf) * HOP_S
    pts = sorted([(r['t'], r['gain']) for r in rows] + anchors)
    curve = np.interp(t, [p[0] for p in pts], [p[1] for p in pts], left=0.0, right=0.0)
    for r in rows:                                    # within long held words: follow the reference's shape (time-normalised)
        if P.get('mode', 'word') != 'line' and (r['h1'] - r['h0']) * 1000 >= P['min_shape_ms'] and len(r['_r']) >= 30 and P['shape_strength'] > 0:
            sm = lambda v: np.convolve(v, np.ones(9) / 9, mode='same')
            a, b = int(r['h0'] / HOP_S), min(nf, int(r['h1'] / HOP_S)); p = np.linspace(0, 1, max(b - a, 2))
            hs_ = np.interp(p, np.linspace(0, 1, len(r['_h'])), sm(r['_h']) - _pm(r['_h'])); rs_ = np.interp(p, np.linspace(0, 1, len(r['_r'])), sm(r['_r']) - _pm(r['_r']))
            d = np.clip(rs_ - hs_, -P['max_db'] / 2, P['max_db'] / 2) * r['strength'] * P['shape_strength']
            d *= np.hanning(len(d) + 2)[1:-1] ** 0.5; d -= d.mean()            # no net change of the word's level, soft at the edges
            curve[a:a + len(d)] += d[:max(0, min(len(d), nf - a))]; r['shape_range_db'] = round(float(d.max() - d.min()), 1)
    w = max(3, int(P['smooth_ms'] / 1000 / HOP_S) | 1); kk = np.hanning(w + 2)[1:-1]; kk /= kk.sum(); curve = np.convolve(curve, kk, mode='same')
    curve = np.clip(curve, -P['max_db'], P['max_db'])
    inword = np.zeros(nf)
    for r in rows:
        inword[max(0, int((r['ws'] - 0.02) / HOP_S)):int((r['we'] + 0.02) / HOP_S)] = 1
    k5 = np.hanning(7); k5 /= k5.sum(); inword = np.convolve(inword, k5, mode='same')
    curve = np.maximum(curve, 0) * inword + np.minimum(curve, 0)
    rep_u = {}
    for r in rows:
        a, b = int(r['h0'] / HOP_S), max(int(r['h0'] / HOP_S) + 1, int(r['h1'] / HOP_S)); r['applied'] = round(float(curve[a:b].mean()), 2)
    for uid, rs in by.items():
        if len(rs) >= 3:
            h = np.array([r['rel_h'] for r in rs]); rf = np.array([r['rel_r'] for r in rs]); ap = np.array([r['applied'] for r in rs]); wn = np.array([r['n'] for r in rs], float)
            h2 = h + ap - np.sum(ap * wn) / wn.sum()
            rep_u[uid] = dict(n_words=len(rs), corr_before=round(float(np.corrcoef(h, rf)[0, 1]), 2), corr_after=round(float(np.corrcoef(h2, rf)[0, 1]), 2),
                              rms_diff_before=round(float(np.sqrt(np.mean((h - rf) ** 2))), 2), rms_diff_after=round(float(np.sqrt(np.mean((h2 - rf) ** 2))), 2),
                              line_term_db=round(rs[0]['line'], 1), mean_applied_db=round(float(np.sum(ap * wn) / wn.sum()), 2))
        else:
            rep_u[uid] = dict(n_words=len(rs), line_term_db=round(rs[0]['line'], 1), mean_applied_db=round(float(np.mean([r['applied'] for r in rs])), 2))
    words = [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items() if not k.startswith('_') and k not in ('h0', 'h1', 'ws', 'we', 'k', 'n')} for r in rows]
    lines = np.array([[M[u][0] - Gh, M[u][1] - Gr, rep_u[u]['mean_applied_db']] for u in M])
    rep = dict(params={k: v for k, v in P.items()}, words=words, units=rep_u,
               line_contour=dict(rms_diff_before=round(float(np.sqrt(np.mean((lines[:, 0] - lines[:, 1]) ** 2))), 2),
                                 rms_diff_after=round(float(np.sqrt(np.mean((lines[:, 0] + lines[:, 2] - lines[:, 1]) ** 2))), 2),
                                 corr_before=round(float(np.corrcoef(lines[:, 0], lines[:, 1])[0, 1]), 2), corr_after=round(float(np.corrcoef(lines[:, 0] + lines[:, 2], lines[:, 1])[0, 1]), 2)))
    return curve, rep


def trim_automation(auto, curve):
    """rides vs the level_match curve: drop rides it already covers, reduce partly covered ones. -> (rides to apply, table)."""
    out = []; tab = []
    for r in auto:
        if r.get('t0') is None or 'breath' in r or r.get('target') == 'reference' or r.get('skip'):
            out.append(r); continue
        a, b = int(r['t0'] / HOP_S), max(int(r['t0'] / HOP_S) + 1, int(r['t1'] / HOP_S)); lm = float(curve[a:b].mean()); ride = float(r['db'])
        row = dict(unit=r.get('unit'), words=r.get('words'), t0=r['t0'], t1=r['t1'], ride_db=ride, level_match_db=round(lm, 1))
        if lm * ride > 0 and abs(lm) >= abs(ride):
            row.update(action='dropped', why='level_match already moves it at least as far', new_db=0.0)
        elif lm * ride > 0 and abs(lm) >= 0.5:
            new = round((ride - lm) * 2) / 2
            if abs(new) < 0.5:
                row.update(action='dropped', why='level_match covers it to within 0.5 dB', new_db=0.0)
            else:
                row.update(action='reduced', why='level_match covers part of it', new_db=new); out.append(dict(r, db=new, db_original=ride))
        elif lm * ride < 0 and abs(lm) >= 1.0:
            row.update(action='kept (opposed)', why='level_match pushes the other way here: the reference is not louder/quieter at this word; the by-ear ride wins only partly', new_db=ride); out.append(r)
        else:
            row.update(action='kept', why='', new_db=ride); out.append(r)
        tab.append(row)
    return out, tab
