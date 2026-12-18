#!/usr/bin/env python3
"""Karaoke version of the film: word-timed lyrics over the 1080p final, muxed with the karaoke audio.

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python
    $PY tools/karaoke/make_karaoke_film.py ass       # tools/karaoke/Proof_karaoke_v6.ass (+ placement report)
    $PY tools/karaoke/make_karaoke_film.py video     # work/karaoke_v3/Proof_karaoke_video.mp4 (film + lyrics, no audio)
    $PY tools/karaoke/make_karaoke_film.py mux       # media/final/Proof_karaoke_1080p.mp4
    $PY tools/karaoke/make_karaoke_film.py stills T1 T2 ...   # check frames -> work/karaoke_v3/stills/
    $PY tools/karaoke/make_karaoke_film.py all       # ass + video + mux
    (tools/karaoke/build_karaoke_film.sh runs the whole chain, lyrics and occupancy included)

Inputs: tools/karaoke/lyrics_v6_timed.json (build_lyrics_v6.py), work/karaoke_v3/occupancy.json (film_occupancy.py),
        media/final/Proof_1080p.mp4 (song from t = 0, so song time = film time),
        audio track 1 inputs/karaoke/Proof_karaoke_v1.wav (karaoke mix, same timing as the v6 song),
        audio track 2 inputs/lyric_edit_bridge/Proof_bridge_edit_v8.wav (the full song; v6 until 2026-12-07).
Look: EB Garamond (the film's lettering face), cream text with a dark ink outline over a soft dark scrim; the sung part
fills left to right in warm gold with each word's timing (ASS \\kf). Lines show up to 4 s ahead on two alternating rows.
Listen lines (lead kept in the karaoke track; the whispered intro): italic, dimmed, with a small "listen" tag, and
they fill in a pale tone only. Rows sit in the lower third unless faces or the film's own lettering are there, in which
case the block of lines moves to the top band.
"""
import json, os, subprocess, sys

from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PY_NOTE = sys.executable
LYR = os.path.join(HERE, "lyrics_v6_timed.json")
if not os.path.exists(LYR):   # fresh clone: the committed made-up example
    LYR = os.path.join(HERE, "lyrics_v6_timed.example.json")
OCC = os.path.join(ROOT, "work", "karaoke_v3", "occupancy.json")
FILM = os.path.join(ROOT, "media", "final", "Proof_1080p.mp4")
ASS = os.path.join(HERE, "Proof_karaoke_v6.ass")
PLACE = os.path.join(HERE, "Proof_karaoke_v6_placement.txt")
VID = os.path.join(ROOT, "work", "karaoke_v3", "Proof_karaoke_video.mp4")
OUT = os.path.join(ROOT, "media", "final", "Proof_karaoke_1080p.mp4")
KARAOKE_WAV = os.path.join(ROOT, "inputs", "karaoke", "Proof_karaoke_v1_withbacking.wav")   # Jade AN: backing vocals kept in the choruses
SHOWN = os.path.join(HERE, "shown_lines.json")      # which lines to draw (tools/karaoke/decide_shown.py); missing -> all
# song v8 (Jade 2026-12-07, "v8 is good") was: SONG_WAV = os.path.join(ROOT, "inputs", "lyric_edit_bridge", "Proof_bridge_edit_v6.wav")
SONG_WAV = os.path.join(ROOT, "inputs", "lyric_edit_bridge", "Proof_bridge_edit_v8.wav")
FONTS = os.path.join(HERE, "fonts")
FONT = "EB Garamond Karaoke"
TTF = {False: os.path.join(FONTS, "EBGaramondKaraoke-Medium.ttf"), True: os.path.join(FONTS, "EBGaramondKaraoke-MediumItalic.ttf")}
W, H = 1920, 1080

FS = 70                          # lyric size (px)
MAXW = 1600                      # widest lyric line (px); longer lines are scaled down
ROWS = {"bottom": (926, 1012), "top": (88, 174)}   # r2b: 86 px apart so the two rows' boxes never overlap
WIN_K = 1000 / 1437
BAND = {"bottom": (868, 1068), "top": (30, 232)}     # scrim / placement test rectangles (y0, y1)
LEAD_IN, HOLD, GAP_RESET, GAP_DOTS = 4.0, 1.4, 3.0, 5.0
BEAT = 60 / 99.4
SWEEP_MAX, SWEEP_PER_CHAR = 0.30, 0.07       # fill sweep length: at most 0.30 s + 0.07 s per letter

CREAM, GOLD, INK = "#FBF3E2", "#F6B941", "#20160E"
BOX, BOX_A, BOXPAD, SCRIM = "#140E09", 0x2C, 30, False
BOX_UP, BOX_DN, TAGW, DOTSW = 0.52, 0.54, 110, 100     # box above / below the row centre (x size); room for the listen tag, the dots   # r2 (Jade AN): a real dark box behind each line (81 % opaque), no soft scrim
DIM, DIM_SUNG = "#C3CAD6", "#EEF2F7"     # listen: cool pale, fills to near-white


def col(hexrgb, a=0):
    r, g, b = int(hexrgb[1:3], 16), int(hexrgb[3:5], 16), int(hexrgb[5:7], 16)
    return "&H%02X%02X%02X%02X" % (a, b, g, r)


def c_(hexrgb):          # colour for inline override tags (\1c etc.)
    r, g, b = int(hexrgb[1:3], 16), int(hexrgb[3:5], 16), int(hexrgb[5:7], 16)
    return "&H%02X%02X%02X&" % (b, g, r)


def ts(s):
    s = max(0.0, s)
    cs = int(round(s * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def esc(s):
    return s.replace("{", "(").replace("}", ")").replace("\\", "").replace("'", "’")


_fonts = {}


def text_w(text, italic=False, size=FS):
    k = (italic, size)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(TTF[italic], size)
    # libass sizes a font so that its OS/2 winAscent + winDescent (1047 + 390 units) equals the style size, so glyphs
    # render at 1000/1437 of PIL's size (r2b: measured; before, widths were ~40 % too wide)
    return (_fonts[k].getlength(text) * WIN_K + 0.6 * max(0, len(text) - 1))   # style spacing 0.6


# ------------------------------------------------------------------------------------------------ placement ------
_BAKED_F = next((f for f in (os.path.join(HERE, "baked_lettering.json"), os.path.join(HERE, "baked_lettering.example.json"))
                 if os.path.exists(f)), None)
BAKED = json.load(open(_BAKED_F))["boxes"] if _BAKED_F else []


def load_occ():
    if not os.path.exists(OCC):
        sys.exit("missing %s: run tools/karaoke/film_occupancy.py" % OCC)
    return json.load(open(OCC))


def band_cost(occ, t0, t1, where, half_w, xc=W / 2):
    """Mean over samples in [t0, t1] of: face area inside the band rectangle (fraction of face, x3) + share of the
    rectangle's cells holding the film's own lettering (x12) + 1.5 if any lettering touches the lyric's box."""
    y0, y1 = BAND[where]
    x0, x1 = max(0, xc - half_w - 120), min(W, xc + half_w + 120)
    cell = occ["cell"]
    cx0, cx1, cy0, cy1 = int(x0 // cell), int(x1 // cell) + 1, int(y0 // cell), int(y1 // cell) + 1
    fs, ns, tot = 0.0, 0, 0.0
    face_hits = text_hits = 0
    for s in occ["samples"]:
        if not (t0 <= s["t"] <= t1):
            continue
        ns += 1
        fc = 0.0
        for fx, fy, fw, fh, _ in s["faces"]:
            ix = max(0, min(x1, fx + fw) - max(x0, fx)); iy = max(0, min(y1, fy + fh) - max(y0, fy))
            fc = max(fc, ix * iy / max(1, fw * fh))
        tc = 0.0
        if s["text"]:
            rows = s["text"][cy0:cy1]
            cells = sum(r[cx0:cx1].count("1") for r in rows)
            tc = cells / max(1, (cy1 - cy0) * (cx1 - cx0))
        # any lettering touching the lyric's own box (40 px margin) counts in full: a single crossed word is a collision
        # r2b: never cover the film's own lettering: a box (both rows of the band, + 10 px) touching any lettering cell
        # or any lettering baked into a clip (tools/karaoke/baked_lettering.json) is ruled out (+100)
        hit = 0.0
        by0, by1 = ROWS[where][0] - BOX_UP * FS - 10, ROWS[where][1] + BOX_DN * FS + 10
        bx0, bx1 = xc - half_w, xc + half_w
        if s["text"]:
            ix0, ix1 = int(max(0, bx0) // cell), int(min(W - 1, bx1) // cell) + 1
            hit = 1.0 if any(r[ix0:ix1].count("1") for r in s["text"][int(by0 // cell):int(by1 // cell) + 1]) else 0.0
        for bk in BAKED:
            x0b, y0b, x1b, y1b = bk["box"]
            if bk["t0"] <= s["t"] <= bk["t1"] and x0b < bx1 and x1b > bx0 and y0b < by1 and y1b > by0:
                hit = 1.0
        face_hits += fc > 0.15
        text_hits += hit > 0
        tot += 3 * fc + 12 * tc + 100 * hit
    return (tot / ns if ns else 0.0), face_hits, text_hits, ns


# ------------------------------------------------------------------------------------------------------ ASS ------
def build_ass(d, occ):
    lines = [l for l in d["lines"] if l["words"]]
    if os.path.exists(SHOWN):          # Jade AN: only the lines whose words are not already on screen
        keep = {round(x["start"], 2) for x in json.load(open(SHOWN))["lines"] if x["show"]}
        drop = {round(x["start"], 2): set(x.get("drop", [])) for x in json.load(open(SHOWN))["lines"] if x["show"]}
        lines = [l for l in lines if round(l["start"], 2) in keep]
        # r2b (Jade: "only display the words that aren't already present"): leave out the words lettered on screen
        for n, l in enumerate(lines):
            dr = drop.get(round(l["start"], 2))
            if dr:
                ws = [w for w in l["words"] if w["w"] not in dr]
                lines[n] = dict(l, words=ws, text=" ".join(w["w"] for w in ws), end=ws[-1]["e"])
    lines.sort(key=lambda l: l["start"])
    hdr = f"""[Script Info]
; Proof - karaoke lyrics over media/final/Proof_1080p.mp4 (song time = film time). Built by tools/karaoke/make_karaoke_film.py
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyric,{FONT},{FS},{col(GOLD)},{col(CREAM)},{col(INK, 0x20)},&HFF000000,0,0,0,0,100,100,0.6,0,1,2.2,0,5,0,0,0,1
Style: Listen,{FONT},{FS - 4},{col(DIM_SUNG)},{col(DIM)},{col(INK, 0x20)},&HFF000000,0,1,0,0,100,100,0.6,0,1,2.0,0,5,0,0,0,1
Style: Tag,{FONT},40,{col(DIM)},{col(DIM)},{col(INK, 0x20)},&HFF000000,0,1,0,0,100,100,2,0,1,1.6,0,6,0,0,0,1
Style: Dots,{FONT},44,{col(GOLD)},{col(GOLD)},{col(INK, 0x20)},&HFF000000,0,0,0,0,100,100,0,0,1,1.6,0,6,0,0,0,1
Style: Scrim,{FONT},20,&H00000000,&H00000000,&HFF000000,&HFF000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []

    def add(t0, t1, style, text, layer=2):
        if t1 > t0 + 0.02:
            ev.append(f"Dialogue: {layer},{ts(t0)},{ts(t1)},{style},,0,0,0,,{text}")

    # size of each line
    sizes, widths = [], []
    for l in lines:
        style_it = l["listen"]
        fs0 = FS - 4 if style_it else FS
        txt = " ".join(w["w"] for w in l["words"])
        wpx = text_w(txt, style_it, fs0)
        fs = fs0 if wpx <= MAXW else int(fs0 * MAXW / wpx)
        sizes.append(fs)
        widths.append(min(wpx, MAXW) + (TAGW if l["listen"] else 0))      # + the "listen" tag on the left

    def timing(resets, floor):
        """rows alternate, restarting on the upper row after a pause or a band switch (resets); a line shows up to
        LEAD_IN early, once the previous line of its row has gone and never before floor[i]."""
        rows, r = [], 1
        for i, l in enumerate(lines):
            r = 0 if i in resets else 1 - r
            rows.append(r)
        appear = []
        for i, l in enumerate(lines):
            a = max(l["start"] - LEAD_IN, floor[i])
            for j in range(i - 1, -1, -1):
                if rows[j] == rows[i] and j >= max([k for k in resets if k <= i] or [0]):
                    a = max(a, lines[j]["end"] + 0.12)
                    break
            if i and rows[i] == 1 and rows[i - 1] == 0:
                a = max(a, appear[i - 1])
            appear.append(min(a, l["start"] - 0.4))
        gone = []
        for i, l in enumerate(lines):
            g = l["end"] + HOLD
            nxt = next((k for k in sorted(resets) if k > i), None)
            for j in range(i + 1, len(lines)):
                if nxt is not None and j >= nxt:          # the next run takes over: leave when it shows up
                    if floor[nxt] > 0:
                        g = min(g, appear[nxt] - 0.02)
                    break
                if rows[j] == rows[i]:
                    g = min(g, appear[j] - 0.05)
                    break
            gone.append(max(g, l["end"] + 0.1))
        return rows, appear, gone

    gap_resets = {i for i, l in enumerate(lines) if i == 0 or l["start"] - lines[i - 1]["end"] >= GAP_RESET}
    rows, appear, gone = timing(gap_resets, [0.0] * len(lines))

    # placement per line: cost of each band (and a sideways nudge of the line) over the line's time on screen, then the
    # cheapest sequence of bands with a penalty for every switch (dynamic programming), so the lyrics only jump when
    # the film needs it. At a switch in a breath of >= MIN_SWITCH_GAP s the old band
    # clears as the new one fills; a tighter switch costs more and lets the next line show early in the other band.
    report = ["# line placement: cost = mean(3 x face share in band + 12 x lettering cell share + 100 x box touching film or baked lettering); face/text = samples hit / samples",
              "# appear  gone    where  x-off  bottom(cost face text /n)   top(cost face text /n)   line"]
    SWITCH, SWITCH_TIGHT, TOP_BIAS, NUDGE, MIN_SWITCH_GAP = 0.6, 1.2, 0.04, 0.2, 0.9
    C = []
    for i in range(len(lines)):
        dots = (lines[i]["start"] - (lines[i - 1]["end"] if i else 0)) >= GAP_DOTS and not lines[i]["listen"]
        hw = widths[i] / 2 + BOXPAD + (DOTSW / 2 if dots else 0) + 10      # the box's half width + 10 px
        ci = {}
        for w in ("bottom", "top"):
            opts = []
            for off in (0, -140, 140, -280, 280, -380, 380, -500, 500, -620, 620):
                if 960 + off - hw < 40 or 960 + off + hw > W - 40:
                    continue
                c = band_cost(occ, appear[i], gone[i], w, hw, 960 + off - (DOTSW / 2 if dots else 0))
                opts.append((c[0] + NUDGE * abs(off) / 280, off, c))
            ci[w] = min(opts, key=lambda o: o[0])
        C.append(ci)
    best = {w: (C[0][w][0] + (TOP_BIAS if w == "top" else 0), [w]) for w in ("bottom", "top")}
    for i in range(1, len(lines)):
        gap = lines[i]["start"] - lines[i - 1]["end"]
        can = gap >= MIN_SWITCH_GAP
        sw = 0.0 if appear[i] >= gone[i - 1] + 0.5 else (SWITCH if can else SWITCH_TIGHT)   # nothing on screen between: free
        nb = {}
        for w in ("bottom", "top"):
            c0 = C[i][w][0] + (TOP_BIAS if w == "top" else 0)
            nb[w] = min(((best[p][0] + c0 + (0 if p == w else sw)), best[p][1] + [w])
                        for p in ("bottom", "top"))
        best = nb
    seq = min(best.values())[1]
    switches = {i for i in range(1, len(lines)) if seq[i] != seq[i - 1]}
    floor = [0.0] * len(lines)
    for i in sorted(switches):
        if lines[i]["start"] - lines[i - 1]["end"] < MIN_SWITCH_GAP:
            continue          # tight switch: the next line shows up early in the other band while this one finishes
        for j in range(i, len(lines)):
            if j > i and (j in switches or j in gap_resets):
                break
            floor[j] = lines[i - 1]["end"] + 0.1
    rows, appear, gone = timing(gap_resets | switches, floor)
    where_of = dict(enumerate(seq))
    xoff = [C[i][seq[i]][1] for i in range(len(lines))]
    for i, l in enumerate(lines):
        cb, ct = C[i]["bottom"][2], C[i]["top"][2]
        report.append("%7.2f %7.2f  %-6s %+4d  %.3f %3d %3d /%-3d    %.3f %3d %3d /%-3d   %s" % (
            appear[i], gone[i], seq[i], xoff[i], cb[0], cb[1], cb[2], cb[3], ct[0], ct[1], ct[2], ct[3], l["text"]))
    # soft scrim behind each run of lines in the same band
    i = 0
    while i < len(lines):
        j = i
        while j + 1 < len(lines) and seq[j + 1] == seq[i] and appear[j + 1] <= max(gone[i:j + 1]) + 1.0:
            j += 1
        t0, t1 = appear[i], max(gone[i:j + 1])
        y0, y1 = BAND[seq[i]]
        x0 = max(0, int(min(960 + xoff[k] - widths[k] / 2 for k in range(i, j + 1)) - 150))
        x1 = min(W, int(max(960 + xoff[k] + widths[k] / 2 for k in range(i, j + 1)) + 150))
        if SCRIM:
          add(t0 - 0.2, t1 + 0.1, "Scrim",
            r"{\pos(0,0)\an7\1c&H0E0A06&\1a&H80&\blur44\fad(500,600)\p1}m %d %d l %d %d l %d %d l %d %d{\p0}" % (
                x0, y0 + 34, x1, y0 + 34, x1, y1 - 30, x0, y1 - 30), layer=0)
        i = j + 1

    for i, l in enumerate(lines):
        where = where_of[i]
        y = ROWS[where][rows[i]]
        a, g = appear[i], gone[i]
        style = "Listen" if l["listen"] else "Lyric"
        # all karaoke times in whole centiseconds from the event start as written (ts() rounds to cs), so the
        # highlight of every word lands on its onset to the centisecond, with no rounding drift along a line
        a = round(a, 2)
        parts, cur = [], round(a * 100)
        ws = l["words"]
        for k, w in enumerate(ws):
            S, E = round(w["s"] * 100), round(w["e"] * 100)
            if S > cur:
                parts.append(r"{\k%d}" % (S - cur))
                cur = S
            E = max(E, cur + 5)
            sep = " " if k < len(ws) - 1 else ""
            tag = ""
            if style == "Lyric" and w.get("listen"):          # kept-lead words inside a sung line
                tag = r"\i1\1c%s\2c%s" % (c_(DIM_SUNG), c_(DIM))
            elif style == "Lyric" and k and ws[k - 1].get("listen"):
                tag = r"\i0\1c%s\2c%s" % (c_(GOLD), c_(CREAM))
            # the fill sweeps over the word's first syllable-ish stretch, then the word stays lit through a held note,
            # so every onset reads crisply (a 3 s held "Inside?" would otherwise fill too slowly to see it start)
            SW = min(E, cur + round(100 * (SWEEP_MAX + SWEEP_PER_CHAR * len(w["w"]))))
            parts.append(r"{\kf%d%s}%s%s" % (SW - cur, tag, esc(w["w"]), sep))
            if E > SW:
                parts.append(r"{\k%d}" % (E - SW))
            cur = E
        fs_tag = r"\fs%d" % sizes[i] if sizes[i] != (FS - 4 if style == "Listen" else FS) else ""
        t_on = max(0, (l["start"] - a - 0.35)) * 1000      # upcoming lines a little transparent, full at the cue
        pre = r"{\pos(%d,%d)%s\blur0.5\fad(220,300)\alpha&H40&\t(%d,%d,\alpha&H00&)}" % (960 + xoff[i] + (TAGW / 2 if l["listen"] else 0), y, fs_tag, t_on, t_on + 300)
        add(a, g, style, pre + "".join(parts))
        left = 960 + xoff[i] - widths[i] / 2 + (TAGW if l["listen"] else 0)   # left edge of the lyric itself
        if not SCRIM:      # r2: one solid dark box behind the line (and its tag / count-in dots), same look all film
            prev_end = lines[i - 1]["end"] if i else 0
            dots = l["start"] - prev_end >= GAP_DOTS and not l["listen"]
            bx0 = int(960 + xoff[i] - widths[i] / 2 - BOXPAD - (DOTSW if dots else 0))
            bx1 = int(960 + xoff[i] + widths[i] / 2 + BOXPAD)
            by0, by1 = int(y - BOX_UP * sizes[i]), int(y + BOX_DN * sizes[i])
            add(a, g, "Scrim", r"{\pos(0,0)\an7\1c%s\1a&H%02X&\blur1.2\fad(220,300)\p1}m %d %d l %d %d l %d %d l %d %d{\p0}" % (
                c_(BOX), BOX_A, bx0, by0, bx1, by0, bx1, by1, bx0, by1), layer=1)
        if l["listen"]:
            add(a, g, "Tag", r"{\pos(%d,%d)\fad(220,300)}listen" % (left - 22, y + 4))
        # countdown dots before an entry after a pause (one goes out per beat), left of the line
        prev_end = lines[i - 1]["end"] if i else 0
        if l["start"] - prev_end >= GAP_DOTS and not l["listen"]:
            for k in range(3):
                t1 = l["start"] - (2 - k) * BEAT
                add(t1 - BEAT, t1, "Dots", r"{\pos(%d,%d)}%s" % (left - 22, y + 2, " ".join(["•"] * (3 - k))))
    return hdr + "\n".join(ev) + "\n", "\n".join(report) + "\n"


def run(cmd):
    print("+", " ".join(cmd)[:400], flush=True)
    subprocess.run(cmd, check=True)


def probe(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True, check=True).stdout)


def filt():
    a = ASS.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    f = FONTS.replace(":", "\\:").replace("'", "\\'")
    return f"ass='{a}':fontsdir='{f}'"


def do_ass():
    d = json.load(open(LYR))
    txt, rep = build_ass(d, load_occ())
    open(ASS, "w").write(txt)
    open(PLACE, "w").write(rep)
    print(rep)
    print("wrote", ASS, "and", PLACE)


def do_video():
    os.makedirs(os.path.dirname(VID), exist_ok=True)
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-stats", "-i", FILM, "-vf", filt(), "-map", "0:v",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-r", "24", "-an", VID])


def do_mux():
    dur = probe(FILM)
    karaoke = KARAOKE_WAV if os.path.exists(KARAOKE_WAV) else None
    ins = ["-i", VID]
    maps = ["-map", "0:v"]
    meta = []
    k = 1
    if karaoke:
        ins += ["-i", karaoke]; maps += ["-map", f"{k}:a"]
        meta += [f"-metadata:s:a:{k - 1}", "title=Karaoke (Proof_karaoke_v1_withbacking)", f"-metadata:s:a:{k - 1}", "handler_name=Karaoke (Proof_karaoke_v1_withbacking)",
                 f"-metadata:s:a:{k - 1}", "language=eng"]
        k += 1
    ins += ["-i", SONG_WAV]; maps += ["-map", f"{k}:a"]
    meta += [f"-metadata:s:a:{k - 1}", "title=Original song (v6, full vocals)", f"-metadata:s:a:{k - 1}",
             "handler_name=Original song (v6, full vocals)", f"-metadata:s:a:{k - 1}", "language=eng"]
    out = OUT if karaoke else OUT.replace(".mp4", "_NO_KARAOKE_AUDIO_YET.mp4")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *ins, *maps, "-c:v", "copy",
         "-af", "apad", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", "%.3f" % dur, *meta,
         "-disposition:a:0", "default", "-movflags", "+faststart", out])
    print("wrote", out, "| karaoke audio:", karaoke or "MISSING (track 1 = original song only)")


def do_stills(times):
    od = os.environ.get("STILLS_DIR") or os.path.join(ROOT, "work", "karaoke_v3", "stills")
    os.makedirs(od, exist_ok=True)
    for t in times:
        t = float(t)
        p = os.path.join(od, "k_%07.3f.png" % t)
        # seek to the frame showing at t (frame k covers [k/24, (k+1)/24)); the ass filter uses the frame's pts
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "%.4f" % t, "-copyts", "-i", FILM,
             "-vf", filt(), "-frames:v", "1", p])
    print("stills in", od)


if __name__ == "__main__":
    a = sys.argv[1:] or ["all"]
    if a[0] in ("ass", "all"):
        do_ass()
    if a[0] in ("video", "all"):
        do_video()
    if a[0] in ("mux", "all"):
        do_mux()
    if a[0] == "stills":
        do_stills(a[1:])
