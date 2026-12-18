"""Shared helpers for dub-comp (human-dub take comparison). Song-agnostic: everything per-song comes from the config JSON."""
import json, os, re, subprocess
import numpy as np, soundfile as sf

SR = 48000
HOP_S = 0.01          # f0 / envelope hop (10 ms)


class Cfg:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.base = os.path.dirname(self.path)
        self.d = json.load(open(self.path))
        self.work = self.p(self.d.get('work', '.'))
        self.takes = self.d['takes']
        for t in self.takes:
            t['wav'] = os.path.join(self.work, 'takes', t['id'] + '.wav')
        self.ref = self.p(self.d['reference_lead'])
        self.inst = self.p(self.d['instrumental']) if self.d.get('instrumental') else None
        self.duration = self.d.get('duration')

    def p(self, x):
        return x if os.path.isabs(x) else os.path.normpath(os.path.join(self.base, x))

    def out(self, *parts):
        f = os.path.join(self.work, *parts)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        return f

    def lines(self):
        """Scoring units, in song order. By default one unit per timed lyric line:
        {idx, id ('L11' or 'L11a'/'L11b' for split lines), parent (lyric line index), section, text, start, end,
         words:[{w,s,e}], whisper, backing, source ('dub' | 'reference'), flag, note, opts}.
        config "line_overrides": [{"line": 11 | "match": "text fragment", "source": "reference"|"suno"|"dub", "flag": "...",
          "note": "...", "split": [{"words": [0,3], "source": ..., "flag": ..., "note": ..., "opts": {...}}, ...]}]
        source "reference" (alias "suno") = this unit keeps the reference lead: never picked from takes, never on the
        retake list, copied from the reference stem by comp."""
        if getattr(self, '_units', None):
            return [dict(u) for u in self._units]
        L = json.load(open(self.p(self.d['lyrics'])))['lines']
        ov = {}
        for o in self.d.get('line_overrides', []):
            if 'line' in o:
                hits = [o['line']]
            else:
                hits = [i for i, l in enumerate(L) if o['match'].lower() in l['text'].lower()]
            if not hits:
                raise SystemExit(f"line_overrides: no line matches {o}")
            for i in hits:
                ov[i] = o

        def src(o):
            s = (o.get('source') or 'dub').lower()
            return 'reference' if s in ('reference', 'suno', 'ref') else 'dub'
        out = []
        for i, l in enumerate(L):
            words = [dict(w=w['w'], s=w['s'], e=w['e']) for w in l['words']]
            base = dict(parent=i, section=l['section'], whisper=bool(l.get('whisper')), backing=bool(l.get('backing')))
            o = ov.get(i, {})
            if o.get('split'):
                for k, sp in enumerate(o['split']):
                    a, b = sp['words']; ws = words[a:b]
                    out.append(dict(base, id=f'L{i:02d}{chr(97 + k)}', text=' '.join(w['w'] for w in ws), start=ws[0]['s'],
                                    end=(l['end'] if b >= len(words) else ws[-1]['e']), words=ws, source=src(sp), flag=sp.get('flag'),
                                    note=sp.get('note'), opts=dict(o.get('opts', {}), **sp.get('opts', {}))))
            else:
                out.append(dict(base, id=f'L{i:02d}', text=l['text'], start=l['start'], end=l['end'], words=words, source=src(o),
                                flag=o.get('flag'), note=o.get('note'), opts=o.get('opts', {})))
        # non-lyric units (vocalises, ad-libs): {"id","section","text","start","end", "source"?, "flag"?, "note"?, "opts"?}
        for x in self.d.get('extra_units', []):
            out.append(dict(parent=None, section=x['section'], whisper=False, backing=False, id=x['id'], text=x.get('text', x['id']),
                            start=x['start'], end=x['end'], words=[], source=src(x), flag=x.get('flag'), note=x.get('note'),
                            opts=x.get('opts', {}), nolyric=True))
        out.sort(key=lambda u: u['start'])
        for k, u in enumerate(out):
            u['idx'] = k; u.setdefault('nolyric', False)
        self._units = out
        return [dict(u) for u in out]

    def sections(self):
        """Sections in order with [start,end] spanning their lines."""
        secs = []
        for l in self.lines():
            if secs and secs[-1]['name'] == l['section']:
                secs[-1]['lines'].append(l['idx']); secs[-1]['end'] = l['end']
            else:
                secs.append(dict(name=l['section'], lines=[l['idx']], start=l['start'], end=l['end']))
        seen = {}
        for s in secs:                      # unique ids for repeated section names
            k = re.sub(r'[^A-Za-z0-9]+', '', s['name'])
            seen[k] = seen.get(k, 0) + 1
            s['id'] = k if seen[k] == 1 else f'{k}{seen[k]}'
        return secs


def load_mono(path, sr=SR):
    y, s = sf.read(path, dtype='float32', always_2d=True)
    y = y.mean(1)
    if s != sr:
        import librosa
        y = librosa.resample(y, orig_sr=s, target_sr=sr, res_type='soxr_hq')
    return y


def load_stereo(path, sr=SR):
    y, s = sf.read(path, dtype='float32', always_2d=True)
    if y.shape[1] == 1:
        y = np.repeat(y, 2, 1)
    if s != sr:
        import librosa
        y = librosa.resample(y.T, orig_sr=s, target_sr=sr, res_type='soxr_hq').T
    return y[:, :2]


def norm_word(w):
    w = w.lower().replace('’', "'").replace('‘', "'")
    w = re.sub(r"[^a-z0-9']+", '', w).strip("'")
    return {"dad's": 'dads', "there's": 'theres', "what's": 'whats', "he's": 'hes', "that's": 'thats', "doesn't": 'doesnt',
            "don't": 'dont', "can't": 'cant'}.get(w, w.replace("'", ''))


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def rms_env(y, sr=SR, hop=HOP_S, win=0.03):
    """Frame RMS (linear) at HOP_S hop, centred windows."""
    h = int(round(hop * sr)); w = int(round(win * sr))
    n = 1 + len(y) // h
    c = np.concatenate([[0.0], np.cumsum(y.astype(np.float64) ** 2)])
    idx = np.arange(n) * h
    a = np.clip(idx - w // 2, 0, len(y)); b = np.clip(idx + w // 2, 0, len(y))
    return np.sqrt((c[b] - c[a]) / np.maximum(b - a, 1)).astype(np.float32)


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], check=True)


def jdump(obj, path):
    tmp = path + '.tmp'
    json.dump(obj, open(tmp, 'w'), indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    os.replace(tmp, path)


def jload(path):
    return json.load(open(path))
