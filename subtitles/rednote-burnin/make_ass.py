#!/usr/bin/env python3
"""Rewind: burned-in Simplified Chinese for Rednote. Writes the .ass here; --render also encodes the MP4.

Base: subtitles/rewind.zh-Hans.srt (read only). The SRT's 【】 on-screen-text markers are removed for burn-in;
book titles get 《》.
"""
import os
SOURCE_ARTIST = os.environ.get("SOURCE_ARTIST", "ARTIST")   # the artist's name as written in the source SRT
ARTIST_NAME = os.environ.get("ARTIST", SOURCE_ARTIST)       # the name to print (cue 2 uses it in lower case, like the title card)

SLUG = "rewind"
SOURCE = "deliverables/rewind_v10b_master_1080p_sfx.mp4"
SRT = "subtitles/rewind.zh-Hans.srt"
VF_PRE = ""
COLOR = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
CRF, PRESET = 17, "medium"
SIZE, OUTLINE, SHADOW, WHITE_OUTLINE = 70, 4, 1.5, "&H28000000"     # 48 px em; heavier edge: engraved hatching behind the text
BLUR = 2.5                     # softens the edge into a halo
DEFAULT_Y, LOW_Y = 1036, 1058  # \pos bottom of the text block

DROP = {
    1:  "HUD counter [ITERATION 4,095], decoration, value differs from the running counter on screen",
    20: "[GHOSTS] is a small HUD counter label",
    47: "[Room · Guest] is the tiny ledger column heading",
}
CUES = {
    7:  dict(x=1480),                                        # right of the JADE dialogue box
    8:  dict(y=935),                                         # above the burned With no warning in the bottom bar
    9:  dict(text="……时间停止\n暂停：继续 · 倒带 · 退出"),
    12: dict(y=LOW_Y),                                       # under And now I'm back
    15: dict(text="一道影子追着我，像在赛跑\n提示：TVA 特工追踪不到的，就跟不上"),
    16: dict(y=LOW_Y, text="我之字形穿过那片草地 · 希尔伯特旅馆"),   # under I ZIGZAG, one line
    17: dict(y=LOW_Y),                                       # under they chase me
    18: dict(y=LOW_Y),                                       # under With no warning
    19: dict(y=LOW_Y, text="……时间停止  继续？按 ◀◀"),         # under ...and time stops, one line
    21: dict(x=1440),                                        # right of the large Rewind.
    22: dict(text="倒带。\n巴拿赫—塔斯基"),
    23: dict(style="Ink", text="《非线性动力学与混沌》\n《宇宙的琴弦》"),
    24: dict(text="希尔伯特旅馆"),
    25: dict(x=1230, y=905, text="TVA 警报：检测到异常。"),      # inside the alert box, right of its text
    26: dict(segs=[dict(), dict(at=141.0, style="Ink")], text="追踪：已锁定"),
    28: dict(style="Ink"),
    29: dict(y=LOW_Y),                                       # under a shadow chasing me
    36: dict(x=500, text="TVA 报告 · 检测到异常\n案件 4,098"),  # left of the report panel
    37: dict(x=500, text="对象：████ 查无此人\n残留物：无法追踪"),
    38: dict(x=500, text="时间线现为正史"),
    39: dict(x=1640, text="论文答辩，上午 9:00"),               # right of Dissertation defense
    42: dict(x=1130, y=965),                                 # right of the credit block, above ITERATION
    43: dict(x=1130, y=965),
    45: dict(x=1130),
    46: dict(text="希尔伯特旅馆"),
    48: dict(x=1420, text="前台：我们当然有位置给您。"),         # right of the FRONT DESK box
}
EXTRA = []

# ---------------------------------------------------------------- engine (same in all four rednote/ scripts)
import argparse, os, re, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FONT = "Noto Sans CJK SC Medium"        # OFL. Pass its folder with --fontsdir (not installed system-wide).
FONT_URL = "https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/SimplifiedChinese/NotoSansCJKsc-Medium.otf"
FONTSDIR = os.environ.get("REDNOTE_FONTSDIR", str(Path.home() / ".cache" / "fonts" / "noto-cjk"))

def ts(t):
    cs = int(round(t * 100))
    return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"

def parse_srt(path):
    def sec(s):
        h, m, x = s.strip().split(":")
        return int(h) * 3600 + int(m) * 60 + float(x.replace(",", "."))
    out = {}
    for block in Path(path).read_text(encoding="utf-8-sig").strip().split("\n\n"):
        ls = block.split("\n")
        a, b = ls[1].split(" --> ")
        out[int(ls[0])] = (sec(a), sec(b), "\n".join(re.sub(r"<[^>]+>", "", x) for x in ls[2:]))
    return out

def event(t0, t1, text, x=960, y=None, top=False, style="White", size=None, fade=(60, 60), layer=0):
    y = DEFAULT_Y if y is None else y
    tag = "{\\an8" if top else "{\\an2"
    tag += f"\\pos({x},{y})"
    if style == "White": tag += f"\\blur{BLUR}"
    if size: tag += f"\\fs{size}"
    if fade != (0, 0): tag += f"\\fad({fade[0]},{fade[1]})"
    tag += "}"
    return (t0, f"Dialogue: {layer},{ts(t0)},{ts(t1)},{style},,0,0,0,,{tag}{text.replace(chr(10), chr(92) + 'N')}")

def build():
    cues = parse_srt(ROOT / SRT)
    ev, log = [], []
    for n, (a, b, text) in sorted(cues.items()):
        if n in DROP:
            log.append(f"cue {n} dropped: {DROP[n]}")
            continue
        o = dict(CUES.get(n, {}))
        text = o.pop("text", text)
        text = text.replace(SOURCE_ARTIST, ARTIST_NAME).replace(SOURCE_ARTIST.lower(), ARTIST_NAME.lower())
        segs = o.pop("segs", None)
        if segs:                       # the same line continues across a cut, restyled from the given time on
            edges = [a] + [s["at"] for s in segs[1:]] + [b]
            for i, s in enumerate(segs):
                s = {k: v for k, v in s.items() if k != "at"}
                ev.append(event(edges[i], edges[i + 1], text, fade=(60 if i == 0 else 0, 60 if i == len(segs) - 1 else 0), **{**o, **s}))
        else:
            ev.append(event(a, b, text, **o))
    for t0, t1, text, *rest in EXTRA:
        ev.append(event(t0, t1, text.replace(SOURCE_ARTIST, ARTIST_NAME), **(rest[0] if rest else {})))
    ev.sort()
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: White,{FONT},{SIZE},&H00FFFFFF,&H00FFFFFF,{WHITE_OUTLINE},&H80000000,0,0,0,0,100,100,1,0,1,{OUTLINE},{SHADOW},2,40,40,44,1
Style: Ink,{FONT},{SIZE},&H00181818,&H00181818,&H30F4F2EE,&H00000000,0,0,0,0,100,100,1,0,1,2,0,2,40,40,44,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    return head + "\n".join(e for _, e in ev) + "\n", log

def render(ass, fontsdir, out, extra_t=None, crf=CRF, preset=PRESET):
    vf = (VF_PRE + "," if VF_PRE else "") + f"ass={ass}:fontsdir={fontsdir}"
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "info", "-y"]
    if extra_t: cmd += ["-ss", str(extra_t[0]), "-copyts"]
    cmd += ["-i", str(ROOT / SOURCE)]
    if extra_t: cmd += ["-t", str(extra_t[1]), "-vf", vf + ",setpts=PTS-STARTPTS", "-af", "asetpts=PTS-STARTPTS", "-c:a", "aac", "-b:a", "192k"]
    else: cmd += ["-map", "0:v:0", "-map", "0:a:0", "-vf", vf, "-fps_mode", "passthrough", "-c:a", "copy"]
    cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"] + COLOR
    cmd += ["-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render", action="store_true", help="also render the full MP4")
    p.add_argument("--crf", type=int, default=CRF, help="x264 CRF for --render")
    p.add_argument("--out", default=f"{SLUG}_rednote_zh-Hans_1080p.mp4", help="--render output name in this folder")
    p.add_argument("--test", nargs=2, type=float, metavar=("START", "DUR"), help="render a test clip to the path in REDNOTE_TEST_OUT")
    p.add_argument("--fontsdir", default=FONTSDIR, help="folder holding NotoSansCJKsc-Medium.otf; download: " + FONT_URL)
    a = p.parse_args()
    ass, log = build()
    (HERE / f"{SLUG}_zh-Hans.ass").write_text(ass, encoding="utf-8")
    print("\n".join(log))
    print("wrote", HERE / f"{SLUG}_zh-Hans.ass")
    if a.test:
        render(HERE / f"{SLUG}_zh-Hans.ass", a.fontsdir, os.environ["REDNOTE_TEST_OUT"], extra_t=a.test)
    if a.render:
        render(HERE / f"{SLUG}_zh-Hans.ass", a.fontsdir, HERE / a.out, crf=a.crf)
