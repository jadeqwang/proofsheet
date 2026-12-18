"""space: stereo effect RETURNS added to the centred dry lead (decisions "space"). The dry lead is not touched; only take
(dub) units are sent - reference units and extra_regions never are. Engine: Spotify pedalboard (Reverb = Freeverb, Delay,
HighpassFilter, LowpassFilter). We only do the routing, the calibration and the send automation.

decisions:
  "space": {"default":  {"decay_s": 0.65, "predelay_ms": 31, "return_db": -20, "hp_hz": 220, "lp_hz": 6250},
            "per_unit": {"L12": {"decay_s": 1.25, "return_db": -17}, "L44": {"return_db": -28}, "L20": false,
                         "L01": {"enabled": false, "decay_s": 1.2, "return_db": -14, "hp_hz": 600, "lp_hz": 5000,
                                 "delay": {"time_s": 0.30, "feedback": 0.55, "return_db": -7}}},
            "send_automation": [{"unit": "L28", "words": "street by name", "db": -6}],     (same entry forms as "automation")
            "cut_before": ["L36", "L41"], "loudness_match": true, "damping": 0.3}

- One bus per distinct setting (decay, pre-delay, filters, delay). A unit's audio is sent to its bus only (60 ms ramps at unit
  boundaries); tails ring over what follows unless the next unit is in cut_before (all returns fade out just before its start).
- decay_s is RT60. Freeverb has room_size, not seconds: room_size is found by bisection on the measured RT60 (T30) of its
  impulse response at the chosen damping; the measured value is reported.
- return_db: level of the return relative to the dry lead for steady sound. Calibrated from the bus impulse response energy
  (reverb + filters, for sound inside the filter band), so it is a level, not a wet percentage; per-unit differences act on the send. The measured return level
  over the song is reported too. "delay": filtered feedback delay return in parallel with the reverb; its return_db is the
  level of the first repeat relative to the direct sound (each next repeat is `feedback` times the last).
  "mono": true sums the bus to the centre. "tail_s": the unit's return is faded out that long after the unit ends.
  "decay_s": null = no reverb on that bus (delay only).
- loudness_match: the vocal (dry + returns) is scaled so its integrated loudness equals the dry vocal's.
"""
import json
import numpy as np
from common import SR

DEF = dict(decay_s=0.65, predelay_ms=31, return_db=-20.0, hp_hz=220, lp_hz=6250)
_RT = {}


def _freeverb(x, room, damp):
    from pedalboard import Reverb
    return Reverb(room_size=float(room), damping=float(damp), wet_level=1.0, dry_level=0.0, width=1.0)(x.astype(np.float32), SR)


def rt60(room, damp):
    k = (round(room, 4), damp)
    if k not in _RT:
        x = np.zeros((2, SR * 8), np.float32); x[:, 0] = 1; y = _freeverb(x, room, damp)
        e = np.cumsum((y.mean(0) ** 2)[::-1])[::-1]; d = 10 * np.log10(e / e[0] + 1e-30); t = np.arange(len(d)) / SR
        _RT[k] = float((t[np.argmax(d < -35)] - t[np.argmax(d < -5)]) * 2)
    return _RT[k]


def room_for(decay, damp):
    lo, hi = 0.0, 0.95
    if decay <= rt60(lo, damp):
        return lo
    for _ in range(18):
        mid = (lo + hi) / 2
        if rt60(mid, damp) < decay:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _filt(y, hp, lp):
    from pedalboard import Pedalboard, HighpassFilter, LowpassFilter
    fx = ([HighpassFilter(cutoff_frequency_hz=float(hp))] if hp else []) + ([LowpassFilter(cutoff_frequency_hz=float(lp))] if lp else [])
    return Pedalboard(fx)(y.astype(np.float32), SR) if fx else y


def _bus(send, P, damp):
    """send: mono float -> (stereo return (N,2), info). Level-calibrated from the bus's own impulse response."""
    from pedalboard import Delay
    n = len(send); out = np.zeros((2, n), np.float32); info = {}
    imp = np.zeros((2, SR * 6), np.float32); imp[:, 0] = 1
    st = np.stack([send, send]).astype(np.float32)
    inband = np.sqrt(np.mean(np.sum(_filt(imp.copy(), P.get('hp_hz'), P.get('lp_hz')) ** 2, axis=1)))     # what the return filters pass of a flat spectrum
    if P.get('decay_s'):
        room = room_for(P['decay_s'], damp); pd = int(P.get('predelay_ms', 0) / 1000 * SR)
        h = _filt(_freeverb(imp, room, damp), P.get('hp_hz'), P.get('lp_hz')); g = 10 ** (P['return_db'] / 20) * inband / np.sqrt(np.mean(np.sum(h ** 2, axis=1)))
        y = _filt(_freeverb(st, room, damp), P.get('hp_hz'), P.get('lp_hz')) * g
        out[:, pd:] += y[:, :n - pd]
        info.update(room_size=round(room, 3), damping=damp, rt60_measured_s=round(rt60(room, damp), 2), reverb_gain_db=round(float(20 * np.log10(g)), 1))
    if P.get('delay'):
        D = P['delay']; dl = Delay(delay_seconds=float(D['time_s']), feedback=float(D.get('feedback', 0.5)), mix=1.0)
        g = 10 ** (D.get('return_db', -10) / 20)                       # delay return_db = level of the FIRST repeat relative to the direct sound; each next one is `feedback` times that
        out += _filt(dl(st, SR), P.get('hp_hz'), P.get('lp_hz')) * g
        info.update(delay=dict(D))
    if P.get('mono'):
        out[:] = out.mean(0, keepdims=True)
    return out.T, info


def apply(dry_take, src, S, send_curve=None):
    """dry_take: (N,) mono of the take layers as they sit in the comp. src: comp sources (unit pieces, song order).
    -> (stereo returns (N,2), report)."""
    N = len(dry_take); damp = S.get('damping', 0.3); per = S.get('per_unit', {}); default = dict(DEF, **S.get('default', {}))
    pieces = [s for s in src if s['kind'] != 'none']; buses = {}
    for i, s in enumerate(pieces):
        if s['kind'] != 'take':
            continue
        pu = per.get(s['parent'])
        if pu is False:
            continue
        P = dict(default, **{k: v for k, v in (pu or {}).items() if k != 'enabled'}) if not (pu and pu.get('enabled') is False) else dict(default)
        if s.get('whisper') and not (pu and pu.get('enabled', True)):
            continue                                   # whispered units get no room unless given their own enabled entry
        key = json.dumps({k: P.get(k) for k in ('decay_s', 'predelay_ms', 'hp_hz', 'lp_hz', 'delay', 'mono', 'tail_s')}, sort_keys=True)
        t0 = 0.0 if i == 0 else (max(pieces[i - 1].get('hold_end', pieces[i - 1]['end']), pieces[i - 1]['end']) + s['start']) / 2
        t0 = max(t0, s['start'] - 0.5) if i else 0.0
        nxt = pieces[i + 1] if i + 1 < len(pieces) else None
        t1 = N / SR if nxt is None else min((max(s.get('hold_end', s['end']), s['end']) + nxt['start']) / 2, max(s.get('hold_end', s['end']), s['end']) + 0.5)
        t1 = max(t1, t0 + 0.05)
        b = buses.setdefault(key, dict(P=P, env=np.zeros(N, np.float32), units=[]))
        g = 10 ** ((P['return_db'] - b['P']['return_db']) / 20)        # per-unit level differences act on the send
        a_, b_ = int(t0 * SR), min(N, int(t1 * SR)); b['env'][a_:b_] = np.maximum(b['env'][a_:b_], g); b['units'].append(s['unit'])
        if P.get('tail_s') is not None:                # this unit's return is faded out tail_s after the unit ends
            b.setdefault('tails', []).append(max(s.get('hold_end', s['end']), s['end']) + float(P['tail_s']))
    k = np.hanning(int(0.06 * SR)); k /= k.sum()
    ret = np.zeros((N, 2), np.float32); rep = dict(buses=[], damping=damp)
    for key, b in buses.items():
        env = np.convolve(b['env'], k, mode='same').astype(np.float32)
        send = dry_take * env * (send_curve if send_curve is not None else 1.0)
        y, info = _bus(send, b['P'], damp)
        if b.get('tails'):
            oe = np.ones(N, np.float32)
            for te in b['tails']:
                a_, m_ = int((te - 0.3) * SR), int(te * SR); nx = min([int(np.flatnonzero(env[m_:] > 0.01)[0]) + m_] if (env[m_:] > 0.01).any() else [N])
                oe[a_:m_] = np.minimum(oe[a_:m_], 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, m_ - a_))); oe[m_:nx] = 0
            y = y * oe[:, None]
        ret += y
        act = env > 0.5
        dr = float(np.sqrt(np.mean(dry_take[act] ** 2)) + 1e-12); rr = float(np.sqrt(np.mean(np.sum(y[act] ** 2, axis=1) / 2)) + 1e-12)
        rep['buses'].append(dict(settings={k_: b['P'].get(k_) for k_ in ('decay_s', 'predelay_ms', 'return_db', 'hp_hz', 'lp_hz', 'delay', 'mono', 'tail_s')}, units=b['units'], **info,
                                 measured_return_db_re_dry=round(20 * np.log10(rr / dr), 1), return_lr_correlation=round(float(np.corrcoef(y[act][:, 0], y[act][:, 1])[0, 1]), 2)))
    cut = np.ones(N, np.float32); rep['cut_before'] = []
    for uid in S.get('cut_before', []):
        s = next((p for p in pieces if p['parent'] == uid), None)
        if s is None:
            continue
        t = s['start'] - 0.05; a_, m_, b_ = int((t - 0.40) * SR), int((t - 0.05) * SR), int(t * SR)
        cut[a_:m_] = np.minimum(cut[a_:m_], 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, m_ - a_))); cut[m_:b_] = 0
        r2 = int(0.02 * SR); cut[b_:b_ + r2] = np.minimum(cut[b_:b_ + r2], np.linspace(0, 1, r2))
        rep['cut_before'].append(dict(unit=uid, returns_faded=[round(t - 0.40, 2), round(t, 2)]))
    return ret * cut[:, None], rep
