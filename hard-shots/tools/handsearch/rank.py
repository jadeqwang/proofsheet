"""Rank candidate images against a query hand crop.
Usage: python -I rank.py QUERY.jpg CANDDIR OUT.json [HANDMODEL.task]
HANDMODEL defaults to $HARD_SHOTS_HOME/models/hand_landmarker.task (HARD_SHOTS_HOME defaults to
~/.local/share/hard-shots); pass "none" to skip the MediaPipe pose/finger step.
Scores: CLIP ViT-L-14 cosine, DINOv2-base cosine (max over query and mirrored query),
MediaPipe hand-landmark pose distance (min over mirror), finger-extension pattern."""
import sys, os, json, glob, math
import numpy as np, torch
from PIL import Image, ImageOps

Q, CD, OUT = sys.argv[1:4]
HM = sys.argv[4] if len(sys.argv) > 4 else os.path.join(
    os.environ.get("HARD_SHOTS_HOME", os.path.expanduser("~/.local/share/hard-shots")), "models", "hand_landmarker.task")
if HM.lower() == "none" or not os.path.exists(HM): HM = None
dev = "cpu"
torch.set_grad_enabled(False)

def load(p):
    im = Image.open(p); im = ImageOps.exif_transpose(im)
    return im.convert("RGB")

files = sorted(glob.glob(os.path.join(CD, "*.jpg")))
meta = {}
mp_ = os.path.join(CD, "meta.jsonl")
if os.path.exists(mp_):
    for l in open(mp_):
        d = json.loads(l); meta[d["id"]] = d
qim = load(Q); qmir = ImageOps.mirror(qim)

import open_clip
model, _, pre = open_clip.create_model_and_transforms("ViT-L-14", pretrained="openai")
model.eval()
def clip_emb(ims):
    x = torch.stack([pre(i) for i in ims])
    e = model.encode_image(x); return torch.nn.functional.normalize(e, dim=-1).numpy()

from transformers import AutoImageProcessor, AutoModel
dp = AutoImageProcessor.from_pretrained("facebook/dinov2-base")
dm = AutoModel.from_pretrained("facebook/dinov2-base").eval()
def dino_emb(ims):
    x = dp(images=ims, return_tensors="pt")
    o = dm(**x)
    e = torch.cat([o.last_hidden_state[:, 0], o.last_hidden_state[:, 1:].mean(1)], -1)
    return torch.nn.functional.normalize(e, dim=-1).numpy()

qc = clip_emb([qim, qmir]); qd = dino_emb([qim, qmir])
# text probe: does the image show an open palm-up hand at all?
tok = open_clip.get_tokenizer("ViT-L-14")
te = model.encode_text(tok(["a photo of a relaxed open hand, palm up, fingers extended",
                            "a photo of something else"]))
te = torch.nn.functional.normalize(te, dim=-1).numpy()

lm = None
if HM:
    import mediapipe as mpp
    from mediapipe.tasks.python import vision, BaseOptions
    lm = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=HM), num_hands=2,
        min_hand_detection_confidence=0.3))

FING = [(1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20)]
def hand_feats(im):
    if lm is None: return []
    a = np.asarray(im)
    import mediapipe as mpp
    r = lm.detect(mpp.Image(image_format=mpp.ImageFormat.SRGB, data=np.ascontiguousarray(a)))
    out = []
    for i, pts in enumerate(r.hand_landmarks):
        P = np.array([[p.x * im.width, p.y * im.height] for p in pts])
        W = np.array([[p.x, p.y, p.z] for p in r.hand_world_landmarks[i]])
        ext = []
        for f in FING:
            seg = sum(np.linalg.norm(W[f[k + 1]] - W[f[k]]) for k in range(3))
            ext.append(float(np.linalg.norm(W[f[3]] - W[f[0]]) / seg))
        # palm normal sign in image space (wrist, index MCP, pinky MCP)
        v1 = P[5] - P[0]; v2 = P[17] - P[0]
        cross = float(v1[0] * v2[1] - v1[1] * v2[0])
        hd = r.handedness[i][0].category_name
        out.append({"P": P, "ext": ext, "cross": cross, "hand": hd,
                    "score": r.handedness[i][0].score})
    return out

def norm_pose(P):
    P = P - P[0]; s = np.linalg.norm(P[9]); P = P / max(s, 1e-6)
    ang = math.atan2(P[9][0], P[9][1])
    c, si = math.cos(ang), math.sin(ang)
    R = np.array([[c, -si], [si, c]]); return P @ R.T

qh = hand_feats(qim); qhm = hand_feats(qmir)
print("query hands:", [(h["hand"], round(h["score"], 2), [round(e, 2) for e in h["ext"]], round(h["cross"])) for h in qh])
qposes = [norm_pose(h["P"]) for h in qh + qhm]

rows = []
B = 16
for i in range(0, len(files), B):
    chunk = files[i:i + B]; ims = []
    good = []
    for f in chunk:
        try: ims.append(load(f)); good.append(f)
        except Exception: pass
    if not ims: continue
    ce = clip_emb(ims); de = dino_emb(ims)
    cs = (ce @ qc.T).max(1); ds = (de @ qd.T).max(1)
    tp = (ce @ te.T); tp = np.exp(100 * tp); tp = tp[:, 0] / tp.sum(1)
    for j, f in enumerate(good):
        cid = os.path.splitext(os.path.basename(f))[0]
        hs = hand_feats(ims[j]); best = None
        for h in hs:
            if not qposes: break
            d = min(float(np.sqrt(((norm_pose(h["P"]) - qp) ** 2).sum(1)).mean()) for qp in qposes)
            if best is None or d < best[0]: best = (d, h)
        r = {"id": cid, "file": f, "clip": float(cs[j]), "dino": float(ds[j]),
             "palm_text_p": float(tp[j]), "n_hands": len(hs), **{k: v for k, v in meta.get(cid, {}).items()}}
        if best:
            e = best[1]["ext"]
            r.update(pose_dist=best[0], ext=[round(x, 3) for x in e], mp_hand=best[1]["hand"],
                     cross=best[1]["cross"],
                     idx_ring_less=bool(e[1] < e[2] and e[3] < e[4]))
        rows.append(r)
    print(i + len(chunk), "/", len(files), flush=True)

def z(k, inv=False, default=None):
    v = np.array([r.get(k, np.nan) for r in rows], float)
    m, s = np.nanmean(v), np.nanstd(v) + 1e-9
    zz = (v - m) / s; zz = -zz if inv else zz
    return np.where(np.isnan(zz), default if default is not None else np.nanmin(zz), zz)
zc, zd, zp = z("clip"), z("dino"), z("pose_dist", inv=True, default=-1.5)
for k, r in enumerate(rows):
    r["combined"] = float((zc[k] + zd[k]) / 2 * 0.5 + zp[k] * 0.5)
    r["embed"] = float((zc[k] + zd[k]) / 2)
json.dump({"query_hands": [{"hand": h["hand"], "ext": h["ext"], "cross": h["cross"]} for h in qh],
           "rows": rows}, open(OUT, "w"), indent=1)
print("done", len(rows))
