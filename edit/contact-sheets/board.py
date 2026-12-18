#!/usr/bin/env python3
"""board.py OUT.jpg ITEM [ITEM ...]   contact board for review. ITEM = a keyframe key (P_0.6 -> media/keyframes/P_0.6.jpg)
or any image path; "label=path" sets the caption. Tiles are 640 px wide, 3 across."""
import os, sys
from PIL import Image, ImageDraw
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
out, items = sys.argv[1], sys.argv[2:]
W, cols = 640, 3
tiles = []
for it in items:
    label, _, p = it.rpartition("=")
    if not os.path.exists(p):
        for e in (".jpg", ".png"):
            if os.path.exists(f"media/keyframes/{p}{e}"):
                label = label or p; p = f"media/keyframes/{p}{e}"; break
    if not os.path.exists(p):
        print("missing", it); continue
    im = Image.open(p).convert("RGB"); im = im.resize((W, round(W * im.height / im.width)))
    d = ImageDraw.Draw(im); t = label or os.path.basename(p); d.rectangle((0, 0, 8 + 7 * len(t), 15), fill=(0, 0, 0)); d.text((4, 2), t, fill=(255, 255, 0))
    tiles.append(im)
H = max(t.height for t in tiles)
sheet = Image.new("RGB", (W * cols, H * ((len(tiles) + cols - 1) // cols)), (12, 12, 12))
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % cols) * W, (i // cols) * H))
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
sheet.save(out, quality=84); print(out, len(tiles))
