#!/usr/bin/env python3
"""Keyframe play-through page: one card per shot of the CURRENT cut, written to media/keyframes/r5/index.html
(open it from disk in Chrome).

    python3 r5_page.py

Re-run it whenever a pick or a time changes: everything is resolved at build time.

- One card per shot in song order (TIMELINE below, transcribed from the project's shot plan). The page shows the shot
  from its first frame until the next shot starts (stills hold).
- Times: the curated plan time, overridden at build time by media/keyframes/r3/footage_slots.json and by the animatic
  lists in media/keyframes/r4/_animatic/build_intro.py (OPENING, CLOSET, WALL), when they name the same shot within
  NEAR seconds. layout/sets/<set>/shots.js is only cross-checked (shown as a note).
- Picture, in this order: footage_slots footage (video, at its speed or ramp) > a video pick in picks.json (`video`
  key or an .mp4 pick) > the still pick (media/keyframes/r4/<set>/picks.json, else r3) > the best guide render
  (media/layout/<set>/<id>_lit|form|contour.png), clearly labelled GUIDE.
- STALE_SWAPS.md: every card whose picture or time differs from what the r4 page or the animatic timelines showed.
- Audio: SONG_MP3 (env) or inputs/song.mp3, by relative path: no server needed.
Read-only on every set's files; writes only media/keyframes/r5/ (index.html, _thumbs/, STALE_SWAPS.md).

The TIMELINE / ALTERNATES / CAPTIONS below are a small made-up example; replace them with your own cut.
"""
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
KF = os.path.join(ROOT, "media", "keyframes")
R3, R4, R5 = (os.path.join(KF, r) for r in ("r3", "r4", "r5"))
TH = os.path.join(R5, "_thumbs")
ANIM = os.path.join(R4, "_animatic")
MP3 = os.environ.get("SONG_MP3", os.path.join(ROOT, "inputs", "song.mp3"))
DURATION = float(os.environ.get("SONG_DURATION", "60.0"))   # length of the cut in seconds
NEAR = 6.0   # a time source overrides a curated time only if it names the same shot within this many seconds
IM = "media/keyframes/r4/_intro/masters/"   # example folder of intro master clips

# (curated start s, id, set | kind, label, extra)
#   set   = a set folder: the shot's current pick (or guide)
#   "fs"  = a footage_slots.json entry (video)
#   "img" = a fixed image (extra["src"]); "vid" = a fixed clip (extra: src, c0, speed)
# extra: flop (mirror), note (shown on the card), move (this card is a later key of one camera move)
TIMELINE = [
    (0.00, "TITLE", "vid", "Title card over a slow drift of dust in a light beam", {"src": "media/keyframes/r4/_animatic/title.mp4", "c0": 0, "speed": 1}),
    (4.00, "ROOM_wide", "room01", "Wide: the empty room, morning light", {}),
    (12.50, "ROOM_close", "room01", "Close: hands on the table", {"note": "example note shown on the card"}),
    (20.00, "WINDOW", "fs", "Footage slot: frost grows on the window", {}),
    (32.00, "ROOM_push", "room01", "Slow push-in on the table", {"move": True}),
    (48.00, "END", "img", "End card", {"src": "media/keyframes/r4/_animatic/end_card.png"}),
]

# Shown on the page under the play-through, never played.
ALTERNATES = [
    ("ROOM_alt", "room01", "Option B (not chosen): over-the-shoulder angle"),
]

CAPTIONS = [  # (start, end, text, style) laid on by the page: the non-legend text (title). Lyric/caption legends
    (1.2, 3.8, "TITLE", "title"),   # come from legends.py next to this file, resolved on this page's shot times
]


def legend_captions(entries, problems):
    """tools/kf/legends.py resolved against this page's shot times -> caption rows [t0, t1, text, style, extra].
    style: fig (strip line, italic) | fig2 (second voice, roman) | key | mark (a label on one shot; extra.shot)."""
    spec = importlib.util.spec_from_file_location("legends_r5", os.path.join(HERE, "legends.py"))
    L = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(L)
    times = {}
    for e in entries:
        times.setdefault(e["id"], []).append((e["t"], e["end"]))
    rows = []
    for g in L.resolve(times):
        for i, ln in enumerate(g["lines"]):
            if ln["t0"] is None or ln["t1"] is None:
                problems.append(f"legend {g['id']}: a line is anchored on a shot not in the cut")
                continue
            st = "key" if g["style"] == "key" else ("fig2" if ln.get("face") == "roman" else "fig")
            rows.append([ln["t0"], ln["t1"], ln["text"], st, {"legend": g["id"], "order": i}])
        for m in g["marks"]:
            if m["t0"] is None or m["t1"] is None:
                continue
            if m["shot"] not in times:
                problems.append(f"legend {g['id']}: mark on {m['shot']} not shown (shot not on this page yet)")
                continue
            ex = {"legend": g["id"], "shot": m["shot"], "face": m.get("face", "italic"), "ink": m.get("ink", "ink")}
            q = m.get("quad")
            if "world" in m:
                q = L.world_quad(m["world"])
            if q:                      # a surface: centre, angle and cap height of the quad, for a CSS-rotated label
                import math
                cx, cy = sum(p[0] for p in q) / 4, sum(p[1] for p in q) / 4
                ang = math.degrees(math.atan2(q[1][1] - q[0][1], q[1][0] - q[0][0]))
                cap = math.hypot(q[3][0] - q[0][0], q[3][1] - q[0][1])
                ex.update(at=[round(cx), round(cy)], rot=round(ang, 1), cap=round(cap, 1), surface=True, plate=bool(m.get("plate")), scrim=bool(m.get("scrim")))
            else:
                ex.update(at=m["at"], leader=m.get("leader"), arrow=m.get("arrow"), size=m.get("size", L.SIZE["label"]))
            rows.append([m["t0"], m["t1"], m["text"], "mark", ex])
    return rows


def font_faces():
    """IM FELL (the plates' type) embedded, so the page shows the real caption face when opened from disk."""
    import base64
    out = []
    for fam, f in (("FellIt", "IMFeENit28P.ttf"), ("FellRm", "IMFeENrm28P.ttf"), ("FellSc", "IMFeENsc28P.ttf")):
        p = os.path.join(ROOT, "media", "footage", "frost", "fonts", f)
        if os.path.exists(p):
            b = base64.b64encode(open(p, "rb").read()).decode()
            out.append(f"@font-face {{ font-family:{fam}; src:url(data:font/ttf;base64,{b}) format('truetype'); }}")
    return "\n".join(out)


def load(p):
    return json.load(open(p)) if os.path.exists(p) else {}


def mmss(s):
    m, x = divmod(float(s), 60)
    return f"{int(m)}:{x:05.2f}"


def build_intro():
    """media/keyframes/r4/_animatic/build_intro.py, imported with PIL stubbed out (only its shot lists are read)."""
    try:   # 2026-11-29 r18 (closet): build_intro now pulls in lettering.py, which measures text with ImageFont at import: use real PIL when installed (run with the .venv python)
        import PIL.Image, PIL.ImageDraw, PIL.ImageFont, PIL.ImageOps  # noqa: F401,E401
    except ImportError:
        pass
    for name in ("PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont", "PIL.ImageOps"):
        sys.modules.setdefault(name, types.ModuleType(name))
    for attr in ("Image", "ImageDraw", "ImageFont", "ImageOps"):
        setattr(sys.modules["PIL"], attr, sys.modules["PIL." + attr])
    sys.modules.setdefault("mote_float", types.ModuleType("mote_float"))   # 2026-11-28 r15: build_intro now imports its sibling mote_float (PIL / numpy); only the shot lists are read here
    spec = importlib.util.spec_from_file_location("build_intro_r5", os.path.join(ANIM, "build_intro.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def anim_times(bi):
    """{shot id: [(start, end, list name, kind, arg)]} from OPENING / CLOSET / WALL (stills and ramps)."""
    out = {}
    for name in ("OPENING", "CLOSET", "WALL"):
        for (a, b, kind, arg, label, _cap) in getattr(bi, name, []):
            sid = arg if isinstance(arg, str) else None
            if kind == "ramp":
                sid = "CL_hands"
            if sid:
                out.setdefault(sid, []).append((a, b, name, kind, arg))
    return out


_SHOTS_JS = {}


def shots_js_t(st, sid):
    """layout/sets/<st>/shots.js `t: [a, b]` for a shot (plain text scan), or None."""
    if st not in _SHOTS_JS:
        p = os.path.join(ROOT, "layout", "sets", st, "shots.js")
        _SHOTS_JS[st] = open(p).read() if os.path.exists(p) else ""
    src = _SHOTS_JS[st]
    m = re.search(r"\bid: '" + re.escape(sid) + r"'", src)
    if not m:
        return None
    blk = src[m.end():m.end() + 4000]
    nx = re.search(r"\bid: '", blk)
    blk = blk[:nx.start()] if nx else blk
    t = re.search(r"\bt: \[([\d.]+), ([\d.]+)\]", blk)
    return float(t.group(1)) if t else None


def resolve_pick_path(rnd, st, pick):
    if not pick:
        return None
    if pick.startswith("media/"):
        return pick
    return os.path.relpath(os.path.normpath(os.path.join(KF, rnd, st, pick)), ROOT)


def exists(rel):
    return bool(rel) and os.path.exists(os.path.join(ROOT, rel))


def guide_for(st, sid):
    for kind in ("lit", "form", "contour"):
        g = f"media/layout/{st}/{sid}_{kind}.png"
        if exists(g):
            return g, kind
    return None, None


def current_pick(st, sid):
    """-> dict(kind=still|video|guide|none, src, round, pick, note)."""
    for rnd in ("r4", "r3"):
        pk = load(os.path.join(KF, rnd, st, "picks.json")).get(sid)
        if not isinstance(pk, dict) and rnd == "r4":
            # painted in r4 but nobody has picked yet: the first r4 take on disk (as the r4 page showed it)
            outs = (load(os.path.join(KF, "r4", st, "_prompts", "_jobs.json")).get(sid) or {}).get("outs", [])
            have = [o for o in outs if exists(o)]
            if have:
                return {"kind": "still", "src": have[0], "round": "r4", "pick": os.path.basename(have[0]),
                        "note": f"no pick in picks.json yet; first of {len(have)} r4 takes on disk ({', '.join(os.path.basename(h) for h in have)})"}
        if not isinstance(pk, dict):
            continue
        if pk.get("source") == "retired" or pk.get("status") == "retired":
            continue
        note = pk.get("note") or ""
        vid = pk.get("video")
        if isinstance(vid, str) and vid.lower().endswith((".mp4", ".mov", ".webm")):
            p = resolve_pick_path(rnd, st, vid)
            if exists(p):
                return {"kind": "video", "src": p, "round": rnd, "pick": vid, "note": note, "c0": float(pk.get("video_start_s") or 0), "speed": float(pk.get("video_speed") or 1)}
        pick = pk.get("pick")
        if pick and pick.lower().endswith((".mp4", ".mov", ".webm")):
            p = resolve_pick_path(rnd, st, pick)
            if exists(p):
                return {"kind": "video", "src": p, "round": rnd, "pick": pick, "note": note, "c0": float(pk.get("video_start_s") or 0), "speed": float(pk.get("video_speed") or 1)}
        if pick:
            p = resolve_pick_path(rnd, st, pick)
            if exists(p):
                still = {"kind": "still", "src": p, "round": rnd, "pick": pick, "note": note}
                if isinstance(vid, dict) and vid.get("src"):   # tolerate {"video": {"src": ...}}
                    vp = resolve_pick_path(rnd, st, vid["src"])
                    if exists(vp):
                        return {"kind": "video", "src": vp, "round": rnd, "pick": vid["src"], "note": note, "c0": float(vid.get("start_s") or 0), "speed": float(vid.get("speed") or 1)}
                return still
    return {"kind": "none"}


def thumb(rel, w, flop=False):
    p = os.path.join(ROOT, rel)
    out = os.path.join(TH, rel.replace("/", "__").rsplit(".", 1)[0] + f"_{w}{'_flop' if flop else ''}.jpg")
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(p):
        os.makedirs(TH, exist_ok=True)
        cmd = ["convert", p + "[0]", "-resize", f"{w}x{w}>"] + (["-flop"] if flop else []) + ["-quality", "85", out]
        subprocess.run(cmd, check=True)
    return os.path.relpath(out, R5)


def title_png():
    """Jade AG: "have proof in the large font (same as credits) in the very first clip". The page drew the title row as 28 px
    Georgia under the picture; now it is the credits' PROOF (IM FELL English SC, 96 px of 1920 = the credits card's 64 px of
    1280, tracked 0.34 em) on the picture, at lettering.TITLE's place (right of the floating mote, never on it), exactly as
    make_review.py burns it into review_full.mp4. A transparent 1920x1080 PNG; the page fades it like the review film."""
    from PIL import Image, ImageDraw, ImageFont
    spec = importlib.util.spec_from_file_location("lettering_t", os.path.join(HERE, "lettering.py"))
    Lt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Lt)
    T = Lt.TITLE
    f = ImageFont.truetype(os.path.join(ROOT, "media/footage/frost/fonts/IMFeENsc28P.ttf"), T["size"])
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = T["x"]
    for c in T["text"]:
        d.text((x, T["baseline"]), c, font=f, fill=(58, 52, 46, 215), anchor="ls")
        x += d.textlength(c, font=f) + T["track"] * T["size"]
    out = os.path.join(R5, "title_proof.png")
    im.save(out)
    return {"img": "title_proof.png", "on": T["on"], "off": T["off"], "fade_in": 0.9, "fade_out": 0.45}


def page_rel(rel):
    return os.path.relpath(os.path.join(ROOT, rel), R5)


def segments_from_slot(slot, bi_ramp):
    """footage_slots entry -> [[song offset a, song offset b, clip a, clip b]]."""
    if bi_ramp:   # build_intro's ramp: [(c0, c1, song duration)]
        segs, o = [], 0.0
        for c0, c1, d in bi_ramp:
            segs.append([round(o, 4), round(o + d, 4), c0, c1])
            o += d
        return segs
    f0, f1 = float(slot["footage_start_s"]), float(slot["footage_end_s"])
    dur = float(slot["song_end_s"]) - float(slot["song_start_s"])
    return [[0.0, round(dur, 4), f0, f1]]


def old_r4_cards():
    p = os.path.join(R4, "index.html")
    if not os.path.exists(p):
        return {}
    h = open(p).read()
    i = h.find("const C = ")
    if i < 0:
        return {}
    cards, _ = json.JSONDecoder().raw_decode(h[i + 10:])
    out = {}
    for c in cards:
        if c.get("kind") == "plate":
            continue
        kf = (c.get("kf") or [None, None])[1]
        src = os.path.relpath(os.path.normpath(os.path.join(R4, kf)), ROOT) if kf else None
        out.setdefault(c["id"], {"src": src, "t": c.get("t"), "time": c.get("time"), "kind": c.get("kind")})
    return out


def old_animatic(bi):
    """{(id, rounded start): source} from the built timeline_*.json (what the animatic mp4s show)."""
    out = {}
    for name, lst in (("intro", "OPENING"), ("closet", "CLOSET"), ("wall", "WALL")):
        tl = load(os.path.join(ANIM, f"timeline_{name}.json")) or []
        for e in tl:
            src = e.get("source") or ""
            m = re.match(r"(\S+)", src)
            out[(name, round(float(e["start"]), 2))] = (src, e.get("what", ""), m.group(1) if m else "")
    return out


def main():
    os.makedirs(R5, exist_ok=True)
    slots = load(os.path.join(R3, "footage_slots.json")).get("shots", {})
    bi = build_intro()
    at = anim_times(bi)
    lines = load(os.path.join(ROOT, "media", "karaoke_v2", "lyrics_timed.json")).get("lines", [])
    old = old_r4_cards()
    old_anim = old_animatic(bi)
    entries, problems = [], []

    for (t0, sid, st, label, extra) in TIMELINE:
        e = {"id": sid, "set": st if st not in ("fs", "img", "vid") else "", "label": label, "t": t0, "plan_t": t0,
             "flags": [], "note": extra.get("note", ""), "move": bool(extra.get("move")), "flop": bool(extra.get("flop"))}
        # ---- time overrides
        slot = slots.get(sid)
        if extra.get("t_fixed"):   # 2026-11-30: the row's own time wins over footage_slots.json / build_intro.py (closet r20 short hold moved C2a)
            slot = None
        if slot and abs(float(slot["song_start_s"]) - t0) <= NEAR:
            if abs(float(slot["song_start_s"]) - t0) > 0.02:
                e["flags"].append(f"time from footage_slots.json ({slot['song_time']}); the page's plan transcription said {mmss(t0)}")
            e["t"] = float(slot["song_start_s"])
        else:
            slot = None if st != "fs" else slots.get(sid)
        for (a, b, lname, kind, arg) in ([] if extra.get("t_fixed") else at.get(sid, [])):
            if abs(a - e["t"]) <= NEAR and abs(a - e["t"]) > 0.02:
                e["flags"].append(f"time from build_intro.py {lname} ({mmss(a)}); was {mmss(e['t'])}")
                e["t"] = a
        if e["set"] and not e["move"]:
            sj = shots_js_t(e["set"], sid)
            if sj is not None and abs(sj - e["t"]) > 0.3:
                e["info"] = f"shots.js still says {mmss(sj)} (stale there; the plan's time is used)"
        # ---- picture
        ramp = None
        if sid == "CL_hands":
            for (a, b, lname, kind, arg) in at.get("CL_hands", []):
                if kind == "ramp":
                    ramp = arg[1]
        if st == "img":
            e.update(kind="still", src=extra["src"], source="plate")
        elif st == "vid":
            if "song0" in extra:
                e.update(kind="video", src=extra["src"], source="footage", segs=[[0, 999, e["t"] - extra["song0"], 999]], rate=1.0)
            else:
                e.update(kind="video", src=extra["src"], source="footage", segs=[[0, 999, extra["c0"], 999]], rate=extra["speed"])
        elif st == "fs" or (slot and slot.get("footage")):
            if not slot or not slot.get("footage"):
                problems.append(f"{sid}: no footage_slots.json entry with footage")
                e.update(kind="none", source="missing")
            else:
                segs = segments_from_slot(slot, ramp)
                e.update(kind="video", src=slot["footage"], source="footage", segs=segs,
                         rate=None, slot_note=f"{os.path.basename(slot['footage'])} {slot['footage_start_s']}-{slot['footage_end_s']} s, {slot.get('speed')}")
                if ramp:
                    e["slot_note"] = f"{os.path.basename(slot['footage'])}: ramp {', '.join(f'{c0:g}-{c1:g} s in {d:g} s' for c0, c1, d in ramp)}"
                if slot.get("still") and exists(slot["still"]):
                    e["poster"] = slot["still"]
        else:
            cp = {"kind": "none"} if extra.get("guide_only") else current_pick(st, sid)
            if cp["kind"] == "video":
                e.update(kind="video", src=cp["src"], source="video", segs=[[0, 999, cp["c0"], 999]], rate=cp["speed"],
                         pick=f"{cp['round']}/{st}/{cp['pick']}", pnote=cp["note"])
            elif cp["kind"] == "still":
                e.update(kind="still", src=cp["src"], source="painted" if cp["round"] == "r4" else "carried",
                         pick=f"{cp['round']}/{st}/{cp['pick']}", pnote=cp["note"])
            else:
                g, gk = guide_for(st, sid)
                if g:
                    e.update(kind="still", src=g, source="guide", pick=f"guide ({gk}) {g}")
                else:
                    e.update(kind="none", source="missing")
                    problems.append(f"{sid}: no pick and no guide render")
        if extra.get("inset"):
            s2 = slots.get(extra["inset"])
            if s2 and s2.get("footage"):
                e["inset"] = {"id": extra["inset"], "src": s2["footage"], "t0": float(s2["song_start_s"]), "t1": float(s2["song_end_s"]),
                              "c0": float(s2["footage_start_s"]), "rate": float(s2.get("speed") or 1)}
        entries.append(e)

    # ---- order, ends, overlaps
    entries.sort(key=lambda e: e["t"])
    for i, e in enumerate(entries):
        e["end"] = entries[i + 1]["t"] if i + 1 < len(entries) else DURATION
        if e["end"] - e["t"] < 0.05:
            problems.append(f"{e['id']} at {mmss(e['t'])}: zero-length or overlapping slot (next starts {mmss(e['end'])})")
        if e.get("kind") == "video" and e.get("segs") and e["segs"][-1][1] < 900:
            span = e["segs"][-1][1]
            slot_len = e["end"] - e["t"]
            if span + 0.05 < slot_len:
                e["flags"].append(f"the footage runs {span:.2f} s; its last frame holds for {slot_len - span:.2f} s")
            elif span > slot_len + 0.05:
                e["flags"].append(f"the footage span is {span:.2f} s, cut at the next shot after {slot_len:.2f} s")
    if entries and entries[0]["t"] > 0.01:
        problems.append(f"nothing before {mmss(entries[0]['t'])}")

    # ---- lyric, thumbs, stale audit
    swaps = []
    for e in entries:
        mid = e["t"] + 0.01
        e["lyric"] = " / ".join(l["text"] for l in lines if l.get("start_full", l["start"]) < e["end"] and l.get("end_full", l["end"]) > e["t"])
        if e.get("src") and e["kind"] == "still":
            if not exists(e["src"]):
                problems.append(f"{e['id']}: missing file {e['src']}")
                e["kind"] = "none"
            else:
                e["img"] = thumb(e["src"], 1600, e["flop"])
                e["th"] = thumb(e["src"], 360, e["flop"])
                e["full"] = page_rel(e["src"])
        elif e.get("kind") == "video":
            if not exists(e["src"]):
                problems.append(f"{e['id']}: missing clip {e['src']}")
                e["kind"] = "none"
            else:
                e["vsrc"] = page_rel(e["src"])
                if e.get("poster"):
                    e["th"] = thumb(e["poster"], 360)
                else:
                    # a frame from the clip for the card thumbnail
                    c0 = e["segs"][0][2]
                    out = os.path.join(TH, e["src"].replace("/", "__").rsplit(".", 1)[0] + f"_f{c0:.2f}_360.jpg")
                    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(os.path.join(ROOT, e["src"])):   # AG: re-rendered clips get a new card thumb
                        os.makedirs(TH, exist_ok=True)
                        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(c0, 0) + 0.2:.2f}", "-i", os.path.join(ROOT, e["src"]),
                                        "-frames:v", "1", "-vf", "scale=360:-2", out], check=True)
                    e["th"] = os.path.relpath(out, R5)
        if e.get("src") and e.get("kind") in ("still", "video") and exists(e["src"]):
            e["ver"] = int(os.path.getmtime(os.path.join(ROOT, e["src"])))   # AG: the page appends ?v=<mtime> (cache-busting)
        if e.get("inset"):
            e["inset"]["vsrc"] = page_rel(e["inset"]["src"])
        # audit against the r4 page (first occurrence of an id, by time proximity)
        o = old.get(e["id"])
        if o and o.get("t") is not None and o["t"] < 9000 and abs(o["t"] - e["t"]) < 30:
            why = []
            new_src = e.get("src") if e.get("kind") in ("still", "video") else None
            both_footage = o.get("kind") == "footage" and e.get("source") == "footage"
            if new_src and not both_footage and os.path.normpath(o["src"] or "") != os.path.normpath(new_src):
                why.append(("picture", os.path.relpath(o["src"], "media/keyframes") if o["src"] else "(none)",
                            os.path.relpath(new_src, "media/keyframes") if new_src.startswith("media/keyframes") else new_src))
            if abs(o["t"] - e["t"]) > 0.05:
                why.append(("time", o.get("time") or mmss(o["t"]), mmss(e["t"])))
            for kind, a, b in why:
                reason = ""
                if kind == "picture":
                    reason = ("newer pick in picks.json" if e.get("source") in ("painted", "carried", "video") else
                              "no painted keyframe: current guide" if e.get("source") == "guide" else
                              "plays as footage (footage_slots.json: " + (e.get("slot_note") or "") + ")" if e.get("source") == "footage" else "")
                    if e.get("pnote"):
                        reason += ": " + re.sub(r"\s+", " ", e["pnote"])[:160]
                else:
                    reason = "plan time (Jade r8-r14)" + ("; " + "; ".join(e["flags"]) if e["flags"] else "")
                swaps.append((e["t"], e["id"], kind, a, b, reason))
        e["key"] = f"{e['id']}@{e['t']:.2f}"

    # audit against the animatic timelines
    for (name, st0), (src, what, path0) in old_anim.items():
        for e in entries:
            if abs(e["t"] - st0) < 0.3 and e.get("kind") == "still" and path0.startswith(("media/", "r3/", "r4/")):
                p0 = path0 if path0.startswith("media/") else "media/keyframes/" + path0
                if os.path.normpath(p0) != os.path.normpath(e["src"]) and "flopped" not in src:
                    swaps.append((e["t"], e["id"], f"animatic {name}.mp4", os.path.relpath(p0, "media/keyframes"),
                                  os.path.relpath(e["src"], "media/keyframes") if e["src"].startswith("media/keyframes") else e["src"],
                                  f"the animatic was built before this pick ({name}.mp4 needs a rebuild to match)"))
    # structural changes vs the r4 page
    played = {e["id"] for e in entries}
    for sid, o in old.items():
        if o.get("t") is not None and o["t"] < 9000 and sid not in played:
            alt = next((w for a, s, w in ALTERNATES if a == sid), "not in the current cut")
            swaps.append((o["t"], sid, "removed", f"{o.get('time')} {os.path.relpath(o['src'], 'media/keyframes') if o.get('src') else ''}", "(not played)", alt))
    for e in entries:
        if e["id"] not in old and e.get("source") != "plate":
            swaps.append((e["t"], e["id"], "added", "(no card on the r4 page)", (os.path.relpath(e["src"], "media/keyframes") if e.get("src", "").startswith("media/keyframes") else e.get("src", "")) + f" at {mmss(e['t'])}", e["label"]))

    alts = []
    for sid, st, why in ALTERNATES:
        cp = current_pick(st, sid)
        src = cp.get("src") if cp["kind"] == "still" else None
        gk = None
        if not src:
            src, gk = guide_for(st, sid)
        alts.append({"id": sid, "set": st, "why": why, "th": thumb(src, 360) if src else None, "full": page_rel(src) if src else None,
                     "pick": (f"{cp['round']}/{st}/{cp['pick']}" if cp["kind"] in ("still", "video") else (f"guide ({gk})" if gk else "nothing on disk"))})

    write_swaps(swaps, entries, problems)
    counts = {}
    for e in entries:
        counts[e.get("source", "?")] = counts.get(e.get("source", "?"), 0) + 1
    data = {"entries": [{k: e.get(k) for k in ("key", "id", "set", "label", "t", "end", "kind", "source", "img", "th", "full", "vsrc",
                                              "segs", "rate", "inset", "flags", "info", "note", "pick", "slot_note", "lyric", "move", "ver")}
                        for e in entries],
            "alts": alts, "captions": [list(c) + [{}] for c in CAPTIONS] + legend_captions(entries, problems), "duration": DURATION,
            "lines": [{"t": l.get("start_full", l["start"]), "end": l.get("end_full", l["end"]), "text": l["text"]} for l in lines],
            "audio": page_rel(os.path.relpath(MP3, ROOT)).replace(" ", "%20").replace("(", "%28").replace(")", "%29"),
            "counts": counts, "problems": problems, "title": title_png(),
            "built": subprocess.run(["date", "+%Y-%m-%d %H:%M"], capture_output=True, text=True).stdout.strip()}
    page = TEMPLATE.replace("__FONTS__", font_faces()).replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    with open(os.path.join(R5, "index.html"), "w") as f:
        f.write(page)
    print(f"wrote media/keyframes/r5/index.html: {len(entries)} shots {counts}; {len(alts)} alternates; "
          f"{len(swaps)} stale-swap rows; problems: {len(problems)}")
    for p in problems:
        print("  problem:", p)


def write_swaps(swaps, entries, problems):
    swaps.sort(key=lambda x: (x[0], x[1]))
    L = ["# Keyframes r5: stale swaps", "",
         "Written by `tools/kf/r5_page.py` (re-run to refresh). Each row is a shot whose picture or time on the r5 play-through",
         "differs from what the r4 review page (`media/keyframes/r4/index.html`, built 2026-11-28 01:08) or the built animatic",
         "clips (`media/keyframes/r4/_animatic/timeline_*.json`) showed. Paths are under `media/keyframes/` unless they start with `media/`.",
         "", "| Time | Shot | What | Old | New | Why |", "| --- | --- | --- | --- | --- | --- |"]
    for t, sid, kind, a, b, why in swaps:
        cell = lambda x: str(x).replace("|", "/").replace("\n", " ")
        L.append(f"| {mmss(t)} | {sid} | {kind} | {cell(a)} | {cell(b)} | {cell(why)} |")
    guides = [e for e in entries if e.get("source") == "guide"]
    L += ["", "## Shots with no painted keyframe yet (the page shows the guide, labelled GUIDE)", ""]
    L += [f"- {mmss(e['t'])} {e['id']} ({e['set']}): {e.get('pick')}" for e in guides] or ["- none"]
    carried = [e for e in entries if e.get("source") == "carried"]
    L += ["", "## Shots still on an r3 pick (no r4 pick in picks.json)", ""]
    L += [f"- {mmss(e['t'])} {e['id']}: {e.get('pick')}" for e in carried] or ["- none"]
    flagged = [e for e in entries if e.get("flags") or e.get("note")]
    L += ["", "## Timing notes", ""]
    L += [f"- {mmss(e['t'])} {e['id']}: " + "; ".join(e.get("flags", []) + ([e["note"]] if e.get("note") else [])) for e in flagged] or ["- none"]
    L += ["", "## Problems", ""] + ([f"- {p}" for p in problems] or ["- none"])
    with open(os.path.join(R5, "STALE_SWAPS.md"), "w") as f:
        f.write("\n".join(L) + "\n")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Proof keyframes r5: play-through of the current cut</title>
<style>
:root { --ink:#2b2724; --paper:#f4efe6; --mut:#7b7268; --gold:#b8892b; }
* { box-sizing: border-box; }
body { margin:0; font:14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; background:#1b1a19; color:#eee; }
header { padding:14px 22px 6px; }
header h1 { font-size:18px; margin:0 0 4px; font-weight:600; }
header .sub { color:#aaa; font-size:12.5px; }
header .sub a { color:#d9b56a; }
#wrap { max-width:1320px; margin:0 auto; padding:0 18px; }
#stage { position:relative; width:min(100%, calc((100vh - 250px) * 16 / 9)); min-width:480px; margin:0 auto; aspect-ratio:16/9; background:#000; overflow:hidden; border-radius:4px; }
#stage img, #stage video.main { position:absolute; inset:0; width:100%; height:100%; object-fit:contain; display:none; }
#stage .on { display:block !important; }
#inset { position:absolute; right:2%; bottom:4%; width:28%; aspect-ratio:16/9; border:2px solid var(--gold); display:none; background:#000; }
#inset video { width:100%; height:100%; object-fit:contain; }
#inset span { position:absolute; left:4px; top:2px; font-size:11px; background:rgba(0,0,0,.6); padding:0 4px; }
#ovl { position:absolute; left:0; top:0; right:0; padding:8px 12px; display:flex; justify-content:space-between; align-items:flex-start; pointer-events:none;
       background:linear-gradient(rgba(0,0,0,.55), rgba(0,0,0,0)); font-size:13px; }
#ovl .id { font-weight:600; font-size:15px; }
.badge { display:inline-block; font-size:11px; padding:1px 6px; border-radius:9px; margin-left:6px; vertical-align:1px; font-weight:600; color:#111; }
.b-painted { background:#9fd49a; } .b-carried { background:#e4d58c; } .b-footage { background:#8cc4e4; } .b-video { background:#c7a2ea; }
.b-guide { background:#f08a6a; } .b-plate { background:#ccc; } .b-missing { background:#f33; color:#fff; }
#guideTag { position:absolute; left:50%; bottom:12%; transform:translateX(-50%); background:rgba(240,138,106,.92); color:#111; font-weight:700;
            padding:3px 12px; border-radius:3px; display:none; font-size:13px; }
#cap { position:absolute; left:0; right:0; bottom:5%; text-align:center; pointer-events:none; }
#cap span { display:inline-block; padding:2px 10px; background:rgba(244,239,230,.82); color:#3a342e; font:italic 20px Georgia, serif; }
#cap span.title { background:none; color:#4a443e; font:28px Georgia, serif; letter-spacing:.3em; font-style:normal; text-shadow:0 0 6px rgba(255,255,255,.5); }
#cap span.toner { font:700 18px "Courier New", monospace; font-style:normal; background:rgba(255,255,255,.85); color:#222; }
#cap span.label { font-size:16px; }
__FONTS__
#stage { container-type:inline-size; }
#strip { position:absolute; left:0; right:0; bottom:0; display:none; pointer-events:none; background:rgba(242,234,218,.97); color:#2b2622;
         text-align:center; padding:calc(48cqw / 19.2) 2% calc(22cqw / 19.2); border-top:calc(2.6cqw / 19.2) solid #2b2622;
         box-shadow:0 calc(-6cqw / 19.2) 0 calc(-4.6cqw / 19.2) #2b2622; line-height:1.24; }
#strip div { font:calc(54cqw / 19.2) FellIt, Georgia, serif; font-style:normal; }
#strip div.fig2 { font:calc(50cqw / 19.2) FellRm, Georgia, serif; }
#strip div.key { font-size:calc(50cqw / 19.2); }
#marks { position:absolute; inset:0; pointer-events:none; }
#stage img#ttl { position:absolute; inset:0; width:100%; height:100%; object-fit:contain; pointer-events:none; opacity:0; display:block; }
#marks svg { position:absolute; inset:0; width:100%; height:100%; }
#marks span { position:absolute; white-space:nowrap; color:#2b2622; font-family:FellIt, Georgia, serif;
              text-shadow:0 0 4px rgba(242,234,218,.95), 0 0 9px rgba(242,234,218,.8); transform:translateY(-78%); }
#marks span.sc { font-family:FellSc, Georgia, serif; letter-spacing:.06em; text-shadow:none; transform-origin:0 0; }
#marks span.srf { text-shadow:none; transform-origin:0 0; }
#marks span.scr { background:rgba(238,228,206,.82); box-shadow:0 0 .5em .4em rgba(238,228,206,.82); border-radius:.3em; }   /* lettering scrim (comp.py 'scrim') */   /* wall lettering (tools/kf/lettering.py): italic / roman rows on a surface */
#marks span.roman { font-family:FellRm, Georgia, serif; }
#marks span.pp { color:#f4e8d2; opacity:.86; }
#marks span.tag { background:rgba(242,234,218,.95); border:1px solid #2b2622; padding:0 .3em; }
#empty { position:absolute; inset:0; display:none; align-items:center; justify-content:center; color:#f88; font-size:18px; }
#bar { display:flex; gap:10px; align-items:center; padding:10px 0 6px; }
#bar button { background:#333; color:#eee; border:1px solid #555; border-radius:4px; padding:5px 12px; font-size:14px; cursor:pointer; }
#bar button:hover { background:#444; }
#play { min-width:76px; }
#tm { font-variant-numeric:tabular-nums; min-width:120px; }
#bar label { font-size:12.5px; color:#bbb; }
#scrub { position:relative; height:34px; background:#2a2826; border-radius:3px; cursor:pointer; user-select:none; margin-bottom:4px; }
#scrub .seg { position:absolute; top:0; height:22px; border-right:1px solid #1b1a19; opacity:.75; }
#scrub .seg:hover { opacity:1; }
#scrub .sec { position:absolute; top:22px; height:12px; font-size:9.5px; color:#999; white-space:nowrap; overflow:hidden; border-left:1px solid #555; padding-left:2px; }
#ph { position:absolute; top:0; bottom:0; width:2px; background:#fff; pointer-events:none; }
.c-painted { background:#5c9a56; } .c-carried { background:#a8983f; } .c-footage { background:#3f86ad; } .c-video { background:#8a5fb5; }
.c-guide { background:#c4553a; } .c-plate { background:#888; } .c-missing { background:#f00; }
#now { padding:4px 0 10px; min-height:64px; }
#now .lab { font-size:15px; }
#now .ly { color:#d9b56a; font-style:italic; margin-top:2px; }
#now .fl { color:#e8a35a; font-size:12.5px; margin-top:2px; }
#now .pk { color:#999; font-size:12px; }
.legend span { margin-right:10px; font-size:12px; color:#bbb; }
.legend i { display:inline-block; width:10px; height:10px; margin-right:4px; vertical-align:-1px; }
h2 { font-size:15px; margin:22px 0 8px; font-weight:600; }
#grid, #alts { display:grid; grid-template-columns:repeat(auto-fill, minmax(232px, 1fr)); gap:10px; }
.card { background:#262422; border:1px solid #333; border-radius:4px; padding:6px; cursor:pointer; font-size:12.5px; }
.card.cur { outline:2px solid #fff; background:#34302c; }
.card.move { border-left:3px solid #666; }
.card img { width:100%; aspect-ratio:16/9; object-fit:contain; background:#000; display:block; }
.card .t { color:#aaa; font-variant-numeric:tabular-nums; }
.card .id { font-weight:600; }
.card .l { color:#ddd; margin-top:2px; }
.card .pk { color:#888; font-size:11px; word-break:break-all; }
.card .fl { color:#e8a35a; font-size:11.5px; }
.card .nfo { color:#8aa; font-size:11px; }
.probs { color:#f99; font-size:12.5px; }
footer { color:#777; font-size:12px; padding:24px 0 40px; }
kbd { background:#333; border:1px solid #555; border-radius:3px; padding:0 4px; font-size:11px; }
</style></head>
<body>
<header><div id="wrap0" style="max-width:1320px;margin:0 auto">
<h1>Proof: keyframes r5, the current cut, played through</h1>
<div class="sub" id="sub"></div>
</div></header>
<div id="wrap">
<div id="stage">
  <img id="imgA" alt=""><img id="imgB" alt="">
  <div id="inset"><video muted playsinline preload="auto"></video><span></span></div>
  <div id="guideTag">GUIDE RENDER: no painted keyframe yet</div>
  <div id="marks"></div><img id="ttl" alt=""><div id="strip"></div>
  <div id="cap"></div>
  <div id="empty">no picture for this shot</div>
  <div id="ovl"><div><span class="id" id="oid"></span><span id="obadge"></span><div id="olab" style="font-size:12.5px;opacity:.9"></div></div><div id="otm" style="font-variant-numeric:tabular-nums"></div></div>
</div>
<div id="bar">
  <button id="prev" title="previous shot (Left arrow)">&#9664;&#9664;</button>
  <button id="play" title="play / pause (Space)">Play</button>
  <button id="next" title="next shot (Right arrow)">&#9654;&#9654;</button>
  <span id="tm">0:00.0 / 4:28.4</span>
  <label><input type="checkbox" id="labels" checked> labels on picture</label>
  <label><input type="checkbox" id="caps" checked> captions</label>
  <label title="when on, the page scrolls the grid to the current shot while playing"><input type="checkbox" id="follow"> grid follows (scrolls the page)</label>
  <label>speed <select id="rate"><option>0.5</option><option>0.75</option><option selected>1</option></select></label>
  <span title="A/V offset: + delays the picture against the sound (e.g. for Bluetooth headphones). Keys [ and ] step 10 ms. Remembered in this browser.">A/V
    <button id="avm">&minus;</button><span id="avv">0 ms</span><button id="avp">+</button>
    <label><input type="checkbox" id="avauto"> + device latency <span id="avlat">(press Play)</span></label></span>
  <span style="flex:1"></span>
  <span style="color:#888;font-size:12px"><kbd>Space</kbd> play/pause &nbsp;<kbd>&larr;</kbd><kbd>&rarr;</kbd> shot &nbsp;<kbd>Shift</kbd>+<kbd>&larr;</kbd><kbd>&rarr;</kbd> 5 s &nbsp;<kbd>[</kbd><kbd>]</kbd> A/V 5 s</span>plusmn;10 ms</span>
</div>
<div id="scrub"><div id="ph"></div></div>
<div class="legend" id="legend"></div>
<div id="now"></div>
<audio id="au" preload="auto"></audio>
<h2>All shots in song order <span style="color:#888;font-weight:400;font-size:12.5px">(click one to jump there)</span></h2>
<div id="grid"></div>
<h2>Alternates and dropped shots (not played)</h2>
<div id="alts"></div>
<div class="probs" id="probs"></div>
<footer>Built by <code>tools/kf/r5_page.py</code> from the current picks.json files, footage_slots.json and the animatic shot lists; re-run it to refresh. Stale swaps: <a href="STALE_SWAPS.md" style="color:#d9b56a">STALE_SWAPS.md</a>. Previous round: <a href="../r4/index.html" style="color:#d9b56a">r4/index.html</a>.</footer>
</div>
<script>
const D = __DATA__;
const E = D.entries, N = E.length;
// AG 2026-12-01: cache-busting. A clip re-rendered in place keeps its path; the browser would keep playing the old bytes.
E.forEach(e => { const q = e.ver ? '?v=' + e.ver : ''; if (e.vsrc) e.vsrc = e.vsrc + q; if (e.img) e.img = e.img + q; });
const $ = (id) => document.getElementById(id);
const au = $('au'); au.src = D.audio;
const esc = (x) => String(x == null ? '' : x).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmt = (s) => { s = Math.round(Math.max(0, s || 0) * 10) / 10; const m = Math.floor(s / 60), x = s - m * 60; return m + ':' + (x < 10 ? '0' : '') + x.toFixed(1); };
const SRC = { painted: 'painted (r4 pick)', carried: 'carried (r3 pick)', footage: 'footage', video: 'video clip', guide: 'GUIDE (not painted)', plate: 'plate / card', missing: 'MISSING' };
const badge = (s) => `<span class="badge b-${s}">${esc(SRC[s] || s)}</span>`;
let cur = -1, showA = true, vids = {}, curVid = null, dragging = false;

$('sub').innerHTML = `Built ${esc(D.built)} &middot; ${N} shots &middot; ` + Object.entries(D.counts).map(([k, v]) => `${v} ${esc(SRC[k] || k)}`).join(', ') +
  ` &middot; audio: <code>${esc(D.audio)}</code> &middot; <a href="STALE_SWAPS.md">stale swaps</a>`;
$('legend').innerHTML = Object.keys(SRC).filter(k => D.counts[k]).map(k => `<span><i class="c-${k}"></i>${esc(SRC[k])}</span>`).join('');
if (D.problems.length) $('probs').innerHTML = '<h2>Build problems</h2>' + D.problems.map(p => '<div>' + esc(p) + '</div>').join('');

// scrub bar
const scrub = $('scrub'), dur = D.duration;
E.forEach((e, i) => {
  const s = document.createElement('div'); s.className = 'seg c-' + (e.source || 'missing');
  s.style.left = (100 * e.t / dur) + '%'; s.style.width = (100 * (e.end - e.t) / dur) + '%';
  s.title = `${fmt(e.t)} ${e.id}: ${e.label}`; scrub.appendChild(s);
});
const SECS = [[0,'Pad'],[4.87,'Taps'],[19.04,'Groove'],[29.74,'Verse 1'],[58.55,'Piano break'],[78.05,'Pre-chorus'],[92.68,'Band out'],[97.4,'Chorus 1'],[114.5,'Tail 1'],[126.3,'Verse 2'],[143.7,'Interlude'],[154.5,'Bridge'],[172.5,'Stop'],[174.7,'Verse 3'],[199.05,'Silence'],[204.75,'Chorus 2'],[223,'Tail 2'],[234.94,'Outro'],[252.9,'Coda'],[264.06,'Credits']];
SECS.forEach(([t, n], k) => { const s = document.createElement('div'); s.className = 'sec'; const t1 = k + 1 < SECS.length ? SECS[k + 1][0] : dur; s.style.left = (100 * t / dur) + '%'; s.style.width = (100 * (t1 - t) / dur) + '%'; s.textContent = n; s.title = n + ' ' + fmt(t); scrub.appendChild(s); });
function seekFromX(x) { const r = scrub.getBoundingClientRect(); seek(Math.min(dur - 0.05, Math.max(0, (x - r.left) / r.width * dur))); }
scrub.addEventListener('mousedown', (ev) => { dragging = true; seekFromX(ev.clientX); });
window.addEventListener('mousemove', (ev) => { if (dragging) seekFromX(ev.clientX); });
window.addEventListener('mouseup', () => { dragging = false; });

// grid
const grid = $('grid'), cards = [];
E.forEach((e, i) => {
  const c = document.createElement('div'); c.className = 'card' + (e.move ? ' move' : ''); c.id = 'k-' + i;
  c.innerHTML = (e.th ? `<img loading="lazy" src="${esc(e.th)}" alt="">` : '<div style="aspect-ratio:16/9;background:#400;display:flex;align-items:center;justify-content:center">no picture</div>') +
    `<div><span class="t">${fmt(e.t)}-${fmt(e.end)}</span> <span class="id">${esc(e.id)}</span>${badge(e.source || 'missing')}</div>` +
    `<div class="l">${esc(e.label)}</div>` + (e.pick ? `<div class="pk">${esc(e.pick)}</div>` : '') + (e.slot_note ? `<div class="pk">${esc(e.slot_note)}</div>` : '') +
    (e.flags && e.flags.length ? `<div class="fl">${esc(e.flags.join('; '))}</div>` : '') + (e.note ? `<div class="fl">${esc(e.note)}</div>` : '') +
    (e.info ? `<div class="nfo">${esc(e.info)}</div>` : '') + (e.full ? `<div class="pk"><a href="${esc(e.full)}" target="_blank" style="color:#9ab" onclick="event.stopPropagation()">full size</a></div>` : '');
  c.addEventListener('click', () => seek(e.t + 0.001));
  grid.appendChild(c); cards.push(c);
});
$('alts').innerHTML = D.alts.map(a => `<div class="card" style="cursor:default">` + (a.th ? `<img loading="lazy" src="${esc(a.th)}" alt="">` : '<div style="aspect-ratio:16/9;background:#222"></div>') +
  `<div><span class="id">${esc(a.id)}</span> <span class="t">${esc(a.set)}</span></div><div class="l">${esc(a.why)}</div><div class="pk">${esc(a.pick)}</div></div>`).join('');

// playback
function idxAt(t) { let lo = 0, hi = N - 1, r = 0; while (lo <= hi) { const m = (lo + hi) >> 1; if (E[m].t <= t + 1e-6) { r = m; lo = m + 1; } else hi = m - 1; } return r; }
function getVid(src, main) {
  const k = (main ? 'm:' : 'i:') + src;
  if (!vids[k]) {
    const v = document.createElement('video'); v.muted = true; v.playsInline = true; v.preload = 'auto'; v.src = src;
    if (main) { v.className = 'main'; $('stage').insertBefore(v, $('inset')); } else { v.style.cssText = 'width:100%;height:100%;object-fit:contain'; }
    vids[k] = v;
  }
  return vids[k];
}
function target(e, off) {
  // -> [clip time, rate]; past the last segment: hold its last frame
  for (const [a, b, c0, c1] of e.segs) {
    if (off < b || b >= 900) {
      const rate = b >= 900 ? (e.rate || 1) : (c1 - c0) / (b - a);
      return [c0 + Math.max(0, off - a) * rate, rate];
    }
  }
  const s = e.segs[e.segs.length - 1]; return [s[3], 0];
}
function syncVideo(v, want, rate, playing) {
  if (!v || !isFinite(want)) return;
  if (v.duration && want > v.duration - 0.04) { want = v.duration - 0.04; rate = 0; }
  const r = rate * au.playbackRate;
  if (playing && rate > 0) {
    // AG: soft lock. Small drift (> 20 ms, e.g. the 0-38 ms decode lag seen in Chrome) is pulled in by nudging the rate
    // up to +-15 %, so song-locked fingers land on their notes without seek stutter; big drift still hard-seeks.
    const err = want - v.currentTime;
    const nudge = Math.abs(err) > 0.02 ? Math.max(-0.15, Math.min(0.15, err * 3)) : 0;
    const pr = Math.min(16, Math.max(0.0625, r * (1 + nudge)));
    if (Math.abs(v.playbackRate - pr) > 1e-3) v.playbackRate = pr;
    if (v.paused) v.play().catch(() => {});
    if (Math.abs(err) > Math.max(0.3, rate * 0.12)) v.currentTime = want;
  } else {
    if (!v.paused) v.pause();
    if (Math.abs(v.currentTime - want) > 0.03) v.currentTime = want;
  }
}
function show(i) {
  const e = E[i]; cur = i;
  const A = $('imgA'), B = $('imgB');
  if (curVid && (e.kind !== 'video' || curVid !== getVid(e.vsrc, true))) { curVid.pause(); curVid.classList.remove('on'); curVid = null; }
  $('empty').style.display = 'none';
  if (e.kind === 'still') {
    const nxt = showA ? A : B, old = showA ? B : A;
    nxt.src = e.img; nxt.classList.add('on'); old.classList.remove('on'); showA = !showA;
  } else {
    A.classList.remove('on'); B.classList.remove('on');
    if (e.kind === 'video') { curVid = getVid(e.vsrc, true); curVid.classList.add('on'); }
    else $('empty').style.display = 'flex';
  }
  $('guideTag').style.display = e.source === 'guide' ? 'block' : 'none';
  $('oid').textContent = e.id; $('obadge').innerHTML = badge(e.source || 'missing'); $('olab').textContent = e.label;
  $('now').innerHTML = `<div class="lab"><b>${fmt(e.t)}-${fmt(e.end)}</b> &nbsp;${esc(e.id)}${badge(e.source || 'missing')} &nbsp;${esc(e.label)}</div>` +
    (e.lyric ? `<div class="ly">${esc(e.lyric)}</div>` : '') + (e.pick ? `<div class="pk">${esc(e.pick)}</div>` : '') + (e.slot_note ? `<div class="pk">${esc(e.slot_note)}</div>` : '') +
    (e.flags && e.flags.length ? `<div class="fl">${esc(e.flags.join('; '))}</div>` : '') + (e.note ? `<div class="fl">${esc(e.note)}</div>` : '');
  cards.forEach((c, j) => c.classList.toggle('cur', j === i));
  if ($('follow').checked && isPlaying()) { const r = cards[i].getBoundingClientRect(); if (r.top < 0 || r.bottom > innerHeight) cards[i].scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
  for (let j = i + 1; j < Math.min(N, i + 4); j++) { if (E[j].kind === 'still') { const im = new Image(); im.src = E[j].img; } else if (E[j].kind === 'video') { const v = getVid(E[j].vsrc, true), w = target(E[j], 0)[0]; if (v !== curVid && Math.abs(v.currentTime - w) > 0.02) { v.pause(); v.currentTime = w; } } }   // pre-seek (intro_montage_smooth_r1 page check): no stale end frame at the cut on replay
}
// Jade AG: the song file ends 268.44 but the credits run to D.duration: past the audio's end the page keeps time on a
// silent clock ("tail"), so the credits (card 1 with the models band, then the one people page) play to DURATION. Seek/step/pause work on it too.
let tail = null;   // {t0, w, paused}
// Jade AG (piano fingers "slightly ahead of the audio"): A/V offset. The picture is drawn for song time clock() - avDelay():
// a manual offset (avMs, +-10 ms steps, localStorage) plus, if ticked, the device output latency an AudioContext reports
// (ctx.outputLatency; Bluetooth 100-250 ms). Off by default: Chrome/Firefox media clocks already count the output delay, so
// the auto term can double-count there (tools/kf/r5_sync/measure.mjs: page vs a muxed file within ~10 ms, no lead in the page).
let avMs = +(localStorage.getItem('r5_av_ms') || 0), avCtx = null, avLat = 0;
$('avauto').checked = localStorage.getItem('r5_av_auto') === '1';
function avOffset() { return avMs; }
function avDelay() { return (avMs + ($('avauto').checked ? avLat * 1000 : 0)) / 1000; }
function avShow() { $('avv').textContent = (avMs > 0 ? '+' : '') + avMs + ' ms'; if (avCtx) $('avlat').textContent = '(' + Math.round(avLat * 1000) + ' ms)'; }
function avNudge(d) { avMs = Math.max(-500, Math.min(1000, avMs + d)); localStorage.setItem('r5_av_ms', avMs); avShow(); }
function avProbe() {
  try { if (!avCtx) avCtx = new (window.AudioContext || window.webkitAudioContext)(); if (avCtx.state !== 'running') avCtx.resume().catch(() => {}); } catch (err) { return; }
  avLat = avCtx.outputLatency || 0; avShow();
}
$('avm').onclick = () => avNudge(-10); $('avp').onclick = () => avNudge(10);
$('avauto').onchange = () => { localStorage.setItem('r5_av_auto', $('avauto').checked ? '1' : '0'); avProbe(); };
au.addEventListener('play', () => { avProbe(); setTimeout(avProbe, 1000); });
avShow();
au.addEventListener('ended', () => { if (au.duration < dur - 0.05) tail = { t0: au.duration, w: performance.now(), paused: false }; });
function clock() {
  if (!tail) return au.currentTime || 0;
  if (tail.paused) return tail.t0;
  const t = tail.t0 + (performance.now() - tail.w) / 1000 * au.playbackRate;
  if (t >= dur - 0.01) { tail = { t0: dur - 0.01, w: performance.now(), paused: true }; return dur - 0.01; }
  return t;
}
const isPlaying = () => tail ? !tail.paused : !au.paused;
function tick() {
  const ta = clock(), t = Math.max(0, ta - avDelay()), playing = isPlaying();   // ta: the song; t: what the picture shows
  const i = idxAt(t);
  if (i !== cur) show(i);
  const e = E[i];
  if (e.kind === 'video' && curVid) { const [w, r] = target(e, t - e.t); syncVideo(curVid, w, r, playing); }
  // inset
  const box = $('inset');
  if (e.inset && t >= e.inset.t0 && t < e.inset.t1) {
    const v = box.querySelector('video'); if (v.getAttribute('src') !== e.inset.vsrc) v.src = e.inset.vsrc;
    box.style.display = 'block'; box.querySelector('span').textContent = 'intercut: ' + e.inset.id;
    syncVideo(v, e.inset.c0 + (t - e.inset.t0) * e.inset.rate, e.inset.rate, playing);
  } else if (box.style.display !== 'none') { box.style.display = 'none'; box.querySelector('video').pause(); }
  // captions
  const cp = $('caps').checked ? D.captions.filter(c => t >= c[0] && t < c[1]) : [];
  const plain = cp.filter(c => ['toner', 'cap', 'label'].includes(c[3]));
  // the opening title on the picture (title_proof.png: the credits' PROOF), faded as review_full.mp4 burns it
  const T = D.title, ttl = $('ttl');
  if (T) { if (!ttl.getAttribute('src')) ttl.src = T.img; const k = $('caps').checked && t >= T.on && t < T.off ? Math.min(1, Math.max(0, (t - T.on) / T.fade_in)) * Math.min(1, Math.max(0, (T.off - t) / T.fade_out)) : 0; const o = k.toFixed(3); if (ttl.style.opacity !== o) ttl.style.opacity = o; }
  const ch = plain.map(c => `<span class="${c[3]}">${esc(c[2])}</span>`).join('<br>');
  if ($('cap').innerHTML !== ch) $('cap').innerHTML = ch;
  // legends (tools/kf/legends.py, adopted r17): the page strip under the picture, and labels on their own shot
  const sl = cp.filter(c => ['fig', 'fig2', 'key'].includes(c[3])).sort((a, b) => (a[4].legend < b[4].legend ? -1 : a[4].legend > b[4].legend ? 1 : a[4].order - b[4].order));
  let keyLine = sl.filter(c => c[3] === 'key').map(c => esc(c[2])).join(' ');
  const sh = sl.filter(c => c[3] !== 'key').map(c => `<div class="${c[3]}">${esc(c[2])}</div>`).join('') + (keyLine ? `<div class="key">${keyLine}</div>` : '');
  if ($('strip').innerHTML !== sh) { $('strip').innerHTML = sh; $('strip').style.display = sh ? 'block' : 'none'; }
  const mk = cp.filter(c => c[3] === 'mark' && c[4].shot === e.id);
  const P = (v, d) => (100 * v / d) + '%';
  let svg = '', sp = '';
  mk.forEach(c => {
    const x = c[4];
    if (x.leader) { svg += `<polyline points="${x.leader.map(p => p.join(',')).join(' ')}" fill="none" stroke="#2b2622" stroke-width="2"/>`; const q = x.leader[x.leader.length - 1]; svg += `<circle cx="${q[0]}" cy="${q[1]}" r="4.5" fill="#2b2622"/>`; }
    if (x.arrow) svg += `<polyline points="${x.arrow.map(p => p.join(',')).join(' ')}" fill="none" stroke="#2b2622" stroke-width="2.8" stroke-dasharray="10 10" marker-end="url(#ah)"/>`;
    if (x.surface) {
      const cap = x.cap / 0.70;   // em from cap height
      sp += `<span class="${x.face === 'sc' ? 'sc' : 'srf ' + x.face}${x.ink === 'paper' ? ' pp' : ''}${x.plate ? ' tag' : ''}${x.scrim ? ' scr' : ''}" style="left:${P(x.at[0], 1920)};top:${P(x.at[1], 1080)};font-size:${cap / 19.2}cqw;transform:rotate(${x.rot}deg) translate(-50%,-62%)">${esc(c[2])}</span>`;
    } else sp += `<span style="left:${P(x.at[0], 1920)};top:${P(x.at[1], 1080)};font-size:${(x.size || 58) / 19.2}cqw">${esc(c[2])}</span>`;
  });
  const mh = mk.length ? `<svg viewBox="0 0 1920 1080" preserveAspectRatio="none"><defs><marker id="ah" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0 L7,4 L0,8" fill="none" stroke="#2b2622" stroke-width="1.4"/></marker></defs>${svg}</svg>${sp}` : '';
  if ($('marks').innerHTML !== mh) $('marks').innerHTML = mh;
  $('ovl').style.display = $('labels').checked ? 'flex' : 'none';
  $('otm').textContent = fmt(ta);
  $('tm').textContent = fmt(ta) + ' / ' + fmt(dur);
  $('ph').style.left = (100 * ta / dur) + '%';
  $('play').textContent = playing ? 'Pause' : 'Play';
}
function loop() { tick(); requestAnimationFrame(loop); }
function seek(t) {
  t = Math.max(0, Math.min(dur - 0.05, t));
  if (au.duration && t >= au.duration - 0.02) { const was = isPlaying(); au.pause(); tail = { t0: t, w: performance.now(), paused: !was }; }
  else { const was = tail && !tail.paused; tail = null; au.currentTime = t; if (was) au.play().catch(() => {}); }
  tick();
}
function toggle() {
  if (tail) { if (tail.paused) { if (tail.t0 >= dur - 0.05) return seek(0); tail = { t0: tail.t0, w: performance.now(), paused: false }; } else tail = { t0: clock(), w: performance.now(), paused: true }; return; }
  if (au.paused) au.play().catch(err => { $('now').innerHTML = '<div class="fl">Could not play the audio: ' + esc(err.message) + ' (expected at ' + esc(D.audio) + ')</div>'; }); else au.pause(); }
function step(d) {
  const t = clock(), i = idxAt(t);
  if (d < 0 && t - E[i].t > 0.8) return seek(E[i].t + 0.001);
  seek(E[Math.max(0, Math.min(N - 1, i + d))].t + 0.001);
}
$('play').onclick = toggle; $('prev').onclick = () => step(-1); $('next').onclick = () => step(1);
$('rate').onchange = () => { au.playbackRate = +$('rate').value; };
au.addEventListener('error', () => { $('now').innerHTML = '<div class="fl">Audio not found: ' + esc(D.audio) + '</div>'; });
document.addEventListener('keydown', (ev) => {
  if (ev.target.tagName === 'INPUT' || ev.target.tagName === 'SELECT') { if (ev.code !== 'Space') return; }
  if (ev.code === 'Space') { ev.preventDefault(); toggle(); }
  else if (ev.code === 'ArrowRight') { ev.preventDefault(); ev.shiftKey ? seek(clock() + 5) : step(1); }
  else if (ev.code === 'BracketLeft') avNudge(-10);
  else if (ev.code === 'BracketRight') avNudge(10);
  else if (ev.code === 'ArrowLeft') { ev.preventDefault(); ev.shiftKey ? seek(clock() - 5) : step(-1); }
});
const h = location.hash.match(/t=([\d.]+)/); if (h) { au.currentTime = +h[1]; au.addEventListener('loadedmetadata', () => seek(+h[1]), { once: true }); }
if (/play/.test(location.hash)) au.play().catch(() => {});
window.r5state = () => ({ t: clock(), cur: E[cur] && E[cur].id, paused: !isPlaying(), tail: !!tail, vid: curVid ? [curVid.currentTime, curVid.playbackRate, curVid.paused, curVid.readyState] : null, ready: au.readyState });
if (/debug/.test(location.hash)) setInterval(() => { document.title = JSON.stringify(window.r5state()); }, 250);
loop();
</script>
</body></html>
"""

if __name__ == "__main__":
    main()
