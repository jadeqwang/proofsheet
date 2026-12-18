#!/usr/bin/env python3
"""placecheck: is every piece of furniture / fixed object in a painted keyframe where the 3D model puts it?

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python     # (any python with numpy + Pillow)
    $PY /home/jade/Documents/video-toolkit/hard-shots/tools/placecheck.py media/keyframes/livingroom/LR1_v5.jpg --set livingroom --shot LR1
    $PY /home/jade/Documents/video-toolkit/hard-shots/tools/placecheck.py <painting> --set S --shot X [--model haiku|sonnet] [--runs 1] [--out-dir D] [--rerender]

Why (Jade 2026-11-29, MG1b_mid_v5 "completely broken ... wrong furniture in the wrong place"): image models move, swap
and invent furniture even when the guide is right, and a tired eye passes it because the people look right. Every take
painted from a 3D guide is checked object by object against the model before it is offered (docs/HARD_SHOTS_PLAYBOOK.md).

How it works
  1. Ground truth from the model: `node layout/render.mjs --set S --shots X --modes objid --nojson` writes
     media/layout/S/X_objid.png (per-object index, R + 256*G) and X_objid.json (legend). Rendered automatically if missing
     (or with --rerender). Mesh labels are grouped into objects ("coffee table (dusty pink...) (lower shelf): glass panel"
     -> "coffee table"); walls / floor / ceiling are skipped; objects under --min-frac of the frame (default 0.2 %) too.
  2. Pictures for the judge: the lit render with every checked object outlined and numbered (guide), the painting, and
     the painting with the same numbered outlines (where the model says each object is, in the painting's frame).
  3. Two vision calls through the Claude Code CLI (`claude -p --model haiku`, Read tool only; ~1-3 cents, on the plan):
     a BLIND inventory of the painting's furniture (it has not seen the model, so it cannot just agree), then a per-object
     comparison (present / same kind / same place, what the painting shows there) plus EXTRAS: furniture in the painting
     with no counterpart in the model.
  4. Cheap pixel cue per object (advisory, not gating): mean colour inside the object's mask, painting vs lit render
     (deltaE-ish in Lab). Big mismatches on big objects are printed next to the verdict.
  Each failed object gets a severity (minor / major). A BROKEN piece = a MAJOR failure (majority of runs) on a person or a
  floor-standing piece (sofa, chair, table, piano, cabinet...) covering >= 2 % of the frame in the model or the painting,
  or such a piece added by the painting. broken_pct = the frame share of the broken pieces.
    FAIL  broken_pct >= 8 (--fail-pct): the room is wrong. Reject the take; repaint or fix it.     exit 2
    WARN  something broken but smaller: look at the sheet, fix or name it when offering the take.   exit 3
    PASS  nothing broken (rows may still say WARN: wall art, windows, drapes, lamps, props and prints (other audits own
          those), edge slivers, minor differences).                                                 exit 0
  Calibrated on Jade's 2026-11-29 verdicts: MG1b_v3 and MG1b_end_v5 "good", MG1b_mid_v5 "completely broken". --runs 2 asks the
  comparison N times and FAILs an object only if most runs fail it (Haiku flips on ~1 object in 15 between runs; the default
  is 3 runs: about 6-9 cents, 2-3 minutes).

Output: <painting dir>/_placecheck/<stem>.json and <stem>.jpg (painting with per-object PASS/FAIL outlines, guide with
numbers, table). Exit code 0 = PASS, 2 = FAIL, 1 = error. Also importable: run(painting, set, shot, ...) -> dict.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# the project root (Proof's layout is the reference): --root DIR, else HARDSHOTS_ROOT (or the tool's own *_ROOT env var),
# else the nearest folder at or above the current directory with layout/render.mjs or media/layout/, else the current
# directory. The 3D guide files are read from LAYOUT_OUT/<set>/<SHOT>_* (default ROOT/media/layout; HARDSHOTS_LAYOUT_OUT
# overrides) and made if missing with `node LAYOUT_RENDER --set S --shots X --modes objid --nojson` (default
# ROOT/layout/render.mjs; HARDSHOTS_LAYOUT_RENDER overrides).
def _find_root():
    for i, a in enumerate(sys.argv):
        if a == "--root" and i + 1 < len(sys.argv):
            return os.path.abspath(sys.argv[i + 1])
        if a.startswith("--root="):
            return os.path.abspath(a.split("=", 1)[1])
    r = os.environ.get("HARDSHOTS_ROOT") or os.environ.get("PLACECHECK_ROOT")
    if r:
        return os.path.abspath(r)
    d = os.getcwd()
    while True:
        if os.path.exists(os.path.join(d, "layout", "render.mjs")) or os.path.isdir(os.path.join(d, "media", "layout")):
            return d
        p = os.path.dirname(d)
        if p == d:
            return os.getcwd()
        d = p


ROOT = _find_root()
LAYOUT_OUT = os.environ.get("HARDSHOTS_LAYOUT_OUT") or os.path.join(ROOT, "media", "layout")
LAYOUT_RENDER = os.environ.get("HARDSHOTS_LAYOUT_RENDER") or os.path.join(ROOT, "layout", "render.mjs")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
STRUCTURE = re.compile(r"\b(wall|walls|floor|floors|ceiling|skirting|baseboard|cornice|crown moulding|sky|ground|backdrop)\b", re.I)
FURNITURE = re.compile(r"(lamp|table|desk|chair|stool|bench|sofa|couch|loveseat|settee|piano|window|door|mirror|picture|painting|"
                       r"poster|frame|shelf|shelves|cabinet|dresser|bed|rug|carpet|drape|curtain|blind|radiator|fridge|stove|sink)", re.I)
FLOOR = re.compile(r"(couch|sofa|loveseat|settee|armchair|chair|table|desk|piano|bench|cabinet|dresser|bed\b|bookcase|sideboard|"
                   r"fridge|refrigerator|stove|counter|island|wardrobe|ottoman)", re.I)
NOT_FLOOR = re.compile(r"(window|lamp|picture|mirror|seal|print|label)", re.I)
PALETTE = [(230, 25, 75), (60, 180, 75), (0, 130, 200), (245, 130, 48), (145, 30, 180), (70, 240, 240), (240, 50, 230),
           (210, 245, 60), (250, 190, 212), (0, 128, 128), (220, 190, 255), (170, 110, 40), (255, 250, 200), (128, 0, 0),
           (170, 255, 195), (128, 128, 0), (255, 215, 180), (0, 0, 128), (255, 225, 25), (128, 128, 128)]


def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except OSError:
        return ImageFont.load_default()


# ----------------------------------------------------------------------------- ground truth from the model
def ensure_objid(set_, shot, rerender=False):
    d = os.path.join(LAYOUT_OUT, set_)
    png, js = os.path.join(d, f"{shot}_objid.png"), os.path.join(d, f"{shot}_objid.json")
    if rerender or not (os.path.exists(png) and os.path.exists(js)):
        subprocess.run(["node", LAYOUT_RENDER, "--set", set_, "--shots", shot, "--modes", "objid", "--nojson"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    return png, js


def base_name(key):
    if key.startswith("person:"):
        return key
    name = key.split(":")[0].strip()
    b = re.sub(r"\s*\(.*$", "", name).strip()
    return b or name


def load_objects(set_, shot, min_frac=0.002, max_objects=22, rerender=False):
    png, js = ensure_objid(set_, shot, rerender)
    leg = json.load(open(js))
    a = np.asarray(Image.open(png).convert("RGB")).astype(np.int32)
    idx = a[..., 0] + 256 * a[..., 1]
    H, W = idx.shape
    groups = {}
    for e in leg["legend"]:
        k = e["key"]
        if not k.startswith("person:") and STRUCTURE.search(k.split(":")[0]):
            continue
        g = groups.setdefault(base_name(k), {"members": [], "n": 0, "desc": k, "best": 0, "box": None})
        g["members"].append(e["index"])
        if e.get("world_box"):
            bb = np.array(e["world_box"], float)
            g["box"] = bb if g["box"] is None else np.array([np.minimum(g["box"][0], bb[0]), np.maximum(g["box"][1], bb[1])])
        g["n"] += e["n"]
        if e["n"] > g["best"]:
            g["best"], g["desc"] = e["n"], k.split(":")[0].strip()
    objs, small = [], []
    for name, g in groups.items():
        m = np.isin(idx, g["members"])
        n = int(m.sum())
        if n / (W * H) < min_frac:
            if n >= 30:
                small.append(g["desc"])
            continue
        ys, xs = np.nonzero(m)
        cx, cy = xs.mean(), ys.mean()
        if not m[int(cy), int(cx)]:                       # anchor = the mask pixel nearest the centroid
            j = int(np.argmin((xs - cx) ** 2 + (ys - cy) ** 2))
            cx, cy = xs[j], ys[j]
        objs.append({"name": name, "desc": g["desc"], "person": name.startswith("person:"), "mask": m, "frac": n / (W * H),
                     "layout": layout_words(g["box"], leg.get("camera")), "box": g["box"],
                     "bbox": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1], "anchor": [int(cx), int(cy)]})
    objs.sort(key=lambda o: -o["frac"])
    small += [o["desc"] for o in objs[max_objects:]]
    objs = objs[:max_objects]
    pbox = [o["bbox"] for o in objs if o["person"]]
    for i, o in enumerate(objs):
        o["id"] = i + 1
        o["colour"] = PALETTE[i % len(PALETTE)]
        # role: what gates the verdict. 'set' = furniture / fixtures (this tool's job); 'prop' = held items, clothing and
        # prints inside a person's box (other audits own those: hands, seals, costume); 'edge' = a sliver on the frame edge
        # (a few % of reframing moves it in or out); 'person'
        x0, y0, x1, y1 = o["bbox"]
        inside = max([0.0] + [max(0, min(x1, b[2]) - max(x0, b[0])) * max(0, min(y1, b[3]) - max(y0, b[1])) / max(1, (x1 - x0) * (y1 - y0)) for b in pbox])
        edge = (x0 <= 2 and x1 - x0 < 0.05 * W) or (x1 >= W - 2 and x1 - x0 < 0.05 * W) or (y0 <= 2 and y1 - y0 < 0.05 * H) or (y1 >= H - 2 and y1 - y0 < 0.05 * H)
        size = float(np.max(o["box"][1] - o["box"][0])) if o.get("box") is not None else 0.0
        o["role"] = ("person" if o["person"] else "prop" if (inside > 0.6 and o["frac"] < 0.05 and size < 0.7 and not FURNITURE.search(o["name"]))
                     else "edge" if edge else "furniture" if (FLOOR.search(o["name"]) and not NOT_FLOOR.search(o["name"])) else "fixture")
    return objs, (W, H), small


def occlusions(objs, set_, shot, W, H, min_px=120):
    """Who hides whom in the model: for every pair of checked objects that touch on screen, the one nearer the camera
    along the shared edge (depth render: brighter = nearer) is in front. Returns lines like
    '3 floral couch is IN FRONT of 5 the woman and hides its lower part'."""
    dp = os.path.join(LAYOUT_OUT, set_, f"{shot}_depth.png")
    if not os.path.exists(dp):
        return []
    dep = np.asarray(Image.open(dp).convert("L").resize((W, H))).astype(np.int32)
    lab_ = np.zeros((H, W), np.int32)
    for o in objs:
        lab_[o["mask"]] = o["id"]
    by = {o["id"]: o for o in objs}
    acc = {}
    for dy, dx in ((0, 3), (3, 0)):
        a, b = lab_[:H - dy, :W - dx], lab_[dy:, dx:]
        da, db = dep[:H - dy, :W - dx], dep[dy:, dx:]
        m = (a > 0) & (b > 0) & (a != b)
        ys, xs = np.nonzero(m)
        for ia, ib, za, zb, y in zip(a[m], b[m], da[m], db[m], ys):
            if za == zb:
                continue
            front, back = (ia, ib) if za > zb else (ib, ia)
            e = acc.setdefault((front, back), [0, 0.0])
            e[0] += 1
            e[1] += y
    out = []
    for (f, b), (n, ysum) in acc.items():
        n2 = acc.get((b, f), [0])[0]
        if n < min_px or n < 0.15 * n2:
            continue
        bo = by[b]
        yr = (ysum / n - bo["bbox"][1]) / max(1, bo["bbox"][3] - bo["bbox"][1])
        part = "lower part" if yr > 0.6 else "upper part" if yr < 0.3 else "middle"
        out.append(f"{f} {by[f]['name'].replace('person:', '')} is IN FRONT of {b} {bo['name'].replace('person:', '')} (hides its {part})")
    return sorted(out, key=lambda t: int(t.split()[0]))


def layout_words(box, cam):
    """World box + camera -> 'long side RECEDES into depth (2.2 m), 1.3-3.6 m from camera' / 'runs ACROSS the frame'."""
    if box is None or not cam:
        return ""
    lo, hi = box
    ext = hi - lo
    c = np.array(cam["position"], float)
    fwd = np.array(cam["forward"], float)
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    dist = (corners - c) @ fwd
    words = f"{max(0.0, dist.min()):.1f}-{dist.max():.1f} m from the camera"
    hx, hz = ext[0], ext[2]
    if 0.6 < max(hx, hz) < 5.0 and max(hx, hz) > 1.4 * min(hx, hz):   # > 5 m: several instances share the label
        ax = np.array([1.0, 0, 0]) if hx > hz else np.array([0, 0, 1.0])
        f2 = np.array([fwd[0], 0, fwd[2]]); f2 /= np.linalg.norm(f2) or 1
        cos = abs(ax @ f2)
        how = "RECEDES into depth (seen end-on)" if cos > 0.7 else "runs ACROSS the frame" if cos < 0.4 else "runs diagonally into depth"
        words = f"long side ({max(hx, hz):.1f} m) {how}; " + words
    return words


def outline(mask, width=3):
    e = mask.copy()
    for _ in range(width):
        e = e & np.roll(e, 1, 0) & np.roll(e, -1, 0) & np.roll(e, 1, 1) & np.roll(e, -1, 1)
    return mask & ~e


def where_words(b, W, H):
    cx, cy = (b[0] + b[2]) / 2 / W, (b[1] + b[3]) / 2 / H
    h = "left" if cx < 0.33 else "right" if cx > 0.67 else "centre"
    v = "top" if cy < 0.33 else "bottom" if cy > 0.67 else "middle"
    return f"{v}-{h}"


def annotate(img, objs, colours=None, alpha=1.0, width=4, labels=True):
    """img: PIL RGB at guide size. Draw each object's outline + its number."""
    a = np.asarray(img).copy()
    for o in objs:
        c = np.array((colours or {}).get(o["id"], o["colour"]))
        ol = outline(o["mask"], width)
        a[ol] = (a[ol] * (1 - alpha) + c * alpha).astype(np.uint8)
    im = Image.fromarray(a)
    if labels:
        d = ImageDraw.Draw(im)
        f = font(max(18, img.size[0] // 60))
        for o in objs:
            c = tuple((colours or {}).get(o["id"], o["colour"]))
            t = str(o["id"])
            x, y = o["anchor"]
            bb = d.textbbox((x, y), t, font=f, anchor="mm")
            d.rectangle([bb[0] - 5, bb[1] - 4, bb[2] + 5, bb[3] + 4], fill=(255, 255, 255), outline=c, width=3)
            d.text((x, y), t, fill=(0, 0, 0), font=f, anchor="mm")
    return im


# ----------------------------------------------------------------------------- cheap pixel cue
def lab(a):
    a = a / 255.0
    a = np.where(a > 0.04045, ((a + 0.055) / 1.055) ** 2.4, a / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = a @ M.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def colour_cue(paint, lit, objs):
    P, L = lab(np.asarray(paint).astype(float)), lab(np.asarray(lit).astype(float))
    out = {}
    for o in objs:
        m = o["mask"]
        # chroma + hue matter more than brightness (the painting's light differs from the render's)
        dp, dl = P[m].mean(0), L[m].mean(0)
        out[o["id"]] = round(float(np.sqrt(0.25 * (dp[0] - dl[0]) ** 2 + (dp[1] - dl[1]) ** 2 + (dp[2] - dl[2]) ** 2)), 1)
    return out


# ----------------------------------------------------------------------------- vision judge (Claude Code CLI)
def ask_claude(prompt, images, model="haiku", timeout=600, tries=3):
    """One judge call; a malformed or missing JSON answer is asked again (up to `tries` times)."""
    last = None
    for _ in range(tries):
        try:
            return _ask_claude(prompt, images, model, timeout)
        except (RuntimeError, ValueError) as e:
            last = e
    raise RuntimeError(f"judge failed {tries}x: {last}")


def _ask_claude(prompt, images, model="haiku", timeout=600):
    paths = "\n".join(f"- {k}: {p}" for k, p in images)
    full = (f"Use the Read tool to look at each of these image files first:\n{paths}\n\n{prompt}\n\n"
            "Answer with ONE JSON object only (no prose before or after), inside a ```json fence.")
    t0 = time.time()
    r = subprocess.run(["claude", "-p", full, "--model", model, "--allowedTools", "Read", "--output-format", "json"],
                       capture_output=True, text=True, timeout=timeout, cwd=os.path.dirname(images[0][1]))
    if r.returncode != 0:
        raise RuntimeError(f"claude -p failed: {r.stderr[-800:]}")
    env = json.loads(r.stdout)
    txt = env.get("result", "")
    m = re.search(r"```json\s*(\{.*\})\s*```", txt, re.S) or re.search(r"(\{.*\})", txt, re.S)
    if not m:
        raise RuntimeError(f"no JSON in answer: {txt[:800]}")
    raw = re.sub(r",\s*([}\]])", r"\1", m.group(1))          # trailing commas
    return json.loads(raw), {"cost_usd": env.get("total_cost_usd"), "secs": round(time.time() - t0, 1),
                                    "model": next(iter(env.get("modelUsage", {}) or {model: 0}))}


INVENTORY = """You are a continuity checker on a film. The image `painting` is one painted frame of an interior.
Make a complete, honest INVENTORY of every piece of furniture and every large fixed object you can see in it: sofas (say
how many seat cushions: 3-seat sofa / loveseat / armchair), tables (coffee table / side table / dining table; top material),
chairs, piano (lid open or closed, how much of it shows), lamps, windows, drapes/curtains, blinds, doors, mirrors, framed
pictures, shelves, rugs, plants, etc. Ignore the people's bodies and small hand props, but say which furniture each person
sits on or stands by.
For each item give: "kind", "look" (colour / material / pattern, few words), "bbox_pct" [x0,y0,x1,y1] as percent of the
image width/height, "visible" (whole / mostly / partly cropped or hidden), "orientation" (which way it faces or which way its
long side runs on screen: across the frame, or receding into depth along a wall), "in_front_of" / "behind" (other items or
people). Format: {"items": [...], "people": [{"who": "...", "on": "...", "bbox_pct": [...]}]}"""

COMPARE = """You are a continuity checker on a film. The 3D model of the set is the truth; the painting must show the same
room: the same furniture, each object where the model puts it, in front of / behind the same things.
Images:
- `guide`: the 3D render for this shot. Every object to check is outlined in colour with its NUMBER on it.
- `painting`: the painted frame to check.
- `painting_outlined`: the painting with the SAME numbered outlines drawn where the model says each object is.
The painting may be reframed slightly (a shift of up to ~10% of the frame, or ~15% zoom) and its fabrics, colours and
light may differ: that alone is NOT a failure. Judge identity and placement. Judge each object's kind by what the GUIDE
RENDER shows of it in this view (the names are hints: a two-cushion loveseat seen end-on looks like an armchair, and the
painting may show it the same way). A sliver at the frame edge that the painting shows a little more or less of is fine.
Objects in the model (number: name, model description, where in the guide frame, share of frame):
{table}
A blind inventory of the painting made by someone who never saw the model:
{inventory}
For EACH numbered object decide:
- "present": yes / no / partly (partly = cropped or hidden as in the model is fine)
- "same_kind": yes / no (no = e.g. a 3-seat sofa where the model has a loveseat, a big coffee table where it has a small
  side table, an open piano where it is closed, a window where it is a mirror)
- "same_place": yes / no (no = missing from its outlined area, on the other side of a person or another object, in front
  where the model has it behind or the reverse, turned 90 degrees, or much bigger / smaller in frame than the outline)
- "painting_shows_there": what the painting shows inside that object's outline
- "painted_pct": roughly what percent of the painting's frame this object covers there (0 if absent)
- "verdict": "PASS" or "FAIL", and "why" (one short sentence)
- "severity": "none" (PASS), "minor" (a detail: a little more or less of it shows, its size is off by under ~30%, a
  cushion count or arm hidden at the edge, a slightly different style of the same piece in the same spot), or "major" (a
  viewer cutting between shots of this room would see the room change: the piece is missing, replaced by a different
  piece, moved to another part of the room, turned, much bigger, in front where it should be behind, or reveals what it
  should hide)
Then "extras": furniture or large objects (each at least ~2% of the frame) in the painting that have NO counterpart
in the model at all (neither numbered nor in the small list), or a second copy of one, or a numbered object's REPLACEMENT
standing where the model has something else; each {"kind", "where", "why_wrong", "floor_furniture": yes/no (a piece
standing on the floor: sofa, chair, table, piano, cabinet, bed...; not windows, curtains, wall art, lamps), "painted_pct"}. Do not list wall colour, light, small
props, the people's own bodies, or objects already failed above.
Then "summary": one sentence.
Format: {"objects": [{"id": 1, "present": ..., "same_kind": ..., "same_place": ..., "painting_shows_there": ..., "verdict": ..., "why": ..., "severity": ..., "painted_pct": ...}, ...], "extras": [...], "summary": "..."}"""


def pct(v):
    try:
        return float(str(v).strip().rstrip("%"))
    except (TypeError, ValueError):
        return 0.0


def run(painting, set_, shot, model="haiku", runs=3, out_dir=None, min_frac=0.002, rerender=False, major=0.02, fail_pct=8.0, quiet=False):
    objs, (W, H), small = load_objects(set_, shot, min_frac=min_frac, rerender=rerender)
    lit_p = os.path.join(LAYOUT_OUT, set_, f"{shot}_lit.png")
    if not os.path.exists(lit_p):
        lit_p = os.path.join(LAYOUT_OUT, set_, f"{shot}_flat.png")
    lit = Image.open(lit_p).convert("RGB").resize((W, H), Image.LANCZOS)
    paint = Image.open(painting).convert("RGB")
    pW, pH = paint.size
    if abs(pW / pH - W / H) > 0.02:
        print(f"! aspect differs: painting {pW}x{pH}, guide {W}x{H} (stretched to compare)", file=sys.stderr)
    paint_g = paint.resize((W, H), Image.LANCZOS)
    out_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(painting)), "_placecheck")
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(painting))[0]
    tmp = tempfile.mkdtemp(prefix="placecheck_")
    guide_a = annotate(lit, objs)
    gp, pp, po = os.path.join(tmp, "guide.jpg"), os.path.join(tmp, "painting.jpg"), os.path.join(tmp, "painting_outlined.jpg")
    guide_a.save(gp, quality=88)
    paint_g.save(pp, quality=90)
    annotate(paint_g, objs, alpha=0.85).save(po, quality=88)
    cue = colour_cue(paint_g, lit, objs)
    table = "\n".join(f"{o['id']}: {o['name'].replace('person:', 'PERSON ')} -- {o['desc']} -- {where_words(o['bbox'], W, H)}, "
                      f"box x {100 * o['bbox'][0] / W:.0f}-{100 * o['bbox'][2] / W:.0f}% y {100 * o['bbox'][1] / H:.0f}-{100 * o['bbox'][3] / H:.0f}%, "
                      f"{100 * o['frac']:.1f}% of frame" + (f"; {o['layout']}" if o.get("layout") else "") for o in objs)
    occ = occlusions(objs, set_, shot, W, H)
    if occ:
        pass
    if small:
        table += "\nAlso in the model's frame but too small to check (so NOT extras if the painting shows them): " + "; ".join(small)
    if occ:
        table += "\nIn the model, who is in front of whom (a painting that shows the hidden part instead, or reverses the order, FAILS both objects):\n" + "\n".join(occ)
    calls = []
    inv, meta = ask_claude(INVENTORY, [("painting", pp)], model=model)
    calls.append({"call": "inventory", **meta})
    comps = []
    from concurrent.futures import ThreadPoolExecutor
    q = COMPARE.replace("{table}", table).replace("{inventory}", json.dumps(inv, ensure_ascii=False))
    with ThreadPoolExecutor(max_workers=max(1, runs)) as ex:
        for c, meta in ex.map(lambda _: ask_claude(q, [("guide", gp), ("painting", pp), ("painting_outlined", po)], model=model), range(max(1, runs))):
            calls.append({"call": "compare", **meta})
            comps.append(c)
    rows, fails = [], []
    for o in objs:
        vs = [next((r for r in c.get("objects", []) if int(r.get("id", -1)) == o["id"]), None) for c in comps]
        vs = [v for v in vs if v]
        v0 = vs[0] if vs else {}
        fv = [v for v in vs if str(v.get("verdict", "")).upper() == "FAIL"]
        failed = bool(vs) and len(fv) * 2 > len(vs)                       # majority of the runs
        sev_major = failed and sum(str(v.get("severity", "major")).lower() == "major" for v in fv) * 2 > len(fv)
        if fv:
            v0 = fv[0]
        row = {"id": o["id"], "object": o["name"], "desc": o["desc"], "frame_pct": round(100 * o["frac"], 2),
               "role": o["role"], "severity": v0.get("severity"), "painted_pct": v0.get("painted_pct"),
               "major": sev_major and (o["role"] == "person" or (o["role"] in ("furniture", "edge") and FLOOR.search(o["name"]) and not NOT_FLOOR.search(o["name"])
                                                                 and max(o["frac"], pct(v0.get("painted_pct")) / 100) >= major)), "verdict": "FAIL" if failed else ("PASS" if vs else "UNJUDGED"),
               "present": v0.get("present"), "same_kind": v0.get("same_kind"), "same_place": v0.get("same_place"),
               "painting_shows_there": v0.get("painting_shows_there"), "why": v0.get("why"), "colour_dist": cue[o["id"]],
               "runs": [v.get("verdict") for v in vs]}
        rows.append(row)
        if failed and not row["major"]:
            row["verdict"] = "WARN"     # failed, but minor / a prop / an edge sliver / tiny: reported, does not gate
        if failed and row["major"]:
            fails.append(o["name"])
            row["weight_pct"] = round(100 * max(o["frac"], pct(v0.get("painted_pct")) / 100), 2)
    def big_x(c):
        return [e for e in c.get("extras", []) if str(e.get("floor_furniture", "")).lower().startswith("y") and pct(e.get("painted_pct")) >= 100 * major]
    with_x = [c for c in comps if big_x(c)]
    extras = big_x(with_x[0]) if len(with_x) * 2 > len(comps) else []    # a majority of runs found a big floor-standing extra
    extras_warn = [e for c in comps[:1] for e in c.get("extras", []) if e not in extras]
    # how much of the frame the broken pieces cover (model or painting, whichever is larger) + the extras' share
    score = sum(r.get("weight_pct", 0) for r in rows) + sum(pct(e.get("painted_pct")) for e in extras)
    verdict = "FAIL" if score >= fail_pct else "WARN" if (fails or extras) else "PASS"
    res = {"painting": os.path.relpath(os.path.abspath(painting), ROOT), "set": set_, "shot": shot, "verdict": verdict,
           "broken_pct": round(score, 1), "fail_pct": fail_pct,
           "failed_objects": fails, "extras": extras, "extras_warn": extras_warn, "summary": [c.get("summary") for c in comps], "objects": rows,
           "inventory": inv, "model": model, "runs": runs, "calls": calls,
           "cost_usd": round(sum(c.get("cost_usd") or 0 for c in calls), 4), "date": time.strftime("%Y-%m-%d %H:%M"),
           "objid": f"media/layout/{set_}/{shot}_objid.png", "occlusions": occ}
    jp = os.path.join(out_dir, stem + ".json")
    json.dump(res, open(jp, "w"), indent=1, ensure_ascii=False)
    sheet(paint_g, guide_a, objs, rows, res, os.path.join(out_dir, stem + ".jpg"))
    res["json"], res["sheet"] = os.path.relpath(jp, ROOT), os.path.relpath(os.path.join(out_dir, stem + ".jpg"), ROOT)
    if not quiet:
        print(report(res))
    return res


def sheet(paint_g, guide_a, objs, rows, res, path):
    W, H = paint_g.size
    col = {r["id"]: ((40, 200, 70) if r["verdict"] == "PASS" else (235, 30, 30) if r["verdict"] == "FAIL" else (245, 160, 0)) for r in rows}
    left = annotate(paint_g, objs, colours=col, alpha=0.9, width=5)
    s = 0.5
    lw, lh = int(W * s), int(H * s)
    tw = 900
    out = Image.new("RGB", (lw + tw, 2 * lh), (250, 250, 246))
    out.paste(left.resize((lw, lh)), (0, 0))
    out.paste(guide_a.resize((lw, lh)), (0, lh))
    d = ImageDraw.Draw(out)
    f, fb = font(15), font(20)
    y = 10
    d.text((lw + 12, y), f"{res['verdict']}  {res['shot']}  {os.path.basename(res['painting'])}  broken {res['broken_pct']}%", font=fb,
           fill=(200, 0, 0) if res["verdict"] == "FAIL" else (210, 130, 0) if res["verdict"] == "WARN" else (0, 140, 40))
    y += 30
    for r in rows:
        c = col[r["id"]]
        line = f"{r['id']:>2} {r['verdict']:<5} {r['object'].replace('person:', '')[:30]:<30} {r['frame_pct']:>4.1f}%  dE{r['colour_dist']:>5}"
        d.text((lw + 12, y), line, font=f, fill=c if r["verdict"] != "PASS" else (30, 120, 50))
        y += 19
        if r["verdict"] != "PASS" and r.get("why"):
            for chunk in wrap(str(r["why"]), 95)[:2]:
                d.text((lw + 40, y), chunk, font=font(13), fill=(90, 90, 90))
                y += 16
    for e, c_ in [(e, (200, 0, 0)) for e in res["extras"]] + [(e, (210, 130, 0)) for e in res.get("extras_warn", [])]:
        for chunk in wrap(f"EXTRA{'' if c_[0] == 200 else ' (warn)'}: {e.get('kind')} ({e.get('where')}): {e.get('why_wrong')}", 95)[:2]:
            d.text((lw + 12, y), chunk, font=font(14), fill=c_)
            y += 17
    y += 8
    for s_ in res["summary"]:
        for chunk in wrap(str(s_), 95)[:4]:
            d.text((lw + 12, y), chunk, font=font(14), fill=(40, 40, 40))
            y += 17
    d.text((12, 8), "painting + model outlines (green PASS / orange WARN / red FAIL)", font=fb, fill=(255, 255, 0))
    d.text((12, lh + 8), "3D guide (lit) + numbered objects", font=fb, fill=(255, 255, 0))
    out.save(path, quality=86)


def wrap(t, n):
    out, line = [], ""
    for w in t.split():
        if len(line) + len(w) + 1 > n:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    return out + ([line] if line else [])


def report(res):
    lines = [f"placecheck {res['verdict']}: {res['painting']} vs {res['set']}/{res['shot']} (broken {res['broken_pct']}% of frame, "
             f"FAIL at {res['fail_pct']}%; {res['model']} x{res['runs']}, ${res['cost_usd']})"]
    for r in res["objects"]:
        lines.append(f"  {r['id']:>2} {r['verdict']:<5} {r['object'][:44]:<44} {r['frame_pct']:>5.1f}%  dE {r['colour_dist']:>5}  "
                     + ("" if r["verdict"] == "PASS" else f"-- {r.get('why')}"))
    for e in res["extras"]:
        lines.append(f"  EXTRA {e.get('kind')} ({e.get('where')}): {e.get('why_wrong')}")
    for e in res.get("extras_warn", []):
        lines.append(f"  extra (warn) {e.get('kind')} ({e.get('where')}): {e.get('why_wrong')}")
    lines.append(f"  sheet {res.get('sheet')}  json {res.get('json')}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("painting")
    ap.add_argument("--set", required=True)
    ap.add_argument("--shot", required=True)
    ap.add_argument("--model", default="haiku", help="Claude Code CLI model alias for the judge (haiku default; sonnet for a second opinion)")
    ap.add_argument("--runs", type=int, default=3, help="comparison runs, majority vote (default 3)")
    ap.add_argument("--out-dir")
    ap.add_argument("--min-frac", type=float, default=0.002)
    ap.add_argument("--fail-pct", type=float, default=8.0, help="FAIL when the broken pieces cover this %% of the frame (default 8)")
    ap.add_argument("--rerender", action="store_true", help="re-render the objid map from the current model first")
    ap.add_argument("--root", help="project root (default: see ROOT above)")
    a = ap.parse_args()
    try:
        res = run(a.painting, a.set, a.shot, model=a.model, runs=a.runs, out_dir=a.out_dir, min_frac=a.min_frac, rerender=a.rerender, fail_pct=a.fail_pct)
    except Exception as e:  # noqa: BLE001
        print(f"placecheck ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
    sys.exit({"PASS": 0, "WARN": 3}.get(res["verdict"], 2))


if __name__ == "__main__":
    main()
