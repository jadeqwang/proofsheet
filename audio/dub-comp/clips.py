"""clips: per (unit, take, attempt) and per (section, take) audition clips, time-aligned to the song: solo voice and voice
over the instrumental, plus the reference. wav (48 k) + small mp3 copies, and clips/index.json."""
import os, subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np, soundfile as sf
from common import SR, load_mono, load_stereo, jdump, jload
from levels import take_gains

PRE, POST = 0.4, 0.4


def cut(y, a, b):
    """samples [a,b) of y (mono or stereo), zero-padded outside."""
    n = b - a
    out = np.zeros((n,) + y.shape[1:], np.float32)
    s0, s1 = max(a, 0), min(b, len(y))
    if s1 > s0:
        out[s0 - a:s1 - a] = y[s0:s1]
    return out


def fade(x, ms=8):
    n = min(int(SR * ms / 1000), len(x) // 2)
    if n > 0:
        r = np.linspace(0, 1, n, dtype=np.float32)
        r = r if x.ndim == 1 else r[:, None]
        x[:n] *= r; x[-n:] *= r[::-1]
    return x


def clips(cfg):
    units = cfg.lines(); secs = cfg.sections(); sc = jload(cfg.out('analysis', 'scores.json')); loc = jload(cfg.out('analysis', 'locate.json'))
    gains = take_gains(cfg)
    ref = load_stereo(cfg.ref); inst = load_stereo(cfg.inst) if cfg.inst else None
    T = {t['id']: load_mono(t['wav']) for t in cfg.takes}
    index = dict(song=cfg.d.get('song'), take_gain_db=gains, note='all clips are on the song timeline: sample 0 = song_start; *_mix = voice (level-matched to the reference lead) over the instrumental',
                 units=[], sections=[])
    jobs = []

    def write(rel, x):
        p = cfg.out('clips', rel + '.wav')
        pk = float(np.abs(x).max())
        if pk > 0.98:
            x = x * (0.98 / pk)
        tmp = p + '.new.wav'
        sf.write(tmp, fade(x.copy()), SR, subtype='PCM_16')
        mp3 = cfg.out('clips', 'mp3', rel + '.mp3')
        if os.path.exists(p) and open(p, 'rb').read() == open(tmp, 'rb').read():
            os.remove(tmp)                      # unchanged: leave the existing file (and its mp3) untouched
            if not os.path.exists(mp3):
                jobs.append((p, mp3))
        else:
            os.replace(tmp, p); jobs.append((p, mp3))
        return os.path.join('clips', rel + '.wav'), os.path.join('clips', 'mp3', rel + '.mp3')

    def render(prefix, a_s, b_s, voice_st):
        a, b = int(a_s * SR), int(b_s * SR)
        e = {}
        e['solo'], e['solo_mp3'] = write(prefix + '_solo', voice_st)
        if inst is not None:
            e['mix'], e['mix_mp3'] = write(prefix + '_mix', voice_st + cut(inst, a, b))
        return e

    def take_voice(tid, off, a_s, b_s):
        a, b = int(round((a_s - off) * SR)), int(round((b_s - off) * SR))
        b = a + int(b_s * SR) - int(a_s * SR)
        m = cut(T[tid], a, b) * 10 ** (gains[tid] / 20)
        return np.stack([m, m], 1)

    for u in units:
        A = sc['units'][u['id']]['attempts']
        nxt = units[u['idx'] + 1]['start'] if u['idx'] + 1 < len(units) else u['end'] + 3
        ends = [s['take_end_song'] for a in A for s in a['sustain'] if s['final']]
        b_s = min(max([u['end']] + ends) + POST, max(nxt + 0.3, u['end'] + POST)); a_s = max(0.0, u['start'] - PRE)
        ent = dict(id=u['id'], text=u['text'], section=u['section'], source=u['source'], flag=u['flag'], song_start=round(a_s, 3), song_end=round(b_s, 3),
                   line_start=u['start'], line_end=u['end'], clips=[])
        r = render(f"units/{u['id']}/{u['id']}_REF", a_s, b_s, cut(ref, int(a_s * SR), int(b_s * SR)))
        ent['clips'].append(dict(take='REF', attempt=0, **r))
        for a in A:
            r = render(f"units/{u['id']}/{a['key']}", a_s, b_s, take_voice(a['take'], a['offset'], a_s, b_s))
            ent['clips'].append(dict(take=a['take'], attempt=a['attempt'], key=a['key'], verdict=a['verdict'], composite=a['composite'], **r))
        index['units'].append(ent)
    for s in secs:
        us = [units[i] for i in s['lines']]
        a_s = max(0.0, s['start'] - 0.5); b_s = s['end'] + 1.0
        ent = dict(id=s['id'], name=s['name'], units=[u['id'] for u in us], song_start=round(a_s, 3), song_end=round(b_s, 3), clips=[])
        r = render(f"sections/{s['id']}/{s['id']}_REF", a_s, b_s, cut(ref, int(a_s * SR), int(b_s * SR)))
        ent['clips'].append(dict(take='REF', **r))
        for t in cfg.takes:
            tid = t['id']
            cov = [a for a in loc[tid]['attempts'] if a['line'] in s['lines']]
            if not cov:
                continue
            for p in sorted({a['pass'] for a in cov}):
                off = next(a['offset'] for a in cov if a['pass'] == p)
                r = render(f"sections/{s['id']}/{s['id']}_{tid}" + (f"_p{p}" if p else ''), a_s, b_s, take_voice(tid, off, a_s, b_s))
                ent['clips'].append(dict(take=tid, **{'pass': p}, units_covered=[units[a['line']]['id'] for a in cov if a['pass'] == p], **r))
        index['sections'].append(ent)

    def enc(j):
        os.makedirs(os.path.dirname(j[1]), exist_ok=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', j[0], '-c:a', 'libmp3lame', '-b:a', '128k', j[1]], check=True)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(enc, jobs))
    jdump(index, cfg.out('clips', 'index.json'))
    print(f"clips: {len(jobs)} new/changed (wav + mp3), {len(index['units'])} units, {len(index['sections'])} sections; take gains {gains}")
