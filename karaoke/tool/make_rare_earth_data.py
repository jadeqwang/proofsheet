#!/usr/bin/env python3
"""Write karaoke/rare-earth/song.json, lyrics.json and sung.srt (sibling of make_song_data.py, which it reuses).

    python3 tool/make_rare_earth_data.py

Words and line times: rare-earth/work/align.json (scripts/align_lyrics.py: the 26 canonical lines force-aligned to the
LEAD stem of the -2 semitone recording). Beats and sections: rare-earth-alt-pop/analysis/songmap_m2/audio.json if present.
Only what the lead vocal sings becomes a kind=lyric cue (and so a sung.srt cue); the two wordless stretches are
kind=vocalise hints. No on-screen facts/labels are included. Never touches marks.json.
"""
import json
from pathlib import Path
from make_song_data import KARAOKE, write

import os
RE = Path(os.environ.get("RARE_EARTH_ALT_POP", "/home/jade/Documents/rare-earth-alt-pop"))   # per-song project dir (env override)
d = KARAOKE / "rare-earth"
al = json.loads((d / "work/align.json").read_text())
texts = json.loads((d / "work/lines.json").read_text())["lines"]
# line 20 ("... looking for a friend", 2nd time): the word is held on E4 until ~90.85, then the voice runs up wordlessly
# (to D5, until ~94.6) into the solo section. Line 25 ("How could we be alone", last): the word is held on E4 and
# becomes the wordless vocalise of the final section.
END_CAP = {20: 90.85, 25: 143.9}
# Word starts moved by hand to the onset seen in the lead stem (energy + pitch), where CTC put them late:
# "alone" starts on its first syllable (the D4 before the C4), "on" / "up" start right after the "p" of "Keep".
WORD_FIX = {(9, "alone"): 38.75, (25, "alone"): 142.78, (12, "on"): 63.93, (13, "up"): 67.65}
lyrics = []
for li, text in enumerate(texts):
    ws = [o for o in al if o["line"] == li]
    end = min(ws[-1]["end"], END_CAP.get(li, 1e9))
    text = text[0].upper() + text[1:]
    lyrics.append({"start": round(ws[0]["t"], 3), "end": round(end, 3), "text": text, "kind": "lyric",
                   "words": [[WORD_FIX.get((li, o["word"]), round(o["t"], 3)), o["word"]] for o in ws]})
lyrics.append({"start": 90.85, "end": 94.6, "text": "♪ wordless run out of \"friend\" (lead stem; kept by marks.json)", "kind": "vocalise"})
lyrics.append({"start": 143.5, "end": 158.5, "text": "♪ wordless vocalise, final section (backing stem; lead fades out 143.5-149)", "kind": "vocalise"})
lyrics.sort(key=lambda x: x["start"])

import subprocess
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     str(d / "source.wav")], text=True))
video = RE / "out/rare_earth_alt_pop_yt.mp4"      # the film cut to this audio; live layout: render.py --video .../rare_earth_alt_pop_live.mp4 --suffix _live
info = {"title": "Rare Earth (alt-pop, −2 st)", "video": str(video),
        "srt": str(d / "sung.srt"), "duration": round(dur, 3),
        "video_duration": round(dur, 3), "end_fade_s": 0.6, "bpm": None, "beats": [], "downbeats": [], "sections": [],
        "notes": "Audio: rare-earth-alt-pop/inputs/Rare Earth (-2 sm).wav. Lines/words: work/align.json (CTC on the lead "
                 "stem). end_fade_s: the recording stops dead at -34 dB; the film fades its last 0.6 s, so the karaoke mix does too."}
m2 = RE / "analysis/songmap_m2/audio.json"
if m2.exists():
    m = json.loads(m2.read_text())
    info["bpm"] = m.get("bpm_start")
    info["beats"] = [round(b["t"], 3) for b in m["beats"] if b["t"] < dur]
    info["downbeats"] = [round(b["t"], 3) for b in m["beats"] if b.get("down") and b["t"] < dur]
    info["sections"] = [{"name": s["id"], "start": s["t"], "end": s["end"]} for s in m["sections"]]
    info["notes"] += " Beats/sections: analysis/songmap_m2/audio.json."
write(d, info, lyrics)
