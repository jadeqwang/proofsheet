"""Full-size before/after of the drawings a relip run changed (from its --preview log), for checking seams and colour.
  python -I pipeline/sync/relipqa.py KEY PREVIEW_DIR OUT.jpg X Y W H   (crop box in take pixels; before above, after below)"""
import sys, os, json, cv2, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
key, prev, out = sys.argv[1:4]; x, y, w, h = [int(v) for v in sys.argv[4:8]]
src = eval(open(os.path.join(HERE, 'relip.py')).read().split(f"'{key}': {{'src': ")[1].split(',')[0])
def read(p):
    cap = cv2.VideoCapture(p); fr = []
    while True:
        ok, f = cap.read()
        if not ok: break
        fr.append(f)
    return fr
A = read(os.path.join(HERE, '..', 'base_clips', src)); B = read(os.path.join(HERE, '..', 'base_clips', src.replace('.mp4', '_lips.mp4')))
log = json.load(open(f'{prev}/{key}_relip.json'))
cells = []
for name, rows in log['shots'].items():
    for r in rows:
        if r['kept'] and 'how' not in r: continue
        e = r['frame']
        c = np.vstack([A[e][y:y + h, x:x + w], B[e][y:y + h, x:x + w]])
        cv2.putText(c, f"f{e} {r['t']:.2f} {r.get('how', '')}", (4, 16), 0, 0.5, (0, 255, 255), 1)
        cells.append(c)
N = max(1, min(len(cells), 1900 // w))
while len(cells) % N: cells.append(np.zeros_like(cells[0]))
cv2.imwrite(out, np.vstack([np.hstack(cells[k:k + N]) for k in range(0, len(cells), N)]), [cv2.IMWRITE_JPEG_QUALITY, 92])
print(len(cells), 'cells')
