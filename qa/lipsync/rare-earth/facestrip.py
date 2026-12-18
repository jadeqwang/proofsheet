"""Fixed-box crop sheet of a take (for takes the face cascade cannot track), one tile per frame, numbered.
  python -I pipeline/sync/facestrip.py TAKE.mp4 OUT.jpg X Y W H [f0 f1 [step [cols [tile]]]]
With W = 0 the whole frame is tiled (to find the box)."""
import sys, cv2, numpy as np
p, out = sys.argv[1], sys.argv[2]
x, y, w, h = [int(v) for v in sys.argv[3:7]]
a = [int(v) for v in sys.argv[7:]]
cap = cv2.VideoCapture(p); fr = []
while True:
    ok, f = cap.read()
    if not ok: break
    fr.append(f)
f0, f1 = (a[0], a[1]) if len(a) > 1 else (0, len(fr))
step = a[2] if len(a) > 2 else 1; N = a[3] if len(a) > 3 else 12; T = a[4] if len(a) > 4 else 150
tiles = []
for i in range(f0, min(f1, len(fr)), step):
    c = fr[i] if w == 0 else fr[i][max(0, y):y + h, max(0, x):x + w]
    c = cv2.resize(c, (T, int(T * c.shape[0] / c.shape[1])), interpolation=cv2.INTER_AREA if c.shape[1] > T else cv2.INTER_CUBIC)
    cv2.putText(c, str(i), (4, 20), 0, 0.6, (0, 0, 0), 3); cv2.putText(c, str(i), (4, 20), 0, 0.6, (255, 255, 255), 1)
    tiles.append(c)
while len(tiles) % N: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, np.vstack([np.hstack(tiles[k:k + N]) for k in range(0, len(tiles), N)]), [cv2.IMWRITE_JPEG_QUALITY, 88])
print(p, len(fr), 'frames', fr[0].shape)
