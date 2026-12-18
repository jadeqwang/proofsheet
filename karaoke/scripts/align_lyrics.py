#!/usr/bin/env python
"""Forced-align canonical lyric lines to the LEAD stem (wav2vec2 CTC, per vocal window); cross-check with whisper words.
Adapted from rare-earth-alt-pop/analysis/songmap/pipeline/ctc_align.py.

  align_lyrics.py <song> LINES.json WHISPER.json      (python with torch + torchaudio + librosa)

LINES.json: {"lines": ["text", ...], "windows": [[t0, t1, first_line, last_line], ...]}
Writes <song>/work/align.json: [{line, word, t, end, conf, whisper_t}]
"""
import json, re, sys, os, torch, torchaudio, librosa, numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
song, LJ, WH = sys.argv[1:4]
sd = os.path.join(ROOT, song)
spec = json.load(open(LJ)); LINES = spec["lines"]
B = torchaudio.pipelines.WAV2VEC2_ASR_LARGE_LV60K_960H
dev = "cuda" if torch.cuda.is_available() else "cpu"
model = B.get_model().to(dev).eval(); labels = B.get_labels(); d = {c: i for i, c in enumerate(labels)}
VOC = os.path.join(sd, "stems", "lead.wav")
y, _ = librosa.load(VOC, sr=16000, mono=True)
def toks(w): return [d[c] for c in re.sub(r"[^A-Z']", "", w.upper().replace("-", "").replace("’", "'"))]
out = []
for a, b, l0, l1 in spec["windows"]:
    lis = list(range(l0, l1 + 1))
    seg = torch.tensor(y[int(a * 16000):int(b * 16000)])[None].to(dev)
    with torch.inference_mode():
        em, _ = model(seg); em = torch.log_softmax(em, -1)
    words = [(li, w) for li in lis for w in LINES[li].split()]
    tk, wid = [], []
    for k, (_, w) in enumerate(words):
        if k: tk.append(d["|"]); wid.append(-1)
        t = toks(w); tk += t; wid += [k] * len(t)
    al, sc = torchaudio.functional.forced_align(em, torch.tensor([tk], dtype=torch.int32).to(dev), blank=0)
    al, sc = al[0].cpu().numpy(), sc[0].exp().cpu().numpy()
    fr = (b - a) / em.shape[1]
    pos, j, prev = [], -1, 0
    for f, lab in enumerate(al):
        if lab != 0 and (lab != prev or j < 0 or (f > 0 and al[f - 1] == 0)):
            j += 1
        prev = lab
        if lab != 0: pos.append((f, j, sc[f]))
    st = {}
    for f, j, s in pos:
        k = wid[j]
        if k < 0: continue
        e = st.setdefault(k, [f, f, []]); e[0] = min(e[0], f); e[1] = max(e[1], f); e[2].append(s)
    for k, (li, w) in enumerate(words):
        f0, f1, ss = st[k]
        out.append({"line": li, "word": w, "t": round(a + f0 * fr, 3), "end_c": round(a + (f1 + 1) * fr, 3), "conf": round(float(np.mean(ss)), 3)})
# word end = next word start within the line; line end = last char + sustain while the lead stem stays loud
v22, sr = librosa.load(VOC, sr=22050, mono=True); hop = 128
rms = librosa.feature.rms(y=v22, frame_length=1024, hop_length=hop)[0]; rn = rms / np.percentile(rms, 99)
for i, o in enumerate(out):
    nxt = out[i + 1] if i + 1 < len(out) else None
    if nxt and nxt["line"] == o["line"]:
        o["end"] = nxt["t"]
    else:
        k = int(o["end_c"] * sr / hop)
        while k < len(rn) - 1 and rn[k] > 0.10 and k * hop / sr < o["end_c"] + 2.5: k += 1
        o["end"] = round(max(o["end_c"], k * hop / sr), 3)
        if nxt: o["end"] = round(min(o["end"], nxt["t"] - 0.02), 3)
ww = [w for s in json.load(open(WH))["segments"] for w in s["words"]]
key = lambda s: re.sub(r"[^a-z]", "", s.lower())[:3]
for o in out:
    near = min(ww, key=lambda w: abs(w["start"] - o["t"]) + (0 if key(w["word"]) == key(o["word"]) else 5))
    o["whisper_t"] = round(near["start"], 3) if key(near["word"]) == key(o["word"]) else None
json.dump(out, open(os.path.join(sd, "work", "align.json"), "w"), indent=1)
for li in range(len(LINES)):
    ws = [o for o in out if o["line"] == li]
    print(f"L{li:02d} {ws[0]['t']:7.2f}-{ws[-1]['end']:7.2f} | " + " ".join(
        f"{o['word']}@{o['t']:.2f}({o['conf']:.2f}{'' if o['whisper_t'] is None else ',%+.2f' % (o['whisper_t'] - o['t'])})" for o in ws))
