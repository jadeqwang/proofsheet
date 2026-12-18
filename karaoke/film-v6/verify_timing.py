#!/usr/bin/env python3
"""Check the karaoke highlight timing on the RENDERED video against the word onsets.

    /home/jade/Documents/video-toolkit/.venv/bin/python tools/karaoke/verify_timing.py [KARAOKE_MP4] [N]

For every word that follows a held stretch (so the gold fill is idle just before it), decodes frames around its onset
from the karaoke video and from the plain film, counts the gold lyric pixels (karaoke frame gold-hued and differing
from the film frame), and finds the first frame where that count grows. Expected: frame ceil(onset * 24) (libass
draws frame k at its pts k/24), i.e. the highlight starts within one frame (42 ms) of the onset. Writes a table to
work/karaoke_v3/verify_timing.txt and contact strips of a few words to work/karaoke_v3/verify_strips/.
"""
import json, math, os, sys
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
KV = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "karaoke_v3", "Proof_karaoke_video.mp4")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 40
FILM = os.path.join(ROOT, "media", "final", "Proof_1080p.mp4")
LYR = os.path.join(HERE, "lyrics_v6_timed.json")
if not os.path.exists(LYR):   # fresh clone: the committed made-up example
    LYR = os.path.join(HERE, "lyrics_v6_timed.example.json")
OUT = os.path.join(ROOT, "work", "karaoke_v3", "verify_timing.txt")
STRIPS = os.path.join(ROOT, "work", "karaoke_v3", "verify_strips")
FPS = 24
sys.path.insert(0, HERE)
from make_karaoke_film import SWEEP_MAX, SWEEP_PER_CHAR  # noqa: E402


def frames(cap, k0, k1):
    cap.set(cv2.CAP_PROP_POS_FRAMES, k0)
    out = []
    for _ in range(k0, k1):
        ok, f = cap.read()
        if not ok:
            break
        out.append(f)
    return out


def gold(kf, ff):
    hsv = cv2.cvtColor(kf, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    g = (h >= 14) & (h <= 28) & (s >= 120) & (v >= 170)          # #F6B941 is h~20 s~187 v~246 in OpenCV units
    diff = np.abs(kf.astype(int) - ff.astype(int)).max(2) > 40
    m = g & diff
    m[230:850] = False                                             # lyric bands only (top 30-232, bottom 868-1068)
    return m


def main():
    d = json.load(open(LYR))
    cands = []
    for L in d["lines"]:
        if L["listen"]:
            continue
        ws = L["words"]
        for k in range(1, len(ws)):
            p = ws[k - 1]
            sweep_end = p["s"] + min(p["e"] - p["s"], SWEEP_MAX + SWEEP_PER_CHAR * len(p["w"]))
            if ws[k]["s"] - sweep_end >= 0.15 and not ws[k].get("listen"):
                cands.append((ws[k]["s"], ws[k]["w"], L["section"]))
    # spread the picks over the song, always including the bridge edit words that qualify
    bridge = [c for c in cands if 161.79 <= c[0] <= 169.65]
    rest = [c for c in cands if c not in bridge]
    step = max(1, len(rest) // max(1, N - len(bridge)))
    picks = sorted(bridge + rest[::step])
    ck, cf = cv2.VideoCapture(KV), cv2.VideoCapture(FILM)
    os.makedirs(STRIPS, exist_ok=True)
    rows, errs = [], []
    for s, w, sec in picks:
        exp = math.ceil(s * FPS - 1e-6)
        k0, k1 = exp - 4, exp + 5
        K, F = frames(ck, k0, k1), frames(cf, k0, k1)
        cnt = [int(gold(a, b).sum()) for a, b in zip(K, F)]
        base = max(cnt[:3])
        first = next((k0 + i for i, c in enumerate(cnt) if i >= 1 and c > base + 25 and c > cnt[i - 1] + 15), None)
        err = None if first is None else first - exp
        errs.append(err)
        rows.append("%8.3f  %-12s %-9s expected frame %5d  first gold growth %5s  (%+s frames)  counts %s" % (
            s, w, sec, exp, first, "?" if err is None else err, cnt))
        if len(os.listdir(STRIPS)) < 12 or 161.79 <= s <= 169.65:
            ys = 868 if gold(K[-1], F[-1])[868:].sum() > gold(K[-1], F[-1])[:868].sum() else 30
            crops = [cv2.putText(cv2.resize(f[ys:ys + 200, 160:1760], (800, 100)), "f%d" % (k0 + i), (5, 20), 0, 0.6, (0, 255, 255), 2)
                     for i, f in enumerate(K[2:8])]
            cv2.imwrite(os.path.join(STRIPS, "%07.3f_%s.jpg" % (s, "".join(c for c in w if c.isalnum()))), np.vstack(crops))
    ok = [e for e in errs if e is not None]
    summ = "%d words checked; detected %d; |error| <= 1 frame: %d; errors (frames): %s" % (
        len(picks), len(ok), sum(abs(e) <= 1 for e in ok), sorted(set(ok)))
    open(OUT, "w").write(summ + "\n" + "\n".join(rows) + "\n")
    print("\n".join(rows)); print(summ); print("wrote", OUT)


if __name__ == "__main__":
    main()
