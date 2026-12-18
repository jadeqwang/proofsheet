#!/usr/bin/env python3
"""Build a "how it was made" Short: the source plate above, the finished film below, in sync.

    .venv/bin/python tools/makingof.py specs/makingof-rare-earth.json [--preview] [--sheet-only]
    .venv/bin/python tools/makingof.py specs/makingof-rare-earth.json --sync 1.0,7.5,12

Spec (specs/makingof-*.json; this is not a tools/build_short.py spec):
    id, song, final (film file, relative to shorts/ or absolute), in / out (film seconds),
    fade_in / fade_out (audio, s),
    plates: [{"t0", "t1" (film seconds), and one of
               "file" + "at" (a video take; "at" = seconds into the take at film time t0,
                        "rate" = take seconds per film second, default 1),
               "still" (an image shown for the whole span),
               "card"  (list of lines: there is no source for this span)}
             , optional "tag" to override the panel label for that span],
    plate_tag, final_tag   default labels on the two panels,
    theme: {"accent", "tag_font", "tag_size", "card_font"},
    hook:   block for tools/build_short.render_block (drawn at the top, from frame 0),
    footer: block (song title and one mono line, under the pictures).
Spans not covered by "plates" get the default card.

Outputs: out/<id>.mp4, review/<id>_sheet.jpg (8 frames), work/<id>/ (layers, ffmpeg command,
sync grabs).
"""
import argparse
import math
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_short import FFMPEG, H, ROOT, W, font, hex_rgba, render_block  # noqa: E402  (read-only reuse)

FPS = 24
PW, PH = 800, 450                 # each panel, 16:9
PX = (W - PW) // 2                # 140
GAP_HOOK, GAP_MID, GAP_FOOT = 36, 18, 22
FOOT_MAX = 1480                   # house safe zone: captions end above the YouTube UI


def layout(spec):
    """Panel tops from the hook's measured height; the footer sits under the lower panel."""
    probe = Image.new("RGBA", (W, H))
    hook_end = render_block(probe, spec["hook"])
    ya = hook_end + GAP_HOOK
    yb = ya + PH + GAP_MID
    yf = yb + PH + GAP_FOOT
    foot_end = render_block(Image.new("RGBA", (W, H)), {**spec["footer"], "y": yf})
    if foot_end > FOOT_MAX:
        print(f"warning: footer ends at y={foot_end} (> {FOOT_MAX}); shorten the hook")
    return ya, yb, yf


def rel(p):
    p = Path(p)
    return p if p.is_absolute() else (ROOT / p).resolve()


def tag(img, x, y, text, fkey, size, fg="#ffffff", bg="#000000c8", pad=(12, 7)):
    d = ImageDraw.Draw(img)
    f = font(fkey, size)
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    box = [x, y, x + (r - l) + 2 * pad[0], y + (b - t) + 2 * pad[1]]
    d.rectangle(box, fill=hex_rgba(bg))
    d.text((x + pad[0] - l, y + pad[1] - t), text, font=f, fill=hex_rgba(fg))
    return box


def render_card(lines, path, theme):
    """A panel-sized card for spans with no source footage."""
    img = Image.new("RGB", (PW, PH), hex_rgba(theme.get("card_bg", "#121216"))[:3])
    d = ImageDraw.Draw(img)
    f = font(theme.get("card_font", theme.get("tag_font", "jetbrains")), theme.get("card_size", 30))
    hs = [d.textbbox((0, 0), ln, font=f) for ln in lines]
    lh = max(b - t for _, t, _, b in hs) + 14
    y = (PH - lh * len(lines)) / 2
    for ln, (l, t, r, b) in zip(lines, hs):
        d.text(((PW - (r - l)) / 2 - l, y - t), ln, font=f, fill=hex_rgba(theme.get("card_fg", "#8c8a84")))
        y += lh
    img.save(path)


def render_code(path, lines, out, theme):
    """A source listing, panel-wide, as a tall PNG (gold on indigo, like the film's jiehua)."""
    txt = Path(path).read_text().splitlines()
    if lines:
        txt = txt[lines[0] - 1:lines[1]]
    f = font(theme.get("code_font", "plexmono"), theme.get("code_size", 15))
    lh = int(theme.get("code_size", 15) * 1.45)
    head = [f"// {Path(path).name}", ""]
    rows = head + [ln[:84] for ln in txt]
    img = Image.new("RGB", (PW, max(PH + 10, 28 + lh * len(rows))), hex_rgba(theme.get("code_bg", "#0f1530"))[:3])
    d = ImageDraw.Draw(img)
    for j, ln in enumerate(rows):
        col = theme.get("code_fg", "#d4a84b") if not ln.lstrip().startswith("//") else theme.get("code_comment", "#8f8a7a")
        if j == 0:
            col = "#ffffff"
        d.text((22, 18 + j * lh), ln, font=f, fill=hex_rgba(col))
    img.save(out)


def plate_list(spec):
    """Sorted plate spans covering [in, out]; gaps become the default card."""
    a, b = spec["in"], spec["out"]
    ps = sorted((dict(p) for p in spec["plates"]), key=lambda p: p["t0"])
    out, t = [], a
    default = spec.get("default_card", ["NO SOURCE FOOTAGE", "FOR THIS SHOT"])
    for p in ps:
        p["t0"], p["t1"] = max(p["t0"], a), min(p["t1"], b)
        if p["t1"] <= p["t0"]:
            continue
        if p["t0"] > t + 1e-6:
            out.append({"t0": t, "t1": p["t0"], "card": default})
        out.append(p)
        t = p["t1"]
    if t < b - 1e-6:
        out.append({"t0": t, "t1": b, "card": default})
    return out


def frames(t0, t1, a):
    """Whole frames for a span, from the film-start origin, so spans tile exactly."""
    return round((t1 - a) * FPS) - round((t0 - a) * FPS)


EASE = {
    "linear": lambda u: u,
    "in": lambda u: u * u,
    "out": lambda u: 1 - (1 - u) ** 2,
    "inOutSine": lambda u: -(math.cos(math.pi * u) - 1) / 2,
}


def keyval(keys, x):
    """Keyframes [[t, v, ease?], ...] (ease on the left key), as in rewind-take-two/render/engine/src/keys.js."""
    if x <= keys[0][0]:
        return keys[0][1]
    for k0, k1 in zip(keys, keys[1:]):
        if x < k1[0]:
            u = (x - k0[0]) / (k1[0] - k0[0])
            e = EASE[k0[2] if len(k0) > 2 else "linear"]
            return k0[1] + (k1[1] - k0[1]) * e(min(1.0, max(0.0, u)))
    return keys[-1][1]


def build_track(spec, work):
    """spec["track"]: re-time source takes onto the film clock, one frame per film frame.

    track = {"shots": [{"t0", "t1" (film s), "file", "in" (take s at t0), "rate", or "keys"
             ([[shot-local s, take s, ease], ...]), "delay" (hold the first frame this long)}]}
    Take frame = floor(take_s * fps + 1e-4), clamped, the rule the Rewind engine uses.
    Writes work/<id>/plate_track.mp4 covering spec in..out (1280x720)."""
    import shutil
    a, b = spec["in"], spec["out"]
    fdir = work / "takes"
    fdir.mkdir(exist_ok=True)
    seq = work / "seq"
    shutil.rmtree(seq, ignore_errors=True)
    seq.mkdir()
    cache = {}
    log = []
    for i in range(round((b - a) * FPS)):
        t = a + (i + 0.5) / FPS - 0.5 / FPS
        sh = next((s for s in spec["track"]["shots"] if s["t0"] - 1e-6 <= t < s["t1"] - 1e-6), None)
        if sh is None:
            sys.exit(f"track: no shot at film {t:.3f}")
        src = rel(sh["file"])
        if src not in cache:
            d = fdir / f"{len(cache):02d}_{src.parent.name}_{src.stem}"
            d.mkdir(exist_ok=True)
            if not any(d.iterdir()):
                subprocess.run([FFMPEG, "-hide_banner", "-v", "error", "-i", str(src), "-vf",
                                "scale=1280:720:flags=lanczos", "-q:v", "2", "-fps_mode", "passthrough",
                                str(d / "%04d.jpg")], check=True)
            cache[src] = (d, len(list(d.glob("*.jpg"))))
        d, n = cache[src]
        lt = t - sh["t0"]
        x = max(0.0, lt - sh.get("delay", 0.0))
        st = keyval(sh["keys"], x) if "keys" in sh else sh.get("in", 0.0) + sh.get("rate", 1.0) * x
        fi = max(0, min(n - 1, math.floor(st * FPS + 1e-4)))
        (seq / f"f{i:05d}.jpg").symlink_to(d / f"{fi + 1:04d}.jpg")
        log.append([round(t, 4), str(src.relative_to(src.parents[2])), round(st, 4), fi])
    (work / "track_frames.json").write_text(json.dumps(log))
    subprocess.run([FFMPEG, "-hide_banner", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(seq / "f%05d.jpg"),
                    "-c:v", "libx264", "-crf", "14", "-preset", "medium", "-pix_fmt", "yuv420p",
                    str(work / "plate_track.mp4")], check=True)


def build(spec_path, preview=False, sheet_only=False, sync=None):
    spec = json.loads(Path(spec_path).read_text())
    # optional extra fonts for this spec, {"key": "path relative to shorts/"} (e.g. CJK faces for a Rednote version)
    import build_short
    for k, p in spec.get("fonts", {}).items():
        build_short.FONTS[k] = rel(p)
    sid = spec["id"]
    work = ROOT / "work" / sid
    work.mkdir(parents=True, exist_ok=True)
    if "track" in spec and not sheet_only:
        build_track(spec, work)
    out = ROOT / "out" / f"{sid}{'_preview' if preview else ''}.mp4"
    a, b = spec["in"], spec["out"]
    nfr = round((b - a) * FPS)
    dur = nfr / FPS
    theme = spec.get("theme", {})
    plates = plate_list(spec)
    YA, YB, YF = layout(spec)

    if not sheet_only:
        # ---- caption layers: one static layer, plus one per distinct plate tag
        base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(base)
        line = hex_rgba(theme.get("frame", "#ffffff40"))
        for y in (YA, YB):
            d.rectangle([PX - 2, y - 2, PX + PW + 1, y + PH + 1], outline=line, width=2)
        render_block(base, spec["hook"])
        render_block(base, {**spec["footer"], "y": YF})
        tf, ts = theme.get("tag_font", "jetbrains"), theme.get("tag_size", 22)
        acc = theme.get("accent", "#f2c14e")
        tag(base, PX + 14, YB + 14, spec["final_tag"], tf, ts, fg="#ffffff")
        base.save(work / "layer_static.png")
        tags = []
        for p in plates:
            txt = p.get("tag", None if "card" in p else spec["plate_tag"])
            if txt is None:
                continue
            if tags and tags[-1]["text"] == txt and abs(tags[-1]["t1"] - p["t0"]) < 1e-6:
                tags[-1]["t1"] = p["t1"]
            else:
                tags.append({"text": txt, "t0": p["t0"], "t1": p["t1"]})
        layers = []
        for i, tg in enumerate(tags):
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            tag(im, PX + 14, YA + 14, tg["text"], tf, ts, fg=acc)
            pth = work / f"layer_tag{i}.png"
            im.save(pth)
            layers.append((pth, tg["t0"] - a, tg["t1"] - a))

        # ---- inputs
        cmd = [FFMPEG, "-hide_banner", "-y", "-v", "error", "-stats",
               "-ss", f"{a:.3f}", "-t", f"{dur + 0.5:.3f}", "-i", str(rel(spec["final"]))]
        fc, plabels = [], []
        k = 1
        for i, p in enumerate(plates):
            n = frames(p["t0"], p["t1"], a)
            fit = (f"scale={PW}:{PH}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,"
                   f"pad={PW}:{PH}:(ow-iw)/2:(oh-ih)/2:color=#121216,setsar=1")
            if "file" in p:
                rate = p.get("rate", 1.0)
                at = p["at"]
                pre = max(0.0, -at)
                need = (p["t1"] - p["t0"]) * rate + 1.0
                cmd += ["-ss", f"{max(0.0, at):.4f}", "-t", f"{need:.3f}", "-i", str(rel(p["file"]))]
                chain = f"[{k}:v]setpts=(PTS-STARTPTS)/{rate},fps={FPS},{fit}"
                if pre > 0:
                    chain += f",tpad=start_mode=clone:start_duration={pre / rate:.4f}"
                # hold the last frame if the take runs out (the renderer clamps the same way)
                chain += f",tpad=stop_mode=clone:stop_duration={p['t1'] - p['t0'] + 1:.3f}"
            elif "code" in p:
                # the shot's source is code: scroll the listing (rendered to a tall PNG) through the panel
                src = work / f"code{i}.png"
                render_code(rel(p["code"]), p.get("lines"), src, theme)
                cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{n / FPS + 1:.3f}", "-i", str(src)]
                sp = p.get("speed", 40)
                chain = (f"[{k}:v]fps={FPS},crop={PW}:{PH}:0:'min(ih-{PH},t*{sp})',setsar=1")
            else:
                if "still" in p:
                    src = rel(p["still"])
                else:
                    src = work / f"card{i}.png"
                    render_card(p["card"], src, theme)
                cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{n / FPS + 1:.3f}", "-i", str(src)]
                chain = f"[{k}:v]fps={FPS},{fit}"
                if "still" in p and p.get("push"):
                    z = p["push"]   # slow push-in on a still, as a fraction of size
                    chain = (f"[{k}:v]fps={FPS},scale={PW * 2}:{PH * 2}:force_original_aspect_ratio=decrease,"
                             f"pad={PW * 2}:{PH * 2}:(ow-iw)/2:(oh-ih)/2:color=#121216,"
                             f"zoompan=z='1+{z}*on/{max(1, n)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                             f":d=1:s={PW}x{PH}:fps={FPS},setsar=1")
            chain += f",trim=start_frame=0:end_frame={n},setpts=PTS-STARTPTS,format=yuv420p[p{i}]"
            fc.append(chain)
            plabels.append(f"[p{i}]")
            k += 1
        lay0 = k
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur + 1:.3f}", "-i", str(work / "layer_static.png")]
        k += 1
        for pth, _, _ in layers:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur + 1:.3f}", "-i", str(pth)]
            k += 1

        fc.append("".join(plabels) + f"concat=n={len(plabels)}:v=1:a=0[plate]")
        fc.append(f"[0:v]fps={FPS},trim=start_frame=0:end_frame={nfr},setpts=PTS-STARTPTS,split=2[vbg][vfg]")
        dim = theme.get("bg_dim", 0.3)
        fc.append(f"[vbg]scale=-2:240,crop=136:240,boxblur=12:2,scale={W}:{H}:flags=bicubic,"
                  f"colorchannelmixer=rr={dim}:gg={dim}:bb={dim},setsar=1[bg]")
        fc.append(f"[vfg]scale={PW}:{PH}:flags=lanczos,setsar=1[fg]")
        fc.append(f"[bg][plate]overlay=x={PX}:y={YA}:eof_action=pass[c1]")
        fc.append(f"[c1][fg]overlay=x={PX}:y={YB}[c2]")
        fc.append(f"[c2][{lay0}:v]overlay=0:0:shortest=1[l0]")
        last = "l0"
        for i, (_, s0, s1) in enumerate(layers):
            fc.append(f"[{last}][{lay0 + 1 + i}:v]overlay=0:0:shortest=1:"
                      f"enable='between(t,{s0 - 0.001:.3f},{s1 - 0.001:.3f})'[l{i + 1}]")
            last = f"l{i + 1}"
        fc.append(f"[{last}]trim=start_frame=0:end_frame={nfr},format=yuv420p[vout]")
        fi, fo = spec.get("fade_in", 0.05), spec.get("fade_out", 0.4)
        fc.append(f"[0:a]atrim=0:{dur:.4f},asetpts=PTS-STARTPTS,aresample=48000,"
                  f"afade=t=in:st=0:d={fi},afade=t=out:st={dur - fo:.3f}:d={fo}[aout]")
        cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
                "-frames:v", str(nfr), "-r", str(FPS),
                "-c:v", "libx264", "-preset", "veryfast" if preview else "slow",
                "-crf", "23" if preview else "18", "-pix_fmt", "yuv420p", "-profile:v", "high",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", str(out)]
        (work / "ffmpeg_cmd.txt").write_text(" ".join(f"'{c}'" if (" " in c or ";" in c) else c for c in cmd))
        (work / "plates_resolved.json").write_text(json.dumps(plates, indent=1))
        r = subprocess.run(cmd)
        if r.returncode:
            sys.exit(f"ffmpeg failed for {sid}")

    if sync:
        # side-by-side grabs at given Short times, for checking sync by eye
        for t in sync:
            subprocess.run([FFMPEG, "-hide_banner", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(out),
                            "-frames:v", "1", "-vf", "scale=540:960", str(work / f"sync_{t:06.2f}.jpg")], check=True)

    sheet = ROOT / "review" / f"{sid}_sheet.jpg"
    times = [dur * (i + 0.5) / 8 for i in range(8)]
    times[0] = min(0.5, dur / 16)
    tiles = Image.new("RGB", (4 * 270 + 3 * 4, 2 * 480 + 4), "white")
    for n, t in enumerate(times):
        g = work / f"sheet_{n}.png"
        subprocess.run([FFMPEG, "-hide_banner", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(out),
                        "-frames:v", "1", "-vf", "scale=270:480", str(g)], check=True)
        tiles.paste(Image.open(g).convert("RGB"), ((n % 4) * 274, (n // 4) * 484))
    tiles.save(sheet, quality=90)
    print(f"{sid}: {out.relative_to(ROOT)}  ({dur:.2f} s, {nfr} frames)  sheet {sheet.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--sheet-only", action="store_true")
    ap.add_argument("--sync", help="comma-separated Short times for sync grabs")
    o = ap.parse_args()
    for s in o.specs:
        build(s, o.preview, o.sheet_only, [float(x) for x in o.sync.split(",")] if o.sync else None)
