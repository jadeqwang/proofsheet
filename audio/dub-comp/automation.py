"""Level automation for comp: decisions "automation": [ ... ] on the song timeline.

Entry forms (db > 0 louder, < 0 quieter):
  {"t0": 92.0, "t1": 92.2, "db": -6, "target": "comp"}                    explicit range
  {"unit": "L41", "words": "Keep", "db": 4}                               word(s) of a unit, timed from the forced alignment of the
  {"unit": "L16", "words": "Resting", "part": [0, 0.5], "db": 3}          take actually picked for that unit (+ its offset/nudge);
  {"unit": "V1b", "db": 2}                                                "part" = fraction of the word span; no words = whole unit
  {"breath": {"after": ["L11a", "culture,"], "before": ["L11b", "that's"]}, "db": -6}
                                                                           the inhale between two words: the longest unvoiced,
                                                                           above-noise-floor run in that gap (of the incoming source)
Optional on every entry: "target": "comp" (default; the whole comped vocal) | "take" (only take layers) | "reference" (only
reference-stem layers) - matters where two voices overlap; "ramp_ms" (default 40); "note"; "snap": false to keep exact edges.
Edges are moved up to 60 ms to the nearest level minimum of the source so ramps sit in quiet moments.
resolve() returns the entries with t0/t1 filled in, plus rel_db = level of that range relative to its unit's sung level.
"""
import numpy as np
from common import SR, HOP_S, norm_word


def _pmean(e):
    return float(10 * np.log10(np.mean(10 ** (np.asarray(e, float) / 10)) + 1e-12)) if len(e) else -120.0


class Ctx:
    """What resolve needs from comp: units, sources (one per unit, or one per part of a unit), alignments, envelopes, f0."""
    def __init__(self, units, src, fa_all, ENV, F0, peak):
        self.units = {u['id']: u for u in units}; self.pieces = {}
        for s in src:
            self.pieces.setdefault(s.get('parent', s['unit']), []).append(s)
        self.fa, self.ENV, self.F0, self.peak = fa_all, ENV, F0, peak

    def at(self, uid, t):
        """the source that sings unit uid at song time t (parts change between their words)."""
        P = self.pieces[uid]; t = float(np.mean(t))
        for a, b in zip(P, P[1:]):
            if t < (a['end'] + b['start']) / 2:
                return a
        return P[-1]

    def words(self, uid):
        """[(word, start, end)] of the unit in song time, each word from the alignment of the source that sings it."""
        u = self.units[uid]; out = []
        for k, w in enumerate(u['words']):
            s = next((p for p in self.pieces[uid] if p['k0'] <= k <= p['k1']), self.pieces[uid][-1])
            if s['kind'] == 'take':
                fa = self.fa.get(s['key'], {}).get(f"{s.get('src_unit', uid)}#{s.get('attempt', 1)}"); sh = s['shift']; kk = k + s.get('kshift', 0)
            else:
                fa = self.fa['REF'].get(uid); sh = 0.0; kk = k
            f = fa[kk] if fa and 0 <= kk < len(fa) and fa[kk]['s'] is not None else None
            out.append((w['w'], f['s'] + sh, f['e'] + sh) if f else (w['w'], w['s'], w['e']))
        return out

    def env(self, uid, t):
        s = self.at(uid, t)
        if s['kind'] == 'none':
            return np.full(np.shape(t), -120.0)
        e = self.ENV[s['key']]; i = np.clip(np.round((np.asarray(t) - s['shift']) / HOP_S).astype(int), 0, len(e) - 1)
        return e[i]

    def voiced(self, uid, t):
        s = self.at(uid, t); f = self.F0[s['key']]
        i = np.clip(np.round((np.asarray(t) - s['shift']) / HOP_S).astype(int), 0, len(f) - 1)
        return ~np.isnan(f[i])

    def find(self, uid, words):
        W = self.words(uid); want = [norm_word(x) for x in words.split()]; have = [norm_word(w[0]) for w in W]
        for k in range(len(have) - len(want) + 1):
            if have[k:k + len(want)] == want:
                return W[k][1], W[k + len(want) - 1][2], k, k + len(want) - 1
        raise SystemExit(f"automation: words '{words}' not found in {uid} ({' '.join(w[0] for w in W)})")

    def snap(self, uid, t, lo, hi):
        ts = np.arange(t + lo, t + hi + 1e-6, 0.005)
        return float(ts[int(np.argmin(self.env(uid, ts)))])


def resolve(entries, cx):
    out = []
    for e in entries:
        r = dict(e); uid = None
        if 'breath' in e:
            (ua, wa), (ub, wb) = (list(e['breath']['after']) + [None])[:2], (list(e['breath']['before']) + [None])[:2]
            ta = cx.find(ua, wa)[1] if wa else cx.words(ua)[-1][2] if cx.words(ua) else cx.units[ua]['end']
            tb = cx.find(ub, wb)[0] if wb else cx.words(ub)[0][1] if cx.words(ub) else cx.units[ub]['start']
            uid = ub
            ts = np.arange(ta, tb, HOP_S)
            if len(ts) < 4:
                r.update(t0=None, t1=None, skipped=f'no gap between the two words ({ta:.2f}-{tb:.2f})'); out.append(r); continue
            ev = cx.env(ub, ts); s = cx.at(ub, ts); floor = float(np.percentile(cx.ENV[s['key']], 5)) if s['kind'] != 'none' else -120
            br = (~cx.voiced(ub, ts)) & (ev > floor + 8)
            best = None; k = 0
            while k < len(br):
                if br[k]:
                    m = k
                    while m + 1 < len(br) and (br[m + 1] or (m + 2 < len(br) and br[m + 2]) or (m + 5 < len(br) and br[m + 1:m + 6].any())):
                        m += 1
                    if best is None or m - k > best[1] - best[0]:
                        best = (k, m)
                    k = m + 1
                else:
                    k += 1
            if best is None or (best[1] - best[0]) * HOP_S < 0.06:
                r.update(t0=None, t1=None, skipped=f'no breath-like (unvoiced, above the noise floor) segment found in {ta:.2f}-{tb:.2f}s'); out.append(r); continue
            t0, t1 = max(float(ts[best[0]]) - 0.02, ta - 0.02), min(float(ts[best[1]]) + 0.03, tb - 0.02)
            r['breath_peak_db_re_loud'] = round(float(ev[best[0]:best[1] + 1].max() - cx.peak[s['key']]), 1)
            r['window'] = [round(float(ta), 2), round(float(tb), 2)]
        elif 't0' in e:
            t0, t1 = float(e['t0']), float(e['t1'])
        else:
            uid = e['unit']; u = cx.units[uid]; s = cx.pieces[uid][-1]
            if e.get('words'):
                t0, t1, k0, k1 = cx.find(uid, e['words'])
                if e.get('part'):
                    a, b = e['part']; t0, t1 = t0 + a * (t1 - t0), t0 + b * (t1 - t0)
                if e.get('snap', True):
                    if not e.get('part') or e['part'][0] == 0:
                        t0 = cx.snap(uid, t0, -0.06, 0.02)
                    if not e.get('part') or e['part'][1] == 1:
                        t1 = cx.snap(uid, t1, -0.02, 0.06)
            else:
                W = cx.words(uid)
                t0 = min(u['start'], W[0][1] if W else u['start']) - 0.08; t1 = max(s.get('hold_end', u['end']), u['end']) + 0.10
        if uid is not None and 'breath' not in e and cx.at(uid, [t0, t1])['kind'] != 'none':
            u = cx.units[uid]; W = cx.words(uid)
            ua, ub_ = (W[0][1] if W else u['start']), max(cx.pieces[uid][-1].get('hold_end', u['end']), u['end'])
            eu = cx.env(uid, np.arange(ua, ub_, HOP_S)); ew = cx.env(uid, np.arange(t0, t1, HOP_S))
            act = eu > np.percentile(eu, 95) - 25
            r['rel_db'] = round(_pmean(ew[ew > np.percentile(eu, 95) - 30]) - _pmean(eu[act]), 1) if len(ew) else None
            r['source'] = cx.at(uid, [t0, t1])['key']
        r.update(t0=round(float(t0), 3), t1=round(float(t1), 3))
        out.append(r)
    return out


def curves(resolved, N):
    """dB automation curves per target -> linear gain arrays {'comp','take','reference'} (None when unused)."""
    cur = {}
    for r in resolved:
        if r.get('t0') is None or r.get('skip'):
            continue
        tg = r.get('target', 'comp')
        c = cur.setdefault(tg, np.zeros(N, np.float32))
        ramp = int(r.get('ramp_ms', 40) / 1000 * SR); a, b = int(r['t0'] * SR), int(r['t1'] * SR)
        ramp = max(8, min(ramp, max(8, (b - a))))
        a0, b1 = max(0, a - ramp // 2), min(N, b + ramp // 2)
        seg = np.ones(b1 - a0, np.float32)
        up = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ramp))).astype(np.float32)
        n1 = min(ramp, len(seg)); seg[:n1] = up[:n1]; seg[-n1:] = np.minimum(seg[-n1:], up[::-1][-n1:])
        c[a0:b1] += seg * float(r['db'])
    return {k: (10 ** (v / 20)).astype(np.float32) for k, v in cur.items()}
