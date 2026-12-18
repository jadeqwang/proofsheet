#!/usr/bin/env python3
"""LIPSYNC v6 MEASURE: constant picture-vs-sound offset of the singer's mouth in media/comp/<ID>.mp4.
   python tools/review/ls6_offset.py [ID ...] [--retrack]
d > 0 = picture LATE (mouth event happens d frames after the sound); fix = advance the picture d frames.
Re-execs itself into the mediapipe venv (MP_PY of sing_onset_v4).  Series cache: work/lipsync6/series/<ID>.json."""
import json, math, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import sing_onset_v4 as S
try:
    import mediapipe  # noqa
except ImportError:
    if os.environ.get("LS6_REEXEC") != "1":
        sys.exit(subprocess.run([S.MP_PY, os.path.abspath(__file__)] + sys.argv[1:], env=dict(os.environ, LS6_REEXEC="1")).returncode)
import numpy as np
from scipy.io import wavfile

OUT = os.path.join(ROOT, "work/lipsync6"); FPS = 24.0
DS = list(range(-10, 11))
# shots measured on part of the file only; seed overrides if tracking fails
EXTRA = {"E3": dict(frames=72), "B2": dict(frames=57), "G5": dict(only=None)}
CLOSE_CH = set("妈蹦没白不拔把每")
_audio = {}


def envelope():
    if "e" not in _audio:
        sr, x = wavfile.read(os.path.join(ROOT, "work/stems/vocals_v4.wav"))
        x = x.astype(np.float64)
        if x.ndim > 1: x = x.mean(1)
        x /= max(1.0, np.abs(x).max())
        hop = sr / FPS
        n = int(len(x) / hop)
        e = np.array([math.sqrt(np.mean(x[int(i * hop):int((i + 1) * hop)] ** 2)) for i in range(n)])
        _audio["e"] = e
    return _audio["e"]


def smooth(e):
    return np.convolve(e, [0.25, 0.5, 0.25], mode="same")


def get_series(sid, cfg, retrack=False):
    p = os.path.join(OUT, "series", sid + ".json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p) and not retrack:
        return json.load(open(p))
    frames = S.read_frames(os.path.join(ROOT, "media/comp", sid + ".mp4"))
    rows = S.track(frames, cfg["seed"], cfg.get("upscale", False))
    j = dict(n=len(frames), rows=[None if r is None else dict(gap=float(r["gap"]), width=float(r["width"]), fh=float(r["fh"]), nose=[float(v) for v in r["nose"]],
                                                                 mouth=[float(v) for v in r["mouth"]]) for r in rows])
    json.dump(j, open(p, "w"))
    return j


def sound_words(sid, cfg, nm):
    """words of the singer (non-echo, singer in kinds) + mask of frames (relative to the shot) inside other singers' lines"""
    T = json.load(open(os.path.join(ROOT, "analysis/timing_v4.json")))
    t0 = cfg["t0"]
    ws = []
    other = []
    for l in T["lines"]:
        if l.get("echo"): continue
        if l["singer"] in cfg["kinds"]:
            for w in l["words"]:
                if cfg.get("only") and w["w"] not in cfg["only"]: continue
                a = (w["start"] - t0) * FPS; b = (w["end"] - t0) * FPS
                on = math.ceil(a - 1e-6); en = max(math.ceil(b - 1e-6), on + 1)
                if on >= nm or en <= -2: continue
                ws.append(dict(w=w["w"], on=on, end=en, conf=w.get("confidence", ""), line=l["id"]))
        else:
            other.append(((l["start"] - t0) * FPS, (l["end"] - t0) * FPS, l["singer"]))
    return ws, other


def is_close(w):
    c = w[0]
    return c in CLOSE_CH or (c.isascii() and c.lower() in "mbp")


def analyse(sid):
    cfg = dict(S.SHOTS[sid]); cfg.update({k: v for k, v in EXTRA.get(sid, {}).items() if v is not None})
    ser = get_series(sid, cfg)
    n = ser["n"]; nm = min(n, cfg.get("frames", n))
    rows = ser["rows"]
    g = np.array([r["gap"] if r else np.nan for r in rows]); wd = np.array([r["width"] if r else np.nan for r in rows])
    ws, other = sound_words(sid, cfg, nm)
    res = dict(shot=sid, who=cfg["who"], frames=n, measured=nm, n_words=len(ws))
    if not ws or np.isnan(g[:nm]).mean() > 0.5:
        res.update(verdict="NOT MEASURABLE", why="no words or face lost on >50% of frames"); return res, cfg, ser, ws, g, wd, None, None
    # audio envelope per shot frame (song time), padded range
    e = smooth(envelope()); t0f = int(round(cfg["t0"] * FPS))
    def env_at(f):
        i = t0f + f
        return e[i] if 0 <= i < len(e) else 0.0
    ovl = np.zeros(nm + 30, bool)  # index f+10
    for a, b, s in other:
        for f in range(max(-10, int(a)), min(nm + 20, int(b) + 1)):
            ovl[f + 10] = True
    first = min(w["on"] for w in ws); last = max(w["end"] for w in ws)
    lo, hi = max(0, first - 6), min(nm, last + 6)
    rest = np.nanpercentile(g[:nm], 10); R = np.nanpercentile(g[:nm], 90) - rest
    # (i) Pearson
    rs = {}
    for d in DS:
        xs, ys = [], []
        for f in range(lo, hi):
            if np.isnan(g[f]) or ovl[f - d + 10]: continue
            xs.append(g[f]); ys.append(env_at(f - d))
        rs[d] = float(np.corrcoef(xs, ys)[0, 1]) if len(xs) > 8 and np.std(xs) > 0 and np.std(ys) > 0 else float("nan")
    rv = np.array([rs[d] for d in DS])
    r_best = DS[int(np.nanargmax(rv))]
    peaks = [DS[i] for i in range(len(DS)) if not np.isnan(rv[i]) and (i == 0 or rv[i] >= rv[i - 1]) and (i == len(DS) - 1 or rv[i] >= rv[i + 1])]
    peaks = sorted(peaks, key=lambda d: -rs[d])[:3]
    # (ii) rises, (iii) closures
    lags, clos = [], []
    thr = rest + 0.3 * R
    for w in ws:
        on = w["on"]
        if on < 0 or on >= nm: continue
        a = max(0, on - 6); b = min(nm - 1, on + 8)
        seg = g[a:b + 1]
        if np.isnan(seg).mean() > 0.3: w["rise"] = None; continue
        gg = np.where(np.isnan(g), np.nan, g)
        meth = "slope"; rf = None
        if not np.isnan(g[a]) and g[a] < thr and np.nanmax(seg) > thr:
            for f in range(a, b + 1):
                if not np.isnan(g[f]) and g[f] > thr: rf = f; meth = "thr"; break
        if rf is None:
            dg = np.array([g[f] - g[f - 1] if f > 0 and not np.isnan(g[f]) and not np.isnan(g[f - 1]) else -9 for f in range(a, b + 1)])
            if dg.max() > max(0.004, 0.05 * R): rf = a + int(dg.argmax())
        w["rise"] = None if rf is None else rf - on; w["rise_m"] = meth
        if rf is not None: lags.append(rf - on)
        if is_close(w["w"]):
            a2 = max(0, on - 5); b2 = min(nm - 1, on + 3)
            s2 = g[a2:b2 + 1]
            if not np.isnan(s2).all() and np.nanmax(s2) - np.nanmin(s2) > max(0.01, 0.1 * R):
                cf = a2 + int(np.nanargmin(s2)); w["close"] = cf - on; clos.append(cf - on)
    res.update(r_best=r_best, r_peaks=";".join("%+d:%.2f" % (d, rs[d]) for d in peaks), r_at0=round(rs[0], 3), rest=round(float(rest), 4), R=round(float(R), 4),
               n_overlap_frames=int(ovl[lo + 10:hi + 10].sum()))
    if lags:
        med = float(np.median(lags)); q1, q3 = np.percentile(lags, [25, 75])
        near = sum(1 for x in lags if abs(x - round(med)) <= 1)
        res.update(rise_med=med, rise_iqr="%.1f..%.1f" % (q1, q3), rise_n=len(lags), rise_agree=near, rise_agree_pct=round(100 * near / len(lags)))
    if clos:
        res.update(close_med=float(np.median(clos)), close_n=len(clos), close_list=",".join(map(str, clos)))
    # verdict
    face_px = int(np.nanmedian([r["fh"] for r in rows if r]))
    res["face_px"] = face_px
    if not lags or len(lags) < 4 or face_px < 60:
        res.update(verdict="NOT MEASURABLE", why="only %d words with a measurable rise, face %d px" % (len(lags), face_px))
    else:
        md = round(res["rise_med"])
        support = [("r", r_best)] + ([("close", res["close_med"])] if clos else [])
        sup_ok = [k for k, v in support if abs(v - res["rise_med"]) <= 1.5]
        if abs(md) >= 2 and sup_ok and res["rise_agree_pct"] >= 60:
            res.update(verdict="CLEAR %+d f" % md, why="rise median %+.1f, agrees with %s, %d%% words within +-1" % (res["rise_med"], "+".join(sup_ok), res["rise_agree_pct"]))
        else:
            res.update(verdict="NO CLEAR OFFSET", why="rise median %+.1f (%d%% within +-1 of it), r-best %+d, closure %s" % (res["rise_med"], res["rise_agree_pct"], r_best, res.get("close_med", "-")))
    best = round(res["rise_med"]) if lags else r_best
    # d used for the dbest strip: rise median if CLEAR else r-best if |.|>=1... keep rise median (lead's candidate)
    res["d_strip"] = best
    return res, cfg, ser, ws, g, wd, rs, (e, t0f, other)


def crops(sid, ser, nm, frames, f0, f1, ws, d, out_prefix, tag):
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    rows = ser["rows"]
    fhs = [r["fh"] for r in rows if r]; fh = float(np.median(fhs))
    bw = int(max(60, fh * 0.95)); bh = int(bw * 0.62)
    sc = 3 if bw < 110 else 2
    cw, ch = bw * sc, bh * sc; lab = 48
    cols = max(3, min(8, 1960 // cw)); per = cols * 6
    font = ImageFont.truetype(S.CJK_FONT, 15); small = ImageFont.truetype(S.LATIN_FONT, 11); latin = ImageFont.truetype(S.LATIN_FONT, 14)
    word_at = {}
    for w in ws:
        for f in range(max(w["on"], -50), w["end"]): word_at.setdefault(f, w)
    fl = list(range(f0, f1)); parts = [fl[i:i + per] for i in range(0, len(fl), per)]
    last = None; names = []
    for pi, part in enumerate(parts):
        nrows = math.ceil(len(part) / cols)
        img = Image.new("RGB", (cols * cw, nrows * (ch + lab)), (22, 20, 15)); dr = ImageDraw.Draw(img)
        for k, f in enumerate(part):
            r = rows[f]
            if r: last = np.array(r["mouth"])
            if last is None: continue
            x0, y0 = int(last[0] - bw / 2), int(last[1] - bh / 2)
            pad = cv2.copyMakeBorder(frames[f], bh, bh, bw, bw, cv2.BORDER_CONSTANT, value=(20, 20, 20))
            crop = cv2.resize(pad[y0 + bh:y0 + 2 * bh, x0 + bw:x0 + 2 * bw], (cw, ch), interpolation=cv2.INTER_CUBIC)
            cx, cy = (k % cols) * cw, (k // cols) * (ch + lab)
            img.paste(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), (cx, cy))
            w = word_at.get(f - d); on = w is not None and w["on"] == f - d
            dr.rectangle([cx, cy + ch, cx + cw - 1, cy + ch + lab - 1], fill=(70, 60, 30) if on else (40, 36, 28))
            dr.text((cx + 4, cy + ch + 2), "f%d%s%s" % (f, "  ONSET" if on else "", "" if r else " noface"), font=small, fill=(255, 150, 100) if on else (190, 190, 190))
            if w: dr.text((cx + 4, cy + ch + 16), w["w"], font=font if ord(w["w"][0]) > 0x2e80 else latin, fill=(120, 230, 140))
            if r: dr.rectangle([cx + 4, cy + ch + lab - 9, cx + 4 + int((cw - 8) * min(1, r["gap"] / 0.2)), cy + ch + lab - 4], fill=(217, 180, 90))
            if on: dr.rectangle([cx, cy, cx + cw - 1, cy + ch - 1], outline=(255, 90, 60), width=3)
        nm_ = "%s_%s%s.jpg" % (sid, tag, "" if pi == 0 else "_p%d" % (pi + 1))
        img.save(os.path.join(OUT, "strips", nm_), quality=84); names.append(nm_)
    return names


def plot(sid, res, g, ws, nm, e, t0f, rs, f0, f1):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm; fm.fontManager.addfont(S.CJK_FONT); plt.rcParams["font.family"]=["DejaVu Sans","Droid Sans Fallback"]
    fig, ax = plt.subplots(2, 1, figsize=(11, 5.5), gridspec_kw=dict(height_ratios=[3, 1.4]))
    fr = np.arange(f0, f1); env = np.array([e[t0f + f] if 0 <= t0f + f < len(e) else 0 for f in fr])
    ax[0].plot(fr, g[f0:f1], color="#c8802a", label="mouth gap / face h"); ax[0].set_ylabel("g")
    a2 = ax[0].twinx(); a2.plot(fr, env, color="#3a6ea5", label="vocal RMS"); a2.set_ylabel("env")
    for w in ws:
        if f0 <= w["on"] < f1:
            ax[0].axvline(w["on"], color="#999", lw=.6, ls=":"); ax[0].text(w["on"], ax[0].get_ylim()[1], w["w"], fontsize=7, rotation=90, va="top",)
            if w.get("rise") is not None: ax[0].plot([w["on"] + w["rise"]], [g[w["on"] + w["rise"]]], "rv", ms=4)
    ax[0].set_title("%s  %s   (red v = detected rise; dotted = word onset)" % (sid, res.get("verdict", "")), fontsize=9)
    ax[0].set_xlabel("frame")
    if rs: ax[1].bar(DS, [rs[d] for d in DS], color="#777"); ax[1].set_title("r(g[f], env[f-d]); d>0 = picture late", fontsize=8); ax[1].set_xticks(DS)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "strips", sid + "_plot.png"), dpi=90); plt.close(fig)


def main():
    a = sys.argv[1:]; retrack = "--retrack" in a; a = [x for x in a if not x.startswith("--")]
    ids = a or list(S.SHOTS)
    os.makedirs(os.path.join(OUT, "strips"), exist_ok=True)
    allres = {}
    tsvp = os.path.join(OUT, "offsets.json")
    if os.path.exists(tsvp): allres = json.load(open(tsvp))
    for sid in ids:
        if retrack:
            try: os.remove(os.path.join(OUT, "series", sid + ".json"))
            except OSError: pass
        res, cfg, ser, ws, g, wd, rs, aud = analyse(sid)
        nm = res["measured"]
        if rs is not None:
            frames = S.read_frames(os.path.join(ROOT, "media/comp", sid + ".mp4"))
            f0 = max(0, min(w["on"] for w in ws) - 4); f1 = min(nm, max(w["end"] for w in ws) + 4)
            d = res["d_strip"]
            res["strips"] = crops(sid, ser, nm, frames, f0, f1, ws, 0, "", "d0") + crops(sid, ser, nm, frames, f0, f1, ws, d, "", "dbest")
            plot(sid, res, g, ws, nm, aud[0], aud[1], rs, f0, f1)
            res["words"] = [dict(w=w["w"], on=w["on"], conf=w["conf"], rise=w.get("rise"), close=w.get("close")) for w in ws]
            res["r_curve"] = {str(k): round(v, 3) for k, v in rs.items()}
        allres[sid] = res
        print(sid, res.get("verdict"), "|", res.get("why"), "| r_best", res.get("r_best"), res.get("r_peaks"), "| rise", res.get("rise_med"), res.get("rise_iqr"), "n", res.get("rise_n"), "agree", res.get("rise_agree_pct"), "| close", res.get("close_med"), res.get("close_n"), "| face", res.get("face_px"), flush=True)
        print("   rises:", [(w["w"], w.get("rise")) for w in ws if w.get("rise") is not None][:40], flush=True)
        json.dump(allres, open(tsvp, "w"), ensure_ascii=False, indent=1)
    cols = ["shot", "verdict", "d_strip", "r_best", "r_peaks", "rise_med", "rise_iqr", "rise_n", "rise_agree_pct", "close_med", "close_n", "n_words", "face_px", "n_overlap_frames", "why"]
    order = [s for s in S.SHOTS if s in allres]
    with open(os.path.join(OUT, "offsets.tsv"), "w") as fo:
        fo.write("\t".join(cols) + "\n")
        for s in order: fo.write("\t".join(str(allres[s].get(c, "")) for c in cols) + "\n")
    with open(os.path.join(OUT, "offsets.md"), "w") as fo:
        fo.write("# Mouth offset vs sung words (tools/review/ls6_offset.py)\n\nd>0 = picture LATE (fix = advance picture d frames). Numbers are weak evidence; see notes/MEASURE.md caveats.\n\n")
        fo.write("| shot | verdict | strip d | r-best | r peaks (d:r) | rise median (IQR, n) | words within +-1 | closure median (n) |\n|---|---|---|---|---|---|---|---|\n")
        for s in order:
            r = allres[s]
            fo.write("| %s | %s | %s | %s | %s | %s (%s, %s) | %s%% | %s (%s) |\n" % (s, r.get("verdict"), r.get("d_strip", "-"), r.get("r_best", "-"), r.get("r_peaks", "-"), r.get("rise_med", "-"), r.get("rise_iqr", "-"), r.get("rise_n", "-"), r.get("rise_agree_pct", "-"), r.get("close_med", "-"), r.get("close_n", "-")))
        fo.write("\n## Per-word lags (frames; rise = mouth opening rise minus onset)\n")
        for s in order:
            r = allres[s]
            if "words" in r: fo.write("\n**%s**: " % s + ", ".join("%s%s" % (w["w"], "" if w["rise"] is None else "%+d" % w["rise"]) + ("[c%+d]" % w["close"] if w.get("close") is not None else "") for w in r["words"]) + "\n")


if __name__ == "__main__":
    main()
