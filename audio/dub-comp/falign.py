"""align: forced alignment (torchaudio MMS_FA, 20 ms frames) of each unit's words, on the reference lead and on every
located take attempt, in a window around the unit. Same aligner on both sides, so its systematic biases cancel when
word onsets are compared. Output analysis/align.json: {"REF": {unit_id: [words]}, take: {"<unit_id>#<attempt>": [words]}}
word = {w, s, e, score} (s/e in that file's own time)."""
import re
import numpy as np, torch, torchaudio
from common import SR, load_mono, norm_word, jdump, jload

PAD = 0.45


def spell(w):
    w = w.lower().replace('’', "'")
    w = re.sub(r"[^a-z']", '', w)
    return w or 'a'


class FA:
    def __init__(self):
        b = torchaudio.pipelines.MMS_FA
        self.model = b.get_model(with_star=True).cuda().eval()
        self.dic = b.get_dict(star='*')
        self.fs = b.sample_rate

    def align(self, y16, t0, words):
        """y16: window audio (16 k); returns [{w,s,e,score}] with times offset by t0."""
        x = torch.from_numpy(y16 / (np.abs(y16).max() + 1e-9) * 0.7)[None].float().cuda()
        with torch.inference_mode():
            em, _ = self.model(x)
            em = torch.log_softmax(em, -1)
        toks, owner = [self.dic['*']], [-1]
        for wi, w in enumerate(words):
            for ch in spell(w):
                if ch in self.dic:
                    toks.append(self.dic[ch]); owner.append(wi)
        toks.append(self.dic['*']); owner.append(-1)
        if em.shape[1] < len(toks) + 2:
            return None
        ali, sc = torchaudio.functional.forced_align(em, torch.tensor([toks], device=em.device), blank=0)
        ali = ali[0].cpu().numpy(); sc = sc[0].exp().cpu().numpy().astype(np.float32)
        ratio = len(y16) / self.fs / em.shape[1]
        out = [dict(w=w, s=None, e=None, score=[]) for w in words]
        spans = torchaudio.functional.merge_tokens(torch.from_numpy(ali), torch.from_numpy(sc))
        for k, sp in enumerate(spans):                      # spans are in token order
            wi = owner[k] if k < len(owner) else -1
            if wi < 0:
                continue
            o = out[wi]
            if o['s'] is None:
                o['s'] = sp.start * ratio
            o['e'] = sp.end * ratio; o['score'].append(sp.score)
        res = []
        for o in out:
            if o['s'] is None:
                res.append(dict(w=o['w'], s=None, e=None, score=0.0))
            else:
                res.append(dict(w=o['w'], s=round(t0 + o['s'], 3), e=round(t0 + o['e'], 3), score=round(float(np.mean(o['score'])), 3)))
        return res


def window(y16, a, b):
    a = max(0.0, a); b = min(len(y16) / 16000, b)
    return y16[int(a * 16000):int(b * 16000)], a


def align_all(cfg):
    import librosa
    fa = FA()
    lines = cfg.lines()
    loc = jload(cfg.out('analysis', 'locate.json'))
    res = {'REF': {}}
    r16 = librosa.resample(load_mono(cfg.ref), orig_sr=SR, target_sr=16000, res_type='soxr_hq')
    for l in lines:
        if not l['words']:
            res['REF'][l['id']] = None; continue
        seg, t0 = window(r16, l['start'] - PAD, l['end'] + PAD)
        res['REF'][l['id']] = fa.align(seg, t0, [w['w'] for w in l['words']])
    for t in cfg.takes:
        y16 = librosa.resample(load_mono(t['wav']), orig_sr=SR, target_sr=16000, res_type='soxr_hq')
        res[t['id']] = {}
        for a in loc[t['id']]['attempts']:
            l = lines[a['line']]
            if not l['words']:
                continue
            seg, t0 = window(y16, a['take_start'] - PAD, a['take_end'] + PAD)
            res[t['id']][f"{l['id']}#{a['attempt']}"] = fa.align(seg, t0, [w['w'] for w in l['words']])
        print('aligned', t['id'], len(res[t['id']]), flush=True)
    jdump(res, cfg.out('analysis', 'align.json'))
    # sanity: reference FA vs the timed lyrics
    d = []
    for l in lines:
        for w, f in zip(l['words'], res['REF'][l['id']] or []):
            if f['s'] is not None:
                d.append(f['s'] - w['s'])
    d = np.array(d)
    print(f'REF FA onset - lyric-json onset: median {np.median(d)*1000:+.0f} ms, MAD {np.median(np.abs(d-np.median(d)))*1000:.0f} ms, '
          f'p90 |d| {np.percentile(np.abs(d),90)*1000:.0f} ms, n {len(d)}')
