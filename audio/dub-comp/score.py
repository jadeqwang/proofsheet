"""score: per (unit, take, attempt) raw sub-metrics against the reference lead. Output analysis/scores.json.

Sub-metrics (all raw numbers are kept; the composite is only a sorting aid):
  lyrics   ASR words vs the unit's words (words the ASR also gets wrong on the REFERENCE are discounted)
  timing   forced-alignment word onsets, take (on the song timeline) minus reference
  pitch    pYIN f0 of the take vs reference f0 after a word-anchored time warp; cents
  breaks   f0 blips (jump and return), voicing dropouts where the reference is voiced, jitter on held notes
  sustain  held length of long / final words vs the reference
  quality  level, clipping, low-frequency (plosive) bursts
"""
import difflib
import numpy as np
from common import SR, HOP_S, norm_word, jdump, jload, load_mono, load_stereo, db
import pitch as pitchmod

MINSC = 0.03


def cents(f, g):
    return 1200 * np.log2(f / g)


def fr(t):
    return int(round(t / HOP_S))


def runs(mask):
    d = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(np.int8), [0]])))
    return list(zip(d[::2], d[1::2]))


def voice_end(env_db, i0, i1, thr, hole=8):
    """last frame index (exclusive) of the contiguous above-thr region starting at/after i0, bridging holes <= `hole` frames."""
    i1 = min(i1, len(env_db)); end = i0; gap = 0; started = False
    for i in range(i0, i1):
        if env_db[i] > thr:
            end = i + 1; gap = 0; started = True
        else:
            gap += 1
            if started and gap > hole:
                break
    return end


def asr_compare(asr, words, t0, t1, i0=None, i1=None, before=(), after=()):
    """ASR words vs unit words -> (heard text, per-word status, heard-instead, extra words).
    The ASR words are taken by index range (i0..i1 from locate, widened by 4) when given, else by time. The neighbouring
    units' words (`before`, `after`) are included in the comparison so their words are not blamed on this unit."""
    if i0 is not None:
        cand = asr[max(0, i0 - 4):i1 + 5]
    else:
        cand = [w for w in asr if t0 - 0.6 <= (w['s'] + w['e']) / 2 <= t1 + 0.6]
    a = [norm_word(w['w']) for w in cand]
    full = list(before[-3:]) + list(words) + list(after[:3]); nb = len(before[-3:])
    b = [norm_word(w['w']) for w in full]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    status = ['missing'] * len(b); heard = [None] * len(b); amap = {}
    ops = sm.get_opcodes()
    for tag, a1, a2, j1, j2 in ops:
        if tag == 'equal':
            for k in range(j2 - j1):
                status[j1 + k] = 'ok'; amap[j1 + k] = a1 + k
        elif tag == 'replace':
            txt = ' '.join(cand[i]['w'] for i in range(a1, a2))
            for k in range(j1, j2):
                status[k] = 'wrong'; heard[k] = txt
            for k in range(j1, j2):
                amap[k] = a1
    own = range(nb, nb + len(words))
    hit = [amap[k] for k in own if k in amap]
    extra = []
    if hit:
        lo, hi = min(hit), max(hit)
        for tag, a1, a2, j1, j2 in ops:
            if tag == 'delete' and lo < a1 and a2 - 1 < hi:
                extra.append(' '.join(cand[i]['w'] for i in range(a1, a2)))
        text = ' '.join(cand[i]['w'] for i in range(lo, hi + 1))
    else:
        text = ''
    return text, [status[k] for k in own], [heard[k] for k in own], extra


def held_notes(f0, i0, i1, min_len=0.4, tol=80):
    """Runs of voiced frames in [i0,i1) staying within +-tol cents of the run median for >= min_len."""
    out = []
    for a, b in runs(~np.isnan(f0[i0:i1])):
        a += i0; b += i0
        k = a
        while k < b:
            m = k + 1; med = f0[k]
            while m < b and abs(cents(f0[m], np.median(f0[k:m]))) < tol:
                m += 1
            if (m - k) * HOP_S >= min_len:
                out.append((k, m))
            k = m if m > k + 1 else k + 1
    return out


def blips(f0, i0, i1, jump=350, ret=150, win=18):
    """Sudden f0 jumps that return: frame k jumps > `jump` cents from the previous voiced frame (<=3 frames back) and f0
    comes back within `ret` cents of the pre-jump value inside `win` frames. Returns [(frame, cents)]."""
    ev = []; last = None; skip = -1
    for k in range(i0, min(i1, len(f0))):
        if np.isnan(f0[k]):
            continue
        if last is not None and k - last <= 4 and k > skip:
            dj = cents(f0[k], f0[last])
            if abs(dj) > jump:
                pre = f0[last]
                for m in range(k + 1, min(k + win, len(f0))):
                    if not np.isnan(f0[m]) and abs(cents(f0[m], pre)) < ret:
                        ev.append((k, float(dj))); skip = m
                        break
        last = k
    return ev


def score_attempt(u, nxt_start, T, R, off, fa_t, fa_r, asr_t, ref_asr_status, transpose, asr_rng=(None, None), ctx=((), ()), nxt_take_onset=None):
    """u: unit; T/R: f0 dicts (take / ref); off: song = take + off; fa_t/fa_r: aligned words; returns metrics dict."""
    m = {}
    # ---------- timing
    pairs = [(wr, wt) for wr, wt in zip(fa_r or [], fa_t or []) if wr['s'] is not None and wt['s'] is not None
             and wr['score'] >= MINSC and wt['score'] >= MINSC]
    d = np.array([(wt['s'] + off) - wr['s'] for wr, wt in pairs])
    if len(d):
        k = int(np.argmax(np.abs(d)))
        third = max(1, len(d) // 3)
        m['timing'] = dict(n=len(d), mean_ms=round(float(d.mean()) * 1000), median_ms=round(float(np.median(d)) * 1000),
                           mae_ms=round(float(np.abs(d).mean()) * 1000), worst_ms=round(float(d[k]) * 1000), worst_word=pairs[k][0]['w'],
                           first_word_ms=round(float(d[0]) * 1000),
                           drift_ms=round(float(d[-third:].mean() - d[:third].mean()) * 1000) if len(d) >= 4 else None,
                           per_word=[dict(w=wr['w'], ms=round(float(x) * 1000)) for (wr, _), x in zip(pairs, d)])
    else:
        m['timing'] = None
    # ---------- warp: reference time -> take time (song timeline), anchored at word onsets
    if len(d):
        xs = [u['start'] - 0.5] + [wr['s'] for wr, _ in pairs] + [u['end'] + 0.5]
        ys = [u['start'] - 0.5 + d[0]] + [wt['s'] + off for _, wt in pairs] + [u['end'] + 0.5 + d[-1]]
        o = np.argsort(xs); xs = np.array(xs)[o]; ys = np.maximum.accumulate(np.array(ys)[o])
    else:
        xs = np.array([u['start'] - 0.5, u['end'] + 0.5]); ys = xs.copy()
    warp = lambda t: np.interp(t, xs, ys)
    r0, r1 = fr(u['start']), fr(u['end'])
    t_first = (fa_t[0]['s'] if fa_t and fa_t[0]['s'] is not None else u['start'] - off)
    ts0, ts1 = fr(max(0, min(t_first, u['start'] - off) - 0.05)), fr(u['end'] - off + 0.05)
    # ---------- pitch (under two time maps: word-anchored warp and plain constant offset; the better one is kept,
    #            so a forced-alignment slip cannot wreck the pitch numbers)
    rf, tf = R['f0'], T['f0']
    ridx = np.arange(r0, min(r1, len(rf)))
    rv = ridx[~np.isnan(rf[ridx])]
    ref_voiced_frac = len(rv) / max(1, len(ridx))
    stable = 0
    if len(rv) > 5:
        c = 1200 * np.log2(rf[r0:r1] / 100.0)
        dc = np.abs(np.diff(c)); ok = np.concatenate([[False], dc < 40]) & ~np.isnan(c)
        stable = sum(b - a for a, b in runs(ok) if b - a >= 8) / max(1, len(rv))

    def pcmp(wf):
        errs = []; where = []; miss = 0; up = 0; down = 0
        for i in rv:
            k = fr(wf(i * HOP_S) - off)
            best = None
            for j in range(k - 3, k + 4):
                if 0 <= j < len(tf) and not np.isnan(tf[j]):
                    e = cents(tf[j], rf[i]) - transpose * 100
                    if best is None or abs(e) < abs(best):
                        best = e
            if best is None:
                miss += 1
            elif abs(abs(best) - 1200) < 150:
                up += best > 0; down += best < 0
                errs.append(best - np.sign(best) * 1200); where.append(i)       # octave folded, counted separately
            else:
                errs.append(best); where.append(i)
        errs = np.array(errs)
        return errs, np.array(where), miss, up, down, (float((np.abs(errs) <= 50).mean()) if len(errs) else 0.0)
    ca, cb = pcmp(warp), pcmp(lambda t: t)
    errs, where, miss, oup, odown, _ = ca if ca[5] >= cb[5] else cb
    tmap = 'word-anchored warp' if ca[5] >= cb[5] else 'constant offset'
    if u['whisper'] or ref_voiced_frac < 0.25 or len(rv) < 15:
        conf = 'n/a'
    elif stable < 0.45:
        conf = 'low'
    else:
        conf = 'ok'
    pw = []
    if len(errs) >= 10:
        for wr in fa_r or []:
            if wr['s'] is None:
                continue
            sel = (where >= fr(wr['s'])) & (where < fr(wr['e']))
            if sel.sum() >= 6:
                pw.append(dict(w=wr['w'], cents=round(float(np.median(errs[sel]))), n=int(sel.sum())))
        m['pitch'] = dict(conf=conf, n=len(errs), median_abs_cents=round(float(np.median(np.abs(errs)))),
                          pct_within_50=round(float((np.abs(errs) <= 50).mean()) * 100), pct_within_100=round(float((np.abs(errs) <= 100).mean()) * 100),
                          bias_cents=round(float(np.median(errs))), unvoiced_miss_pct=round(100 * miss / max(1, len(rv))),
                          octave_up_pct=round(100 * oup / max(1, len(rv))), octave_down_pct=round(100 * odown / max(1, len(rv))),
                          ref_voiced_frac=round(ref_voiced_frac, 2), ref_stable_frac=round(float(stable), 2), time_map=tmap,
                          pct50_warp=round(ca[5] * 100), pct50_const=round(cb[5] * 100),
                          worst_words=sorted([p for p in pw if abs(p['cents']) > 60], key=lambda p: -abs(p['cents']))[:4], per_word=pw)
    else:
        m['pitch'] = dict(conf='n/a', n=len(errs), ref_voiced_frac=round(ref_voiced_frac, 2), ref_stable_frac=round(float(stable), 2))
    # ---------- breaks
    bl = blips(tf, ts0, ts1)
    drop = []
    tv = ~np.isnan(tf)
    inv = lambda t: np.interp(t, ys, xs)          # take(song) time -> ref time
    for a, b in runs(~tv[ts0:ts1]):
        a += ts0; b += ts0
        if not (3 <= b - a <= 15) or a - 3 < 0 or b + 3 > len(tv):
            continue
        if not (tv[a - 3:a].all() and tv[b:b + 3].all()):
            continue
        if T['env_db'][a:b].min() < min(T['env_db'][a - 1], T['env_db'][b]) - 9:      # a real pause / stop consonant
            continue
        ra, rb = fr(inv(a * HOP_S + off)) - 5, fr(inv(b * HOP_S + off)) + 5
        if ra >= 0 and rb <= len(rf) and not np.isnan(rf[ra:rb]).any():
            drop.append((a, b))
    jit_t, jit_r, wob_t, wob_r = [], [], [], []
    for a, b in held_notes(rf, r0, min(r1 + 30, len(rf))):
        ta, tb = fr(warp(a * HOP_S) - off), fr(warp(b * HOP_S) - off)
        seg = tf[max(ta, 0):tb]; seg = seg[~np.isnan(seg)]
        rseg = rf[a:b]
        if len(seg) >= 25:
            for s_, jl, wl in ((seg, jit_t, wob_t), (rseg, jit_r, wob_r)):
                c = 1200 * np.log2(s_ / np.median(s_))
                jl.append(float(np.median(np.abs(np.diff(c))))); wl.append(float(np.std(c[3:-3]) if len(c) > 12 else np.std(c)))
    m['breaks'] = dict(blips=[dict(t=round(k * HOP_S, 2), song_t=round(k * HOP_S + off, 2), cents=round(c)) for k, c in bl],
                       dropouts=[dict(t=round(a * HOP_S, 2), song_t=round(a * HOP_S + off, 2), ms=int((b - a) * 10)) for a, b in drop],
                       held_notes=len(jit_t),
                       jitter_cents=round(float(np.median(jit_t)), 1) if jit_t else None, ref_jitter_cents=round(float(np.median(jit_r)), 1) if jit_r else None,
                       wobble_cents=round(float(np.max(wob_t))) if wob_t else None, ref_wobble_cents=round(float(np.max(wob_r))) if wob_r else None)
    # ---------- sustain (long / final words): held length = word onset until the level falls 10 dB under the word's own
    #            sung level for > 250 ms, so fricatives inside a word do not end it (the reference stem is wet, so a looser threshold would count its reverb tail)
    def hold_end(env, i_on, i_lim):
        i_lim = min(i_lim, len(env))
        if i_lim - i_on < 6:
            return i_lim
        lvl = np.percentile(env[i_on:min(i_lim, i_on + 60)], 75)
        return voice_end(env, i_on, i_lim, lvl - 10, hole=25)
    sus = []
    if fa_r and fa_t:
        for wi, (wr, wt) in enumerate(zip(fa_r, fa_t)):
            last = wi == len(fa_r) - 1
            if wr['s'] is None or wt['s'] is None or not (last or wr['e'] - wr['s'] >= 0.6):
                continue
            if last:
                rlim = nxt_start if nxt_start is not None else u['end'] + 4
                rend = hold_end(R['env_db'], fr(wr['s']), fr(rlim)) * HOP_S
                tlim = (nxt_take_onset - 0.03) if nxt_take_onset is not None else rlim - off + 1.5      # stop at her next line's first word
                tend = hold_end(T['env_db'], fr(wt['s']), fr(tlim)) * HOP_S
            else:
                nr, nt = fa_r[wi + 1], fa_t[wi + 1]
                rend = hold_end(R['env_db'], fr(wr['s']), fr(nr['s'] if nr['s'] else wr['e'])) * HOP_S
                tend = hold_end(T['env_db'], fr(wt['s']), fr(nt['s'] if nt['s'] else wt['e'])) * HOP_S
            rl, tl = rend - wr['s'], tend - wt['s']
            if not last and rl < 0.8:
                continue
            def hstats(f0, on, end):
                seg = f0[fr(on) + 8:fr(end) - 3]; nseg = max(1, fr(end) - 3 - fr(on) - 8); seg = seg[~np.isnan(seg)]
                if len(seg) < 20:
                    return None
                c = 1200 * np.log2(seg / np.median(seg))
                return dict(std_cents=round(float(np.std(c))), drift_cents=round(float(np.median(c[-10:]) - np.median(c[:10]))),
                            jitter_cents=round(float(np.median(np.abs(np.diff(c)))), 1),
                            voiced_pct=round(100 * len(seg) / nseg), median_midi=round(float(12 * np.log2(np.median(seg) / 440) + 69), 2))
            hold = hstats(tf, wt['s'], tend); ref_hold = hstats(rf, wr['s'], rend)
            sus.append(dict(w=wr['w'], final=last, ref_s=round(rl, 2), take_s=round(tl, 2), ratio=round(tl / rl, 2) if rl > 0.05 else None,
                            take_end_song=round(tend + off, 2), ref_end_song=round(rend, 2), hold=hold, ref_hold=ref_hold))
    m['sustain'] = sus
    # ---------- lyrics
    if not u['words']:                 # non-lyric unit: no lyric check
        text, status, heard, extra = '', [], [], []
    else:
        text, status, heard, extra = asr_compare(asr_t, u['words'], u['start'] - off, u['end'] - off, asr_rng[0], asr_rng[1], ctx[0], ctx[1])
    bad = [dict(w=w['w'], status=s, heard=h, asr_also_fails_on_reference=(rs != 'ok'))
           for w, s, h, rs in zip(u['words'], status, heard, ref_asr_status) if s != 'ok']
    real = [b for b in bad if not b['asr_also_fails_on_reference']]
    m['lyrics'] = dict(heard=text, n_words=len(u['words']), wrong_or_missing=bad, n_bad=len(real), n_bad_raw=len(bad), extra=extra, skipped=not u['words'])
    # ---------- quality
    e = T['env_db'][ts0:ts1]; lf = T['lf_db'][ts0:ts1]
    act = e > np.percentile(e, 95) - 28 if len(e) else np.zeros(0, bool)
    pl = []
    if len(e):
        hot = (lf > e - 4) & (lf > np.percentile(e, 95) - 22)
        pl = [dict(t=round((a + ts0) * HOP_S, 2), song_t=round((a + ts0) * HOP_S + off, 2), lf_db=round(float(lf[a:b].max()), 1))
              for a, b in runs(hot) if b - a <= 12]
    m['quality'] = dict(active_rms_db=round(float(db(np.sqrt(np.mean(10 ** (e[act] / 10))))), 1) if act.any() else None,
                        peak_env_db=round(float(e.max()), 1) if len(e) else None, plosive_bursts=pl)
    return m


def composite(m, u):
    """0-100 sorting aid + sub-scores. NOT a measure of expressiveness."""
    sub = {}
    ly = m['lyrics']; sub['lyrics'] = None if ly.get('skipped') else round(100 * (1 - ly['n_bad'] / max(1, ly['n_words'])))
    t = m['timing']; sub['timing'] = None if not t else round(100 * float(np.clip(1 - max(0, t['mae_ms'] - 30) / 150, 0, 1)))
    p = m['pitch']
    sub['pitch'] = None if p['conf'] == 'n/a' or 'pct_within_50' not in p else round(0.6 * p['pct_within_50'] + 0.4 * p['pct_within_100'] - 0.5 * p['unvoiced_miss_pct'])
    b = m['breaks']; sub['breaks'] = max(0, 100 - 30 * len(b['blips']) - 20 * len(b['dropouts']))
    w = dict(lyrics=0.25, timing=0.2, pitch=0.35 if p['conf'] == 'ok' else 0.15, breaks=0.2)
    num = sum(w[k] * sub[k] for k in sub if sub[k] is not None); den = sum(w[k] for k in sub if sub[k] is not None)
    return round(num / den, 1), sub


def verdict(m, sub, u, th):
    """good / usable / weak + list of reasons (problems)."""
    prob = []; minor = []
    ly = m['lyrics']
    fmt = lambda bs: ', '.join(f"{b['w']}" + (f" (heard '{b['heard']}')" if b['heard'] else ' (not heard)') for b in bs)
    real = [b for b in ly['wrong_or_missing'] if not b['asr_also_fails_on_reference'] and not b.get('same_in_all_takes')]
    shared = [b for b in ly['wrong_or_missing'] if not b['asr_also_fails_on_reference'] and b.get('same_in_all_takes')]
    if real:
        prob.append('lyrics: ' + fmt(real))
    if shared:
        minor.append('lyrics, same in every take (pronunciation or ASR - listen): ' + fmt(shared))
    if ly['extra']:
        minor.append('extra word(s): ' + ', '.join(ly['extra']))
    t = m['timing']
    if t:
        if t.get('uncertain'):
            minor.append(f"timing unclear: aligner says {t['mean_ms']:+d} ms, envelope says {t['env_lag_ms']:+d} ms - listen")
        elif t['mae_ms'] > th['timing_mae_bad']:
            prob.append(f"timing off (mean abs {t['mae_ms']} ms, mean {t['mean_ms']:+d} ms)")
        elif t['mae_ms'] > th['timing_mae_ok'] or abs(t['worst_ms']) > th['timing_worst_ok']:
            minor.append(f"timing: {t['worst_word']} {t['worst_ms']:+d} ms (mean abs {t['mae_ms']} ms)")
    p = m['pitch']
    if p['conf'] != 'n/a' and 'pct_within_50' in p:
        lim_bad, lim_ok = (th['pitch_pct50_bad'], th['pitch_pct50_ok']) if p['conf'] == 'ok' else (th['pitch_pct50_bad'] - 15, th['pitch_pct50_ok'] - 15)
        ww = ', '.join(f"{x['w']} {x['cents']:+d}c" for x in p['worst_words'][:3])
        if p['pct_within_50'] < lim_bad:
            prob.append(f"pitch: only {p['pct_within_50']}% within 50c (bias {p['bias_cents']:+d}c{'; ' + ww if ww else ''})")
        elif p['pct_within_50'] < lim_ok or abs(p['bias_cents']) > th['pitch_bias_ok']:
            minor.append(f"pitch: {p['pct_within_50']}% within 50c, bias {p['bias_cents']:+d}c{'; ' + ww if ww else ''}")
        elif ww:
            minor.append(f"pitch words: {ww}")
    if not t and abs(m.get('env_lag_ms', 0)) > 120:
        minor.append(f"timing (envelope only): {m['env_lag_ms']:+d} ms")
    if p.get('octave_up_pct', 0) + p.get('octave_down_pct', 0) >= 15:
        minor.append(f"sung an octave {'above' if p['octave_up_pct'] > p['octave_down_pct'] else 'below'} the reference on {p['octave_up_pct'] + p['octave_down_pct']}% of frames")
    b = m['breaks']
    if b['blips']:
        (prob if len(b['blips']) >= 2 else minor).append('f0 blip(s) at ' + ', '.join(f"{x['song_t']:.2f}s ({x['cents']:+d}c)" for x in b['blips']) + ' - possible crack')
    if b['dropouts']:
        minor.append('voicing dropout(s) at ' + ', '.join(f"{x['song_t']:.2f}s" for x in b['dropouts']))
    for s in m['sustain']:
        if s['ratio'] is not None and s['ref_s'] >= 0.5:
            if s['ratio'] < th['sustain_short']:
                (prob if (s['ratio'] < 0.5 and s['final'] and s['ref_s'] >= 1.5) else minor).append(f"'{s['w']}' held short ({s['take_s']:.2f}s vs {s['ref_s']:.2f}s)")
            elif s['ratio'] > th['sustain_long'] and not u['opts'].get('allow_longer_sustain'):
                minor.append(f"'{s['w']}' held long ({s['take_s']:.2f}s vs {s['ref_s']:.2f}s)")
        lim = u['opts'].get('must_end_before')
        if lim and s['final'] and s['take_end_song'] > lim:
            minor.append(f"'{s['w']}' runs to {s['take_end_song']:.2f}s, past {lim}s")
    if m['quality']['plosive_bursts']:
        minor.append(f"{len(m['quality']['plosive_bursts'])} low-frequency burst(s) (plosive pop?)")
    v = 'weak' if prob else ('usable' if len(minor) >= 2 else 'good')
    return v, prob, minor


TH = dict(timing_mae_ok=70, timing_mae_bad=120, timing_worst_ok=180, pitch_pct50_ok=60, pitch_pct50_bad=40, pitch_bias_ok=30,
          sustain_short=0.7, sustain_long=1.5)


def ref_fx(cfg, units, R, fa):
    """Heuristic 'does the reference lead carry an audible effect here': stereo width, tail after the last word, voicing."""
    st = load_stereo(cfg.ref)
    out = {}
    rows = []
    for u in units:
        a, b = int(u['start'] * SR), int(u['end'] * SR)
        seg = st[a:b]; mid = seg.mean(1); side = (seg[:, 0] - seg[:, 1]) / 2
        width = float(db(np.sqrt(np.mean(side ** 2)) + 1e-9) - db(np.sqrt(np.mean(mid ** 2)) + 1e-9))
        e = R['env_db']; r0, r1 = fr(u['start']), fr(u['end'])
        pk = np.percentile(e[r0:r1], 95)
        w = (fa.get(u['id']) or [None])[-1]
        # tail: only where >= 0.8 s of silence follows; time from the unit's end until the level is 40 dB under the peak
        tail = None
        nxt = units[u['idx'] + 1]['start'] if u['idx'] + 1 < len(units) else 1e9
        if nxt - u['end'] >= 0.8:
            m_ = r1
            while m_ < min(len(e), fr(nxt)) and e[m_] > pk - 40:
                m_ += 1
            tail = (m_ - r1) * HOP_S
        f = R['f0'][r0:r1]; act = e[r0:r1] > pk - 25
        vf = float((~np.isnan(f) & act).sum() / max(1, act.sum()))
        rows.append((u['id'], width, tail, vf))
    wmed = np.median([r[1] for r in rows]); tmed = np.median([r[2] for r in rows if r[2] is not None])
    for uid, width, tail, vf in rows:
        fl = []
        if width > wmed + 6 and width > -18:
            fl.append(f'wide stereo ({width:.0f} dB side/mid vs median {wmed:.0f}) - doubling / stereo effect?')
        if tail is not None and tail > max(1.0, 2.2 * tmed):
            fl.append(f'long tail ({tail:.2f}s to -40 dB vs median {tmed:.2f}s) - reverb/delay throw or long fade?')
        if vf < 0.35:
            fl.append(f'mostly unvoiced ({vf*100:.0f}% voiced) - whisper / breathy')
        out[uid] = dict(width_db=round(width, 1), tail_s=None if tail is None else round(tail, 2), voiced_frac=round(vf, 2), flags=fl)
    return out


def score_all(cfg):
    units = cfg.lines()
    loc = jload(cfg.out('analysis', 'locate.json')); fa = jload(cfg.out('analysis', 'align.json'))
    R = pitchmod.load(cfg, 'REF')
    ref_asr = jload(cfg.out('analysis', 'asr', 'REF.json'))['words']
    ctx = {u['id']: (units[u['idx'] - 1]['words'] if u['idx'] else (), units[u['idx'] + 1]['words'] if u['idx'] + 1 < len(units) else ()) for u in units}
    ref_status = {u['id']: asr_compare(ref_asr, u['words'], u['start'], u['end'], None, None, *ctx[u['id']])[1] for u in units}
    th = dict(TH, **cfg.d.get('thresholds', {}))
    res = dict(takes={}, units={}, thresholds=th)
    F0 = {t['id']: pitchmod.load(cfg, t['id']) for t in cfg.takes}
    # transposition per take: median raw cents error over all units, rounded to a semitone
    trans = {}
    for t in cfg.takes:
        tid = t['id']; T = F0[tid]; errs = []
        for a in loc[tid]['attempts']:
            u = units[a['line']]
            i = np.arange(fr(u['start']), min(fr(u['end']), len(R['f0'])))
            j = i - fr(a['offset'])
            ok = (j >= 0) & (j < len(T['f0']))
            i, j = i[ok], j[ok]
            v = ~np.isnan(R['f0'][i]) & ~np.isnan(T['f0'][j])
            errs += list(cents(T['f0'][j][v], R['f0'][i][v]))
        errs = np.array(errs)
        med = float(np.median(errs)) if len(errs) else 0.0
        trans[tid] = int(round(med / 100))
        res['takes'][tid] = dict(transposition_semitones=trans[tid], raw_median_cents=round(med), n_frames=len(errs),
                                 offset=[s['offset'] for s in loc[tid]['stretches']][:1], bleed=loc[tid]['bleed'])
        print(tid, 'transposition', trans[tid], 'semitones (raw median', round(med), 'cents)')
    for u in units:
        res['units'][u['id']] = dict(idx=u['idx'], text=u['text'], section=u['section'], start=u['start'], end=u['end'], source=u['source'],
                                     flag=u['flag'], note=u['note'], attempts=[])
    for t in cfg.takes:
        tid = t['id']; asr_t = jload(cfg.out('analysis', 'asr', tid + '.json'))['words']
        for a in loc[tid]['attempts']:
            u = units[a['line']]
            nxt = units[u['idx'] + 1]['start'] if u['idx'] + 1 < len(units) else None
            key = f"{u['id']}#{a['attempt']}"
            nfa = None
            for v in units[u['idx'] + 1:u['idx'] + 3]:                 # her next sung line in this pass, if any
                na = next((x for x in loc[tid]['attempts'] if x['line'] == v['idx'] and x['pass'] == a['pass']), None)
                if na:
                    w0 = next((w for w in (fa[tid].get(f"{v['id']}#{na['attempt']}") or []) if w['s'] is not None), None)
                    nfa = w0['s'] if w0 else na['take_start']
                    break
            m = score_attempt(u, nxt, F0[tid], R, a['offset'], fa[tid].get(key), fa['REF'].get(u['id']), asr_t, ref_status[u['id']], trans[tid], (a['asr_i0'], a['asr_i1']), ctx[u['id']], nfa)
            m['env_lag_ms'] = round(a['env_lag'] * 1000)
            if m['timing']:
                m['timing']['env_lag_ms'] = round(a['env_lag'] * 1000)
                m['timing']['uncertain'] = bool(m['timing']['mae_ms'] > 70 and abs(m['timing']['mean_ms'] - a['env_lag'] * 1000) > 100)
            res['units'][u['id']]['attempts'].append(dict(take=tid, attempt=a['attempt'], key=f"{u['id']}_{tid}_a{a['attempt']}", offset=a['offset'],
                                                          take_start=a['take_start'], take_end=a['take_end'], locate_confidence=a['confidence'],
                                                          coverage=a['coverage'], **m))
    for u in units:
        A = res['units'][u['id']]['attempts']
        # a word "wrong" in every take (>= 2 takes) is more likely pronunciation / ASR than a slip: demote to a listen-note
        if len({a['take'] for a in A}) >= 2:
            sets = [{b['w'] for b in a['lyrics']['wrong_or_missing'] if not b['asr_also_fails_on_reference']} for a in A]
            shared = set.intersection(*sets)
        else:
            shared = set()
        for a in A:
            for b in a['lyrics']['wrong_or_missing']:
                b['same_in_all_takes'] = b['w'] in shared
            a['lyrics']['n_bad'] = sum(1 for b in a['lyrics']['wrong_or_missing'] if not b['asr_also_fails_on_reference'] and not b['same_in_all_takes'])
            a['composite'], a['sub'] = composite(a, u)
            a['verdict'], a['problems'], a['minor'] = verdict(a, a['sub'], u, th)
    # reference against itself: baseline for breaks / lyrics-ASR metrics (pitch & timing are 0 by construction)
    base = {}
    for u in units:
        nxt = units[u['idx'] + 1]['start'] if u['idx'] + 1 < len(units) else None
        m = score_attempt(u, nxt, R, R, 0.0, fa['REF'].get(u['id']), fa['REF'].get(u['id']), ref_asr, ['ok'] * len(u['words']), 0, (None, None), ctx[u['id']])
        base[u['id']] = dict(blips=len(m['breaks']['blips']), dropouts=len(m['breaks']['dropouts']), jitter_cents=m['breaks']['jitter_cents'],
                             asr_bad=[b['w'] for b in m['lyrics']['wrong_or_missing']], asr_heard=m['lyrics']['heard'],
                             plosive_bursts=len(m['quality']['plosive_bursts']),
                             pitch_selfcheck=(m['pitch'].get('median_abs_cents'), m['pitch'].get('pct_within_50')),
                             pitch_conf=m['pitch']['conf'], ref_stable_frac=m['pitch'].get('ref_stable_frac'),
                             sustain=[dict(w=s['w'], ref_s=s['ref_s']) for s in m['sustain']])
    res['reference_baseline'] = base
    res['reference_fx'] = ref_fx(cfg, units, R, fa['REF'])
    jdump(res, cfg.out('analysis', 'scores.json'))
    for uid, U in res['units'].items():
        for a in U['attempts']:
            p = a['pitch']; t = a['timing']
            print(f"{uid:5s} {a['take']:8s} {a['composite']:5.1f} {a['verdict']:6s} lyr {str(a['sub']['lyrics']):>4} tim {t['mae_ms'] if t else '-':>4} "
                  f"pit[{p['conf']:3s}] {p.get('pct_within_50','-'):>3} med {p.get('median_abs_cents','-'):>3} bias {p.get('bias_cents','-'):>4} "
                  f"bl {len(a['breaks']['blips'])} dr {len(a['breaks']['dropouts'])} | {'; '.join(a['problems'])[:110]}")


def plots(cfg, which=None):
    """f0 overlay plots (reference vs each attempt, on the song timeline) -> plots/<unit>.png, for eyeballing the metrics."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    units = cfg.lines(); sc = jload(cfg.out('analysis', 'scores.json')); fa = jload(cfg.out('analysis', 'align.json'))
    R = pitchmod.load(cfg, 'REF'); F0 = {t['id']: pitchmod.load(cfg, t['id']) for t in cfg.takes}
    for u in units:
        if which is not None and u['idx'] not in which and u['parent'] not in which:
            continue
        A = sc['units'][u['id']]['attempts']
        if not A:
            continue
        fig, ax = plt.subplots(len(A), 1, figsize=(13, 2.6 * len(A)), squeeze=False)
        a0, a1 = u['start'] - 0.5, u['end'] + 1.5
        for k, a in enumerate(A):
            x = ax[k][0]
            i = np.arange(fr(a0), fr(a1)); x.plot(i * HOP_S, 12 * np.log2(R['f0'][i] / 440) + 69, color='k', lw=2.5, alpha=.45, label='reference')
            T = F0[a['take']]; j = i - fr(a['offset']); ok = (j >= 0) & (j < len(T['f0']))
            tr = sc['takes'][a['take']]['transposition_semitones']
            x.plot(i[ok] * HOP_S, 12 * np.log2(T['f0'][j[ok]] / 440) + 69 - tr, color='C3', lw=1.2, label=f"{a['take']} (unwarped)")
            for w in fa['REF'][u['id']] or []:
                if w['s'] is not None:
                    x.axvline(w['s'], color='k', ls=':', lw=.6); x.text(w['s'], x.get_ylim()[1], w['w'], fontsize=7, va='top')
            for w in fa[a['take']].get(f"{u['id']}#{a['attempt']}") or []:
                if w['s'] is not None:
                    x.axvline(w['s'] + a['offset'], color='C3', ls=':', lw=.6)
            for b in a['breaks']['blips']:
                x.axvline(b['song_t'], color='m', lw=2, alpha=.4)
            p = a['pitch']; t = a['timing']
            x.set_title(f"{u['id']} {a['take']} a{a['attempt']}: {a['verdict']} comp {a['composite']} | pitch {p.get('pct_within_50')}%<50c bias {p.get('bias_cents')} [{p['conf']}] | "
                        f"timing mae {t['mae_ms'] if t else None} ms | {u['text']}", fontsize=8)
            x.set_xlim(a0, a1); x.legend(fontsize=6, loc='lower right'); x.set_ylabel('MIDI note')
        fig.tight_layout(); fig.savefig(cfg.out('plots', u['id'] + '.png'), dpi=80); plt.close(fig)
