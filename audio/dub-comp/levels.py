"""Per-take gain that matches each take's sung level to the reference lead's (median over the units the take covers)."""
import numpy as np
from common import HOP_S, db, jload
import pitch as pitchmod


def active_db(env_db, a, b):
    e = env_db[max(0, int(a / HOP_S)):int(b / HOP_S)]
    if len(e) < 5:
        return None
    act = e > np.percentile(e, 95) - 25
    return float(10 * np.log10(np.mean(10 ** (e[act] / 10))))


def take_gains(cfg):
    units = cfg.lines(); loc = jload(cfg.out('analysis', 'locate.json')); R = pitchmod.load(cfg, 'REF')
    g = {}
    for t in cfg.takes:
        T = pitchmod.load(cfg, t['id']); d = []
        for a in loc[t['id']]['attempts']:
            u = units[a['line']]
            r = active_db(R['env_db'], u['start'], u['end']); k = active_db(T['env_db'], a['take_start'], a['take_end'])
            if r is not None and k is not None:
                d.append(r - k)
        g[t['id']] = round(float(np.median(d)), 2) if d else 0.0
    return g
