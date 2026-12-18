"""comp: render a comped vocal on the song timeline from a decisions JSON, plus a mix over the instrumental.

decisions.json: {"units": {"L02": {"take": "T11v1", "attempt": 1, "nudge_ms": 0, "gain_db": 0},
                           "L09": {"source": "reference"},      # copy the reference lead stem for this unit
                           "L21b": {"source": "none"}}}         # silence
- Takes are placed at their located offset (+ nudge_ms; positive = later) and level-matched to the reference lead
  (per-take gain, + gain_db per unit).
- Adjacent units from the same source play through uncut. Where the source changes, the join is put at the minimum of
  max(outgoing level, incoming level) in the gap between the two units, with a short raised-cosine crossfade.
- Join mode "overlap" (decisions "joins": {"L10>L11a": {"mode": "overlap", "in_start"?: s, "out_end"?: s}}; default
  where a take and the reference meet with both voices mid-note): no cut. The outgoing voice rings to the natural end of
  its note (capped by comp.max_ring_s, and before any word that would be doubled); the incoming voice starts at its own
  onset (reference that is legato from its previous word: at the word boundary; otherwise in the silence before it).
- In instrumental gaps longer than `comp.gap_trim_s` (default 2 s) the voice is faded out after the last unit and faded
  in before the next one, so breaths/noise/unscored ad-libs in long gaps are not carried along.
- Level automation: decisions "automation" (time ranges, unit words, breaths; see automation.py). Peaks: the global trim
  is the one the comp needs without automation; anything automation pushes over is caught by a look-ahead peak limiter.
Outputs: comp/<name>_vocal.wav, comp/<name>_mix.wav (+ mp3), comp/<name>_joins.json (every join with a feasibility read).
"""
import os, subprocess
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt
from common import SR, HOP_S, load_mono, load_stereo, jdump, jload, db
from levels import take_gains
import pitch as pitchmod
import automation
import tune as tunemod
import levelmatch as lmod
import space as spacemod
import echo as echomod
import arrange as arrmod
import tone as tonemod
from common import norm_word


def band_db(x):
    """rough spectral balance: level in 3 bands (dB) of a mono snippet."""
    out = []
    for lo, hi in ((100, 500), (500, 2000), (2000, 8000)):
        y = sosfilt(butter(4, [lo, hi], btype='band', fs=SR, output='sos'), x)
        out.append(float(db(np.sqrt(np.mean(y ** 2)) + 1e-9)))
    return out


def comp(cfg, decisions=None, name=None, dry=False):
    units = cfg.lines(); sc = jload(cfg.out('analysis', 'scores.json'))
    dpath = cfg.p(decisions) if decisions else cfg.out('decisions_provisional.json')
    dfile = jload(dpath); dec = dfile['units']; dec_joins = dfile.get('joins', {})
    name = name or ('comp_provisional' if not decisions else 'comp_' + os.path.splitext(os.path.basename(dpath))[0].replace('decisions_', '').replace('decisions', 'custom'))
    opt = cfg.d.get('comp', {})
    xf = opt.get('crossfade_ms', 20) / 1000; xf_long = opt.get('crossfade_overlap_ms', 60) / 1000; gap_trim = opt.get('gap_trim_s', 2.0)
    pre_roll, post_roll = opt.get('pre_roll_s', 0.45), opt.get('post_roll_s', 0.35); max_ring = opt.get('max_ring_s', 1.2)
    gains = take_gains(cfg)
    ref = load_stereo(cfg.ref); N = len(ref) if not cfg.duration else max(len(ref), int(cfg.duration * SR))
    T = {t['id']: load_mono(t['wav']) for t in cfg.takes}
    ENV = {t['id']: pitchmod.load(cfg, t['id'])['env_db'] for t in cfg.takes}; ENV['REF'] = pitchmod.load(cfg, 'REF')['env_db']
    peak = {k: float(np.percentile(v, 95)) for k, v in ENV.items()}
    PER = pitchmod.load(cfg, 'REF')['period']; FA_ALL = jload(cfg.out('analysis', 'align.json')); FA = FA_ALL['REF']
    F0 = {t['id']: pitchmod.load(cfg, t['id'])['f0'] for t in cfg.takes}; F0['REF'] = pitchmod.load(cfg, 'REF')['f0']
    sung = {(a['take'], uid) for uid, v in sc['units'].items() for a in v['attempts']}       # which take sings which unit

    def ltas(y):
        e = np.abs(y); act = e > 10 ** ((db(np.percentile(e, 99)) - 30) / 20)
        b = []
        for lo, hi in ((100, 500), (500, 2000), (2000, 8000)):
            z = sosfilt(butter(4, [lo, hi], btype='band', fs=SR, output='sos'), y)
            b.append(float(db(np.sqrt(np.mean(z[act] ** 2)) + 1e-9)))
        return b
    TONE = {k: ltas(v) for k, v in T.items()}; TONE['REF'] = ltas(ref.mean(1))
    tone = {k: dict(low_100_500=round(v[0] - v[1], 1), high_2k_8k=round(v[2] - v[1], 1)) for k, v in TONE.items()}     # re the 0.5-2 k band

    # ---- sources: one per unit, or one per part of a unit (decision "parts"); a part/unit may borrow another unit's attempt ("from_unit")
    UN = {u['id']: u for u in units}; borrowed = []

    def wspan(u, words):
        """indices (k0, k1) of the words in unit u."""
        want = [norm_word(x) for x in words.split()]; have = [norm_word(w['w']) for w in u['words']]
        for k in range(len(have) - len(want) + 1):
            if have[k:k + len(want)] == want:
                return k, k + len(want) - 1
        raise SystemExit(f"decisions: words '{words}' not in {u['id']}")

    def reft(u, k, key):
        f = (FA.get(u['id']) or [None] * 99)[k] if k < len(FA.get(u['id']) or []) else None
        return f[key] if f and f[key] is not None else u['words'][k][key]

    def make(u, d, first, last):
        if u['source'] == 'reference' and d.get('source') != 'reference' and 'take' not in d:
            d = {'source': 'reference'}
        k0, k1 = wspan(u, d['words']) if d.get('words') else (0, len(u['words']) - 1)
        start = u['start'] if first else reft(u, k0, 's'); end = u['end'] if last else reft(u, k1, 'e')
        if d.get('source') == 'reference':
            s = dict(kind='ref', key='REF', shift=0.0, gain=float(d.get('gain_db', 0)), hold_end=end)
        elif d.get('take'):
            su = UN[d.get('from_unit', u['id'])]
            a = next((a for a in sc['units'][su['id']]['attempts'] if a['take'] == d['take'] and a['attempt'] == d.get('attempt', 1)), None)
            if a is None:
                raise SystemExit(f"decisions: {su['id']} has no attempt {d}")
            j0, j1 = wspan(su, d['words']) if d.get('words') else (0, len(su['words']) - 1)
            fa = FA_ALL.get(d['take'], {}).get(f"{su['id']}#{a['attempt']}")
            extra = 0.0
            if su['id'] != u['id']:
                # same performance at another occurrence of the text: line-start difference, refined against the reference lead at the target
                base = u['start'] - su['start']
                ta = (fa[j0]['s'] + a['offset'] if fa and fa[j0]['s'] is not None else su['words'][j0]['s']) - 0.15
                tb = (fa[j1]['e'] + a['offset'] if fa and fa[j1]['e'] is not None else su['words'][j1]['e']) + 0.15
                ts = np.arange(ta, tb, HOP_S)
                et = np.maximum(ENV[d['take']][np.clip(np.round((ts - a['offset']) / HOP_S).astype(int), 0, len(ENV[d['take']]) - 1)] - peak[d['take']], -40)
                lags = np.arange(-0.30, 0.3001, HOP_S); cc = []
                for lg in lags:
                    er = np.maximum(ENV['REF'][np.clip(np.round((ts + base + lg) / HOP_S).astype(int), 0, len(ENV['REF']) - 1)] - peak['REF'], -40)
                    cc.append(float(np.corrcoef(et, er)[0, 1]))
                best = int(np.argmax(cc)); xc = base + float(lags[best])
                on = [reft(u, k0 + i, 's') - (fa[j0 + i]['s'] + a['offset']) for i in range(j1 - j0 + 1)] if fa else []
                extra = float(d['shift_s']) if 'shift_s' in d else xc
                borrowed.append(dict(unit=u['id'], take=d['take'], from_unit=su['id'], words=d.get('words'), line_start_diff_s=round(base, 3),
                                     env_xcorr_shift_s=round(xc, 3), env_xcorr_r=round(cc[best], 2), word_onset_diffs_s=[round(float(x), 3) for x in on],
                                     shift_used_s=round(extra, 3), how='decision shift_s' if 'shift_s' in d else 'envelope cross-correlation with the reference lead'))
            sh = a['offset'] + extra + d.get('nudge_ms', 0) / 1000.0
            fin = [x for x in a['sustain'] if x['final']]
            if last and j1 == len(su['words']) - 1:
                hold = (fin[0]['take_end_song'] + extra if fin else end) + d.get('nudge_ms', 0) / 1000.0
            else:
                hold = fa[j1]['e'] + sh if fa and fa[j1]['e'] is not None else end
            s = dict(kind='take', key=d['take'], take=d['take'], shift=sh, gain=gains[d['take']] + float(d.get('gain_db', 0)), hold_end=hold,
                     attempt=a['attempt'], src_unit=su['id'], kshift=j0 - k0)
        else:
            s = dict(kind='none', key='-', shift=0.0, gain=0.0, hold_end=end)
        s.update(parent=u['id'], start=start, end=end, k0=k0, k1=k1)
        s['pre_roll'] = d.get('pre_roll_s'); s['fi'] = d.get('fade_in_ms'); s['whisper'] = bool(u.get('whisper'))
        return s

    src = []
    for u in units:
        d = dec.get(u['id'], {'source': 'none'})
        parts = d.get('parts') or [d]
        for i, pd in enumerate(parts):
            s = make(u, pd, i == 0, i == len(parts) - 1)
            s['unit'] = u['id'] if len(parts) == 1 else f"{u['id']}/{i + 1}"
            src.append(s)
    for b_ in borrowed:
        print(f"  borrowed {b_['take']} {b_['from_unit']} {b_['words'] or ''} -> {b_['unit']}: shift {b_['shift_used_s']:+.3f}s ({b_['how']}; line starts {b_['line_start_diff_s']:+.3f}, env xcorr {b_['env_xcorr_shift_s']:+.3f} r={b_['env_xcorr_r']}, word onsets {b_['word_onset_diffs_s']})")

    def env_at(s, t):
        """level (dB re that file's p95) of source s at song time t (array ok)."""
        if s['kind'] == 'none':
            return np.full(np.shape(t), -120.0)
        e = ENV[s['key']]; i = np.clip(np.round((np.asarray(t) - s['shift']) / HOP_S).astype(int), 0, len(e) - 1)
        return e[i] - peak[s['key']]

    def same(a, b):
        return a['kind'] == b['kind'] and a['key'] == b['key'] and abs(a['shift'] - b['shift']) < 1e-6 and abs(a['gain'] - b['gain']) < 1e-6

    # ---- regions: [t0, t1, source], with fades or crossfades at the edges
    regions = []; joins = []
    cur = None
    for k, s in enumerate(src):
        if s['kind'] == 'none':
            if cur:
                cur['t1'] = min(cur['hold'] + post_roll, s['start']); cur['out'] = 'fade'; regions.append(cur); cur = None
            continue
        if cur is None:
            cur = dict(src=s, t0=max(0.0, s['start'] - (pre_roll if s.get('pre_roll') is None else s['pre_roll'])), inn='fade', hold=max(s['hold_end'], s['end']), units=[s['unit']])
            if s.get('fi') is not None:
                cur['fi'] = s['fi'] / 1000
            continue
        p = cur['src']; gap = s['start'] - cur['hold']
        if same(p, s) and s['start'] - max(cur['hold'], src[k - 1]['end']) <= gap_trim:
            cur['hold'] = max(s['hold_end'], s['end']); cur['units'].append(s['unit']); cur['src'] = dict(p, hold_end=cur['hold'])
            continue
        if s['start'] - max(cur['hold'], src[k - 1]['end']) > gap_trim:              # long instrumental gap: fade out / in
            cur['t1'] = cur['hold'] + post_roll; cur['out'] = 'fade'; regions.append(cur)
            cur = dict(src=s, t0=s['start'] - (pre_roll if s.get('pre_roll') is None else s['pre_roll']), inn='fade', hold=max(s['hold_end'], s['end']), units=[s['unit']])
            if s.get('fi') is not None:
                cur['fi'] = s['fi'] / 1000
            continue
        # source change: find the join
        lo = min(src[k - 1]['end'], s['start']) - 0.12; hi = s['start'] + 0.03
        if cur['hold'] > src[k - 1]['end'] and cur['hold'] < s['start']:
            lo = min(lo, src[k - 1]['end'] - 0.12)
        if hi - lo < 0.06:
            lo = hi - 0.06
        ts = np.arange(lo, hi, 0.005)
        sm = lambda v: np.convolve(v, np.ones(5) / 5, mode='same')
        ea, eb = sm(env_at(p, ts)), sm(env_at(s, ts))
        cost = np.maximum(ea, eb) + 0.5 * np.abs(ts - (lo + hi) / 2) / max(hi - lo, 1e-3)        # mild pull to the middle
        j = int(np.argmin(cost)); tj = float(ts[j])
        jo_ = dec_joins.get(f"{src[k - 1]['unit']}>{s['unit']}", {})
        if 't' in jo_:                                         # join time given in the decisions
            tj = float(jo_['t']); j = int(np.argmin(np.abs(ts - tj)))
        # how long both sides stay quiet (< -35 dB re their p95) around the join
        quiet = (np.maximum(env_at(p, np.arange(tj, hi + 0.3, 0.005)), -200) < -35)
        tt = np.arange(lo - 0.3, hi + 0.3, 0.005)
        q = (env_at(p, tt) < -30) & (env_at(s, tt) < -30) | ((tt < tj) & (env_at(p, tt) >= -30) & False)
        # silent gap = contiguous run around tj where outgoing (after tj) and incoming (before tj) are both below -30 dB
        okm = np.where(tt >= tj, env_at(p, tt) < -30, True) & np.where(tt <= tj, env_at(s, tt) < -30, True)
        jj = int(np.argmin(np.abs(tt - tj))); a_ = jj; b_ = jj
        out_tail = env_at(p, tt); in_head = env_at(s, tt)
        both = (out_tail < -30) & (in_head < -30)
        while a_ > 0 and both[a_ - 1]:
            a_ -= 1
        while b_ < len(tt) - 1 and both[b_ + 1]:
            b_ += 1
        gap_len = float(tt[b_] - tt[a_]) if both[jj] else 0.0
        joins.append(dict(t=round(tj, 3), from_unit=src[k - 1]['unit'], to_unit=s['unit'], frm=p['key'], to=s['key'],
                          out_level_db=round(float(ea[j]), 1), in_level_db=round(float(eb[j]), 1), silent_gap_s=round(gap_len, 3),
                          window=[round(float(lo), 3), round(float(hi), 3)]))
        J = joins[-1]
        jopt = dec_joins.get(f"{J['from_unit']}>{J['to_unit']}", {})
        mixed = (p['kind'] == 'ref') != (s['kind'] == 'ref')
        mode = jopt.get('mode') or ('overlap' if mixed and min(float(ea[j]), float(eb[j])) > -22 else 'crossfade')
        J['mode'] = mode
        if mode == 'overlap':
            # two voices: the outgoing one rings out to the natural end of its note, the incoming one starts at its own onset
            prev_end = src[k - 1]['end']; notes = []
            cap = prev_end + max_ring
            if p['kind'] == 'ref':
                cap = min(cap, s['start'] - 0.01); notes.append('outgoing reference is cut before its own next word (the stem sings on)')
            elif (p['key'], s['parent']) in sung:
                cap = min(cap, s['start'] - 0.01); notes.append(f"{p['key']} also sings {s['unit']}: its ring-out is capped there to avoid doubled words")
            tt = np.arange(max(prev_end - 0.3, lo), max(cap, prev_end - 0.25), 0.005); e = env_at(p, tt)
            out_end = cap
            for i in range(len(tt)):
                if e[i] < -30 and (e[i:i + 12] < -30).all():
                    out_end = min(cap, float(tt[i]) + 0.04); break
            if s['kind'] == 'ref':
                legato = float(np.max(env_at(s, np.arange(s['start'] - 0.10, s['start'] - 0.02, 0.005)))) > -25
                if legato:      # the stem runs from its previous word straight into this one: start at the word boundary
                    w0 = next((w for w in (FA.get(s['unit']) or []) if w['s'] is not None), None)
                    hi_t = (w0['s'] if w0 else s['start'] + 0.2) + 0.05
                    tb = np.arange(s['start'] - 0.10, hi_t, 0.01)
                    per = PER[np.clip(np.round(tb / HOP_S).astype(int), 0, len(PER) - 1)]
                    bound = float(tb[int(np.argmin(per))])
                    in_start = bound - 0.02; fi = 0.025
                    notes.append(f"reference is legato into this unit: starts at the word boundary {bound:.2f}s (periodicity minimum), so its own previous word is excluded")
                else:
                    in_start = s['start'] - min(pre_roll, 0.25); fi = 0.08
            else:
                tb = np.arange(s['start'] - pre_roll, s['start'] - 0.02, 0.005); eb2 = env_at(s, tb)
                loud = np.flatnonzero(eb2 > -30)
                in_start = float(tb[loud[-1]]) + 0.03 if len(loud) else float(tb[0]); fi = 0.06
                in_start = min(in_start, s['start'] - 0.03)
                if (s['key'], src[k - 1]['parent']) in sung:
                    notes.append(f"{s['key']} also sings {src[k - 1]['unit']}: it starts in the silence after that")
            out_end = float(jopt.get('out_end', out_end)); in_start = float(jopt.get('in_start', in_start))
            J.update(in_start=round(in_start, 3), out_end=round(out_end, 3), overlap_s=round(max(0.0, out_end - in_start), 3), notes=notes)
            cur['t1'] = out_end; cur['out'] = 'fade'; cur['fo'] = 0.08; regions.append(cur)
            cur = dict(src=s, t0=in_start, inn='fade', fi=fi, hold=max(s['hold_end'], s['end']), units=[s['unit']])
            continue
        wide = max(float(ea[j]), float(eb[j])) > -22           # voices overlap: use a longer crossfade
        xl = float(jopt.get('crossfade_ms', (xf_long if wide else xf) * 1000)) / 1000
        J['crossfade_ms'] = xl * 1000
        cur['t1'] = tj; cur['out'] = 'xfade'; cur['xo'] = xl; regions.append(cur)
        cur = dict(src=s, t0=tj, inn='xfade', xi=xl, hold=max(s['hold_end'], s['end']), units=[s['unit']])
    if cur:
        cur['t1'] = min(N / SR, cur['hold'] + post_roll + 0.5); cur['out'] = 'fade'; regions.append(cur)

    # ---- level automation (decisions "automation"; see automation.py)
    auto = automation.resolve(dfile.get('automation', []), automation.Ctx(units, src, FA_ALL, ENV, F0, peak))
    for r in auto:
        if r.get('t0') is None:
            print(f"  automation skipped: {r.get('note') or r} -> {r.get('skipped')}")
        else:
            print(f"  automation {r['t0']:8.2f}-{r['t1']:8.2f} {r['db']:+5.1f} dB [{r.get('target', 'comp')}] rel {r.get('rel_db')}{' breath pk ' + str(r['breath_peak_db_re_loud']) if 'breath_peak_db_re_loud' in r else ''} | {r.get('unit') or ''} {r.get('words') or ''} {r.get('note') or ''}{' (SKIP flag)' if r.get('skip') else ''}")
    # ---- level_match (decisions "level_match"; see levelmatch.py): gain curve for take layers, built before the rides
    LM = None; LMREP = None; auto_all = auto
    if dfile.get('level_match') and float(dfile['level_match'].get('strength', lmod.DEF['strength'])) > 0:
        LP = dict(lmod.DEF, **dfile['level_match']); used = {s['key'] for s in src if s['kind'] == 'take'}
        BAND = {k: lmod.band_env(T[k]) for k in used}; BAND['REF'] = lmod.band_env(ref.mean(1))
        cdb, LMREP = lmod.build(automation.Ctx(units, src, FA_ALL, ENV, F0, peak), units, BAND, F0, LP, int(N / SR / HOP_S) + 1)
        LM = (10 ** (np.interp(np.arange(N) / SR, np.arange(len(cdb)) * HOP_S, cdb) / 20)).astype(np.float32)
        if LP.get('trim_automation', True):
            auto, LMREP['automation_trim'] = lmod.trim_automation(auto, cdb)
            for r in LMREP['automation_trim']:
                if r['action'] != 'kept':
                    print(f"  ride {r['unit']} {r['words'] or ''} {r['ride_db']:+.1f}: level_match {r['level_match_db']:+.1f} -> {r['action']} ({r['new_db']:+.1f})")
        print(f"  level_match: {len(LMREP['words'])} words, {sum(1 for w in LMREP['words'] if w['capped'])} capped; line contour rms diff {LMREP['line_contour']['rms_diff_before']} -> {LMREP['line_contour']['rms_diff_after']} dB")
    if dry:
        return dict(automation=auto, level_match=LMREP)
    AC = automation.curves(auto, N)

    def audio(s, a, b):
        """source s audio for song samples [a,b), stereo, gain applied."""
        n = b - a
        if s['kind'] == 'ref':
            x = np.zeros((n, 2), np.float32); s0, s1 = max(a, 0), min(b, len(ref)); x[s0 - a:s1 - a] = ref[s0:s1]
        else:
            y = T[s['key']]; sh = int(round(s['shift'] * SR)); m = np.zeros(n, np.float32)
            s0, s1 = max(a - sh, 0), min(b - sh, len(y))
            if s1 > s0:
                m[s0 - (a - sh):s1 - (a - sh)] = y[s0:s1]
            x = np.stack([m, m], 1)
        return x * 10 ** (s['gain'] / 20)

    extras = [x for x in dfile.get('extra_regions', []) if x.get('enabled', True)]
    # ---- light pitch correction of take regions (decisions "tune"; see tune.py)
    TP = None; TCACHE = {}; TREP = dict(units={}, notes=[], regions=[])
    if dfile.get('tune') and float(dfile['tune'].get('strength', tunemod.DEF['strength'])) > 0:
        TP = dict(tunemod.DEF, **dfile['tune']); TP['scale'] = tunemod.song_scale(F0['REF'])
        TREP['params'] = {k: v for k, v in TP.items()}

    def tuned(r, a, b, x):
        key = (a, b)
        if key in TCACHE:
            return TCACHE[key]
        s = r['src']; nf = (b - a) // int(HOP_S * SR); ts = a / SR + np.arange(nf) * HOP_S
        ft = F0[s['key']]; it = np.round((ts - s['shift']) / HOP_S).astype(int); okk = (it >= 0) & (it < len(ft))
        f_take = np.full(nf, np.nan); f_take[okk] = ft[it[okk]]
        ir = np.clip(np.round(ts / HOP_S).astype(int), 0, len(F0['REF']) - 1); f_ref = F0['REF'][ir].astype(float)
        pieces = [p for p in src if p['unit'] in r['units']]
        uof = np.array([min(range(len(pieces)), key=lambda i: 0 if pieces[i]['start'] <= t <= pieces[i]['end'] else min(abs(t - pieces[i]['start']), abs(t - pieces[i]['end']))) for t in ts]) if nf else np.zeros(0, int)
        st = np.zeros(nf); prm = {}
        for i, p in enumerate(pieces):
            uid = p['parent']; pu = TP['per_unit'].get(uid, {})
            on = (TP['units'] == 'all' or uid in TP['units']) and uid not in TP['skip'] and pu is not False and not p.get('whisper')   # whispered units are never tuned
            prm[i] = dict(TP, **(pu or {})) if on else None
            st[uof == i] = float(prm[i]['strength']) if on else 0.0
        if not st.any():
            TCACHE[key] = x; return x
        curve = np.zeros(nf); recs_all = []
        for i, p in enumerate(pieces):                       # plan per unit so per-unit parameters apply
            if prm[i] is None:
                continue
            m = uof == i; ft_i = np.where(m, f_take, np.nan)
            cv, recs = tunemod.plan(ft_i, f_ref, st, TP['scale'], prm[i]); curve += cv
            for q in recs:
                q.update(unit=p['unit'], take=s['key'], t0=round(float(ts[q['a']]), 2), t1=round(float(ts[min(q['b'], nf - 1)]), 2)); q.pop('a'); q.pop('b')
            recs_all += recs
        mono = x[:, 0].copy()
        y, inf = tunemod.psola(mono, curve, f_take)
        fn, pn, _ = pitchmod.track(y, *cfg.d.get('f0_range', [70, 900]), 0.3)
        fn = np.where(pn >= cfg.d.get('f0_periodicity', 0.3), fn, np.nan)[:nf]; fn = np.pad(fn, (0, nf - len(fn)), constant_values=np.nan)
        fn = np.where(np.isnan(f_take), np.nan, fn)          # same voiced frames as before, for a like-for-like comparison
        for i, p in enumerate(pieces):
            if prm[i] is None:
                continue
            m = (uof == i) & (ts >= p['start'] - 0.1) & (ts <= max(p['hold_end'], p['end']) + 0.1)
            b0, b1 = tunemod.pitch_stats(np.where(m, f_take, np.nan), f_ref), tunemod.pitch_stats(np.where(m, fn, np.nan), f_ref)
            rs = [q for q in recs_all if q['unit'] == p['unit'] and 'shift_cents' in q]
            sa, sb = int(max(0, (p['start'] - 0.1 - a / SR) * SR)), int(min(len(mono), (max(p['hold_end'], p['end']) + 0.1 - a / SR) * SR))
            TREP['units'][p['unit']] = dict(take=s['key'], strength=prm[i]['strength'], before=b0, after=b1, notes_shifted=len(rs), notes_total=len([q for q in recs_all if q['unit'] == p['unit']]),
                                            mean_abs_shift_cents=round(float(np.mean([abs(q['shift_cents']) for q in rs])), 1) if rs else 0.0,
                                            max_abs_shift_cents=round(float(max([abs(q['shift_cents']) for q in rs])), 1) if rs else 0.0,
                                            shifted_ms=int(sum(q['ms'] for q in rs)), checks=tunemod.checks(mono[sa:sb], y[sa:sb]) if sb - sa > SR // 2 else None)
        for q in recs_all:                                    # achieved shift per corrected note (tracker on the result)
            if 'shift_cents' in q:
                m = (ts >= q['t0']) & (ts < q['t1']) & ~np.isnan(fn) & ~np.isnan(f_take)
                q['achieved_cents'] = round(float(np.median(1200 * np.log2(fn[m] / f_take[m]))), 1) if m.sum() > 3 else None
        TREP['notes'] += recs_all; TREP['regions'].append(dict(t0=round(a / SR, 2), t1=round(b / SR, 2), take=s['key'], **inf, checks=tunemod.checks(mono, y)))
        TCACHE[key] = np.stack([y, y], 1).astype(np.float32)
        return TCACHE[key]

    def render(with_auto, only_take=False):
        out = np.zeros((N, 2), np.float32)
        for r in regions:
            if only_take and r['src']['kind'] != 'take':
                continue
            xi, xo = r.get('xi', xf), r.get('xo', xf)
            a = int(round((r['t0'] - (xi / 2 if r['inn'] == 'xfade' else 0)) * SR)); b = int(round((r['t1'] + (xo / 2 if r['out'] == 'xfade' else 0)) * SR))
            a = max(a, 0); b = min(b, N)
            if b <= a:
                continue
            x = audio(r['src'], a, b)
            if TP and r['src']['kind'] == 'take':
                x = tuned(r, a, b, x)
            if LM is not None and r['src']['kind'] == 'take':
                x = x * LM[a:b, None]
            ni = min(int((xi if r['inn'] == 'xfade' else r.get('fi', 0.08)) * SR), len(x) // 2); no = min(int((xo if r['out'] == 'xfade' else r.get('fo', 0.25)) * SR), len(x) // 2)
            if ni > 0:
                x[:ni] *= (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ni, dtype=np.float32)))[:, None]
            if no > 0:
                x[-no:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, no, dtype=np.float32)))[:, None]
            if with_auto:
                for tg in ('comp', 'reference' if r['src']['kind'] == 'ref' else 'take'):
                    if tg in AC:
                        x *= AC[tg][a:b, None]
            out[a:b] += x
            r['samples'] = [a, b]
        for xr in ([] if only_take else extras):            # stretches of the reference stem kept on top of the comp (delay throws, ad libs)
            a, b = max(0, int(xr['t0'] * SR)), min(len(ref), int(xr['t1'] * SR))
            x = ref[a:b] * 10 ** (float(xr.get('gain_db', 0)) / 20)
            if xr.get('hp_hz') or xr.get('lp_hz'):       # band-limited slice (zero-phase, so it stays in phase with a full-band region under it)
                from scipy.signal import butter, sosfiltfilt
                p0, p1 = max(0, a - SR // 4), min(len(ref), b + SR // 4); z = ref[p0:p1]
                if xr.get('hp_hz'):
                    z = sosfiltfilt(butter(4, float(xr['hp_hz']), btype='high', fs=SR, output='sos'), z, axis=0)
                if xr.get('lp_hz'):
                    z = sosfiltfilt(butter(4, float(xr['lp_hz']), btype='low', fs=SR, output='sos'), z, axis=0)
                x = (z[a - p0:b - p0] * 10 ** (float(xr.get('gain_db', 0)) / 20)).astype(np.float32)
            ni, no = min(int(xr.get('fade_in_ms', 40) / 1000 * SR), len(x) // 2), min(int(xr.get('fade_out_ms', 60) / 1000 * SR), len(x) // 2)
            x[:ni] *= (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ni, dtype=np.float32)))[:, None]; x[-no:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, no, dtype=np.float32)))[:, None]
            if with_auto:
                for tg in ('comp', 'reference'):
                    if tg in AC:
                        x = x * AC[tg][a:b, None]
            out[a:b] += x
        return out
    out = render(bool(AC))

    # ---- join feasibility: level and tone on both sides of each join
    for j in joins:
        a = int(j['t'] * SR); w = int(1.2 * SR)
        A, B = out[max(0, a - w):a].mean(1), out[a:a + w].mean(1)
        la = db(np.sqrt(np.mean(A[np.abs(A) > 10 ** (-50 / 20)] ** 2)) + 1e-9) if (np.abs(A) > 10 ** (-50 / 20)).any() else -120
        lb = db(np.sqrt(np.mean(B[np.abs(B) > 10 ** (-50 / 20)] ** 2)) + 1e-9) if (np.abs(B) > 10 ** (-50 / 20)).any() else -120
        j['level_jump_db'] = round(float(lb - la), 1)                    # sung level just after vs just before (1.2 s each; includes musical dynamics)
        j['tone_jump_db'] = dict(low=round(tone[j['to']]['low_100_500'] - tone[j['frm']]['low_100_500'], 1),
                                 high=round(tone[j['to']]['high_2k_8k'] - tone[j['frm']]['high_2k_8k'], 1))   # long-term balance of the two sources
        worst = max(j['out_level_db'], j['in_level_db'])
        if j.get('mode') == 'overlap':
            j['read'] = f"overlap: outgoing rings to {j['out_end']:.2f}s, incoming from {j['in_start']:.2f}s, both sounding for {j['overlap_s']:.2f}s" + (' | ' + '; '.join(j['notes']) if j['notes'] else '')
            continue
        j['read'] = ('legato handoff: both voices are mid-note (no gap exists between these lines); 60 ms crossfade - listen, or give both units to one source' if min(j['out_level_db'], j['in_level_db']) > -16 else
                     'clean: both voices silent at the join' if worst < -35 else
                     'ok: low-level tail/onset under the crossfade' if worst < -22 else
                     'audible overlap: a voice is still sounding at the join - listen / nudge')
        if j['frm'] != j['to'] and 'REF' in (j['frm'], j['to']):
            j['read'] += '; wet reference <-> dry take (reverb tail will stop/start here)'

    os.makedirs(cfg.out('comp', 'x'), exist_ok=True); os.rmdir(cfg.out('comp', 'x'))
    pk = float(np.abs(out).max())
    trim_db = 0.0; lim = None
    pk_plain = float(np.abs(render(False)).max()) if AC else pk
    fixed = dfile.get('trim_db', opt.get('trim_db'))
    if fixed is not None:               # fixed overall trim (decisions or config comp.trim_db): keeps the vocal/backing balance the same between versions
        trim_db = float(fixed); out *= 10 ** (trim_db / 20)
    elif pk_plain > 0.98:               # keep headroom: scale the whole comp (the same trim as without automation)
        trim_db = float(db(0.98 / pk_plain)); out *= 0.98 / pk_plain
    ECREP = None; ARREP = {}; TNREP = None
    need_dry = any(dfile.get(k) for k in ('echoes', 'replies', 'reflections', 'doubles', 'tone', 'space'))
    dry_take = render(bool(AC), only_take=True)[:, 0] * 10 ** (trim_db / 20) if need_dry else None      # the take layers as they sit in the comp
    CX = automation.Ctx(units, src, FA_ALL, ENV, F0, peak)
    if dfile.get('tone') and dfile['tone'].get('enabled', True):              # EQ / parallel compression on the sung take layer (see tone.py)
        TN = dfile['tone']; mask = np.zeros(N, np.float32); byp = set(TN.get('bypass', []))
        for s_ in src:
            if s_['kind'] == 'take':
                w_ = arrmod._win(N, s_['start'] - 0.3, max(s_.get('hold_end', s_['end']), s_['end']) + 0.5, 0.08)
                mask = np.maximum(mask, w_) if not (s_.get('whisper') or s_['parent'] in byp) else mask
        for s_ in src:
            if s_['kind'] == 'take' and (s_.get('whisper') or s_['parent'] in byp):
                mask *= 1 - arrmod._win(N, s_['start'] - 0.25, max(s_.get('hold_end', s_['end']), s_['end']) + 0.45, 0.08)
        toned, TNREP = tonemod.apply(dry_take, mask, TN); out += (toned - dry_take)[:, None]
        TNREP['bypassed_units'] = sorted({s_['parent'] for s_ in src if s_['kind'] == 'take' and (s_.get('whisper') or s_['parent'] in byp)})
        print(f"  tone: {TNREP}")
    if any(e.get('enabled', True) for e in dfile.get('echoes', [])):         # repeats of a word she sang (see echo.py)
        ec, ECREP = echomod.build(dry_take, CX, dfile['echoes'], N, dfile.get('space', {}).get('damping', 0.3))
        out += ec
    if dfile.get('replies'):                                                  # delay answers on word ends (see arrange.py)
        y_, ARREP['replies'] = arrmod.replies(dry_take, CX, dfile['replies'], N); out += y_
    if dfile.get('reflections') and dfile['reflections'].get('enabled', True):
        y_, ARREP['reflections'] = arrmod.reflections(dry_take, CX, src, dfile['reflections'], N); out += y_
    if dfile.get('doubles'):
        UNI = {u['id']: u for u in units}

        def tune_prm(uid):
            if not TP:
                return None
            pu = TP['per_unit'].get(uid, {})
            on = (TP['units'] == 'all' or uid in TP['units']) and uid not in TP['skip'] and pu is not False and not UNI[uid].get('whisper')
            return dict(TP, **(pu or {})) if on else None
        H = dict(alt=lambda uid, tk, att: make(UNI[uid], dict(take=tk, attempt=att, nudge_ms=0, gain_db=0), True, True), audio=audio, F0=F0, FA=FA_ALL, tune_prm=tune_prm, scale=TP['scale'] if TP else None)
        y_, ARREP['doubles'] = arrmod.doubles(dry_take, CX, dfile['doubles'], N, H); out += y_
    SPREP = None
    if dfile.get('space') and dfile['space'].get('enabled', True):           # stereo returns on the take layers (see space.py)
        import pyloudnorm
        SPC = dfile['space']
        sc_curve = None
        if SPC.get('send_automation'):
            sa = automation.resolve(SPC['send_automation'], automation.Ctx(units, src, FA_ALL, ENV, F0, peak))
            sc_curve = automation.curves([dict(r, target='comp') for r in sa], N).get('comp')
        ret, SPREP = spacemod.apply(dry_take, src, SPC, sc_curve)
        meter = pyloudnorm.Meter(SR); l_dry = meter.integrated_loudness(out.astype(np.float64)); wet = out + ret
        l_wet = meter.integrated_loudness(wet.astype(np.float64)); comp_db = (l_dry - l_wet) if SPC.get('loudness_match', True) else 0.0
        out = (wet * 10 ** (comp_db / 20)).astype(np.float32)
        mono = np.repeat(out.mean(1, keepdims=True), 2, 1)
        SPREP.update(lufs_dry=round(l_dry, 2), lufs_with_returns=round(l_wet, 2), loudness_compensation_db=round(comp_db, 2), lufs_out=round(meter.integrated_loudness(out.astype(np.float64)), 2),
                     lufs_out_mono_fold=round(meter.integrated_loudness(mono.astype(np.float64)), 2),
                     returns_rms_db_re_vocal=round(float(10 * np.log10(np.mean(ret ** 2) / np.mean((out / 10 ** (comp_db / 20) - ret) ** 2 + 1e-20) + 1e-20)), 1),
                     returns_mono_fold_change_db=round(float(10 * np.log10(np.mean(ret.mean(1) ** 2) / (np.mean(ret ** 2) + 1e-20) + 1e-20)), 1))
        print(f"  space: {len(SPREP['buses'])} buses; LUFS dry {l_dry:.2f} -> with returns {l_wet:.2f}, compensation {comp_db:+.2f} dB; mono fold {SPREP['lufs_out_mono_fold']:.2f}")
    if dfile.get('balance_db'):            # whole vocal against the backing, after everything else
        out *= 10 ** (float(dfile['balance_db']) / 20)
    if float(np.abs(out).max()) > 0.98:  # automation pushed a few peaks over: limit only those (overall loudness untouched)
        from scipy.ndimage import minimum_filter1d, uniform_filter1d
        need = np.minimum(1.0, 0.975 / np.maximum(np.abs(out).max(1), 1e-9))
        g = uniform_filter1d(minimum_filter1d(need, int(0.012 * SR)), int(0.006 * SR))
        lim = dict(limited_ms=round(float((g < 0.999).sum() / SR * 1000), 1), max_reduction_db=round(float(db(g.min())), 2),
                   at_s=[round(float(t), 2) for t in np.flatnonzero(np.diff((g < 0.999).astype(np.int8)) == 1)[:20] / SR])
        out *= g[:, None].astype(np.float32)
    vocal = cfg.out('comp', name + '_vocal.wav'); sf.write(vocal, out, SR, subtype='PCM_24')
    files = [vocal]
    if cfg.inst:
        inst = load_stereo(cfg.inst); n = min(len(inst), N); mix = np.zeros((N, 2), np.float32); mix[:n] = inst[:n]; mix += out
        mg = dfile.get('mix_gain', opt.get('mix_gain'))      # fixed gain of (backing + vocal): the same in every version, so mixes compare like for like
        if mg is not None:
            mix *= float(mg)
        mp = float(np.abs(mix).max())
        if mp > 0.99:
            if mg is not None:
                print(f"  WARNING: mix peaks at {mp:.3f} with mix_gain {mg}: scaled down to 0.99")
            mix *= 0.99 / mp
        mixf = cfg.out('comp', name + '_mix.wav'); sf.write(mixf, mix, SR, subtype='PCM_24'); files.append(mixf)
    for f in files:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f, '-c:a', 'libmp3lame', '-b:a', '192k', f[:-4] + '.mp3'], check=True)
    info = dict(decisions=dpath, take_gain_db=gains, long_term_tone_db_re_mid=tone, vocal_peak=round(pk, 3), global_trim_db=round(trim_db, 2), peak_limiter=lim, automation=auto, crossfade_ms=xf * 1000,
                borrowed=borrowed, extra_regions=extras, tune=(TREP if TP else None), level_match=LMREP, space=SPREP, echoes=ECREP, arrange=ARREP, tone=TNREP, balance_db=dfile.get('balance_db'), automation_before_level_match=(auto_all if LMREP and 'automation_trim' in LMREP else None), regions=[dict(t0=round(r['t0'], 3), t1=round(r['t1'], 3), source=r['src']['key'], units=r['units'], edge_in=r['inn'], edge_out=r['out']) for r in regions],
                joins=joins, files=[os.path.relpath(f, cfg.work) for f in files])
    jdump(info, cfg.out('comp', name + '_joins.json'))
    print(f"comp {name}: {len(regions)} regions, {len(joins)} joins, vocal peak {pk:.2f}")
    for j in joins:
        print(f"  {j['t']:8.2f}s {j['from_unit']:>5}({j['frm']}) -> {j['to_unit']:<5}({j['to']}) out {j['out_level_db']:6.1f} in {j['in_level_db']:6.1f} gap {j['silent_gap_s']:.2f}s {j.get('mode', '')} "
              f"lvl {j['level_jump_db']:+.1f} tone lo {j['tone_jump_db']['low']:+.1f} hi {j['tone_jump_db']['high']:+.1f} | {j['read']}")
    return info
