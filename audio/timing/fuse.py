"""Fuse word timings -> work/audio/words.json + work/audio/word_disagreements.json.

Estimates per sung word (tools/audio/sung.py):
  * forced alignment, LOCAL pass per line window, two independent acoustic models x two vocal stems:
      nemo_rf, mms_rf (BS-RoFormer vocal stem), nemo_dm, mms_dm (htdemucs_ft vocal stem)            -> primary
  * Whisper large-v3 word timestamps (unprompted, whole-song pass on the RoFormer stem), matched to the sung words
    with difflib on normalised text                                                                  -> independent ASR check
Line windows come from the global passes (work/asr/align_*.json; median of the line starts/ends, outliers > 1 s
dropped), except where tools/audio/overrides.json sets a window (the two climax chants, which the global passes
mis-assign because the same four words repeat).
Fused onset = median of the four forced-alignment starts (estimates > 150 ms from the others' median dropped), then
snapped to the nearest vocal-stem syllable-onset candidate in [-100, +60] ms (backtracked spectral-flux onset or a
high-band > 3.5 kHz rise, i.e. a sibilant / fricative start). Starts strictly increasing (>= 40 ms) inside a line.
End = next word start in the line (minus 10 ms), or for the last word of a line the vocal-activity offset (RoFormer
vocal RMS falls 30 dB below the line's peak or below -50 dBFS, 30 ms smoothed).
Syllable onsets of multi-syllable words: MMS character spans (rf stem) at the first character of each syllable,
snapped to an onset candidate within +-60 ms; the first syllable is the word onset.
Manual overrides (tools/audio/overrides.json) are applied last and flagged.

    .venv/bin/python tools/audio/fuse.py
"""
import difflib, json, os, re, sys
import numpy as np, soundfile as sf, librosa

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import align, sung

ROOT = align.ROOT; W = os.path.join(ROOT, 'work')
L = sung.build()
OV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'overrides.json')))
STEMS = dict(rf='work/stems/vocals.wav', dm='work/stems/vocals_demucs.wav')


def load16(p):
    y, sr = sf.read(os.path.join(ROOT, p)); y = y.mean(1) if y.ndim > 1 else y
    return librosa.resample(y, orig_sr=sr, target_sr=16000, res_type='soxr_hq').astype(np.float32)


# ---------------------------------------------------------------- line windows from the global passes
G = {k: json.load(open(os.path.join(W, f'asr/align_{k}.json'))) for k in STEMS}
win = {}
for li, l in enumerate(L):
    ss_, ee = [], []
    for k in STEMS:
        for mdl in ('nemo', 'mms'):
            ws = G[k][mdl][li]['words']; ss_.append(ws[0]['start']); ee.append(ws[-1]['end'])
    ss_, ee = np.array(ss_), np.array(ee)
    def rmed(v):
        k = np.abs(v - np.median(v)) < 1.0
        return np.median(v[k]) if k.any() else np.median(v)
    s0, e0 = rmed(ss_), rmed(ee)
    win[l['id']] = [float(s0), float(e0)]
for k, v in OV.get('line_windows', {}).items():
    win[int(k)] = v
ids = [l['id'] for l in L]
lw = {}
for i, lid in enumerate(ids):
    s, e = win[lid]
    a = max(s - 0.5, (win[ids[i - 1]][1] - 0.1) if i else 0.0)
    b = min(e + 0.6, (win[ids[i + 1]][0] + 0.1) if i + 1 < len(ids) else 121.8)
    if str(lid) in OV.get('line_windows', {}): a, b = win[lid]
    lw[lid] = (round(a, 3), round(b, 3))

# ---------------------------------------------------------------- local forced alignment (cached)
cache = os.path.join(W, 'asr/local_align.json')
LOC = json.load(open(cache)) if os.path.exists(cache) else {}
key = json.dumps(lw, sort_keys=True)
if LOC.get('_windows') != key:
    LOC = {'_windows': key}
    import torch, torchaudio
    bundle = torchaudio.pipelines.MMS_FA; mms = bundle.get_model(with_star=False).cuda().eval(); dic = bundle.get_dict(star=None)
    for k, p in STEMS.items():
        y16 = load16(p); LOC[k] = {}
        for l in L:
            a, b = lw[l['id']]
            nm = align.ctc.align(y16, a, b, l['align'])
            seg = y16[int(a * 16000):int(b * 16000)]
            x = torch.from_numpy(seg / (np.abs(seg).max() + 1e-9) * 0.7)[None].float().cuda()
            with torch.inference_mode():
                em, _ = mms(x)
            em = torch.log_softmax(em, -1); fr = (len(seg) / 16000) / em.shape[1]
            wl = [''.join(c for c in w.lower() if c in dic) for w in l['align']]
            tok = [dic[c] for w in wl for c in w]
            ali, sc = torchaudio.functional.forced_align(em, torch.tensor([tok], dtype=torch.int32, device='cuda'), blank=0)
            spans = torchaudio.functional.merge_tokens(ali[0], sc[0].exp()); q = 0; mw = []
            for w in wl:
                sp = spans[q:q + len(w)]; q += len(w)
                mw.append(dict(start=round(a + sp[0].start * fr, 3), end=round(a + sp[-1].end * fr, 3),
                               score=round(float(np.mean([s.score for s in sp])), 3),
                               chars=[round(a + s.start * fr, 3) for s in sp]))
            LOC[k][str(l['id'])] = dict(nemo=nm, mms=mw)
    json.dump(LOC, open(cache, 'w'))

# ---------------------------------------------------------------- Whisper words mapped to sung words
WH = json.load(open(os.path.join(W, 'asr/whisper_rf.json')))['noprompt']
whw = [w for s in WH for w in s['words']]
def norm(w): return re.sub(r"[^a-z]", '', w.lower())
wh_est = {}
for l in L:
    a, b = lw[l['id']]
    cand = [w for w in whw if a - 0.8 <= w['start'] <= b + 0.3]
    sm = difflib.SequenceMatcher(a=[norm(x) for x in l['words']], b=[norm(w['w']) for w in cand], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal' or (tag == 'replace' and i2 - i1 == j2 - j1):
            for d in range(i2 - i1):
                wh_est[(l['id'], i1 + d)] = dict(start=cand[j1 + d]['start'], end=cand[j1 + d]['end'], heard=cand[j1 + d]['w'],
                                                 exact=tag == 'equal')

# ---------------------------------------------------------------- vocal-stem onset candidates
SR = 22050; HOP = 110
yv, s0 = sf.read(os.path.join(ROOT, STEMS['rf'])); yv = librosa.resample(yv.mean(1), orig_sr=s0, target_sr=SR, res_type='soxr_hq')
oenv = librosa.onset.onset_strength(y=yv, sr=SR, hop_length=HOP, lag=2)
on = librosa.onset.onset_detect(onset_envelope=oenv, sr=SR, hop_length=HOP, units='frames', delta=0.03, wait=8, backtrack=False)
on_bt = librosa.onset.onset_backtrack(on, oenv) * HOP / SR
on_str = oenv[on] / (np.percentile(oenv, 99) + 1e-9)
Sx = np.abs(librosa.stft(yv, n_fft=512, hop_length=HOP)); fx = librosa.fft_frequencies(sr=SR, n_fft=512)
hf = 10 * np.log10((Sx[fx > 3500] ** 2).sum(0) + 1e-10); hf = np.convolve(hf, np.ones(4) / 4, 'same'); dh = np.diff(hf, prepend=hf[0])
hon = []
for i in librosa.util.peak_pick(np.maximum(dh, 0), pre_max=8, post_max=8, pre_avg=20, post_avg=20, delta=1.5, wait=12):
    j = i
    while j > 0 and dh[j - 1] > 0.3 * dh[i]: j -= 1
    hon.append(j * HOP / SR)
CAND = np.sort(np.r_[on_bt, np.array(hon)])
ON_T, ON_S = on_bt, on_str
HF = 10 * np.log10((Sx[(fx > 4000) & (fx < 10000)] ** 2).sum(0) + 1e-10); HF = np.convolve(HF, np.ones(5) / 5, 'same')
HT = np.arange(len(HF)) * HOP / SR
HF_REF = np.percentile(HF, 99.5)


LF = 10 * np.log10((Sx[(fx > 100) & (fx < 1500)] ** 2).sum(0) + 1e-10); LF = np.convolve(LF, np.ones(5) / 5, 'same')


def fricative_onset_peak(t0):
    """Detector 1: the 4-10 kHz peak in [t0-0.25, t0+0.03] walked back to 10 dB below it; accepted if that peak is >= 8 dB
    above the vowel (t0+0.08..0.2)."""
    m = (HT >= t0 - 0.25) & (HT <= t0 + 0.03)
    idx = np.where(m)[0]; j = idx[np.argmax(HF[idx])]; pk = HF[j]
    vm = (HT >= t0 + 0.08) & (HT <= t0 + 0.2)
    if not vm.any() or pk - np.median(HF[vm]) < 8: return None
    while j > idx[0] and HF[j - 1] > pk - 10: j -= 1
    return float(HT[j])


def fricative_onset(t0):
    """Earliest of detector 1 and detector 2 (either may miss: 1 fails on bright vowels, 2 when the previous vowel rings on)."""
    c = [x for x in (fricative_onset_peak(t0), fricative_onset_ratio(t0)) if x is not None]
    return min(c) if c else None


def fricative_onset_ratio(t0):
    """Detector 2: start of the sibilant before a vowel onset t0: frames where the 4-10 kHz band exceeds the 100-1500 Hz band by > 3 dB
    (unvoiced frication; vowels are the other way round) and is within 30 dB of the song's loudest frication; take the
    contiguous run that ends within 80 ms of t0 and lies inside [t0-0.3, t0+0.03]; accept runs of >= 40 ms."""
    m = (HT >= t0 - 0.3) & (HT <= t0 + 0.03)
    idx = np.where(m)[0]
    fr = (HF[idx] - LF[idx] > 3) & (HF[idx] > HF_REF - 30)
    if not fr.any(): return None
    k = np.where(fr)[0][-1]
    if HT[idx[k]] < t0 - 0.08: return None
    j = k
    while j > 0 and fr[j - 1]: j -= 1
    if HT[idx[k]] - HT[idx[j]] < 0.04: return None
    return float(HT[idx[j]])
rms = 20 * np.log10(librosa.feature.rms(y=yv, frame_length=441, hop_length=HOP)[0] + 1e-9)
rms = np.convolve(rms, np.ones(6) / 6, 'same'); RT = np.arange(len(rms)) * HOP / SR
np.savez(os.path.join(W, 'audio/vocal_onsets.npz'), onset_bt=on_bt, onset_str=on_str, hf=np.array(hon), rms=rms, rms_t=RT)


def snap(t, lo=-0.10, hi=0.06):
    c = CAND[(CAND >= t + lo) & (CAND <= t + hi)]
    return (float(c[np.argmin(np.abs(c - t))]), True) if len(c) else (t, False)


def offset_after(t0, t_max, line_peak):
    m = (RT >= t0) & (RT <= t_max)
    idx = np.where(m & ((rms < line_peak - 30) | (rms < -50)))[0]
    return float(RT[idx[0]]) if len(idx) else float(t_max)


# ---------------------------------------------------------------- fuse
FRIC = ('s', 'sh', 'f', 'th', 'h')       # fricative / aspirated starts: the CTC spike lands inside the hiss, look further back
def snap_word(word, t):
    if word.lower().startswith(FRIC) and word.lower() not in ('the', 'that', 'this'):
        return snap(t, -0.18, 0.06)
    return snap(t)


# per-model bias against the acoustic onsets: snap each model's own estimate, median of (snapped - estimate)
MODELS = [f'{m}_{k}' for k in STEMS for m in ('nemo', 'mms')]
BIAS = {}
for mk in MODELS:
    m, k = mk.split('_')
    d = []
    for l in L:
        if str(l['id']) in OV.get('line_windows', {}): continue
        for wi, w in enumerate(l['words']):
            t = LOC[k][str(l['id'])][m][wi]['start']
            if t is None: continue
            c = CAND[(CAND >= t - 0.15) & (CAND <= t + 0.10)]
            if len(c): d.append(c[np.argmin(np.abs(c - t))] - t)
    BIAS[mk] = float(np.median(d))
print('model bias (onset - estimate, ms):', {k: round(v * 1000) for k, v in BIAS.items()})

out, dis = [], []
for l in L:
    lid = l['id']; a, b = lw[lid]
    est = {f'{m}_{k}': [w['start'] for w in LOC[k][str(lid)][m]] for k in STEMS for m in ('nemo', 'mms')}
    words = []
    for wi, w in enumerate(l['words']):
        v = np.array([est[k][wi] + BIAS[k] for k in est if est[k][wi] is not None])
        keep = np.array([abs(x - np.median(np.delete(v, i))) <= 0.15 for i, x in enumerate(v)]) if len(v) > 2 else np.ones(len(v), bool)
        c = float(np.median(v[keep] if keep.any() else v)); how = 'median'
        if keep.sum() < 3 or (v[keep].max() - v[keep].min()) > 0.15:
            # no 3-of-4 consensus: resolve on the vocal-stem envelope -- score every estimate by the strongest onset
            # candidate within [-80, +50] ms, weighted by proximity; take the best-scoring estimate
            sc = []
            for e in v:
                mm = (ON_T >= e - 0.08) & (ON_T <= e + 0.05)
                sc.append(max([ON_S[j] * (1 - abs(ON_T[j] - e) / 0.1) for j in np.where(mm)[0]], default=0.0))
            c = float(v[int(np.argmax(sc))]); how = 'envelope'
        t, snapped = snap_word(w, c)
        fo = fricative_onset(t) if w.lower().startswith(('s', 'sh')) else None
        if fo is not None and fo < t - 0.02:
            t_vowel = t; t = fo; snapped = 'fricative'
        else: t_vowel = None
        words.append(dict(w=w, start=t, vowel=round(t_vowel, 3) if t_vowel else None, ctc_median=round(c, 3), snapped=snapped, n_est=int(keep.sum()), resolved=how,
                          est={k: est[k][wi] for k in est}, spread_ms=int(round((v[keep].max() - v[keep].min()) * 1000)) if keep.any() else None,
                          whisper=wh_est.get((lid, wi))))
    for wi in range(1, len(words)):
        if words[wi]['start'] < words[wi - 1]['start'] + 0.04: words[wi]['start'] = words[wi - 1]['start'] + 0.04
    pk = rms[(RT >= words[0]['start']) & (RT <= b)].max()
    for wi, w in enumerate(words):
        if wi + 1 < len(words): w['end'] = words[wi + 1]['start'] - 0.01
        else:
            mms_end = max(LOC[k][str(lid)]['mms'][wi]['end'] for k in STEMS)
            nxt = win[ids[ids.index(lid) + 1]][0] if lid != ids[-1] else 121.84
            w['end'] = min(offset_after(max(w['start'] + 0.15, mms_end - 0.1), b + 0.5, pk), nxt - 0.01)
    # syllables from MMS char spans (rf)
    for wi, w in enumerate(words):
        syl = sung.SYL.get(w['w'])
        if not syl: continue
        chars = LOC['rf'][str(lid)]['mms'][wi]['chars']; al = ''.join(c for c in l['align'][wi].lower() if c.isalpha())
        pos, sy = 0, []
        for si, s in enumerate(syl):
            n = len(s)
            if si == 0: sy.append(dict(s=s, start=round(w['start'], 3)))
            else:
                t0 = chars[min(pos, len(chars) - 1)]; t1, ok = snap(t0, -0.06, 0.06)
                sy.append(dict(s=s, start=round(max(t1, sy[-1]['start'] + 0.04), 3), snapped=ok))
            pos += n
        w['syllables'] = sy
    for k2, v in OV.get('words', {}).items():
        oid, owi = map(int, k2.split(':'))
        if oid == lid:
            words[owi].update(v); words[owi]['override'] = True
            if 'start' in v and words[owi].get('syllables'): words[owi]['syllables'][0]['start'] = v['start']
    for w in words:
        w['start'] = round(w['start'], 3); w['end'] = round(w['end'], 3)
        nm, mm = w['est']['nemo_rf'], w['est']['mms_rf']
        wh = w['whisper']['start'] if w['whisper'] else None
        row = dict(line=lid, wi=l['words'].index(w['w']), w=w['w'], fused=w['start'], nemo_rf=nm, mms_rf=mm, nemo_dm=w['est']['nemo_dm'], mms_dm=w['est']['mms_dm'],
                   whisper=wh, d_nemo_mms_ms=int(round((nm - mm) * 1000)) if nm is not None else None,
                   d_fused_whisper_ms=int(round((w['start'] - wh) * 1000)) if wh is not None else None,
                   resolved=w['resolved'], snapped=w['snapped'], override=w.get('override', False),
                   agrees_with=[k for k in ('nemo_rf', 'mms_rf', 'nemo_dm', 'mms_dm') if w['est'][k] is not None and abs(w['est'][k] - w['start']) <= 0.04]
                               + (['whisper'] if wh is not None and abs(wh - w['start']) <= 0.06 else []))
        if (row['d_nemo_mms_ms'] is not None and abs(row['d_nemo_mms_ms']) > 60) or (row['d_fused_whisper_ms'] is not None and abs(row['d_fused_whisper_ms']) > 60):
            dis.append(row)
    out.append(dict(id=lid, section=l['section'], kind=l['kind'], text=l['text'], window=lw[lid], start=words[0]['start'],
                    end=words[-1]['end'], words=words))
for i, l in enumerate(out):
    if i + 1 < len(out): l['words'][-1]['end'] = round(min(l['words'][-1]['end'], out[i + 1]['words'][0]['start'] - 0.01), 3)
    l['start'] = l['words'][0]['start']; l['end'] = l['words'][-1]['end']
json.dump(dict(model_bias_ms={k: round(v * 1000) for k, v in BIAS.items()}, lines=out), open(os.path.join(W, 'audio/words.json'), 'w'), indent=1)
json.dump(dis, open(os.path.join(W, 'audio/word_disagreements.json'), 'w'), indent=1)
allw = [w for l in out for w in l['words']]
print('fricative onsets:', ' '.join(f"{w['w']}@{w['start']:.3f}(vowel {w['vowel']:.3f})" for w in allw if w.get('vowel')))
d = np.array([w['start'] - w['ctc_median'] for w in allw if w['snapped'] is True])
print(f"{len(allw)} words; snapped {int(sum(bool(w['snapped']) for w in allw))}; snap shift median {np.median(d) * 1000:.0f} ms, IQR "
      f"{np.percentile(d, 25) * 1000:.0f}..{np.percentile(d, 75) * 1000:.0f} ms; disagreements >60 ms: {len(dis)}")
for l in out:
    print(f"{l['id']:2d} {l['start']:7.2f}-{l['end']:7.2f} " + ' '.join(f"{w['w']}@{w['start']:.2f}" for w in l['words']))
