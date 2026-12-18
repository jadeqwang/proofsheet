"""Light pitch correction for comp ("tune" in the decisions file). Engine: Praat TD-PSOLA through parselmouth
(Manipulation -> replace pitch tier -> overlap-add resynthesis). We only supply the target curve:

  per sung note of the picked take (segmented from her own f0):
    target = the reference lead's note at that song time, octave-folded, when hers is within `ref_window_cents` (150) of it;
             (if she is over 60 cents from it but much nearer a scale tone, she is on another note or early/late: scale target instead)
             otherwise the nearest tone of the song's scale (estimated from the reference lead) if within `scale_window_cents` (60);
             otherwise the note is left alone.
    shift  = -strength x (her note median - target), capped at max_cents; notes within `dead_cents` (15) are left alone;
             notes shorter than `min_note_ms` (120) or gliding more than `max_glide_cents` (p10-p90 range, 150) are left alone.
  the per-frame shift curve is constant over a note and smoothed over `transition_ms` (80), so vibrato, scoops and drift
  inside the note are kept. Never an octave: the error is folded to +-600 cents before anything else.

decisions:  "tune": {"strength": 0.5, "max_cents": 80, "units": "all" | ["L12", ...], "skip": ["L06"],
                     "per_unit": {"L12": {"strength": 0.3}, "L20": false}}
Reference-source units and extra_regions are never touched.
"""
import numpy as np
from common import SR, HOP_S

DEF = dict(strength=0.5, max_cents=80, dead_cents=15, min_note_ms=120, transition_ms=80, ref_window_cents=150,
           scale_window_cents=60, max_glide_cents=150, units='all', skip=[], per_unit={})


def midi(f):
    return 69 + 12 * np.log2(np.asarray(f, float) / 440.0)


def song_scale(ref_f0):
    """(tuning offset in semitones, sorted pitch classes of the best-fitting diatonic set) from the reference lead."""
    m = midi(ref_f0[~np.isnan(ref_f0)])
    dev = m - np.round(m); tun = float(np.angle(np.mean(np.exp(2j * np.pi * dev))) / (2 * np.pi))
    pc = np.round(m - tun).astype(int) % 12; h = np.bincount(pc, minlength=12).astype(float)
    major = np.array([0, 2, 4, 5, 7, 9, 11]); best = max(range(12), key=lambda k: h[(major + k) % 12].sum())
    return tun, sorted(int(x) for x in (major + best) % 12), round(float(h[(major + best) % 12].sum() / h.sum()), 3)


def notes_of(m):
    """segment a midi track (NaN = unvoiced) into notes: [(a, b)] frame ranges."""
    out = []; n = len(m); i = 0
    while i < n:
        if np.isnan(m[i]):
            i += 1; continue
        j = i
        while j < n and not np.isnan(m[j]):
            j += 1
        a = i; vals = [m[i]]; k = i + 1
        while k < j:
            med = float(np.median(vals[-40:]))
            if abs(m[k] - med) > 0.8 and k + 5 <= j and np.all(np.abs(m[k:k + 5] - med) > 0.8) and np.ptp(m[k:k + 5]) < 1.0:
                out.append((a, k)); a = k; vals = [m[k]]
            else:
                vals.append(m[k])
            k += 1
        out.append((a, j)); i = j
    return out


def plan(f0_take, f0_ref, strength_of_frame, scale, P):
    """-> (cents curve per frame, note records). f0_take / f0_ref: Hz with NaN, same length, same (song) time base."""
    tun, pcs, _ = scale; mt = midi(np.where(np.isnan(f0_take), np.nan, f0_take)); mr = midi(np.where(np.isnan(f0_ref), np.nan, f0_ref))
    curve = np.zeros(len(mt)); recs = []
    tones = np.array([p + 12 * o + tun for o in range(1, 9) for p in pcs])
    for a, b in notes_of(mt):
        st = float(np.max(strength_of_frame[a:b])) if b > a else 0.0
        if st <= 0:
            continue
        L = b - a; rec = dict(a=int(a), b=int(b), ms=int(L * HOP_S * 1000))
        seg = mt[a:b]; core = seg[L // 5: L - L // 5] if L >= 10 else seg
        med = float(np.median(core)); rec['midi'] = round(med, 2)
        if L * HOP_S * 1000 < P['min_note_ms']:
            rec['skip'] = 'short'; recs.append(rec); continue
        glide = float(np.percentile(core, 90) - np.percentile(core, 10)) * 100; rec['glide_cents'] = round(glide)
        if glide > P['max_glide_cents']:
            rec['skip'] = 'gliding / spoken'; recs.append(rec); continue
        r = mr[a:b]; rv = r[~np.isnan(r)]; err = None
        if len(rv) >= max(8, 0.4 * L):
            d = med - float(np.median(rv)); e = (d + 6) % 12 - 6
            rec['ref_err_cents'] = round(e * 100); rec['octaves_from_ref'] = int(round((d - e) / 12))
            es = (med - float(tones[np.argmin(np.abs(tones - med))])) * 100
            if abs(e) * 100 > 60 and abs(es) < abs(e) * 100 - 30:
                rec['note'] = 'nearer a scale tone than the reference note (other note / timing): scale target'
            elif abs(e) * 100 <= P['ref_window_cents']:
                err = e * 100; rec['target'] = 'reference'
        if err is None:
            e = med - float(tones[np.argmin(np.abs(tones - med))])
            if abs(e) * 100 <= P['scale_window_cents']:
                err = e * 100; rec['target'] = 'scale'
            else:
                rec['skip'] = 'no clear target'; recs.append(rec); continue
        rec['err_cents'] = round(err, 1)
        if abs(err) < P['dead_cents']:
            rec['skip'] = 'in tune'; recs.append(rec); continue
        sh = float(np.clip(-st * err, -P['max_cents'], P['max_cents'])); rec['shift_cents'] = round(sh, 1)
        curve[a:b] = sh; recs.append(rec)
    w = max(3, int(P['transition_ms'] / 1000 / HOP_S) | 1); k = np.hanning(w + 2)[1:-1]; k /= k.sum()
    return np.convolve(curve, k, mode='same'), recs


def psola(y, cents, f0_check=None):
    """resynthesise mono y (float, SR) with the per-frame cents curve. Returns (tuned, info). Voiced runs with no shift, and
    runs where Praat's pitch disagrees with the tracker (octave error), keep the original samples."""
    import parselmouth
    from parselmouth.praat import call
    snd = parselmouth.Sound(y.astype(np.float64), SR)
    man = call(snd, 'To Manipulation', 0.01, 70, 1100); pt = call(man, 'Extract pitch tier')
    n = int(call(pt, 'Get number of points')); new = call('Create PitchTier', 'tuned', snd.xmin, snd.xmax)
    tt = np.array([call(pt, 'Get time from index', i + 1) for i in range(n)]); vv = np.array([call(pt, 'Get value at index', i + 1) for i in range(n)])
    fi = np.clip(np.round(tt / HOP_S).astype(int), 0, len(cents) - 1)
    for t, v, c in zip(tt, vv, cents[fi]):
        call(new, 'Add point', float(t), float(v * 2 ** (c / 1200)))
    bad = np.zeros(len(cents), bool)
    if f0_check is not None and n:
        fc = f0_check[fi]; ok = ~np.isnan(fc)
        dis = np.zeros(n, bool); dis[ok] = np.abs(1200 * np.log2(vv[ok] / fc[ok])) > 300
        bad[fi[dis]] = True
    call([new, man], 'Replace pitch tier'); o = call(man, 'Get resynthesis (overlap-add)').values[0]
    o = o[:len(y)] if len(o) >= len(y) else np.pad(o, (0, len(y) - len(o)))
    # use the resynthesis only on stretches that carry a shift; switch in the gaps between voiced stretches
    act = np.abs(cents) > 0.5; use = np.zeros(len(cents), bool); i = 0; n_bad = 0
    gap = np.abs(cents) < 0.05
    while i < len(cents):
        if act[i]:
            a = i
            while a > 0 and not gap[a - 1]:
                a -= 1
            b = i
            while b < len(cents) - 1 and not gap[b + 1]:
                b += 1
            if bad[a:b + 1].mean() > 0.1:
                n_bad += 1
            else:
                use[max(0, a - 2):b + 3] = True
            i = b + 1
        else:
            i += 1
    w = np.repeat(use.astype(np.float64), int(HOP_S * SR))[:len(y)]; w = np.pad(w, (0, len(y) - len(w)))
    k = np.hanning(int(0.03 * SR)); k /= k.sum(); w = np.convolve(w, k, mode='same')
    return (y * (1 - w) + o * w).astype(np.float32), dict(runs_rejected_praat_pitch=n_bad, tuned_fraction=round(float(use.mean()), 3))


def _bands(x):
    S = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2; fr = np.fft.rfftfreq(len(x), 1 / SR); ed = [200, 500, 1000, 2000, 4000, 8000, 16000]
    return np.array([10 * np.log10(S[(fr >= a) & (fr < b)].sum() + 1e-12) for a, b in zip(ed, ed[1:])])


def checks(y, o):
    """numeric artifact checks, original vs tuned (same length)."""
    env = lambda x: np.sqrt(np.convolve(x.astype(np.float64) ** 2, np.ones(240) / 240, mode='same'))[::48]
    ea, eb = env(y), env(o); ea -= ea.mean(); eb -= eb.mean()
    lags = range(-30, 31); cc = [float(np.dot(ea[30:-30], eb[30 + l:len(eb) - 30 + l])) for l in lags]
    d2 = lambda x: float(np.abs(np.diff(x, 2)).max())
    return dict(length_same=bool(len(y) == len(o)), envelope_lag_ms=int(list(lags)[int(np.argmax(cc))]),
                level_change_db=round(float(20 * np.log10((np.std(o) + 1e-9) / (np.std(y) + 1e-9))), 2),
                band_change_db=[round(float(v), 1) for v in _bands(o) - _bands(y)], click_ratio=round(d2(o) / (d2(y) + 1e-12), 2),
                peak_ratio=round(float(np.abs(o).max() / (np.abs(y).max() + 1e-9)), 2))


def pitch_stats(f_take, f_ref):
    ok = ~np.isnan(f_take) & ~np.isnan(f_ref)
    if ok.sum() < 10:
        return None
    d = midi(f_take[ok]) - midi(f_ref[ok]); e = ((d + 6) % 12 - 6) * 100
    return dict(n=int(ok.sum()), median_abs_cents=round(float(np.median(np.abs(e))), 1), pct_within_50=round(float(np.mean(np.abs(e) <= 50) * 100)),
                pct_within_25=round(float(np.mean(np.abs(e) <= 25) * 100)))


def ab(cfg, a_name, b_name, n=3):
    """A/B listening excerpts of the n most-corrected units: <a> then 0.5 s silence then <b>, vocal solo and in the mix."""
    import os, subprocess, soundfile as sf
    from common import jload
    t = jload(cfg.out('comp', b_name + '_joins.json'))['tune']; units = {u['id']: u for u in cfg.lines()}
    rank = sorted(t['units'].items(), key=lambda kv: -kv[1]['shifted_ms'] * kv[1]['mean_abs_shift_cents'])[:n]
    os.makedirs(cfg.out('comp', 'tune_ab'), exist_ok=True); out = []
    for uid, v in rank:
        u = units[uid.split('/')[0]]; a, b = int(max(0, u['start'] - 0.6) * SR), int((u['end'] + 0.8) * SR)
        for kind in ('vocal', 'mix'):
            A, _ = sf.read(cfg.out('comp', f'{a_name}_{kind}.wav'), start=a, stop=b, dtype='float32'); B, _ = sf.read(cfg.out('comp', f'{b_name}_{kind}.wav'), start=a, stop=b, dtype='float32')
            f = cfg.out('comp', 'tune_ab', f"AB_{uid.replace('/', '-')}_{kind}_{a_name}_then_{b_name}.wav")
            sf.write(f, np.concatenate([A, np.zeros((SR // 2, A.shape[1]), np.float32), B]), SR, subtype='PCM_24')
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f, '-c:a', 'libmp3lame', '-b:a', '192k', f[:-4] + '.mp3'], check=True); out.append(f)
        print(f"A/B {uid}: {v['notes_shifted']} notes, mean {v['mean_abs_shift_cents']} c, {v['shifted_ms']} ms shifted")
    return out
