"""Mouth strip AS PLAYED: one tile per drawing the film shows (on twos) in a song window, each labelled with the song
time it comes on, its clip frame and the word being sung, with the vocal stem's level under it (bar) for that drawing.
  python -I pipeline/sync/playstrip.py TAKE.mp4 OUT.jpg X Y W H START LAG T0 T1 [--warp "s0,c0;s1,c1;..."] [--tile 150] [--cols 12]
START/LAG as in selects (clipTime = t - START + LAG). --warp: keys in seconds [song time, clip seconds] (as in timeline.js);
it replaces START/LAG. Box W = 0: use the anime-face cascade (needs the toolkit env (mediapipe))."""
import sys, os, json, numpy as np, cv2, wave
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
a = sys.argv[1:]
def opt(name, d=None):
    if name in a:
        i = a.index(name); v = a[i + 1]; del a[i:i + 2]; return v
    return d
warp = opt('--warp'); T = int(opt('--tile', 150)); N = int(opt('--cols', 12))
p, out = a[0], a[1]; x, y, w, h = [int(v) for v in a[2:6]]; start, lag, t0, t1 = [float(v) for v in a[6:10]]
if warp: warp = [[float(v) for v in k.split(',')] for k in warp.split(';')]
def clip_time(t):
    if not warp: return t - start + lag
    if t <= warp[0][0]: return warp[0][1] + (t - warp[0][0])
    for i in range(1, len(warp)):
        if t <= warp[i][0]:
            (s0, c0), (s1, c1) = warp[i - 1], warp[i]; return c0 + (c1 - c0) * (t - s0) / (s1 - s0)
    return warp[-1][1] + (t - warp[-1][0])
cap = cv2.VideoCapture(p); fr = []
while True:
    ok, f = cap.read()
    if not ok: break
    fr.append(f)
n = len(fr)
boxes = None
if w == 0:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import mouth
    boxes, _ = mouth.detect_faces(fr)
# vocal stem level, 10 ms hop
import soundfile as sf
v, sr = sf.read(os.path.join(ROOT, 'audio', 'stem_vocals_kim.wav'), start=int(max(0, t0 - 1) * 48000), stop=int((t1 + 1) * 48000))
off = max(0, t0 - 1)
if v.ndim > 1: v = v.mean(1)
def level(ta, tb):
    s = v[int((ta - off) * sr):int((tb - off) * sr)]
    return float(np.sqrt((s * s).mean())) if len(s) else 0.0
ref = max(level(t, t + 0.04) for t in np.arange(t0, t1, 0.02)) + 1e-9
words = [wd for l in json.load(open(os.path.join(ROOT, 'analysis/songmap/audio.json')))['lines'] for wd in l['words']]
def word(t):
    for wd in words:
        if wd['t'] <= t < wd['end']: return wd['w']
    return ''
units = []
for k in range(int(round(t0 * 24)), int(round(t1 * 24))):
    t = k / 24
    f = int(np.floor(clip_time(t) * 24 + 1e-3)); f -= f % 2; f = max(0, min(n - 1, f))
    if not units or units[-1][0] != f: units.append([f, t, t + 1 / 24])
    else: units[-1][2] = t + 1 / 24
tiles = []
for f, ta, tb in units:
    if boxes is not None:
        bx, by, bw, bh = boxes[f]; cx, cy, r = bx + bw / 2, by + 0.66 * bh, 0.36 * bw
        X0, Y0, X1, Y1 = [int(q) for q in (cx - r, cy - r, cx + r, cy + r)]
    else: X0, Y0, X1, Y1 = x, y, x + w, y + h
    c = fr[f][max(0, Y0):Y1, max(0, X0):X1]
    c = cv2.resize(c, (T, T if boxes is not None else int(T * h / w)), interpolation=cv2.INTER_CUBIC)
    pad = np.zeros((34, T, 3), np.uint8)
    lv = level(ta, tb) / ref
    cv2.rectangle(pad, (0, 22), (int(T * min(1, lv)), 33), (60, 200, 255), -1)
    cv2.putText(pad, f"{ta:.2f} f{f} {word(ta + 0.02)}", (2, 15), 0, 0.42, (255, 255, 255), 1)
    tiles.append(np.vstack([c, pad]))
while len(tiles) % N: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, np.vstack([np.hstack(tiles[k:k + N]) for k in range(0, len(tiles), N)]), [cv2.IMWRITE_JPEG_QUALITY, 90])
print(os.path.basename(p), n, 'frames;', len(units), 'drawings', units[0], units[-1])
