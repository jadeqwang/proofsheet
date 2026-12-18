"""Lip-sync lag of every collected re-shoot take, measured as the renderer plays it (clipTime = t - t0 + lag).

Adapted from the remix's sync/lag_curve.py + sync_report.py: reads pipeline/reshoot/manifest.json and shots.json, uses
this recording's vocal stem (audio/stem_vocals_kim.wav), and correlates two mouth-openness tracks (anime-face cascade
ROI; skin-blob colour metric) with the vocal RMS envelope over the shot window, for lags of +-0.46 s. A lag is trusted
when both metrics peak together. Writes pipeline/sync/lags.json and prints one line per take.
  /home/jade/Documents/video-toolkit/.venv/bin/python -I pipeline/sync/measure.py [shot_id ...]
"""
import json, os, sys
import numpy as np, librosa
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import mouth, mouth_color
FPS = 24
y, sr = librosa.load(os.path.join(ROOT, "audio/stem_vocals_kim.wav"), sr=22050, mono=True)
hop = sr // FPS
env = librosa.feature.rms(y=y, frame_length=hop * 2, hop_length=hop, center=True)[0]
et = np.arange(len(env)) / FPS
LAGS = [k / FPS for k in range(-11, 12)]


def curve(v, t0, win):
    v = np.asarray(v, float); ok = np.isfinite(v)
    if ok.sum() < 8: return None
    v = np.where(ok, v, np.nanmedian(v)); v = v - np.convolve(v, np.ones(12) / 12, mode="same")
    e = env - np.convolve(env, np.ones(12) / 12, mode="same")
    ts = np.arange(int(win[0] * FPS), int(win[1] * FPS)) / FPS
    out = []
    for lag in LAGS:
        ci = np.clip(np.round((ts - t0 + lag) * FPS).astype(int), 0, len(v) - 1)
        c = np.corrcoef(v[ci], np.interp(ts, et, e))[0, 1]
        out.append(0.0 if not np.isfinite(c) else float(c))
    return out


def main():
    man = json.load(open(os.path.join(ROOT, "pipeline/reshoot/manifest.json")))
    shots = {s["id"]: s for s in json.load(open(os.path.join(ROOT, "pipeline/reshoot/shots.json")))["shots"]}
    outp = os.path.join(HERE, "lags.json")
    res = json.load(open(outp)) if os.path.exists(outp) else {}
    for sid, ent in man.items():
        tl = ent["takes"]
        if sys.argv[1:] and sid not in sys.argv[1:]: continue
        s = shots[sid]
        if not s.get("audio") or s["audio"]["kind"] != "voc": continue
        t0 = s["take_window"]["t0"]
        ws = [w for w in s["words"]]
        a = max(s["shot_window"][0], t0) if not s["status"].startswith("new") else min(w["t"] for w in ws) - 0.1
        b = min(s["shot_window"][1], s["take_window"]["t1"]) if not s["status"].startswith("new") else min(max(w["end"] for w in ws) + 0.1, s["take_window"]["t1"])
        for t in tl:
            f = t.get("file") or (t.get("files") or [None])[0]
            if not f or not os.path.exists(os.path.join(ROOT, f)): continue
            key = os.path.basename(f)
            if key in res: r = res[key]
            else:
                p = os.path.join(ROOT, f)
                tr = mouth.track(p)
                face = curve(tr["open"], t0, (a, b)) if tr["hit"] >= 0.3 else None
                col = curve(mouth_color.openness(p)[0], t0, (a, b))
                r = {"shot": sid, "t0": t0, "win": [round(a, 3), round(b, 3)], "hit": round(tr["hit"], 2), "face": face, "colour": col}
                res[key] = r; json.dump(res, open(outp, "w"), indent=1)
            def pk(c):
                if c is None: return "   n/a      "
                i = int(np.argmax(c)); return f"{LAGS[i]:+.2f} r={c[i]:.2f} (r0={c[11]:.2f})"
            print(f"{key:44s} win {r['win'][0]:.2f}-{r['win'][1]:.2f} hit {r['hit']:.2f}  face {pk(r['face'])}  colour {pk(r['colour'])}")


main()
