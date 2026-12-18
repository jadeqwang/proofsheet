"""Contact sheet: python -I sheet.py RANK.json KEY N OUT.jpg [ids,comma,sep]"""
import sys, json, textwrap
from PIL import Image, ImageDraw, ImageFont, ImageOps
d = json.load(open(sys.argv[1])); key = sys.argv[2]; N = int(sys.argv[3]); out = sys.argv[4]
R = d["rows"]
if len(sys.argv) > 5:
    ids = sys.argv[5].split(","); byid = {r["id"]: r for r in R}; rr = [byid[i] for i in ids]
else:
    rr = [r for r in R if key in r]; rr.sort(key=lambda r: r[key], reverse=(key != "pose_dist")); rr = rr[:N]
T = 300; cols = 6; rows = (len(rr) + cols - 1) // cols
S = Image.new("RGB", (cols * T, rows * (T + 60)), "white"); dr = ImageDraw.Draw(S)
try: f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
except Exception: f = ImageFont.load_default()
for k, r in enumerate(rr):
    im = ImageOps.exif_transpose(Image.open(r["file"])).convert("RGB"); im.thumbnail((T, T))
    x, y = (k % cols) * T, (k // cols) * (T + 60)
    S.paste(im, (x + (T - im.width) // 2, y + (T - im.height) // 2))
    t = f"#{k+1} {r['id']} {r['license']} c{r['clip']:.2f} d{r['dino']:.2f} p{r.get('pose_dist', 9):.2f}\n" + (r.get('title') or '')[:45]
    dr.multiline_text((x + 3, y + T + 3), t, fill="black", font=f)
S.save(out, quality=88)
