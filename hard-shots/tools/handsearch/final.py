"""Final results sheet + copy picked full-size photos into an output folder.
Usage: python -I final.py RANK.json BIGDIR QUERY.jpg OUTDIR PICKS.json [TITLE]
PICKS.json: {"picks": [{"id": "<rank id>", "file": "<file in BIGDIR>", "label": "<out name>", "note": "<short note>"}, ...],
             "baseline": ["<rank id>", ...]}      (baseline optional: plain text-search order, for comparison)
Writes OUTDIR/<label>.jpg for each pick and OUTDIR/hand_search_results.jpg (query + mirror, picks, baseline)."""
import sys, json, os
from PIL import Image, ImageDraw, ImageFont, ImageOps
rank, BIG, QF, OUT, PJ = sys.argv[1:6]
TITLE = sys.argv[6] if len(sys.argv) > 6 else "Hand reference search"
os.makedirs(OUT, exist_ok=True)
R = {r["id"]: r for r in json.load(open(rank))["rows"]}
P = json.load(open(PJ)); PICKS = P["picks"]; BASE = P.get("baseline", [])
try:
    F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
    FB = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
except Exception:
    F = FB = ImageFont.load_default()
T = 340; CAP = 70; W = 4 * T + 50
def tile(im, lines):
    im = ImageOps.exif_transpose(im).convert("RGB"); im.thumbnail((T - 10, T - 10))
    t = Image.new("RGB", (T, T + CAP), "white"); t.paste(im, ((T - im.width) // 2, (T - im.height) // 2))
    ImageDraw.Draw(t).multiline_text((4, T + 2), "\n".join(lines), fill="black", font=F); return t
LIC = {"by": "CC BY", "by-sa": "CC BY-SA", "cc0": "CC0", "cc0/pd": "CC0/PD", "pdm": "PD mark"}
q = Image.open(QF); qm = ImageOps.mirror(q)
sec = [("Query crop + mirrored", [tile(q, ["query crop"]), tile(qm, ["mirrored (handedness)"])])]
tb = []
for i, p in enumerate(PICKS):
    r = R[p["id"]]; im = Image.open(os.path.join(BIG, p["file"]))
    ImageOps.exif_transpose(im).convert("RGB").save(os.path.join(OUT, p["label"] + ".jpg"), quality=92)
    pg = r.get("page") or ""
    src = "Flickr" if "flickr" in pg else ("rawpixel" if "rawpixel" in pg else "Wikimedia" if "wikimedia" in pg else "other")
    tb.append(tile(im, [f"B{i+1} {src} | {LIC.get(r['license'], r['license'])}", f"CLIP {r['clip']:.2f}  DINO {r['dino']:.2f}", p.get("note", "")[:44]]))
sec.append(("Picks (re-ranked by CLIP/DINOv2, after eye check)", tb))
if BASE:
    bb = []
    for cid in BASE:
        r = R[cid]; bb.append(tile(Image.open(r["file"]), [f"{LIC.get(r['license'], r['license'])}  CLIP {r['clip']:.2f}", (r.get('title') or '')[:40]]))
    sec.append(("Baseline: plain text-search order, no image ranking", bb))
y = 10; canvas = Image.new("RGB", (W, 4000), (245, 245, 245)); d = ImageDraw.Draw(canvas)
d.text((20, y), TITLE, fill="black", font=FB); y += 40
for title, tiles in sec:
    d.text((20, y), title, fill="black", font=F); y += 24; x = 20; rh = 0
    for t in tiles:
        if x + t.width > W - 20: x = 20; y += rh + 8; rh = 0
        canvas.paste(t, (x, y)); x += t.width + 8; rh = max(rh, t.height)
    y += rh + 20
canvas.crop((0, 0, W, y)).save(os.path.join(OUT, "hand_search_results.jpg"), quality=88)
print("ok", y)
