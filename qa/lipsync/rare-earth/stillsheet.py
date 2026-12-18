"""Contact sheet of rendered stills (crop box in 1920x1080 px), labelled with their times and the word being sung.
  python -I pipeline/sync/stillsheet.py DIR PREFIX T0 T1 X Y W H OUT.jpg [tile width] [cols]"""
import sys, os, re, json, cv2, numpy as np
d, pre = sys.argv[1], sys.argv[2]; t0, t1 = float(sys.argv[3]), float(sys.argv[4]); x, y, w, h = [int(v) for v in sys.argv[5:9]]; out = sys.argv[9]
T = int(sys.argv[10]) if len(sys.argv) > 10 else 190; N = int(sys.argv[11]) if len(sys.argv) > 11 else 10
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
words = [wd for l in json.load(open(os.path.join(ROOT, 'analysis/songmap/audio.json')))['lines'] for wd in l['words']]
fs = sorted((float(m.group(1)), f) for f in os.listdir(d) for m in [re.match(pre + r'_([\d.]+)\.jpg$', f)] if m and t0 <= float(m.group(1)) <= t1)
tiles = []
for t, f in fs:
    c = cv2.imread(os.path.join(d, f))[y:y + h, x:x + w]
    c = cv2.resize(c, (T, int(T * h / w)), interpolation=cv2.INTER_AREA)
    wd = next((q['w'] for q in words if q['t'] <= t < q['end']), '')
    cv2.putText(c, f'{t:.2f} {wd}', (3, 14), 0, 0.45, (0, 0, 0), 3); cv2.putText(c, f'{t:.2f} {wd}', (3, 14), 0, 0.45, (255, 255, 255), 1)
    tiles.append(c)
while len(tiles) % N: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, np.vstack([np.hstack(tiles[k:k + N]) for k in range(0, len(tiles), N)]), [cv2.IMWRITE_JPEG_QUALITY, 90])
print(out, len(fs), 'stills')
