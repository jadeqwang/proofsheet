"""echoes: repeats of a word the singer already sang in the comp (decisions "echoes") - a delay throw made from her own
voice instead of keeping the reference's. The sung word itself is not touched. Engine: pedalboard filters and the space
reverb bus (space.py); this module only cuts the copy, places and levels it.

  "echoes": [{"id": "E22own", "unit": "L22", "word": "match?",
              "times": [144.98, 145.752, ...]  |  {"t0": 145.0, "every_s": 0.605, "until": 154.0},   (onset of each repeat, song s)
              "end_s": 154.0,              all repeats are faded out by here; a repeat that would not fit complete is dropped
              "max_len_s": 0.55,           longest copy. A longer word is shortened, never time-stretched:
              "shorten": "cut_middle",     "cut_middle" = start of the word, then its closing consonant; "fade" = start only, faded
              "tail": {"db": -6, "max_s": 0.22},    the unvoiced end of the word (CH, S, T): quieter and at most this long
              "hp_hz": 350, "lp_hz": 3600,  band of the repeats (mono, centred)
              "levels": {"first_db": -6, "step_db": -3, "floor_db": -18}  |  [-6, -9, ...],     floor_db null = plain falling
              "reverb": {"decay_s": 1.3, "return_db": -13, "predelay_ms": 20, "hp_hz": 350, "lp_hz": 3000},   (optional)
              "onset_fade": {"from_repeat": 2, "ms": 45},   later copies fade in (softer consonant onset)
              "allow_partial_last": true, "end_fade_ms": 120,    a last repeat that does not fit is kept and faded out at end_s
              "enabled": true}]

- The copy is cut from the take layer as it sits in the comp (same tuning, rides and level), from the word's aligned onset
  to where it has died away (35 dB under its peak, at most 0.3 s after the aligned end), so a breath after it is left out.
- Level: dB of the repeat's voiced part relative to the sung word's voiced part (the band-limit loss is made up).
"""
import numpy as np
from common import SR
import space as spacemod
HOP = 0.01


def _fade(x, n_in, n_out):
    x = x.copy(); n_in, n_out = min(n_in, len(x) // 2), min(n_out, len(x) // 2)
    if n_in > 0:
        x[:n_in] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n_in))
    if n_out > 0:
        x[-n_out:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n_out))
    return x


def build(dry_take, cx, entries, N, damp=0.3):
    """dry_take: (N,) mono take layers as in the comp -> (stereo (N,2) of repeats + their reverb, report list)."""
    out = np.zeros((N, 2), np.float32); rep = []
    rms = lambda x: float(np.sqrt(np.mean(np.square(x)) + 1e-20))
    for e in entries:
        if not e.get('enabled', True):
            continue
        w0, w1, _, _ = cx.find(e['unit'], e['word'])
        a = int(w0 * SR); seg = dry_take[a:int((w1 + 0.3) * SR)]
        env = np.sqrt(np.convolve(seg ** 2, np.ones(480) / 480, 'same')); thr = env.max() * 10 ** (-35 / 20)
        i_fa = int((w1 - w0) * SR); below = np.flatnonzero(env[i_fa:] < thr)
        n = i_fa + (int(below[0]) if len(below) else len(seg) - i_fa)
        t = w0 + np.arange(0, n / SR, HOP); v = cx.voiced(e['unit'], t)
        last_v = int(np.flatnonzero(v)[-1]) if v.any() else len(v) - 1
        nv = min(n, int((last_v + 1) * HOP * SR))                        # end of the voiced part = start of the unvoiced tail
        word = seg[:n].astype(np.float64); T = dict(db=-6.0, max_s=0.22); T.update(e.get('tail') or {})
        tail = _fade(word[nv:nv + int(T['max_s'] * SR)], int(0.005 * SR), int(0.08 * SR)) * 10 ** (T['db'] / 20) if n - nv > int(0.02 * SR) else np.zeros(0)
        maxn = int(float(e.get('max_len_s', 0.55)) * SR); mode = e.get('shorten', 'cut_middle')
        if nv + len(tail) <= maxn:
            copy = np.concatenate([word[:nv], tail]); nh = nv; how = 'whole word'
        elif mode == 'fade' or not len(tail):
            nh = maxn; copy = _fade(word[:maxn], 0, int(0.08 * SR)); how = 'start of the word only, faded (no closing consonant)'
        else:
            nh = maxn - len(tail); xf = int(0.05 * SR)
            copy = np.concatenate([_fade(word[:nh], 0, xf), tail]); how = 'start of the word, 50 ms fade, then its closing consonant (middle of the held vowel left out)'
        copy = _fade(copy, int(0.003 * SR), 0)
        m = np.zeros((2, len(copy) + SR // 2), np.float32); m[:, :len(copy)] = copy
        filt = spacemod._filt(m, e.get('hp_hz', 350), e.get('lp_hz', 3600))[0]
        nvh = min(nh, nv); makeup = rms(word[:nvh]) / rms(filt[:nvh])
        filt = filt[:len(copy) + int(0.03 * SR)] * makeup
        tm = e['times']
        if isinstance(tm, dict):
            tm = list(np.arange(tm['t0'], tm.get('until', e.get('end_s', N / SR)), tm['every_s']))
        end = float(e.get('end_s', N / SR)); times = [float(x) for x in tm if x + len(copy) / SR <= end + 0.03 or (e.get('allow_partial_last') and x < end - 0.15)]
        OF = e.get('onset_fade') or {}
        L = e.get('levels', dict(first_db=-6, step_db=-3, floor_db=-18))
        lv = [float(x) for x in L][:len(times)] if isinstance(L, list) else [max(L['first_db'] + k * L['step_db'], L['floor_db'] if L.get('floor_db') is not None else -200) for k in range(len(times))]
        times = times[:len(lv)]; dry = np.zeros(N, np.float32)
        for q, (t0, g) in enumerate(zip(times, lv)):
            i = int(round(t0 * SR)); x = filt[:max(0, min(len(filt), N - i))]
            if OF and q + 1 >= int(OF.get('from_repeat', 2)):             # soften the consonant onset of later copies
                x = _fade(x, int(float(OF.get('ms', 45)) / 1000 * SR), 0)
            dry[i:i + len(x)] += (x * 10 ** (g / 20)).astype(np.float32)
        i_end = int(end * SR); nf = int(float(e.get('end_fade_ms', 60)) / 1000 * SR); dry[i_end - nf:i_end] *= np.linspace(1, 0, nf) ** 2; dry[i_end:] = 0
        out += dry[:, None]; r = dict(id=e.get('id'), unit=e['unit'], word=e['word'], sung_word_s=[round(w0, 3), round(w0 + n / SR, 3)], sung_word_len_s=round(n / SR, 3),
                                      voiced_part_s=round(nv / SR, 3), copy_len_s=round(len(copy) / SR, 3), copy_made=how, head_s=round(nh / SR, 3), tail_s=round(len(tail) / SR, 3), tail_db=T['db'],
                                      band_hz=[e.get('hp_hz', 350), e.get('lp_hz', 3600)], band_makeup_db=round(20 * np.log10(makeup), 1),
                                      repeats=[dict(t=round(t0, 3), db_re_sung_word=g, overlaps_sung_word_s=round(max(0.0, w0 + n / SR - t0), 3)) for t0, g in zip(times, lv)], dropped=[round(float(x), 3) for x in tm if float(x) not in times])
        if e.get('reverb'):
            P = dict(decay_s=1.3, return_db=-13, predelay_ms=20, hp_hz=350, lp_hz=3000); P.update(e['reverb'])
            y, info = spacemod._bus(dry, P, damp); out += y; r['reverb'] = dict(P, **info)
        rep.append(r)
    return out, rep
