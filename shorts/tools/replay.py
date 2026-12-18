#!/usr/bin/env python3
"""Build a "replay" making-of Short: one short shot shown several times, one stage of how it was made per pass,
over continuous music from the film. Written for makingof-rewind-bean (the F4 Bean dive).

    .venv/bin/python tools/replay.py specs/makingof-rewind-bean.json [--preview]

Spec fields (see specs/makingof-rewind-bean.json):
    audio: {source, in, out, fade_in, fade_out}   music under the whole Short, film seconds
    crop: [x, y, w, h]   region of the 1920x1080 shot shown in every pass (scaled to 1080 wide)
    dive: {src_fps, src_frames}   the shot's source clip: frames per Short second (24 x clip rate), frame count
    passes: [{t0, t1 (Short seconds), kind, step, detail, ...}]
        kind "take":   file (the video model's clip, played from 0 at src_fps)
        kind "frames": dir of fNNN.png (one per source frame), held after "last"
        kind "blend":  dir frames mixed over file at "mix"
        kind "split":  dir frames on the left half, file on the right half, a line between
        kind "film":   source + film_in (the finished film, in sync with the music)
    theme, hook, footer: as in tools/makingof.py
Outputs: out/<id>.mp4 (or out/<id>_preview.mp4), review/<id>_sheet.jpg, work/<id>/.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_short import FFMPEG, H, ROOT, W, hex_rgba, render_block  # noqa: E402

FPS = 24
GAP = 26
FOOT_MAX = 1480


def rel(p):
    p = Path(p)
    return p if p.is_absolute() else (ROOT / p).resolve()


def decode(path, crop, pw, ph, ss=None, t=None):
    """Every frame of a clip, scaled to 1920x1080, cropped, scaled to pw x ph: list of uint8 arrays."""
    x, y, w, h = crop
    cmd = [FFMPEG, "-v", "error"]
    if ss is not None:
        cmd += ["-ss", f"{ss:.4f}"]
    cmd += ["-i", str(path)]
    if t is not None:
        cmd += ["-t", f"{t:.4f}"]
    cmd += ["-vf", f"scale=1920:1080,crop={w}:{h}:{x}:{y},scale={pw}:{ph}:flags=lanczos",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (pw * ph * 3)
    return list(np.frombuffer(raw, np.uint8)[: n * pw * ph * 3].reshape(n, ph, pw, 3))


def load_pngs(d, last, crop, pw, ph):
    x, y, w, h = crop
    out = []
    for i in range(last + 1):
        im = Image.open(rel(d) / f"f{i:03d}.png").convert("RGB").resize((1920, 1080), Image.LANCZOS)
        out.append(np.asarray(im.crop((x, y, x + w, y + h)).resize((pw, ph), Image.LANCZOS)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    # optional extra fonts for this spec, {"key": "path relative to shorts/"} (e.g. CJK faces for a Rednote version)
    import build_short
    for k, p in spec.get("fonts", {}).items():
        build_short.FONTS[k] = rel(p)
    sid = spec["id"]
    work = ROOT / "work" / sid
    work.mkdir(parents=True, exist_ok=True)
    th = spec["theme"]
    crop = spec["crop"]
    pw = W
    ph = round(crop[3] * W / crop[2])
    src_fps = spec["dive"]["src_fps"]
    nsrc = spec["dive"]["src_frames"]

    # layout: hook, then the step label and detail line, then the picture, then the footer
    hook_end = render_block(Image.new("RGBA", (W, H)), spec["hook"])
    step_y = hook_end + GAP + 4
    step_block = lambda p: {"y": step_y, "lines": [
        {"text": p["step"], "font": th["step_font"], "size": th["step_size"], "color": th["accent"], "tracking": 2},
        {"text": p["detail"], "font": th["detail_font"], "size": th["detail_size"], "color": th["detail_color"],
         "space_before": 4}]}
    step_end = render_block(Image.new("RGBA", (W, H)), step_block(spec["passes"][0]))
    pic_y = step_end + 18
    foot_y = pic_y + ph + 22
    foot_end = render_block(Image.new("RGBA", (W, H)), {**spec["footer"], "y": foot_y})
    print(f"layout: hook to {hook_end}, step {step_y}-{step_end}, picture {pic_y}-{pic_y + ph}, footer {foot_y}-{foot_end}")
    if foot_end > FOOT_MAX:
        print(f"warning: footer ends at y={foot_end} (> {FOOT_MAX})")

    # one text layer per pass (hook, step, footer); the picture goes underneath
    bg = Image.new("RGBA", (W, H), (12, 11, 14, 255))
    layers = []
    for i, p in enumerate(spec["passes"]):
        L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        render_block(L, spec["hook"])
        render_block(L, step_block(p))
        render_block(L, {**spec["footer"], "y": foot_y})
        L.save(work / f"layer_{i}.png")
        layers.append(L)

    # sources
    srcs = []
    for p in spec["passes"]:
        k = p["kind"]
        if k == "take":
            srcs.append({"take": decode(rel(p["file"]), crop, pw, ph)})
        elif k == "frames":
            srcs.append({"tjs": load_pngs(p["dir"], p["last"], crop, pw, ph)})
        elif k in ("blend", "split"):
            srcs.append({"tjs": load_pngs(p["dir"], p["last"], crop, pw, ph),
                         "take": decode(rel(p["file"]), crop, pw, ph)})
        elif k == "film":
            srcs.append({"film": decode(rel(p["source"]), crop, pw, ph, ss=p["film_in"], t=p["t1"] - p["t0"] + 0.2)})
        print(f"pass {p['step'].split()[0]}: {k} loaded")

    au = spec["audio"]
    dur = au["out"] - au["in"]
    nframes = round(dur * FPS)
    out = ROOT / "out" / (f"{sid}_preview.mp4" if a.preview else f"{sid}.mp4")
    venc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26"] if a.preview else \
           ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
    cmd = [FFMPEG, "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-ss", f"{au['in']:.4f}", "-t", f"{dur:.4f}", "-i", str(rel(au["source"])),
           "-map", "0:v", "-map", "1:a",
           "-af", f"afade=t=in:d={au['fade_in']},afade=t=out:st={dur - au['fade_out']:.4f}:d={au['fade_out']}",
           *venc, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out)]
    (work / "ffmpeg_cmd.txt").write_text(" ".join(cmd))
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    sheet_t = np.linspace(0.5, dur - 0.5, 8)
    sheet_n = {round(t * FPS) for t in sheet_t}
    sheet = []
    for n in range(nframes):
        t = n / FPS
        i = next(j for j, p in enumerate(spec["passes"]) if p["t0"] <= t < p["t1"] or j == len(spec["passes"]) - 1)
        p, s = spec["passes"][i], srcs[i]
        lt = t - p["t0"]
        si = min(int(lt * src_fps + 1e-6), nsrc - 1)
        if p["kind"] == "take":
            pic = s["take"][min(si, len(s["take"]) - 1)]
        elif p["kind"] == "frames":
            pic = s["tjs"][min(si, p["last"])]
        elif p["kind"] == "blend":
            m = p.get("mix", 0.5)
            pic = (s["tjs"][min(si, p["last"])] * m + s["take"][min(si, len(s["take"]) - 1)] * (1 - m)).astype(np.uint8)
        elif p["kind"] == "split":
            pic = s["take"][min(si, len(s["take"]) - 1)].copy()
            half = pw // 2
            pic[:, :half] = s["tjs"][min(si, p["last"])][:, :half]
            pic[:, half - 2:half + 2] = np.array(hex_rgba(th["accent"])[:3], np.uint8)
        else:
            pic = s["film"][min(round(lt * FPS), len(s["film"]) - 1)]
        fr = bg.copy()
        fr.paste(Image.fromarray(pic), (0, pic_y))
        fr.alpha_composite(layers[i])
        rgb = fr.convert("RGB")
        enc.stdin.write(rgb.tobytes())
        if n in sheet_n:
            sheet.append(rgb.resize((270, 480), Image.LANCZOS))
    enc.stdin.close()
    if enc.wait():
        sys.exit("ffmpeg failed")
    S = Image.new("RGB", (4 * 273, 2 * 483), (255, 255, 255))
    for k, im in enumerate(sheet[:8]):
        S.paste(im, ((k % 4) * 273, (k // 4) * 483))
    S.save(ROOT / "review" / f"{sid}_sheet.jpg", quality=88)
    print(f"{sid}: {out.relative_to(ROOT)}  ({nframes / FPS:.2f} s, {nframes} frames)  sheet review/{sid}_sheet.jpg")


if __name__ == "__main__":
    main()
