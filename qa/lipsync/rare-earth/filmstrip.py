"""Mouth strip of the FILM as rendered: one tile per film frame (24 fps) of a crop box, from a rendered mp4 or a folder
of stills (tools/render.mjs --stills names: PREFIX_ttt.tt.jpg). Under each tile: song time, the lipsheet.json span
being sung at that frame (window NAME; red = lip closure, '.' = rest), the aligned word, and the vocal stem's level
over that frame (bar). A yellow tick on the left edge marks a frame where the picture's mouth crop changed (a new
drawing came on).   Halys venv:
  python -I pipeline/sync/filmstrip.py SRC NAME T0 T1 X Y W H OUT.jpg [--prefix yt] [--tile 160] [--cols 12] [--rows 4]
SRC: film.mp4 or stills dir. With more than --rows rows the sheet is split into OUT_1.jpg, OUT_2.jpg, ..."""
import sys, os, re, json, subprocess, tempfile, shutil, numpy as np, cv2, soundfile as sf
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
a = sys.argv[1:]
def opt(name, d=None):
    if name in a:
        i = a.index(name); v = a[i + 1]; del a[i:i + 2]; return v
    return d
pre = opt('--prefix', 'yt'); T = int(opt('--tile', 160)); N = int(opt('--cols', 12)); R = int(opt('--rows', 4))
src, name = a[0], a[1]; t0, t1 = float(a[2]), float(a[3]); x, y, w, h = [int(v) for v in a[4:8]]; out = a[8]
k0, k1 = int(round(t0 * 24)), int(round(t1 * 24))
frames = {}
if os.path.isdir(src):
    for f in os.listdir(src):
        m = re.match(pre + r'_([\d.]+)\.jpg$', f)
        if m and k0 <= int(round(float(m.group(1)) * 24)) <= k1: frames[int(round(float(m.group(1)) * 24))] = cv2.imread(os.path.join(src, f))[y:y + h, x:x + w]
else:
    tmp = tempfile.mkdtemp(prefix='filmstrip_')
    try:   # decode from the start so frame numbers are exact (no seek rounding)
        subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-i', src, '-vf', f'select=between(n\\,{k0}\\,{k1}),crop={w}:{h}:{x}:{y}',
                        '-vsync', '0', '-q:v', '2', os.path.join(tmp, '%05d.jpg')], check=True)
        for i, f in enumerate(sorted(os.listdir(tmp))): frames[k0 + i] = cv2.imread(os.path.join(tmp, f))
    finally: shutil.rmtree(tmp)
sheet = json.load(open(os.path.join(ROOT, 'pipeline/sync/lipsheet.json')))['windows'].get(name, [])
words = [wd for l in json.load(open(os.path.join(ROOT, 'analysis/songmap/audio.json')))['lines'] for wd in l['words']]
v, sr = sf.read(os.path.join(ROOT, 'audio', 'stem_vocals_kim.wav'), start=int((t0 - 1) * 48000), stop=int((t1 + 1) * 48000))
if v.ndim > 1: v = v.mean(1)
def level(ta, tb):
    s = v[int((ta - t0 + 1) * sr):int((tb - t0 + 1) * sr)]; return float(np.sqrt((s * s).mean())) if len(s) else 0.0
ref = max(level(k / 24, (k + 1) / 24) for k in range(k0, k1 + 1)) + 1e-9
def span(t):
    for s in sheet:
        if s[0] <= t < s[1]: return s
    return None
TH = int(T * h / w); LB = 44; tiles = []; prev = None
for k in sorted(frames):
    t = k / 24; c = cv2.resize(frames[k], (T, TH), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).astype(np.float32)
    new = prev is None or float(np.abs(g - prev).mean()) > 2.0; prev = g
    lab = np.full((LB, T, 3), 24, np.uint8)
    s = span(t + 0.5 / 24)          # the sound at the middle of this frame
    hard = s is not None and (len(s) > 4 and s[4] == 'hard' or s[2] <= 0.05)
    txt = s[3] if s else '.'
    cv2.putText(lab, f'{t:.2f} f{k - k0}', (3, 13), 0, 0.4, (200, 200, 200), 1)
    cv2.putText(lab, txt, (3, 29), 0, 0.5, (80, 80, 255) if hard else (255, 220, 120) if s else (120, 120, 120), 1)
    wd = next((q['w'] for q in words if q['t'] <= t + 0.5 / 24 < q['end']), '')
    cv2.putText(lab, wd, (T - 8 * len(wd) - 3, 29), 0, 0.38, (120, 190, 190), 1)
    cv2.rectangle(lab, (0, LB - 8), (int(T * min(1, level(t, t + 1 / 24) / ref)), LB - 2), (90, 220, 120), -1)
    if s: cv2.rectangle(lab, (0, LB - 12), (int(T * s[2]), LB - 10), (255, 160, 60), -1)   # how open the sheet asks
    tile = np.vstack([c, lab])
    if new: tile[:TH, :4] = (0, 230, 255)
    tile[:, -1] = 60
    tiles.append(tile)
while len(tiles) % N: tiles.append(np.zeros_like(tiles[0]))
rows = [np.hstack(tiles[i:i + N]) for i in range(0, len(tiles), N)]
if len(rows) <= R: cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 90]); print(out, len(frames), 'frames')
else:
    b = os.path.splitext(out)[0]
    for j in range(0, len(rows), R):
        p = f'{b}_{j // R + 1}.jpg'; cv2.imwrite(p, np.vstack(rows[j:j + R]), [cv2.IMWRITE_JPEG_QUALITY, 90]); print(p)
    print(len(frames), 'frames')
