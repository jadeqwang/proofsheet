"""Mouth-crop contact sheet of a take, one tile per frame, labelled with the frame number, for judging sync by eye.
  /home/jade/Documents/video-toolkit/.venv/bin/python -I pipeline/sync/mouthstrip.py TAKE.mp4 OUT.jpg [f0 f1]
"""
import sys, os, json, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mouth
p, out = sys.argv[1], sys.argv[2]
cap = cv2.VideoCapture(p); fr = []
while True:
    ok, f = cap.read()
    if not ok: break
    fr.append(f)
boxes, hit = mouth.detect_faces(fr)
f0, f1 = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, len(fr))
T = 150; tiles = []; op = []
for i in range(f0, min(f1, len(fr))):
    x, y, w, h = boxes[i]
    cx, cy, r = x + w / 2, y + 0.66 * h, 0.36 * w
    x0, y0, x1, y1 = [int(v) for v in (cx - r, cy - r, cx + r, cy + r)]
    c = fr[i][max(0, y0):y1, max(0, x0):x1]
    c = cv2.resize(c, (T, T), interpolation=cv2.INTER_CUBIC)
    o = mouth.openness(fr[i], mouth.mouth_roi(boxes[i], fr[i].shape))[0]; op.append(o)
    cv2.putText(c, f"{i}", (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3); cv2.putText(c, f"{i}", (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    tiles.append(c)
N = 12
while len(tiles) % N: tiles.append(np.zeros((T, T, 3), np.uint8))
cv2.imwrite(out, np.vstack([np.hstack(tiles[k:k + N]) for k in range(0, len(tiles), N)]), [cv2.IMWRITE_JPEG_QUALITY, 85])
print(os.path.basename(p), "hit", round(hit, 2), "open", " ".join(f"{i + f0}:{v:.2f}" for i, v in enumerate(op)))
