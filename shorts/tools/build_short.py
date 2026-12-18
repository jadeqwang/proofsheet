#!/usr/bin/env python3
"""Build one vertical YouTube Short (1080x1920) from a JSON spec.

    .venv/bin/python tools/build_short.py specs/orbital-airlock.json [--preview] [--sheet-only]

A spec cuts one or more segments out of a finished 16:9 music video, places the
picture in a 9:16 frame and lays caption text over it. See specs/README.md for
every field. Outputs:
    out/<id>.mp4                  the Short (H.264 CRF 18, AAC 256k)
    review/<id>_sheet.jpg         8 frames across the Short, for checking captions and framing
    work/<id>/overlay_*.png       the caption layers, as rendered
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent          # shorts/
SHIPPED = ROOT.parent                                    # (old layout: 1-music-shipped/; now only used for the CJK fallback)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 1080, 1920

# Fonts live in shorts/fonts/ (copied from each film, so a Short's captions match its video).
# Two big CJK faces were NOT copied (NotoSerifSC-VF, MaShanZheng): they point at the old moongazing project and
# fall back to the system Droid Sans Fallback (plain CJK, no calligraphy) when that path is gone. See shorts/README.md.
FD = ROOT / "fonts"
OLD_CJK = SHIPPED / "moongazing/render/fonts"
SYSTEM_CJK = Path("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf")
FONTS = {
    # Orbital Sunrise
    "anton": FD / "Anton_normal_400.ttf",
    "instrument-italic": FD / "InstrumentSerif_italic_400.ttf",
    "instrument": FD / "InstrumentSerif_normal_400.ttf",
    "jetbrains": FD / "JetBrainsMono_normal_400.ttf",
    "jetbrains-bold": FD / "JetBrainsMono_normal_800.ttf",
    "oswald": FD / "Oswald_normal_700.ttf",
    # Rare Earth
    "archivo": FD / "Archivo-VF.ttf",
    "unbounded": FD / "Unbounded-VF.ttf",
    "spacemono": FD / "SpaceMono-Regular.ttf",
    "spacemono-bold": FD / "SpaceMono-Bold.ttf",
    "bigshoulders": FD / "BigShouldersDisplay-VF.ttf",
    "notoserif-display": FD / "NotoSerifDisplay-VF.ttf",
    # Moongazing
    "cormorant": FD / "CormorantGaramond-VF.ttf",
    "cormorant-italic": FD / "CormorantGaramond-Italic-VF.ttf",
    "notoserif-sc": FD / "NotoSerifSC-VF.ttf" if (FD / "NotoSerifSC-VF.ttf").exists() else OLD_CJK / "NotoSerifSC-VF.ttf",
    "mashanzheng": FD / "MaShanZheng-Regular.ttf" if (FD / "MaShanZheng-Regular.ttf").exists() else OLD_CJK / "MaShanZheng-Regular.ttf",
    "plexmono": FD / "IBMPlexMono-Medium.ttf",
    # Rewind
    "imfell": FD / "IMFeENrm28P.ttf",
    "imfell-italic": FD / "IMFeENit28P.ttf",
    "pressstart": FD / "PressStart2P-Regular.ttf",
    "plexmono-bold": FD / "IBMPlexMono-Bold.ttf",
    "reenie": FD / "ReenieBeanie.ttf",
    "overpass": FD / "Overpass-wght.ttf",
}


def font(key, size, weight=None):
    fp = FONTS[key]
    if not Path(fp).exists() and key in ("notoserif-sc", "mashanzheng") and SYSTEM_CJK.exists():
        fp = SYSTEM_CJK   # big CJK face not in the toolkit: plain system CJK
    f = ImageFont.truetype(str(fp), size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def hex_rgba(c, alpha=255):
    c = c.lstrip("#")
    if len(c) == 8:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4, 6))
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def render_block(img, block):
    """Draw one text block: a stack of lines, each with its own font, size and colour.

    block = {"y": top, "align": "center"|"left"|"right", "x": margin or centre,
             "gap": extra px between lines, "shadow": true, "lines": [{"text", "font", "size",
             "color", "weight", "tracking", "space_before"}]}
    """
    draw = ImageDraw.Draw(img)
    align = block.get("align", "center")
    margin = block.get("x", 72)
    y = block["y"]
    shadow = block.get("shadow", True)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for ln in block["lines"]:
        y += ln.get("space_before", 0)
        f = font(ln.get("font", "anton"), ln.get("size", 72), ln.get("weight"))
        text = ln["text"]
        tracking = ln.get("tracking", 0)
        # measure, with optional letter spacing
        if tracking:
            widths = [draw.textlength(ch, font=f) + tracking for ch in text]
            tw = sum(widths) - tracking
        else:
            tw = draw.textlength(text, font=f)
        if align == "center":
            x = (W - tw) / 2 if margin == 72 else margin - tw / 2
        elif align == "left":
            x = margin
        else:
            x = W - margin - tw
        asc, desc = f.getmetrics()
        col = hex_rgba(ln.get("color", "#ffffff"))
        if tracking:
            cx = x
            for ch, wch in zip(text, widths):
                ld.text((cx, y), ch, font=f, fill=col)
                cx += wch
        else:
            ld.text((x, y), text, font=f, fill=col)
        y += int((asc + desc) * ln.get("leading", 1.0)) + block.get("gap", 0)
    if shadow:
        # soft drop shadow so type reads over any picture
        a = layer.split()[3]
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sh.putalpha(a.filter(ImageFilter.GaussianBlur(block.get("shadow_blur", 10))).point(
            lambda v: int(v * block.get("shadow_alpha", 0.85))))
        img.alpha_composite(sh, (0, block.get("shadow_dy", 4)))
    img.alpha_composite(layer)
    return y


def render_overlay(ov, path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for sc in ov.get("scrims", []):
        # vertical gradient scrim: {"y0", "y1", "color", "alpha0", "alpha1"}
        g = Image.new("RGBA", (W, sc["y1"] - sc["y0"]))
        gd = ImageDraw.Draw(g)
        r, gg, b, _ = hex_rgba(sc.get("color", "#000000"))
        n = sc["y1"] - sc["y0"]
        for i in range(n):
            a = sc["alpha0"] + (sc["alpha1"] - sc["alpha0"]) * i / max(1, n - 1)
            gd.line([(0, i), (W, i)], fill=(r, gg, b, int(255 * a)))
        img.alpha_composite(g, (0, sc["y0"]))
    for rect in ov.get("rects", []):
        ImageDraw.Draw(img).rectangle(rect["box"], fill=hex_rgba(rect["color"]))
    for block in ov.get("blocks", []):
        render_block(img, block)
    img.save(path)


def pan_expr(pan, src_w_scaled, out_w):
    """Piecewise-linear crop x from keyframes [[t, centre_frac], ...] (t is Short time)."""
    pts = [(float(t), float(c) * src_w_scaled - out_w / 2) for t, c in pan]
    pts = [(t, max(0.0, min(src_w_scaled - out_w, x))) for t, x in pts]
    if len(pts) == 1:
        return f"{pts[0][1]:.2f}"
    expr = f"{pts[-1][1]:.2f}"
    for (t0, x0), (t1, x1) in reversed(list(zip(pts, pts[1:]))):
        # smoothstep easing between keyframes
        u = f"clip((t-{t0})/({t1 - t0}),0,1)"
        seg = f"({x0:.2f}+({x1 - x0:.2f})*({u})*({u})*(3-2*({u})))"
        expr = f"if(lt(t,{t1}),{seg},{expr})"
    return f"if(lt(t,{pts[0][0]}),{pts[0][1]:.2f},{expr})"


def build(spec_path, preview=False, sheet_only=False):
    spec = json.loads(Path(spec_path).read_text())
    sid = spec["id"]
    work = ROOT / "work" / sid
    work.mkdir(parents=True, exist_ok=True)
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "review").mkdir(exist_ok=True)
    out = ROOT / "out" / f"{sid}{'_preview' if preview else ''}.mp4"

    src = spec["source"]
    src = Path(src) if Path(src).is_absolute() else (ROOT / src).resolve()
    src_w, src_h = spec.get("source_size", [1920, 1080])
    fps = spec.get("fps", 24)
    segs = spec["segments"]
    # each segment is a whole number of frames, and its audio is cut to the same length, so a joint
    # can't leave a frame of picture over padded silence
    nframes = [round((s["out"] - s["in"]) * fps) for s in segs]
    dur = sum(nframes) / fps

    if not sheet_only:
        cmd = [FFMPEG, "-hide_banner", "-y", "-v", "error", "-stats"]
        for s, nf in zip(segs, nframes):
            # read a little past the out point; the filter graph trims to exactly nf frames
            cmd += ["-ss", f"{s['in']:.3f}", "-t", f"{nf / fps + 0.1:.3f}", "-i", str(src)]
        overlays = spec.get("overlays", [])
        ov_paths = []
        for i, ov in enumerate(overlays):
            p = work / f"overlay_{i}.png"
            render_overlay(ov, p)
            ov_paths.append(p)
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", str(p)]

        fc = []
        n = len(segs)
        for i, s in enumerate(segs):
            d = nframes[i] / fps
            fi = s.get("fade_in", spec.get("fade_in", 0.08) if i == 0 else 0.02)
            fo = s.get("fade_out", spec.get("fade_out", 0.5) if i == n - 1 else 0.02)
            fc.append(f"[{i}:v]fps={fps},setpts=PTS-STARTPTS,trim=end_frame={nframes[i]},"
                      f"setpts=PTS-STARTPTS,format=yuv420p[v{i}]")
            fc.append(f"[{i}:a]aresample=48000,asetpts=PTS-STARTPTS,atrim=end={d:.6f},asetpts=PTS-STARTPTS,"
                      f"apad=whole_dur={d:.6f},volume={s.get('gain_db', 0)}dB,"
                      f"afade=t=in:st=0:d={fi},afade=t=out:st={max(0, d - fo):.3f}:d={fo}[a{i}]")
        if n > 1:
            fc.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac0]")
        else:
            fc.append("[v0]null[vc]")
            fc.append("[a0]anull[ac0]")
        bed = spec.get("audio_bed")
        if bed:
            # music under the cut: {"in", "at" (Short time it starts), "dur", "gain_db", "fade_in", "fade_out", "source"?}
            k = n + len(overlays)
            at = bed.get("at", 0)
            bd = bed.get("dur", dur - at)
            bsrc = bed.get("source")
            bsrc = src if not bsrc else (Path(bsrc) if Path(bsrc).is_absolute() else (ROOT / bsrc).resolve())
            cmd += ["-ss", f"{bed['in']:.3f}", "-t", f"{bd:.3f}", "-i", str(bsrc)]
            fc.append(f"[{k}:a]aresample=48000,asetpts=PTS-STARTPTS,volume={bed.get('gain_db', 0)}dB,"
                      f"afade=t=in:st=0:d={bed.get('fade_in', 0.3)},"
                      f"afade=t=out:st={max(0, bd - bed.get('fade_out', 0.8)):.3f}:d={bed.get('fade_out', 0.8)},"
                      f"adelay={int(at * 1000)}:all=1[bed]")
            fc.append("[ac0][bed]amix=inputs=2:normalize=0:duration=first[ac]")
        else:
            fc.append("[ac0]anull[ac]")

        lay = spec.get("layout", {})
        mode = lay.get("mode", "stack")
        fg_h = lay.get("fg_h", 608 if mode == "stack" else H)
        fg_w_scaled = round(src_w * fg_h / src_h / 2) * 2
        out_w = min(W, fg_w_scaled)
        y = lay.get("y", (H - fg_h) // 2 if mode == "fill" else 660)
        pan = lay.get("pan", [[0, 0.5]])
        xexpr = pan_expr(pan, fg_w_scaled, out_w)
        fc.append("[vc]split=2[vbg][vfg]")
        bg = lay.get("bg", "blur")
        if bg == "blur":
            fc.append(f"[vbg]scale=-2:240,crop=136:240,boxblur=12:2,scale={W}:{H}:flags=bicubic,"
                      f"colorchannelmixer=rr={lay.get('bg_dim', 0.4)}:gg={lay.get('bg_dim', 0.4)}:"
                      f"bb={lay.get('bg_dim', 0.4)},setsar=1[bg]")
        else:
            fc.append(f"[vbg]scale={W}:{H},drawbox=x=0:y=0:w={W}:h={H}:color={bg}:t=fill,setsar=1[bg]")
        fc.append(f"[vfg]scale={fg_w_scaled}:{fg_h}:flags=lanczos,"
                  f"crop={out_w}:{fg_h}:'{xexpr}':0,setsar=1[fg]")
        fc.append(f"[bg][fg]overlay=x={(W - out_w) // 2}:y={y}:shortest=1[l0]")
        last = "l0"
        for i, ov in enumerate(overlays):
            k = n + i
            en = ""
            if "t0" in ov or "t1" in ov:
                en = f":enable='between(t,{ov.get('t0', 0)},{ov.get('t1', dur + 1)})'"
            fc.append(f"[{last}][{k}:v]overlay=0:0:shortest=1{en}[l{i + 1}]")
            last = f"l{i + 1}"
        fc.append(f"[{last}]format=yuv420p[vout]")

        cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[ac]",
                "-t", f"{dur:.3f}", "-r", str(fps),
                "-c:v", "libx264", "-preset", "veryfast" if preview else "slow",
                "-crf", "23" if preview else "18", "-pix_fmt", "yuv420p",
                "-profile:v", "high", "-colorspace", "bt709", "-color_primaries", "bt709",
                "-color_trc", "bt709", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
                "-movflags", "+faststart", str(out)]
        (work / "ffmpeg_cmd.txt").write_text(" ".join(f"'{c}'" if " " in c or ";" in c else c for c in cmd))
        r = subprocess.run(cmd)
        if r.returncode:
            sys.exit(f"ffmpeg failed for {sid}")

    # review sheet: 8 frames, 4x2, at 270x480
    sheet = ROOT / "review" / f"{sid}_sheet.jpg"
    times = [dur * (i + 0.5) / 8 for i in range(8)]
    times[0] = min(0.5, dur / 16)
    # one frame per sample: select by frame number (a time window can catch two frames)
    sel = "+".join(f"eq(n,{round(t * fps)})" for t in times)
    subprocess.run([FFMPEG, "-hide_banner", "-y", "-v", "error", "-i", str(out),
                    "-vf", f"select='{sel}',scale=270:480,tile=4x2:padding=4:color=white",
                    "-frames:v", "1", "-fps_mode", "vfr", str(sheet)], check=True)
    print(f"{sid}: {out.relative_to(ROOT)}  ({dur:.2f} s)  sheet {sheet.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--preview", action="store_true", help="fast low-quality encode")
    ap.add_argument("--sheet-only", action="store_true", help="only redo the review sheet")
    a = ap.parse_args()
    for s in a.specs:
        build(s, a.preview, a.sheet_only)
