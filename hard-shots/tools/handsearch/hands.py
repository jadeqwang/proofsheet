"""MediaPipe HandLandmarker audit of hand photos: handedness + finger curl.
Usage: python -I hands.py [--model M.task] [--debug-dir DIR] IMG [IMG ...]
For each image, runs the ORIGINAL and the MIRRORED image at rotations 0/90/180/270 and prints:
  - handedness label + score. On an UNMIRRORED image MediaPipe Tasks' label is the SUBJECT'S own hand
    (the mirrored image reads the opposite). Verify on a hand you know before trusting it.
  - 2D thumb-side/palm cross sign (palm-facing-camera rule): cross>0 => a LEFT hand with palm to camera.
  - 3D palm normal z from world landmarks.
  - per-finger joint bend angles (MCP, PIP, DIP; 0 = straight) and finger length, averaged over detected
    rotations (original image only), as a finger-curl calibration for a 3D rig.
  - extension ratio per finger (chord/path length; 1.0 = straight).
Detection thresholds are low (0.1) on purpose: stock photos are hard. Drop results whose
score is low or that flip across rotations. --debug-dir writes skeleton overlays."""
import sys, os, numpy as np
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
from PIL import Image, ImageOps, ImageDraw

args = sys.argv[1:]; model = os.path.join(os.environ.get("HARD_SHOTS_HOME", os.path.expanduser("~/.local/share/hard-shots")), "models", "hand_landmarker.task"); dbg = None
while args and args[0].startswith("--"):
    if args[0] == "--model": model = args[1]
    elif args[0] == "--debug-dir": dbg = args[1]; os.makedirs(dbg, exist_ok=True)
    args = args[2:]
det = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=model), num_hands=1,
    min_hand_detection_confidence=0.1, min_hand_presence_confidence=0.1))
F = {"index": [5, 6, 7, 8], "middle": [9, 10, 11, 12], "ring": [13, 14, 15, 16], "little": [17, 18, 19, 20]}
ang = lambda a, b: np.degrees(np.arccos(np.clip(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))
BONES = [(0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),(5,9),(9,10),(10,11),(11,12),(9,13),(13,14),(14,15),(15,16),(13,17),(0,17),(17,18),(18,19),(19,20)]

def detect(x):
    return det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(np.asarray(x))))

for p in args:
    im = ImageOps.exif_transpose(Image.open(p)).convert("RGB"); name = os.path.splitext(os.path.basename(p))[0]
    print(f"== {os.path.basename(p)}")
    curls = []
    for mir in (0, 1):
        x0 = ImageOps.mirror(im) if mir else im
        for rot in (0, 90, 180, 270):
            x = x0.rotate(rot, expand=True); r = detect(x)
            if not r.handedness:
                print(f"  {'mirror' if mir else 'orig  '} rot{rot:3d}: no hand"); continue
            h = r.handedness[0][0]
            P = np.array([[l.x * x.width, l.y * x.height] for l in r.hand_landmarks[0]])
            W = np.array([[l.x, l.y, l.z] for l in r.hand_world_landmarks[0]])
            n = np.cross(W[5] - W[0], W[17] - W[0])
            v1 = P[9] - P[0]; v2 = P[17] - P[5]; cr = v1[0] * v2[1] - v1[1] * v2[0]
            print(f"  {'mirror' if mir else 'orig  '} rot{rot:3d}: {h.category_name} ({h.score:.2f})  2Dcross {'+' if cr>0 else '-'} normal_z {n[2]:+.4f}")
            if not mir:
                row = {}
                for k, (m, pi, d, t) in F.items():
                    seg = np.linalg.norm(W[pi]-W[m]) + np.linalg.norm(W[d]-W[pi]) + np.linalg.norm(W[t]-W[d])
                    row[k] = (ang(W[m]-W[0], W[pi]-W[m]), ang(W[pi]-W[m], W[d]-W[pi]), ang(W[d]-W[pi], W[t]-W[d]),
                              np.linalg.norm(W[t]-W[m]) / seg, seg)
                curls.append(row)
            if dbg:
                y = x.copy(); dr = ImageDraw.Draw(y)
                for a, b in BONES: dr.line([tuple(P[a]), tuple(P[b])], fill=(255,0,0) if b <= 4 else (0,255,0), width=3)
                dr.text((10, 10), f"{h.category_name} {h.score:.2f}", fill=(255, 255, 0))
                y.save(os.path.join(dbg, f"{name}_{'mir' if mir else 'org'}_{rot}.jpg"))
    if curls:
        print(f"  finger curl (original image, mean of {len(curls)} rotation(s); angles deg, 0=straight):")
        for k in F:
            a = np.array([c[k] for c in curls]).mean(0)
            print(f"    {k:7s} MCP {a[0]:5.1f} PIP {a[1]:5.1f} DIP {a[2]:5.1f}  extension {a[3]:.3f}  finger length {a[4]*100:.2f} cm")
