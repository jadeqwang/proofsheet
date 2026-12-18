"""Face boxes of a take from the anime-face cascade, cached for relip.py (which runs in the halys venv, whose OpenCV 5
has no cascade classifier).   /home/jade/Documents/video-toolkit/.venv/bin/python -I pipeline/sync/trackcache.py TAKE.mp4 [...]
Writes pipeline/sync/tracks/<take>.json: {"hit": share of frames detected, "boxes": [[x, y, w, h], ...] or null}."""
import sys, os, json, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mouth
os.makedirs(os.path.join(HERE, 'tracks'), exist_ok=True)
for p in sys.argv[1:]:
    cap = cv2.VideoCapture(p); fr = []
    while True:
        ok, f = cap.read()
        if not ok: break
        fr.append(f)
    boxes, hit = mouth.detect_faces(fr)
    out = os.path.join(HERE, 'tracks', os.path.basename(p).replace('.mp4', '.json'))
    json.dump({'hit': hit, 'boxes': None if boxes is None else [[round(float(v), 2) for v in b] for b in boxes]}, open(out, 'w'))
    print(os.path.basename(p), len(fr), 'frames, hit', round(hit, 2))
