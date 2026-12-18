"""Every word onset in tools/karaoke/lyrics_v6_timed.json vs onset-strength peaks of a lead stem.
usage: tools/karaoke/onset_check.py STEM.wav   (e.g. inputs/karaoke/Proof_lead_v6.wav, Suno lead stem of v6)"""
import json, sys, numpy as np, soundfile as sf, librosa
y, sr = sf.read(sys.argv[1]); y = y.mean(1) if y.ndim > 1 else y
y = librosa.resample(y, orig_sr=sr, target_sr=22050); sr = 22050; hop = 220
on = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
pk = librosa.util.peak_pick(on, pre_max=3, post_max=3, pre_avg=8, post_avg=8, delta=0.4, wait=5)
pt = pk * hop / sr
rms = 20*np.log10(librosa.feature.rms(y=y, hop_length=hop, frame_length=1024)[0] + 1e-9)
import os; _h = os.path.dirname(os.path.abspath(__file__)); _f = os.path.join(_h, "lyrics_v6_timed.json"); d = json.load(open(_f if os.path.exists(_f) else os.path.join(_h, "lyrics_v6_timed.example.json")))
rows = []
for L in d["lines"]:
    for w in L["words"]:
        j = np.argmin(np.abs(pt - w["s"])); dt = pt[j] - w["s"]
        rows.append((L["section"], w["w"], w["s"], dt, rms[int(w["s"]*sr/hop)+5]))
dts = np.array([r[3] for r in rows])
a = np.abs(dts)
print("%d words: |onset - nearest stem onset peak| median %.3f s, <=0.05: %d, <=0.10: %d, <=0.20: %d" % (len(a), np.median(a), (a<=.05).sum(), (a<=.1).sum(), (a<=.2).sum()))
for r in rows:
    if abs(r[3]) > 0.2 or r[0] == "Bridge":
        print("  %-9s %-12s %.2f  nearest peak %+.2f  rms %.0f dB" % r)
