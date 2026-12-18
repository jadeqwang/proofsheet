"""arrange: extra vocal layers made from the singer's own takes, all optional decisions blocks (each has "enabled").
Engines: pedalboard filters (via space._filt), Praat PSOLA (tune.py). This module only routes, places and levels.

"replies": [{"id": "tinier", "unit": "L05", "words": "tinier,", "last_s": 0.8,        (or explicit "t0", "t1" in song s)
             "time_s": 0.73, "taps": 2, "first_db": -12, "step_db": -7, "hp_hz": 420, "lp_hz": 4800,
             "spread_ms": 14, "spread_db": 2}]
    A delay answer fed only by the pitched end of a word: the send opens on the word's last voiced run (at most last_s
    of it) and closes at its last voiced frame, so the following breath or consonant is never repeated. Tap n comes
    time_s*n later at first_db + step_db*(n-1) relative to the sent sound. spread_*: taps alternate slightly left/right
    (one side later and quieter); 0 = centred mono.

"reflections": {"units": ["L12", ...], "taps": [{"ms": 21, "pan": -1, "db": -18}, {"ms": 33, "pan": 1, "db": -18}],
                "hp_hz": 330, "lp_hz": 6700, "max_mono_loss_db": 1.5}
    Filtered early reflections of the take layer on the listed units. Each word's level change in the mono fold-down is
    reported; if any word loses more than max_mono_loss_db the taps are lowered until none does.

"doubles": [{"id": "side_L", "unit": "L25", "words": "side,", "take": "T10", "attempt": 1, "pan": -0.8, "gain_db": -15,
             "hp_hz": 200, "lp_hz": 7200, "nudge_ms": 0, "tune": true}]
    Instead of "words", "t0"/"t1" give a stretch of the lead in song time (use it where the word alignment is poor): the
    double gets one shift for the stretch, from cross-correlating the two level envelopes.
    Another take's performance of the same words under the lead. Each word is moved so its vowel onset (first voiced
    frame) meets the lead's; only its voiced sound is kept (consonants and breaths faded, 60 ms ramps); it is tuned with
    the lead unit's own tune settings (not at all if the lead unit is untuned); gain_db is its level relative to the lead
    over the same samples (measured, band-limited). pan -1..1, equal-power, centre = both channels at gain.
"""
import numpy as np
from common import SR
import space as spacemod
import tune as tunemod
HOP = 0.01
rms = lambda x: float(np.sqrt(np.mean(np.square(x)) + 1e-20))
db = lambda x: float(20 * np.log10(x + 1e-12))


def _win(N, t0, t1, r=0.03):
    a, b = max(0, int((t0 - r) * SR)), min(N, int((t1 + r) * SR)); w = np.zeros(N, np.float32)
    w[a:b] = np.interp(np.arange(a, b) / SR, [t0 - r, t0, t1, t1 + r], [0, 1, 1, 0]); return w


def _bp(x, hp, lp):
    return spacemod._filt(np.stack([x, x]).astype(np.float32), hp, lp)[0]


def _delay(x, s):
    n = int(round(s * SR)); y = np.zeros_like(x)
    if n < len(x):
        y[n:] = x[:len(x) - n]
    return y


def _pan(p):
    return np.sqrt(1 - p), np.sqrt(1 + p)          # centre -> (1, 1); hard side -> (1.41, 0)


def voiced_end_window(cx, e):
    if 't0' in e:
        return float(e['t0']), float(e['t1'])
    w0, w1, _, _ = cx.find(e['unit'], e['words']); t = np.arange(w0, w1 + 0.15, HOP); v = cx.voiced(e['unit'], t)
    if not v.any():
        return w0, w1
    j = int(np.flatnonzero(v)[-1]); i = j; gap = 0
    while i > 0 and gap <= 4:                       # back through the last voiced run (gaps up to 40 ms)
        i -= 1; gap = 0 if v[i] else gap + 1
    i += gap
    t0, t1 = float(t[i]), float(t[j]) + HOP
    if e.get('last_s'):
        t0 = max(t0, t1 - float(e['last_s']))
    return t0, t1


def replies(dry, cx, entries, N):
    out = np.zeros((N, 2), np.float32); rep = []
    for e in entries:
        if not e.get('enabled', True):
            continue
        t0, t1 = voiced_end_window(cx, e); w = _win(N, t0, t1, e.get('ramp_ms', 30) / 1000)
        src = _bp(dry * w, e.get('hp_hz', 420), e.get('lp_hz', 4800)); dt = float(e['time_s']); taps = []
        sm, sd = e.get('spread_ms', 0) / 1000, e.get('spread_db', 0)
        for n in range(1, int(e.get('taps', 2)) + 1):
            g = float(e.get('first_db', -12)) + float(e.get('step_db', -7)) * (n - 1)
            for ch in (0, 1):
                odd = (ch + n) % 2
                out[:, ch] += _delay(src, dt * n + sm * odd) * 10 ** ((g - sd * odd) / 20)
            taps.append(dict(t=round(t0 + dt * n, 3), db=g))
        a, b = int(t0 * SR), int(t1 * SR)
        rep.append(dict(id=e.get('id'), unit=e.get('unit'), words=e.get('words'), send=[round(t0, 3), round(t1, 3)], time_s=dt, taps=taps,
                        band_loss_db=round(db(rms(src[a:b])) - db(rms(dry[a:b])), 1),
                        first_tap_measured_db_re_word=round(db(rms(src[a:b])) - db(rms(dry[a:b])) + taps[0]['db'] - sd / 2, 1), ends=round(t1 + dt * len(taps), 2)))
    return out, rep


def reflections(dry, cx, src_pieces, R, N):
    units = set(R['units']); env = np.zeros(N, np.float32); words = []
    for s in src_pieces:
        if s['kind'] == 'take' and s['parent'] in units:
            env = np.maximum(env, _win(N, s['start'] - 0.05, max(s.get('hold_end', s['end']), s['end']) + 0.1, 0.06))
    for u in R['units']:
        if u in cx.pieces:
            words += [(u, w, a, b) for w, a, b in cx.words(u) if a is not None and b - a > 0.05]
    src = _bp(dry * env, R.get('hp_hz', 330), R.get('lp_hz', 6700)); taps = R.get('taps', [dict(ms=21, pan=-1, db=-18), dict(ms=33, pan=1, db=-18)])

    def build(off):
        y = np.zeros((N, 2), np.float32)
        for t in taps:
            l, r = _pan(float(t.get('pan', 0))); d = _delay(src, t['ms'] / 1000) * 10 ** ((t['db'] + off) / 20); y[:, 0] += d * l; y[:, 1] += d * r
        return y

    def mono_change(y):
        m = y.mean(1)
        return [(u, w, round(a, 2), round(db(rms(dry[int(a * SR):int(b * SR)] + m[int(a * SR):int(b * SR)])) - db(rms(dry[int(a * SR):int(b * SR)])), 2)) for u, w, a, b in words]
    off = 0.0; y = build(off); mc = mono_change(y); lim = float(R.get('max_mono_loss_db', 1.5))
    while mc and min(x[3] for x in mc) < -lim and off > -12:
        off -= 1.0; y = build(off); mc = mono_change(y)
    act = env > 0.5
    rep = dict(units=sorted(units), taps=taps, backed_off_db=off, band=[R.get('hp_hz', 330), R.get('lp_hz', 6700)],
               level_db_re_lead=[round(db(rms(y[act][:, i])) - db(rms(dry[act])), 1) for i in (0, 1)],
               mono_change_db=dict(min=min(x[3] for x in mc), max=max(x[3] for x in mc), worst=sorted(mc, key=lambda x: x[3])[:4]) if mc else None)
    return y, rep


def doubles(dry, cx, entries, N, H):
    """H: dict(alt=fn(unit, take, attempt)->source, audio=fn(source, a, b)->stereo, F0, FA, tune_prm=fn(unit)->params|None, scale, hop)"""
    out = np.zeros((N, 2), np.float32); rep = []; F0 = H['F0']
    for e in entries:
        if not e.get('enabled', True):
            continue
        uid, tk, att = e['unit'], e['take'], e.get('attempt', 1); s = H['alt'](uid, tk, att); sh = s['shift']
        fa = H['FA'].get(tk, {}).get(f"{uid}#{att}"); LW = cx.words(uid)
        if 't0' in e:
            k0, k1 = 0, -1; LW = [('window', float(e['t0']), float(e['t1']))]; k0 = k1 = 0
        else:
            _, _, k0, k1 = cx.find(uid, e['words'])
        a, b = max(0, int((LW[k0][1] - 0.6) * SR)), min(N, int((LW[k1][2] + 0.8) * SR)); x = H['audio'](s, a, b)[:, 0].astype(np.float64)
        ft = F0[tk]; nf = (b - a) // int(HOP * SR); ts = a / SR + np.arange(nf) * HOP
        it = np.round((ts - sh) / HOP).astype(int); ok = (it >= 0) & (it < len(ft)); f_take = np.full(nf, np.nan); f_take[ok] = ft[it[ok]]
        prm = H['tune_prm'](uid) if e.get('tune', True) else None; tinfo = None
        if prm is not None:
            f_ref = F0['REF'][np.clip(np.round(ts / HOP).astype(int), 0, len(F0['REF']) - 1)].astype(float)
            curve, recs = tunemod.plan(f_take, f_ref, np.full(nf, float(prm['strength'])), H['scale'], prm)
            sh_n = [q for q in recs if 'shift_cents' in q]
            if sh_n:
                x, _ = tunemod.psola(x.astype(np.float32), curve, f_take); x = x.astype(np.float64)
            tinfo = dict(strength=prm['strength'], notes_shifted=len(sh_n), max_abs_shift_cents=round(max([abs(q['shift_cents']) for q in sh_n], default=0.0), 1))
        vt = ~np.isnan(f_take); layer = np.zeros(N); wr = []
        def run_end(v, i, cap):                 # last frame of the voiced run from i (gaps up to 50 ms), not past cap
            j = i; gap = 0
            for q in range(i, min(cap, len(v))):
                if v[q]:
                    j = q; gap = 0
                else:
                    gap += 1
                    if gap > 5:
                        break
            return j
        segs = []
        if 't0' in e:                           # a time window of the lead: one shift for the phrase, from the level envelopes
            t0, t1 = float(e['t0']), float(e['t1']); tw = np.arange(t0 - 0.3, t1 + 0.3, HOP); el = np.maximum(cx.env(uid, tw), -60)
            ed_all = cx.ENV[tk]; lags = np.arange(-0.35, 0.3501, HOP)
            cc = [float(np.corrcoef(el, np.maximum(ed_all[np.clip(np.round((tw - lg - sh) / HOP).astype(int), 0, len(ed_all) - 1)], -60))[0, 1]) for lg in lags]
            delta = float(lags[int(np.argmax(cc))]) + e.get('nudge_ms', 0) / 1000
            segs.append(('window', t0 - delta, t1 - delta, delta, dict(env_r=round(max(cc), 2))))
        else:
            for k in range(k0, k1 + 1):
                if fa is None or fa[k]['s'] is None or LW[k][1] is None:
                    continue
                l0, l1 = LW[k][1], LW[k][2]; d0, d1 = fa[k]['s'] + sh, fa[k]['e'] + sh
                pl = cx.at(uid, l1); l_next = LW[k + 1][1] if k + 1 < len(LW) and LW[k + 1][1] is not None else max(l1 + 0.1, pl['end'], pl.get('hold_end', 0))     # a hold stays inside its unit
                d_next = fa[k + 1]['s'] + sh if k + 1 < len(fa) and fa[k + 1]['s'] is not None else d1 + 1.5
                tl = np.arange(l0 - 0.03, l_next, HOP); vl = cx.voiced(uid, tl); il = int(np.argmax(vl[:max(1, int((l1 - l0 + 0.03) / HOP))]))
                i0 = max(0, int(round((d0 - 0.03 - a / SR) / HOP))); i1 = int(round((d1 - a / SR) / HOP)); vd = vt[i0:i1]
                if not vl[il] or not vd.any():
                    continue
                nl = max(1, int((l1 - l0 + 0.03) / HOP)); il_last = int(np.flatnonzero(vl[:nl])[-1])          # the word's last voiced run is followed to its end (held notes)
                lv_on = float(tl[il]); lv_end = float(tl[run_end(vl, il_last, len(vl))]) + HOP
                jd = i0 + int(np.argmax(vd)); dv_on = float(ts[jd]); jl = i0 + int(np.flatnonzero(vd)[-1]); dv_end = float(ts[run_end(vt, jl, int(round((d_next - a / SR) / HOP)))]) + HOP
                delta = lv_on - dv_on + e.get('nudge_ms', 0) / 1000
                if abs(delta) > 0.4:
                    wr.append(dict(word=LW[k][0], skipped=f'vowel onsets {delta:+.2f} s apart')); continue
                tw = np.arange(lv_on - 0.25, min(lv_end, lv_on + 1.0) + 0.25, HOP); el = np.maximum(cx.env(uid, tw), -60); ed_all = cx.ENV[tk]; lags = np.arange(-0.35, 0.3501, HOP)
                cc = [float(np.corrcoef(el, np.maximum(ed_all[np.clip(np.round((tw - lg - sh) / HOP).astype(int), 0, len(ed_all) - 1)], -60))[0, 1]) for lg in lags]
                elag = float(lags[int(np.argmax(cc))]); info = dict(lead_vowel=[round(lv_on, 2), round(lv_end, 2)], vowel_onset_ms=round(delta * 1000), envelope_ms=round(elag * 1000), env_r=round(max(cc), 2), aligned_by='vowel onset')
                if abs(elag - delta) > 0.1 and max(cc) >= 0.7:          # the word alignment of one of the takes is off: trust the envelopes
                    delta = elag; dv_on = lv_on - delta; dv_end = lv_end - delta; info['aligned_by'] = 'level envelope (vowel onsets disagreed)'
                segs.append((LW[k][0], dv_on, min(dv_end, lv_end - delta + 0.03), delta, info))
        vmask = np.zeros(len(x)); vmask[np.repeat(vt, int(HOP * SR))[:len(x)].nonzero()[0]] = 1.0          # voiced sound only
        kk = np.hanning(int(0.06 * SR)); kk /= kk.sum()
        for name, d_on, d_end, delta, extra in segs:
            m = np.convolve(vmask * _win(len(x), d_on - a / SR, d_end - a / SR, 0.0), kk, 'same')
            seg = x * m; n = int(round(delta * SR)); lo = max(0, -n); dst = a + lo + n
            ln = min(len(seg) - lo, N - dst)
            if ln > 0:
                layer[dst:dst + ln] += seg[lo:lo + ln]
            wr.append(dict(word=name, moved_ms=round(delta * 1000), sounding=[round(d_on + delta, 2), round(d_end + delta, 2)], **extra))
        layer = _bp(layer.astype(np.float32), e.get('hp_hz', 200), e.get('lp_hz', 7200)); act = np.abs(layer) > 10 ** (-60 / 20) * max(np.abs(layer).max(), 1e-9)
        if not act.any():
            rep.append(dict(id=e.get('id'), unit=uid, take=tk, words=wr, note='nothing placed')); continue
        g = 10 ** (float(e.get('gain_db', -15)) / 20) * rms(dry[act]) / rms(layer[act]); l, r = _pan(float(e.get('pan', 0)))
        out[:, 0] += layer * g * l; out[:, 1] += layer * g * r
        rep.append(dict(id=e.get('id'), unit=uid, take=tk, attempt=att, pan=e.get('pan', 0), gain_db_re_lead=e.get('gain_db', -15), applied_gain_db=round(db(g), 1), band=[e.get('hp_hz', 200), e.get('lp_hz', 7200)],
                        tune=tinfo, words=wr, span=[round(float(np.flatnonzero(act)[0]) / SR, 2), round(float(np.flatnonzero(act)[-1]) / SR, 2)]))
    return out, rep
