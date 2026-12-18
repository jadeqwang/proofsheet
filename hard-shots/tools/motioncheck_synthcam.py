"""motioncheck_synthcam.py IN OUT ZOOM_END [PANX PANY ROT_DEG]: apply a synthetic eased push-in (zoom>1, pan as share of the
frame, rotation) to a clip, frame 0 untouched. Test input for motioncheck camera compensation: a known-bad static take
pushed in must still FAIL, a clean one must only WARN for the camera (see docs/HARD_SHOTS_PLAYBOOK.md section 6)."""
import sys, subprocess, cv2, numpy as np
src, dst, z = sys.argv[1], sys.argv[2], float(sys.argv[3])
px, py, rot = [float(v) for v in (sys.argv[4:7] + ["0", "0", "0"][len(sys.argv[4:7]):])]
cap = cv2.VideoCapture(src); fps = cap.get(cv2.CAP_PROP_FPS)
fr = []
while True:
    ok, f = cap.read()
    if not ok: break
    fr.append(f)
H, W = fr[0].shape[:2]; n = len(fr)
p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                      "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE)
for i, f in enumerate(fr):
    u = i / (n - 1); e = u * u * (3 - 2 * u)
    s = 1 + (z - 1) * e
    M = cv2.getRotationMatrix2D((W / 2 + px * e * W, H / 2 + py * e * H), rot * e, s)
    p.stdin.write(cv2.warpAffine(f, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT).tobytes())
p.stdin.close(); p.wait()
