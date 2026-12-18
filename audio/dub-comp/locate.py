"""locate: map every sung stretch of every take onto the song timeline.

1. ASR words (prep.asr) are matched to the lyric word sequence with a chain DP that rewards continuity (next lyric word,
   similar offset), so repeated sections (two choruses) are told apart by what is sung around them, and a restart shows up
   as a jump back in lyric position = a new "stretch".
2. Each stretch gets one song-time offset (song = take + offset): median of the word offsets, refined by cross-correlating
   onset-strength envelopes of take and reference lead over the stretch.
   Continuity prior: a file is one timeline, so its stretches share one offset unless they disagree by > 0.5 s (restart).
   A stretch whose text occurs more than once in the song (chorus) is placed by: config hint (takes[].section_hint /
   offset_hint) > agreement with the file's unique-text stretches > backing bleed at each candidate offset > bleed + lead
   timing together ("probable") > default first occurrence, flagged ambiguous. See stretch["placement"].
3. Per (line, take, attempt): coverage (matched words), take-time span, the stretch offset, a line-local lag (how far this
   line sits from the stretch offset: + = she is late) and a confidence.
4. Bleed test: in the take's silent gaps, correlate with the instrumental at the located offset.
Output: analysis/locate.json
"""
import numpy as np
from scipy.signal import correlate, butter, sosfiltfilt
from common import SR, HOP_S, norm_word, load_mono, rms_env, db, jdump, jload


def onset_env(y):
    import librosa
    o = librosa.onset.onset_strength(y=y, sr=SR, hop_length=int(SR * HOP_S), n_fft=2048, aggregate=np.median)
    return o.astype(np.float32)


def xcorr_lag(a, b, maxlag):
    """lag (frames) by which b must be delayed to match a; normalised peak."""
    n = min(len(a), len(b))
    if n < 20:
        return 0, 0.0
    a = a[:n] - a[:n].mean(); b = b[:n] - b[:n].mean()
    c = correlate(a, b, mode='full'); mid = n - 1
    lo, hi = mid - maxlag, mid + maxlag + 1
    seg = c[lo:hi]; k = int(np.argmax(seg))
    den = np.sqrt((a ** 2).sum() * (b ** 2).sum()) + 1e-9
    return k - maxlag, float(seg[k] / den)


def bleed_test(y, env, floor, inst, off, t0=0.0, t1=1e9, max_gaps=12):
    """Correlate the take's silent gaps with the instrumental at offset `off`. Returns dict or None.
    lag > 0 = the backing in the take is later than `off` says -> true offset = off - lag."""
    quiet = env < floor + 12
    d = np.flatnonzero(np.diff(np.concatenate([[0], quiet.astype(np.int8), [0]])))
    pk = []
    sos = butter(4, [80, 4000], btype='band', fs=SR, output='sos')
    for a, b in zip(d[::2], d[1::2]):
        if (b - a) * HOP_S < 1.5 or b * HOP_S < t0 or a * HOP_S > t1:
            continue
        s0 = int((a * HOP_S + 0.25) * SR); n = int(min((b - a) * HOP_S - 0.5, 6.0) * SR)
        r0 = s0 + int(round(off * SR))
        if r0 < 0 or r0 + n > len(inst) or n < SR:
            continue
        x = sosfiltfilt(sos, y[s0:s0 + n]); z = sosfiltfilt(sos, inst[r0:r0 + n])
        if z.std() < 1e-4:
            continue
        c = correlate(x, z, mode='same'); mid = len(c) // 2; w = int(0.25 * SR)
        c = c[mid - w:mid + w] / (np.sqrt((x ** 2).sum() * (z ** 2).sum()) + 1e-12)
        k = int(np.argmax(np.abs(c)))
        pk.append((float(abs(c[k])), (k - w) / SR, float(db(np.sqrt(np.mean(x ** 2)))), float(db(np.sqrt(np.mean(z ** 2))))))
        if len(pk) >= max_gaps:
            break
    if not pk:
        return None
    good = [p for p in pk if p[0] > 0.2]
    best = max(pk)
    return dict(gaps_tested=len(pk), gaps_with_bleed=len(good), max_norm_xcorr=round(best[0], 3),
                lag_s=round(float(np.median([p[1] for p in good])), 4) if good else None,
                lag_spread_s=round(float(np.ptp([p[1] for p in good])), 4) if good else None,
                gap_level_db=round(float(np.median([p[2] for p in pk])), 1),
                bleed_rel_instrumental_db=round(float(np.median([p[2] - p[3] for p in good])), 1) if good else None,
                verdict=('faint backing bleed in gaps (headphone spill)' if len(good) >= 2 or best[0] > 0.3 else
                         ('trace?' if best[0] > 0.1 else 'dry (no backing detectable in gaps)')))


def bleed_score(y, env, floor, inst, off):
    """Evidence that the backing spill in the take's quiet moments is the instrumental at song offset `off`:
    length-weighted mean of the normalised xcorr peak (within +-60 ms) over quiet runs >= 0.4 s."""
    quiet = env < floor + 12
    d = np.flatnonzero(np.diff(np.concatenate([[0], quiet.astype(np.int8), [0]])))
    sos = butter(4, [80, 4000], btype='band', fs=SR, output='sos')
    num = den = 0.0; n = 0
    for a, b in zip(d[::2], d[1::2]):
        if (b - a) * HOP_S < 0.4:
            continue
        s0 = int((a * HOP_S + 0.08) * SR); m = int(min((b - a) * HOP_S - 0.16, 5.0) * SR)
        r0 = s0 + int(round(off * SR))
        if r0 < 0 or r0 + m > len(inst) or m < int(0.2 * SR):
            continue
        x = sosfiltfilt(sos, y[s0:s0 + m]); z = sosfiltfilt(sos, inst[r0:r0 + m])
        if z.std() < 1e-4:
            continue
        c = correlate(x, z, mode='same'); mid = len(c) // 2; w = int(0.06 * SR)
        pk = float(np.abs(c[mid - w:mid + w]).max() / (np.sqrt((x ** 2).sum() * (z ** 2).sum()) + 1e-12))
        num += pk * m; den += m; n += 1
    return dict(score=round(num / den, 3) if den else 0.0, gaps=n, seconds=round(den / SR, 1))


def chain(asr, lw):
    """asr: [{w,s,e}], lw: [{n (norm), s, line}] -> list of (ai, wj) matches, chained."""
    cands = []          # (ai, wj)
    by = {}
    for j, w in enumerate(lw):
        by.setdefault(w['n'], []).append(j)
    for i, a in enumerate(asr):
        for j in by.get(norm_word(a['w']), []):
            cands.append((i, j))
    if not cands:
        return []
    cands.sort()
    N = len(cands); sc = np.ones(N); prev = -np.ones(N, int)
    for k in range(N):
        i, j = cands[k]; off = lw[j]['s'] - asr[i]['s']
        m = k - 1
        while m >= 0 and cands[m][0] >= i:
            m -= 1
        best, bp = 0.0, -1
        while m >= 0 and i - cands[m][0] <= 12:
            i2, j2 = cands[m]; off2 = lw[j2]['s'] - asr[i2]['s']
            if 0 < j - j2 <= (i - i2) + 3 and abs(off - off2) < 1.5:
                v = sc[m] + 2.0 - 0.15 * ((i - i2 - 1) + (j - j2 - 1))        # continuity
            else:
                v = sc[m] - 3.0                                                  # jump = new stretch
            if v > best:
                best, bp = v, m
            m -= 1
        if bp >= 0:
            sc[k] += best; prev[k] = bp
    k = int(np.argmax(sc)); out = []
    while k >= 0:
        out.append(cands[k]); k = prev[k]
    return out[::-1]


def locate(cfg):
    lines = cfg.lines()
    lw = []
    for l in lines:
        for wi, w in enumerate(l['words']):
            lw.append(dict(n=norm_word(w['w']), s=w['s'], e=w['e'], line=l['idx'], wi=wi))
    wkey = {(w['line'], w['wi']): j for j, w in enumerate(lw)}
    bytext = {}
    for l in lines:
        if l['words']:
            bytext.setdefault(tuple(norm_word(w['w']) for w in l['words']), []).append(l['idx'])
    groups = {i: g for g in bytext.values() if len(g) > 1 for i in g}           # unit idx -> all units with the same text
    ref = load_mono(cfg.ref); ref_on = onset_env(ref)
    inst = load_mono(cfg.inst) if cfg.inst else None
    res = {}
    for t in cfg.takes:
        tid = t['id']
        asr = jload(cfg.out('analysis', 'asr', tid + '.json'))['words']
        y = load_mono(t['wav']); on = onset_env(y); env = db(rms_env(y))
        floor = float(np.percentile(env, 5)); gate = max(floor + 18, float(np.percentile(env, 95)) - 35)
        pairs = chain(asr, lw)
        # split into stretches
        stretches, cur = [], []
        for (i, j) in pairs:
            off = lw[j]['s'] - asr[i]['s']
            if cur:
                i0, j0 = cur[-1]; off0 = lw[j0]['s'] - asr[i0]['s']
                if j <= j0 or abs(off - off0) > 1.5:
                    stretches.append(cur); cur = []
            cur.append((i, j))
        if cur:
            stretches.append(cur)
        stretches = [s for s in stretches if len(s) >= 3]
        def refine(s):
            """(median ASR offset, IQR, xcorr-refined offset, xcorr peak) of a stretch = list of (asr idx, lyric word idx)."""
            offs = np.array([lw[j]['s'] - asr[i]['s'] for i, j in s])
            off_med = float(np.median(offs))
            t0 = asr[s[0][0]]['s']; t1 = asr[s[-1][0]]['e']
            a0 = int(max(0, t0 - 1) / HOP_S); a1 = int(min(len(y) / SR, t1 + 1) / HOP_S)
            r0 = a0 + int(round(off_med / HOP_S))
            seg_t = on[a0:a1]; seg_r = ref_on[max(r0, 0):max(r0, 0) + (a1 - a0)]
            lag, pk = xcorr_lag(seg_r, seg_t, int(1.5 / HOP_S))       # take delayed by lag matches ref
            return off_med, float(np.subtract(*np.percentile(offs, [75, 25]))), off_med + lag * HOP_S, pk

        # ---- placement of stretches whose text occurs more than once in the song (choruses).
        # A recording file is one continuous timeline, so: (1) config hint, (2) the occurrence whose offset agrees with the
        # file's unique-text stretches, (3) backing bleed vs the instrumental at each candidate offset, else ambiguous.
        cands = []
        for s in stretches:
            us = sorted({lw[j]['line'] for i, j in s})
            n = min(len(groups.get(u, [u])) for u in us)
            cl = []
            for k in range(n if n > 1 else 1):
                s2 = [(i, wkey[(groups[lw[j]['line']][k], lw[j]['wi'])]) for i, j in s] if n > 1 else s
                om, iqr, ox, pk = refine(s2)
                cl.append(dict(pairs=s2, off_med=om, iqr=iqr, off=ox, pk=pk, units=[lines[lw[j]['line']]['id'] for j in sorted({j for i, j in s2})][::max(1, len(s2))] ,
                               first=lines[lw[s2[0][1]]['line']]['id'], last=lines[lw[s2[-1][1]]['line']]['id'], section=lines[lw[s2[0][1]]['line']]['section']))
            cands.append(cl)
        anchors = [cl[0]['off'] for cl in cands if len(cl) == 1]
        placement = []
        for si, cl in enumerate(cands):
            if len(cl) == 1:
                placement.append(None); continue
            dflt = next((k for k, c in enumerate(cl) if c['pairs'] == stretches[si]), 0)
            info = dict(candidates=[dict(first=c['first'], last=c['last'], section=c['section'], offset=round(c['off'], 3), xcorr_peak=round(c['pk'], 3)) for c in cl])
            if inst is not None:
                for c, ci in zip(cl, info['candidates']):
                    ci['bleed'] = bleed_score(y, env, floor, inst, c['off'])
            ch = None
            if t.get('section_hint'):
                ch = next((k for k, c in enumerate(cl) if c['section'].lower() == t['section_hint'].lower()), None); why = "config section_hint"
            if ch is None and t.get('offset_hint') is not None:
                ch = int(np.argmin([abs(c['off'] - t['offset_hint']) for c in cl])); why = "config offset_hint"
                if abs(cl[ch]['off'] - t['offset_hint']) > 2.0:
                    ch = None
            if ch is None and anchors:
                d = [min(abs(c['off'] - a) for a in anchors) for c in cl]
                if min(d) < 0.5:
                    ch = int(np.argmin(d)); why = f"continuity: same offset as the file's unique-text stretch (differs by {min(d):.2f} s)"
            if ch is None and inst is not None:
                bs = [ci['bleed']['score'] for ci in info['candidates']]
                o = np.argsort(bs)[::-1]
                if bs[o[0]] >= 0.12 and bs[o[0]] >= 1.8 * max(bs[o[1]], 1e-3) and info['candidates'][o[0]]['bleed']['gaps'] >= 2:
                    ch = int(o[0]); why = f"backing bleed matches the instrumental at this offset ({bs[o[0]]:.2f} vs {bs[o[1]]:.2f} at the other)"
            if ch is None:
                # weaker, combined evidence: bleed and lead-timing cross-correlation both favour the same occurrence
                bs = [ci.get('bleed', {}).get('score', 0) for ci in info['candidates']]; ps = [c['pk'] for c in cl]
                kb, kp = int(np.argmax(bs)), int(np.argmax(ps))
                rb = bs[kb] / max(sorted(bs)[-2], 1e-3); rp = ps[kp] / max(sorted(ps)[-2], 1e-3)
                if kb == kp and rb >= 1.3 and rp >= 1.3:
                    ch = kb; info['confidence'] = 'medium'
                    why = (f"probable, not conclusive: backing bleed ({bs[kb]:.2f} vs {sorted(bs)[-2]:.2f}, only {info['candidates'][kb]['bleed']['seconds']} s of quiet) and "
                           f"timing match to the lead ({ps[kp]:.2f} vs {sorted(ps)[-2]:.2f}) both favour it; pin with takes[].section_hint")
            if ch is None:
                ch = dflt; why = "AMBIGUOUS: only repeated-text lines and no deciding evidence; default (first occurrence). Set takes[].section_hint or offset_hint"
                info['ambiguous'] = True
            info['chosen'] = ch; info['decided_by'] = why
            stretches[si] = cl[ch]['pairs']; placement.append(info)
        out_st = []
        for si, s in enumerate(stretches):
            off_med, iqr, off_x, pk = refine(s)
            t0 = asr[s[0][0]]['s']; t1 = asr[s[-1][0]]['e']
            out_st.append(dict(id=si, take_start=round(t0, 3), take_end=round(t1, 3), n_words=len(s), offset_asr_median=round(off_med, 3),
                               offset_asr_iqr=round(iqr, 3),
                               offset=round(off_x, 3), xcorr_peak=round(pk, 3), placement=placement[si],
                               first_line=lw[s[0][1]]['line'], last_line=lw[s[-1][1]]['line']))
        # passes: consecutive stretches with the same offset are one continuous recording pass; one offset per pass,
        # refined from the backing bleed when there is any (that is the sync she actually sang to)
        bleed = None; pid = -1
        # continuity prior: stretches of one file share one offset (one pass) unless they clearly disagree (> 0.5 s = restart)
        for k, st in enumerate(out_st):
            st['offset_xcorr'] = st['offset']
            prev = next((q for q in out_st[:k] if abs(st['offset'] - q['offset_xcorr']) < 0.5), None)
            if prev is not None:
                st['pass'] = prev['pass']
            else:
                pid += 1; st['pass'] = pid
        # one file = one timeline: a stretch whose offset disagrees with the file's main pass by 0.5-2 s, while the lyric still
        # runs forward across it (no repeated or earlier line, which is what a real restart looks like), is an alignment
        # error of that stretch's cross-correlation, not a restart: snap it to the main pass
        if pid > 0:
            tot = {p: sum(st['n_words'] for st in out_st if st['pass'] == p) for p in range(pid + 1)}; main = max(tot, key=tot.get)
            M = [st for st in out_st if st['pass'] == main]; moff = float(np.median([st['offset_xcorr'] for st in M]))
            for st in out_st:
                if st['pass'] == main or abs(st['offset_xcorr'] - moff) >= 2.0:
                    continue
                fwd = all(q['last_line'] < st['first_line'] for q in M if q['take_end'] <= st['take_start'] + 0.01) and \
                      all(q['first_line'] > st['last_line'] for q in M if q['take_start'] >= st['take_end'] - 0.01)
                if fwd:
                    st['snapped_from'] = st['offset_xcorr']; st['pass'] = main
                    st['snap_note'] = f"own xcorr offset {st['offset_xcorr']:+.3f} disagreed with the file's other stretches ({moff:+.3f}) while the lyric runs forward: treated as an alignment error"
            ids = sorted({st['pass'] for st in out_st}); ren = {p: i for i, p in enumerate(ids)}; pid = len(ids) - 1
            for st in out_st:
                st['pass'] = ren[st['pass']]
        for p in range(pid + 1):
            grp = [st for st in out_st if st['pass'] == p]
            if any('snapped_from' not in st for st in grp):
                grp_v = [st for st in grp if 'snapped_from' not in st]
            else:
                grp_v = grp
            off = float(np.average([st['offset_xcorr'] for st in grp_v], weights=[st['n_words'] for st in grp_v]))
            if np.ptp([st['offset_xcorr'] for st in grp_v]) > 0.05:          # stretches disagree: trust unique-text ones, then the longest
                best = max(grp_v, key=lambda st: (st['placement'] is None, st['n_words'])); off = best['offset_xcorr']
            src = 'onset-envelope xcorr vs reference lead'
            if inst is not None:
                b = bleed_test(y, env, floor, inst, off, grp[0]['take_start'] - 20, grp[-1]['take_end'] + 20)
                if b and b['lag_s'] is not None and b["gaps_with_bleed"] >= 3 and b["lag_spread_s"] < 0.004:
                    off = off - b['lag_s']; src = 'backing bleed xcorr vs instrumental (sample-accurate)'
                if b and (bleed is None or b['max_norm_xcorr'] > bleed['max_norm_xcorr']):
                    bleed = b
            if t.get('offset') is not None:                # pinned by hand in the config (e.g. whispers, where the envelope match is unreliable)
                st0 = off; off = float(t['offset']); src = f'config takes[].offset (pinned; automatic estimate was {st0:+.3f})'
            for st in grp:
                st['offset'] = round(off, 4); st['offset_source'] = src
        # per line attempts
        attempts = []
        for si, s in enumerate(stretches):
            st = out_st[si]; off = st['offset']
            byline = {}
            for i, j in s:
                byline.setdefault(lw[j]['line'], []).append((i, j))
            for li, pr in sorted(byline.items()):
                l = lines[li]; nw = len(l['words'])
                woffs = np.array([lw[j]['s'] - asr[i]['s'] for i, j in pr])
                # line-local lag: onset-envelope xcorr inside the line window, +-0.4 s around the stretch offset
                ts, te = l['start'] - off - 0.3, l['end'] - off + 0.3
                a0 = int(max(ts, 0) / HOP_S); a1 = int(min(te, len(y) / SR) / HOP_S)
                r0 = int(round((a0 * HOP_S + off) / HOP_S))
                lag, pk = xcorr_lag(ref_on[r0:r0 + (a1 - a0)], on[a0:a1], int(0.4 / HOP_S))
                e = env[a0:a1]
                attempts.append(dict(line=li, id=l['id'], take=tid, asr_i0=int(min(i for i, j in pr)), asr_i1=int(max(i for i, j in pr)), **{'pass': st['pass']}, stretch=si, offset=off, take_start=round(l['start'] - off, 3), take_end=round(l['end'] - off, 3),
                                     words_matched=len(pr), words_total=nw, coverage=round(len(pr) / nw, 2),
                                     asr_offset_dev=round(float(np.median(woffs)) - off, 3),       # + = take words earlier than ref (early)
                                     env_lag=round(-lag * HOP_S, 3), env_lag_peak=round(pk, 3),      # + = take late
                                     voiced_fraction=round(float((e > gate).mean()), 2) if len(e) else 0.0))
        # non-lyric units (no words to match): an attempt wherever a pass has voice in the unit's span at the pass offset
        for p in sorted({st['pass'] for st in out_st}):
            off = next(st['offset'] for st in out_st if st['pass'] == p)
            for l in lines:
                if not l.get('nolyric'):
                    continue
                ts, te = l['start'] - off, l['end'] - off
                if ts < 0 or te > len(y) / SR:
                    continue
                a0, a1 = int(ts / HOP_S), int(te / HOP_S); e = env[a0:a1]; vf = float((e > gate).mean())
                if vf < 0.3:
                    continue
                b0 = int(max(ts - 0.3, 0) / HOP_S); b1 = int(min(te + 0.3, len(y) / SR) / HOP_S); r0 = int(round((b0 * HOP_S + off) / HOP_S))
                lag, pk = xcorr_lag(ref_on[r0:r0 + (b1 - b0)], on[b0:b1], int(0.4 / HOP_S))
                attempts.append(dict(line=l['idx'], id=l['id'], take=tid, asr_i0=None, asr_i1=None, **{'pass': p}, stretch=next(k for k, st in enumerate(out_st) if st['pass'] == p),
                                     offset=off, take_start=round(ts, 3), take_end=round(te, 3), words_matched=0, words_total=0, coverage=round(vf, 2),
                                     asr_offset_dev=None, env_lag=round(-lag * HOP_S, 3), env_lag_peak=round(pk, 3), voiced_fraction=round(vf, 2)))
        # number attempts per line (1..n in take-time order)
        cnt = {}
        for a in sorted(attempts, key=lambda a: a['take_start']):
            cnt[a['line']] = cnt.get(a['line'], 0) + 1; a['attempt'] = cnt[a['line']]
            a['confidence'] = round(min(1.0, a['coverage']) * (0.5 + 0.5 * min(1.0, max(0.0, out_st[a['stretch']]['xcorr_peak']) / 0.3)), 2)
        # unmatched voiced regions (sung/spoken audio no lyric line claims)
        claimed = np.zeros(len(env), bool)
        for a in attempts:
            claimed[int(max(a['take_start'] - 0.5, 0) / HOP_S):int((a['take_end'] + 0.5) / HOP_S)] = True
        act = (env > gate) & ~claimed
        d = np.flatnonzero(np.diff(np.concatenate([[0], act.astype(np.int8), [0]])))
        unm = []
        for a, b in zip(d[::2], d[1::2]):
            if unm and a * HOP_S - unm[-1][1] < 0.6:
                unm[-1][1] = b * HOP_S
            else:
                unm.append([a * HOP_S, b * HOP_S])
        unm = [dict(take_start=round(a, 2), take_end=round(b, 2),
                    asr=' '.join(w['w'] for w in asr if a - 0.3 <= w['s'] <= b + 0.3)) for a, b in unm if b - a > 0.5]
        res[tid] = dict(stretches=out_st, attempts=attempts, unmatched_voice=unm, bleed=bleed, gate_db=round(gate, 1), floor_db=round(floor, 1))
        print(tid, 'stretches:', [(s['take_start'], s['take_end'], s['offset'], s['offset_asr_median'], s['xcorr_peak'], s['first_line'], s['last_line']) for s in out_st])
        print('   bleed:', bleed)
        print('   unmatched:', unm)
        for a in attempts:
            print(f"   {lines[a['line']]['id']} att{a['attempt']} cov {a['coverage']:.2f} asrdev {a['asr_offset_dev'] or 0:+.2f} envlag {a['env_lag']:+.2f} pk {a['env_lag_peak']:.2f} | {lines[a['line']]['text']}")
    jdump(res, cfg.out('analysis', 'locate.json'))
