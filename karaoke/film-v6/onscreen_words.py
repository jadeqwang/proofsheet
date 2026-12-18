#!/usr/bin/env python3
"""Which lyric words are already on screen while they are sung?

    /home/jade/Documents/video-toolkit/.venv/bin/python tools/karaoke/onscreen_words.py [FILM]

For every lyric line of tools/karaoke/lyrics_v6_timed.json, samples the film every 0.25 s from 0.3 s before the first
word to the end of the last word and collects:
  * legend : the film's own lettering as TEXT, from the film's own code (make_review.items_at: lettered lyrics,
             strips, plates / Fig. captions, marks, the toner captions) - exact, no OCR
  * ocr    : tesseract on the film frame (catches words painted into the scene, e.g. shelf spines, and anything
             baked into a clip); every 0.5 s
Coverage = longest common subsequence of the line's words with the words seen (legend or OCR, any sample in the
window), divided by the line's word count. Out: work/karaoke_v3/onscreen.json (per line: coverage, words seen,
matched words, sample texts).
"""
import json, os, re, subprocess, sys
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "media", "keyframes", "r4", "_lyrics_all_fable"))
FILM = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "media", "final", "Proof_1080p.mp4")
LYR = os.path.join(HERE, "lyrics_v6_timed.json")
if not os.path.exists(LYR):   # fresh clone: the committed made-up example
    LYR = os.path.join(HERE, "lyrics_v6_timed.example.json")
OUT = os.path.join(ROOT, "work", "karaoke_v3", "onscreen.json")
STEP = 0.25


def toks(s):
    s = s.lower().replace("’", "'").replace("%", " percent ").replace("15", " fifteen ")
    return [t.replace("'", "") for t in re.findall(r"[a-z']+", s) if t.strip("'")]


def lcs(a, b):
    n, m = len(a), len(b)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n):
        for j in range(m):
            D[i + 1][j + 1] = D[i][j] + 1 if a[i] == b[j] else max(D[i][j + 1], D[i + 1][j])
    # matched words of a
    i, j, got = n, m, set()
    while i and j:
        if a[i - 1] == b[j - 1]:
            got.add(i - 1); i -= 1; j -= 1
        elif D[i - 1][j] >= D[i][j - 1]:
            i -= 1
        else:
            j -= 1
    return D[n][m], got


def legend_text(M, t):
    e = M.entry_at(t)
    out = []
    for it in M.items_at(e["id"], t):
        if it.get("kind") == "mark":
            out.append(it.get("text", ""))
        for ln in it.get("lines", []):
            out.append(ln.get("text", ""))
    for c in M.D["captions"]:
        if c[3] == "toner" and c[0] <= t < c[1]:
            out.append(c[2])
    return [x for x in out if x]


def ocr(frame):
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    txt = []
    for img in (g, 255 - g):                       # dark-on-light and light-on-dark lettering
        r = subprocess.run(["tesseract", "-", "-", "--psm", "11", "-l", "eng"], input=cv2.imencode(".png", img)[1].tobytes(),
                           capture_output=True)
        txt.append(r.stdout.decode("utf-8", "ignore"))
    return " ".join(txt)


def main():
    import make_review as M
    d = json.load(open(LYR))
    cap = cv2.VideoCapture(FILM)
    res = []
    for L in d["lines"]:
        t0, t1 = L["start"] - 0.3, L["end"]
        lw = toks(" ".join(w["w"] for w in L["words"]))
        leg, oc, samples = [], [], []
        t = t0
        k = 0
        while t <= t1:
            lt = legend_text(M, t)
            leg += lt
            o = ""
            if k % 2 == 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * 24))
                ok, f = cap.read()
                if ok:
                    o = ocr(f)
                    oc.append(o)
            samples.append({"t": round(t, 2), "legend": lt, "ocr": " ".join(toks(o))[:200]})
            t += STEP; k += 1
        lt_tok = toks(" ".join(dict.fromkeys(leg)))
        oc_tok = toks(" ".join(oc))
        n_leg, got_leg = lcs(lw, lt_tok)
        n_all, got_all = lcs(lw, lt_tok + ["|"] + oc_tok)
        # OCR-only words count if they appear anywhere in the OCR text (painted words need not be in line order)
        got_ocr = {i for i, w in enumerate(lw) if w in set(oc_tok) and len(w) > 2}
        got = got_leg | got_ocr
        r = {"text": L["text"], "start": L["start"], "end": L["end"], "listen": L["listen"], "n": len(lw),
             "cov_legend": round(len(got_leg) / len(lw), 3), "cov": round(len(got) / len(lw), 3),
             "missing": [lw[i] for i in range(len(lw)) if i not in got],
             "legend_texts": list(dict.fromkeys(leg)), "samples": samples}
        res.append(r)
        print("%7.2f cov %.2f (legend %.2f) missing %-40s | %s" % (L["start"], r["cov"], r["cov_legend"], " ".join(r["missing"])[:40], L["text"]), flush=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
