#!/usr/bin/env python3
"""Build the review page of cut v8: the film in parts that play through, one before/after pair per change.

    python3 build_cut_page_v8.py FILM_NEW.mp4 FILM_OLD.mp4 SHOT_TABLE_NEW.txt OUTDIR

A pair is one file: cut v2 on the left, cut v3 on the right, with v3's sound, so the two cannot drift. Writes
OUTDIR/index.html and OUTDIR/clips/*.mp4 (each under 15 MB, the limit for an artifact file)."""
import html as H, json, os, subprocess, sys

try:
    import imageio_ffmpeg
    FF = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FF = "ffmpeg"
film, old, table, out = sys.argv[1:5]
os.makedirs(out + "/clips", exist_ok=True)
X264 = ["-c:v", "libx264", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]


def run(*a):
    subprocess.run([FF, "-y", "-loglevel", "error", *a], check=True)


cuts = []
for line in open(table):
    f = line.split()
    try:
        cuts.append((float(f[1]), float(f[2]), f[0]))
    except (IndexError, ValueError):
        continue
END = max(c[1] for c in cuts); starts = sorted({c[0] for c in cuts})
N = 10
bounds = [0.0] + [min(starts, key=lambda s: abs(s - END * i / N)) for i in range(1, N)] + [END]
parts = []
for i in range(N):
    a, b = bounds[i], bounds[i + 1]; dst = f"{out}/clips/part_{i + 1:02d}.mp4"
    for crf in (24, 26, 28, 30):
        run("-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", film, "-vf", "scale=1280:720", "-crf", str(crf), *X264, dst)
        if os.path.getsize(dst) < 14e6:
            break
    parts.append({"src": f"clips/part_{i + 1:02d}.mp4", "t0": round(a, 2), "t1": round(b, 2), "mb": round(os.path.getsize(dst) / 1e6, 1), "crf": crf})
    print(parts[-1])

# (key, time label, jump to, clip range, her words, what was done)
CUES = [
    ("window", "0:45", 44.84, (44.6, 49.9), "as the camera zooms out, you would expect the perspective in the window to change. Can you use Three.js or some parallax tricks to make it feel natural? … it should use the hangzhou skyline",
     "<b>The real view, on a multi-plane camera.</b> You are looking north-east from the Su Causeway side of the lake: Precious Stone Hill with Baochu Pagoda at the left, the Bai Causeway and Broken Bridge along the water, and behind the low old shore the Wulin towers: the vase-shaped Zhejiang Global Center, Hangzhou Tower, the two Hangzhou Center towers. Every building is placed from its map coordinates and height, then painted. The view is five planes (towers and sky, the hill, the shore and lake, the island point, falling snow); each slides against the window frame by as much as its distance says it should when the camera pulls back, so the frame shrinks while the far towers nearly hold their size. It is drawn in the renderer on every frame, computed from the shot’s own camera move."),
]
cues = ""
for key, lab, t, (a, b), quote, did in CUES:
    dst = f"{out}/clips/cmp_{key}.mp4"
    run("-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", old, "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", film,
        "-filter_complex", "[0:v]scale=960:540[l];[1:v]scale=960:540[r];[l][r]hstack=inputs=2[v]", "-map", "[v]", "-map", "1:a", "-crf", "23", *X264, dst)
    assert os.path.getsize(dst) < 14e6, dst
    print(key, round(os.path.getsize(dst) / 1e6, 2), "MB")
    cues += f'''
    <article class="cue" id="cue-{key}">
      <div class="txt">
        <div class="top"><button type="button" class="jump" data-t="{max(0, t - 2):.1f}" id="jump-{key}">{lab}</button></div>
        <blockquote>{H.escape(quote)}</blockquote>
        <p class="did">{did}</p>
      </div>
      <figure class="pair"><video src="clips/cmp_{key}.mp4" controls loop playsinline preload="metadata" id="v-{key}"></video><figcaption><span>Cut v7</span><span>This cut</span></figcaption></figure>
    </article>'''

tc = lambda t: f"{int(t // 60)}:{int(t % 60):02d}"
chips = "".join(f'<button type="button" class="chip" data-i="{i}" id="part-{i + 1}">{tc(p["t0"])}</button>' for i, p in enumerate(parts))
page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cut_page_v8.html")).read()
page = page.replace("<!--LOOK-->", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cut_page_v8_look.html")).read())
page = page.replace("/*PARTS*/", json.dumps(parts)).replace("<!--CUES-->", cues).replace("<!--CHIPS-->", chips).replace("{{END}}", tc(END))
open(out + "/index.html", "w").write(page)
tot = sum(os.path.getsize(os.path.join(out, "clips", f)) for f in os.listdir(out + "/clips")) / 1e6
print("total MB", round(tot, 1), "->", out + "/index.html")
