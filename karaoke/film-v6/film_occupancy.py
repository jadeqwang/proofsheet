#!/usr/bin/env python3
"""What the film already shows where karaoke lyrics could go: faces and the film's own lettering, every 0.25 s.

    /home/jade/Documents/video-toolkit/.venv/bin/python tools/karaoke/film_occupancy.py [FILM] [OUT]

FILM default media/final/Proof_1080p.mp4; OUT default work/karaoke_v3/occupancy.json.
  faces    : YuNet (OpenCV zoo face_detection_yunet_2023mar.onnx, fetched to work/karaoke_v3/models/) on the film frame,
             boxes in 1920x1080 px, score >= 0.6
  lettering: the film's lettered lyrics / captions / plates, drawn alone by the film's own code (make_review.items_at +
             tools.kf.comp.draw_legend on a blank frame, so the mask is exact), as a 48x27 grid of 40 px cells
             (string rows, '1' = some lettering in the cell)
"""
import json, os, subprocess, sys, urllib.request
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "media", "keyframes", "r4", "_lyrics_all_fable"))
FILM = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "media", "final", "Proof_1080p.mp4")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "work", "karaoke_v3", "occupancy.json")
MODEL = os.path.join(ROOT, "work", "karaoke_v3", "models", "face_detection_yunet_2023mar.onnx")
URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
STEP, W, H, AW, AH, CELL = 0.25, 960, 540, 1920, 1080, 40


def text_mask(M, comp, t):
    e = M.entry_at(t)
    its = M.items_at(e["id"], t)
    for c in M.D["captions"]:
        if c[3] == "toner" and c[0] <= t < c[1]:
            its.append({"kind": "mark", "text": c[2], "face": "sc", "size": 50, "at": [1180, 150], "align": "center", "halo": 0.8})
    if not its:
        return None
    acc = None
    for base in (0.0, 1.0):
        f = np.full((AH // 2, AW // 2, 3), base, np.float32)
        comp.draw_legend(f, its, comp.sheet(AW // 2, AH // 2))
        d = np.abs(f - base).max(2) > 0.03
        acc = d if acc is None else (acc | d)
    return acc


def main():
    if not os.path.exists(MODEL):
        os.makedirs(os.path.dirname(MODEL), exist_ok=True)
        urllib.request.urlretrieve(URL, MODEL)
    import make_review as M          # parses the current cut (media/keyframes/r5/index.html)
    from tools.kf import comp
    det = cv2.FaceDetectorYN.create(MODEL, "", (W, H), 0.6)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", FILM],
                               capture_output=True, text=True).stdout)
    n = int(dur / STEP)
    # frame i = film time (i + 0.5) * STEP (fps filter picks the frame showing at that time)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", "%.3f" % (STEP / 2), "-i", FILM, "-vf",
                           "fps=%g,scale=%d:%d" % (1 / STEP, W, H), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                          stdout=subprocess.PIPE)
    out = []
    for i in range(n):
        buf = ff.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        t = (i + 0.5) * STEP
        im = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        _, faces = det.detect(im)
        fb = [] if faces is None else [[int(v * AW / W) for v in fc[:4]] + [round(float(fc[-1]), 2)] for fc in faces]
        m = text_mask(M, comp, t)
        grid = None
        if m is not None:
            g = m.reshape(AH // CELL, CELL // 2, AW // CELL, CELL // 2).any(axis=(1, 3))
            grid = ["".join("1" if v else "0" for v in row) for row in g]
        out.append({"t": round(t, 3), "faces": fb, "text": grid})
        if i % 100 == 0:
            print("%.1f s  faces %d  text %s" % (t, len(fb), "yes" if grid else "-"), flush=True)
    ff.kill()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"film": os.path.relpath(FILM, ROOT), "step": STEP, "cell": CELL, "samples": out}, open(OUT, "w"))
    print("wrote", OUT, len(out), "samples")


if __name__ == "__main__":
    main()
