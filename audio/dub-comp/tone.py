"""tone: gentle EQ and parallel compression on the sung take layer only (decisions "tone"). Reference units, echoes,
replies, doubles and the space returns are not processed; whispered units and "bypass" units pass unchanged.
Engine: pedalboard (PeakFilter, HighShelfFilter, Compressor).

"tone": {"eq": [{"type": "peak", "hz": 400, "db": -1, "q": 0.8}, {"type": "high_shelf", "hz": 5500, "db": 1.25}],
         "parallel_comp": {"ratio": 3, "attack_ms": 20, "release_ms": 90, "peak_gr_db": 5, "blend": 0.17},
         "bypass": ["L41", "L42", "L43", "L44"], "loudness_neutral": true, "enabled": true}
- parallel_comp: the threshold is found so that gain reduction on the loudest 1 % of sung frames is peak_gr_db; the
  compressed copy is made up to the dry level and blended (blend = its share).
- loudness_neutral: the processed stretches are scaled back to their unprocessed integrated loudness, so the block
  changes tone and density, not level. Top-level decisions "balance_db" moves the whole vocal against the backing.
"""
import numpy as np
from common import SR
rms = lambda x: float(np.sqrt(np.mean(np.square(x)) + 1e-20))


def apply(dry, mask, P):
    """dry: (N,) take layer; mask: (N,) 1 where the tone is on. -> (processed (N,), report)"""
    from pedalboard import Pedalboard, PeakFilter, HighShelfFilter, LowShelfFilter, Compressor
    import pyloudnorm
    fx = []
    for q in P.get('eq', []):
        fx.append(PeakFilter(cutoff_frequency_hz=q['hz'], gain_db=q['db'], q=q.get('q', 0.8)) if q.get('type', 'peak') == 'peak' else
                  HighShelfFilter(cutoff_frequency_hz=q['hz'], gain_db=q['db'], q=q.get('q', 0.707)) if q['type'] == 'high_shelf' else
                  LowShelfFilter(cutoff_frequency_hz=q['hz'], gain_db=q['db'], q=q.get('q', 0.707)))
    x = dry.astype(np.float32)[None]; y = Pedalboard(fx)(x, SR) if fx else x.copy(); rep = dict(eq=P.get('eq', []))
    C = P.get('parallel_comp')
    if C and C.get('blend', 0) > 0:
        on = mask > 0.5; h = int(0.01 * SR); nfr = len(dry) // h
        env = lambda z: np.sqrt(np.mean(z[:nfr * h].reshape(nfr, h) ** 2, axis=1) + 1e-20)
        e0 = env(y[0]); fr_on = on[:nfr * h:h] & (e0 > e0[on[:nfr * h:h]].max() * 10 ** (-30 / 20))

        def run(th):
            c = Compressor(threshold_db=float(th), ratio=float(C.get('ratio', 3)), attack_ms=float(C.get('attack_ms', 20)), release_ms=float(C.get('release_ms', 90)))(y, SR)
            gr = 20 * np.log10(env(c[0])[fr_on] / e0[fr_on]); return c, gr
        lo, hi = -60.0, 0.0; want = float(C.get('peak_gr_db', 5))
        for _ in range(14):
            th = (lo + hi) / 2; c, gr = run(th)
            if -np.percentile(gr, 1) > want:
                lo = th
            else:
                hi = th
        mk = rms(y[0][on]) / rms(c[0][on]); b = float(C['blend'])
        rep['parallel_comp'] = dict(C, threshold_db=round(th, 1), makeup_db=round(float(20 * np.log10(mk)), 1), gr_db=dict(p50=round(float(-np.percentile(gr, 50)), 1), p10=round(float(-np.percentile(gr, 10)), 1), p1=round(float(-np.percentile(gr, 1)), 1), max=round(float(-gr.min()), 1)))
        y = (1 - b) * y + b * c * mk
    y = y[0]; out = dry + mask * (y - dry)
    if P.get('loudness_neutral', True):
        m = pyloudnorm.Meter(SR); on = mask > 0.5; l0, l1 = m.integrated_loudness(dry[on].astype(np.float64)), m.integrated_loudness(out[on].astype(np.float64))
        g = 10 ** ((l0 - l1) / 20); out = dry + mask * (y * g - dry); rep['loudness_makeup_db'] = round(l0 - l1, 2)
    on = mask > 0.5; pk = lambda z: float(np.abs(z[on]).max())
    rep.update(crest_db=dict(before=round(20 * np.log10(pk(dry) / rms(dry[on])), 1), after=round(20 * np.log10(pk(out) / rms(out[on])), 1)), processed_s=round(float(on.sum() / SR), 1))
    return out.astype(np.float32), rep
