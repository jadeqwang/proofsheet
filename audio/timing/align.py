"""Forced alignment of the sung script (tools/audio/sung.py) to a vocal stem, two independent acoustic models, each as ONE
global Viterbi pass over the whole song (a line cannot land in the wrong chorus; instrumental gaps are absorbed by blank):

  nemo  NVIDIA NeMo conformer-CTC-large (BPE, 40 ms frames; tools/audio/ctc.py from holdfire), log-probs on 30 s windows
        with 10 s overlap, centre parts stitched.
  mms   torchaudio MMS_FA (wav2vec2 trained for forced alignment on 1100+ languages, characters, 20 ms frames), whole song
        in one forward pass on the GPU, torchaudio.functional.forced_align.

    .venv/bin/python tools/audio/align.py work/stems/vocals.wav rf         -> work/asr/align_rf.json
    .venv/bin/python tools/audio/align.py work/stems/vocals_demucs.wav dm  -> work/asr/align_dm.json
Output: {model: [{id, words:[{w, start, end, score, chars:[[start,end],...] (mms only)}]}]}
"""
import json, os, sys
import numpy as np, soundfile as sf, librosa, torch, torchaudio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctc, sung

ROOT = ctc.ROOT


def nemo_logprobs(y16, win=30.0, hop=20.0):
    dur = len(y16) / 16000; nF = int(np.ceil(dur / ctc.FRAME)); out = np.zeros((nF, len(ctc.VOC)), np.float32)
    filled = np.zeros(nF, bool); a = 0.0
    while a < dur:
        b = min(dur, a + win); lp = ctc.logprobs(y16, a, b)
        f0 = int(round(a / ctc.FRAME)); n = min(len(lp), nF - f0)
        kf = 0 if a == 0 else int((win - hop) / 2 / ctc.FRAME)
        kt = n if b >= dur else n - int((win - hop) / 2 / ctc.FRAME)
        out[f0 + kf:f0 + kt] = lp[kf:kt]; filled[f0 + kf:f0 + kt] = True
        if b >= dur: break
        a += hop
    out[~filled] = np.log(np.eye(len(ctc.VOC))[ctc.BLANK] * 0.999 + 1e-6)
    return out


def run_nemo(y16, L):
    lp = nemo_logprobs(y16)
    toks, owner = [], []
    for li, l in enumerate(L):
        for wi, w in enumerate(l['align']):
            p = ctc.tokenize(w); toks += p; owner += [(li, wi)] * len(p)
    path, ext = ctc.viterbi(lp, np.array(toks))
    first, last, sc = {}, {}, {}
    for t, s in path:
        if s % 2 == 1:
            k = owner[(s - 1) // 2]; first.setdefault(k, t); last[k] = t; sc.setdefault(k, []).append(lp[t, ext[s]])
    return [dict(id=l['id'], words=[dict(w=w, start=round(first[(li, wi)] * ctc.FRAME, 3), end=round((last[(li, wi)] + 1) * ctc.FRAME, 3),
                                         score=round(float(np.exp(np.mean(sc[(li, wi)]))), 3)) for wi, w in enumerate(l['words'])])
            for li, l in enumerate(L)]


def run_mms(y16, L):
    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=False).cuda().eval()
    dic = bundle.get_dict(star=None)
    x = torch.from_numpy(y16 / (np.abs(y16).max() + 1e-9) * 0.7)[None].float().cuda()
    with torch.inference_mode():
        em, _ = model(x)
    em = torch.log_softmax(em, -1)
    fr = (len(y16) / 16000) / em.shape[1]
    words = [(li, wi, ''.join(c for c in w.lower() if c in dic)) for li, l in enumerate(L) for wi, w in enumerate(l['align'])]
    tok = [dic[c] for _, _, w in words for c in w]
    ali, scores = torchaudio.functional.forced_align(em, torch.tensor([tok], dtype=torch.int32, device='cuda'), blank=0)
    spans = torchaudio.functional.merge_tokens(ali[0], scores[0].exp())
    res = {}; k = 0
    for li, wi, w in words:
        sp = spans[k:k + len(w)]; k += len(w)
        res[(li, wi)] = dict(start=round(sp[0].start * fr, 3), end=round(sp[-1].end * fr, 3),
                             score=round(float(np.mean([s.score for s in sp])), 3),
                             chars=[[round(s.start * fr, 3), round(s.end * fr, 3)] for s in sp])
    return [dict(id=l['id'], words=[dict(w=w, **res[(li, wi)]) for wi, w in enumerate(l['words'])]) for li, l in enumerate(L)]


if __name__ == '__main__':
    voc, tag = sys.argv[1], sys.argv[2]
    y, sr = sf.read(voc); y = y.mean(1) if y.ndim > 1 else y
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000, res_type='soxr_hq').astype(np.float32)
    L = sung.build()
    out = dict(nemo=run_nemo(y16, L), mms=run_mms(y16, L))
    os.makedirs(os.path.join(ROOT, 'work/asr'), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, f'work/asr/align_{tag}.json'), 'w'), indent=1)
    for a, b in zip(out['nemo'], out['mms']):
        print(f"{a['id']:2d} " + ' '.join(f"{x['w']}@{x['start']:.2f}/{z['start']:.2f}" for x, z in zip(a['words'], b['words'])))
