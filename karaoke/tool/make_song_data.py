#!/usr/bin/env python3
"""Write karaoke/<song>/song.json and lyrics.json from the existing project data.

Stdlib only. Re-run any time; it never touches marks.json.

    python3 tool/make_song_data.py            # both songs
    python3 tool/make_song_data.py moongazing

lyrics.json is a list of {start, end, text, kind, ...}:
  kind "lyric"    a sung line (toggleable in the tool); may carry `sung` (the words
                  as sung, e.g. the Chinese original), `section`, `words` [[t, word], ...]
  kind "vocalise" a wordless hum / vocalise region found by analysis (a hint: these are
                  the places a singer usually wants the lead stem kept)
  kind "caption"  an on-screen caption from the SRT that is not sung (Orbital only);
                  shown faintly, not toggleable
"""
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

KARAOKE = Path(__file__).resolve().parent.parent
ROOT = KARAOKE.parent


def parse_srt(path):
    cues = []
    for blk in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
        lines = blk.strip().split("\n")
        m = None
        for i, ln in enumerate(lines):
            m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", ln)
            if m:
                break
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        cues.append({"start": round(start, 3), "end": round(end, 3), "text": " / ".join(lines[i + 1:])})
    return cues


def ffprobe_duration(path, stream=None):
    cmd = ["ffprobe", "-v", "error"]
    if stream:
        cmd += ["-select_streams", stream, "-show_entries", "stream=duration"]
    else:
        cmd += ["-show_entries", "format=duration"]
    cmd += ["-of", "csv=p=0", str(path)]
    return float(subprocess.check_output(cmd, text=True).strip().split("\n")[0])


def audio_duration(song_dir, video):
    src = song_dir / "source.wav"
    if src.exists():
        try:
            with wave.open(str(src)) as w:
                return w.getnframes() / w.getframerate()
        except Exception:
            return ffprobe_duration(src)
    return ffprobe_duration(video, "a:0")


def norm(s):
    return re.sub(r"[^a-z0-9]+", "", s.lower().replace("’", "'"))


def moongazing():
    song = "moongazing"
    d = KARAOKE / song
    video = ROOT / "moongazing-public-version/review/moongazing_public_v10_1080p.mp4"
    srt = ROOT / "youtube-subtitles/moongazing/moongazing.en.srt"
    cues = parse_srt(srt)
    lt = json.loads((ROOT / "moongazing/analysis/lyrics_timing.json").read_text())
    bg = json.loads((ROOT / "moongazing/analysis/beatgrid.json").read_text())

    words = []
    for ln in lt["lines"]:
        for w in ln.get("words", []):
            words.append((w["start"], w["text"], ln["lang"], ln["section"]))
    lyrics = []
    for c in cues:
        ws = [w for w in words if c["start"] - 0.02 <= w[0] < c["end"] - 0.02]
        item = dict(c, kind="lyric")
        if ws:
            item["section"] = ws[0][3]
            item["words"] = [[round(w[0], 3), w[1]] for w in ws]
            if any(w[2] == "zh" for w in ws):
                item["sung"] = "".join(w[1] for w in ws)
        lyrics.append(item)
    for v in lt.get("vocalise_and_humming", []):
        lyrics.append({"start": v["start"], "end": v["end"], "text": "♪ " + v["type"],
                       "kind": "vocalise"})
    lyrics.sort(key=lambda x: x["start"])

    downbeat = {b["bar"]: b["t"] for b in bg["downbeats"]}
    names = [("Intro A", 1), ("Intro B", 8), ("Breath", 16), ("Verse 1", 17), ("Verse 2", 25),
             ("Hook", 41), ("Interlude", 55), ("Breakdown", 61), ("Build", 65), ("Drop", 67),
             ("Outro", 105)]
    dur = audio_duration(d, video)
    sections = []
    for i, (name, bar) in enumerate(names):
        end = downbeat[names[i + 1][1]] if i + 1 < len(names) else dur
        sections.append({"name": name, "start": round(downbeat[bar], 3), "end": round(end, 3)})
    info = {
        "title": "望明月 Moongazing",
        "video": str(video),
        "srt": str(srt),
        "duration": round(dur, 3),
        "video_duration": round(ffprobe_duration(video), 3),
        "bpm": bg["bpm_summary"]["median_bpm_whole_song"],
        "beats": [round(b["t"], 3) for b in bg["beats"] if b["t"] < dur],
        "downbeats": [round(b["t"], 3) for b in bg["downbeats"] if b["t"] < dur],
        "sections": sections,
        "notes": "Beats/sections from moongazing/analysis/beatgrid.json (variable tempo, "
                 "outro beats after ~198 s are extrapolated). Verified: the public v10 video "
                 "audio is sample-aligned (lag 0) with the analysed recording.",
    }
    write(d, info, lyrics)


def orbital():
    song = "orbital-sunrise"
    d = KARAOKE / song
    # final cut with the original artwork (the committed release/ downloads have the earlier redraw)
    video = ROOT / "orbital-sunrise-video/video/out/uploads/Orbital_Sunrise_extended_original_artwork_1080p_x_12Mbps.mp4"
    preview = ROOT / "orbital-sunrise-video/release/extended/Orbital_Sunrise_extended_720p_h264.mp4"
    srt = ROOT / "youtube-subtitles/orbital-sunrise/orbital-sunrise.en.srt"
    cues = parse_srt(srt)
    tj = json.loads((ROOT / "orbital-sunrise-video/video/data/timing.json").read_text())
    dur = audio_duration(d, video)

    lyrics = []
    used = set()
    for ln in tj["lines"]:
        # the SRT cue that starts with this line (same start time) gives the on-screen text
        text = ln["text"]
        for i, c in enumerate(cues):
            if abs(c["start"] - ln["t0"]) < 0.06:
                used.add(i)
                shown = re.sub(r"\s*/?\s*\[[^\]]*\]", "", c["text"]).strip()
                # drop1's chopped vocal is captioned "Sun-rise… bring me home…"
                if shown and norm(shown) != norm(text) and not norm(text).startswith(norm(shown)):
                    text = shown.replace(" / ", " ")
                break
        lyrics.append({"start": ln["t0"], "end": ln["t1"], "text": text, "kind": "lyric",
                       "section": ln["sec"], "words": [[w[0], w[1]] for w in ln["words"]]})
    # text must read exactly as sung: the drop chops are "Sunrise, bring me home" (no "Orbital"),
    # and the caption styling ("Sun-rise…", "(but I'm)") is dropped
    for l in lyrics:
        if l["section"] == "drop1":
            l["text"] = "Sunrise, bring me home"
            l.pop("words", None)  # timing.json maps the hook's words onto the chops; not real word times
        elif norm(l["text"]) == norm("Off course but I'm home"):
            l["text"] = "Off course, but I'm home"
    # 1:45-1:55 is "sunrise ... home ... sunrise ... home" (per Jade); one cue, since the chops'
    # individual word times are not known
    late = [l for l in lyrics if l["section"] == "drop1" and l["start"] > 105]
    if late:
        merged = dict(late[0], end=late[-1]["end"], text="Sunrise… home… Sunrise… home…")
        lyrics = [l for l in lyrics if l not in late[1:]]
        lyrics[lyrics.index(late[0])] = merged
    # the final "home." (3:31) is in timing.json but is not sung in the final mix (per Jade)
    lyrics = [l for l in lyrics if not (norm(l["text"]) == "home" and l["start"] > 210)]
    lyric_norms = {norm(l["text"]) for l in lyrics} | {norm(l["text"]) for l in tj["lines"]}
    for i, c in enumerate(cues):
        if i in used:
            continue
        bare = norm(re.sub(r"\[[^\]]*\]", "", c["text"]))
        if any(bare and (bare == n or n.endswith(bare) or n.startswith(bare)) for n in lyric_norms):
            continue  # continuation of a sung line (e.g. "bring me home", "Home.")
        lyrics.append(dict(c, kind="caption"))
    lyrics.sort(key=lambda x: x["start"])

    beats = [b for b in tj["beats"] if b < dur]
    info = {
        "title": "Orbital Sunrise (extended)",
        "video": str(video),
        "preview_video": str(video),  # H.264, plays in Chrome
        "srt": str(srt),
        "duration": round(dur, 3),
        "video_duration": round(ffprobe_duration(video), 3),
        "bpm": tj["bpm"],
        "beats": beats,
        "downbeats": beats[::4],
        "sections": [{"name": s[0], "start": s[1], "end": s[2]} for s in tj["sections"]],
        "notes": "Lines/words/beats/sections from orbital-sunrise-video/video/data/timing.json "
                 "(keyed to the extended cut; its timemap is identity). Bars are assumed 4/4 "
                 "from the first beat. Non-sung SRT captions are kind=caption.",
    }
    write(d, info, lyrics)


def srt_time(t):
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def write(d, info, lyrics):
    # Karaoke subtitle track: the words as actually sung (e.g. Chinese lines in Chinese, not
    # their English translation), sung lines only.
    # Non-sung captions (e.g. Orbital's mission facts) are left out.
    if True:
        cues = [l for l in lyrics if l.get("kind") == "lyric"]
        out = "".join("%d\n%s --> %s\n%s\n\n" % (i + 1, srt_time(l["start"]), srt_time(l["end"]),
                                                 l.get("sung") or l["text"]) for i, l in enumerate(cues))
        (d / "sung.srt").write_text(out, encoding="utf-8")
        info["karaoke_srt"] = str(d / "sung.srt")
    d.mkdir(parents=True, exist_ok=True)
    (d / "song.json").write_text(json.dumps(info, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (d / "lyrics.json").write_text(
        "[\n" + ",\n".join(" " + json.dumps(l, ensure_ascii=False) for l in lyrics) + "\n]\n",
        encoding="utf-8")
    last = max(l["end"] for l in lyrics)
    n = {k: sum(1 for l in lyrics if l["kind"] == k) for k in ("lyric", "vocalise", "caption")}
    print(f"{d.name}: audio {info['duration']} s, video {info['video_duration']} s, "
          f"last cue ends {last} s, {n}, {len(info['beats'])} beats, {len(info['sections'])} sections")
    if last > info["video_duration"] + 0.5:
        print("  WARNING: subtitles run past the end of the video", file=sys.stderr)


if __name__ == "__main__":
    which = sys.argv[1:] or ["moongazing", "orbital-sunrise"]
    if "moongazing" in which:
        moongazing()
    if "orbital-sunrise" in which:
        orbital()
