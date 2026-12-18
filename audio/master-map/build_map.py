# Builds time_map.json (v3 -> -2sm) from measured anchors. Run from analysis/m2sm: /home/jade/Documents/video-toolkit/.venv/bin/python -I build_map.py
# Anchor sources: "stem" = an on/off event measured in both versions' demucs stems (events.py, fine.py; v3 side from
# analysis/v3/song_map.md); "voc" = vocal-stem envelope cross-correlation per lyric line (line_lag.py -> line_lag.log);
# "dtw" = chroma/onset DTW path (dtw.py). -2sm times are FULL-MIX times of inputs/Proof (-2sm).wav.
import json, os
# Anchors: (old time, new time, label, source). Read from anchors.json ([[old, new, label, source], ...]) when it exists;
# the list below is a made-up example. "voc" labels quote the line's first words ('...') so the forced-alignment
# onset of that word can be looked up in the lyric timing file.
A = [tuple(x) for x in json.load(open("anchors.json"))] if os.path.exists("anchors.json") else [  # old, new, label, source
    (0.00, 0.00, "file start", "stem"),
    (5.10, 4.85, "first hit", "stem"),
    (8.90, 8.67, "verse 1 'Paper boats along the gutter'", "voc"),
    (13.00, 12.70, "'Racing down to meet the rain'", "voc"),
    (28.90, 28.40, "chorus 'Every drop a little drummer'", "voc"),
    (33.00, 32.45, "'Calling out the street by name'", "voc"),
    (44.40, 43.80, "outro: band out", "stem"),
    (60.00, 59.20, "file end", "stem"),
]
OLD = os.environ.get("OLD_MASTER", "inputs/older version/song.wav")
NEW = os.environ.get("NEW_MASTER", "inputs/song (new).wav")
A.sort()
for (a, b, l, s), (c, d, m, t) in zip(A, A[1:]):
    assert d >= b, (l, m)
    sl = (d - b) / (c - a) if c > a else 1
    if not (0.85 < sl < 1.15): print(f"slope {sl:.3f} between {l!r} ({a}) and {m!r} ({c})")
LY = json.load(open("../../media/karaoke_v2/lyrics_timed.json"))
def m2(t):
    for (a, b, *_), (c, d, *_) in zip(A, A[1:]):
        if a <= t <= c: return b + (t - a) * (d - b) / (c - a) if c > a else b
    return None
out = {
    "about": f"Piecewise-linear map from old-master times ({OLD}) to new-master times ({NEW}, full-mix time).",
    "from": f"old: {OLD}",
    "to": f"new: {NEW}",
    "accuracy_s": "+/-0.05 at stem events, +/-0.1 at lyric lines in the body",
    "anchors": [{"v3": a, "m2sm": b, "label": l, "source": s} for a, b, l, s in A],
    # spans present in only one master, and musical / lyric changes between them: fill in per song, e.g.
    # {"v3": [154.10, 163.80], "m2sm_collapses_to": 153.45, "flag": "NO COUNTERPART: ...", "what": "..."}
    "only_in_v3": [],
    "only_in_m2sm": [],
    "content_changes": [],
    "lyric_lines": [],
    "downbeats_m2sm": json.load(open("downbeats.json")) if os.path.exists("downbeats.json") else [],
    "downbeats_note": "Beat-tracker beats (features_mix.json) phase-locked to a measured hit in each section, every 4th beat [G]. Bar ~2.42 s.",
}
# Each lyric anchor also gets the -2sm forced-alignment onset of its first word (media/karaoke_v2/lyrics_timed.json).
# v3's line starts come from whisper and often sit 0.3-1.0 s before the sung onset (whisper stretches a word back over
# the breath before it); the audio map keeps that offset, `remap.py --snap` replaces it with the -2sm word onset.
import re
W = [(w["s_full"], re.sub(r"[^a-z']", "", w["w"].lower().replace("’", "'"))) for l in LY["lines"] for w in l["words"]]
for a in out["anchors"]:
    if a["source"] != "voc": continue
    q = re.search(r"'(.+)'", a["label"].replace("’", "'"))
    if not q: continue
    first = re.sub(r"\(.*?\)\s*", "", q.group(1)).split()
    if not first: first = q.group(1).strip("()").split()
    norm = lambda w: re.sub(r"[^a-z']", "", w.lower())
    w0 = norm(first[0]); w1 = norm(first[1]) if len(first) > 1 else None; x = m2(a["v3"])
    c = [W[i][0] for i in range(len(W)) if W[i][1] == w0 and abs(W[i][0] - x) < 2.5 and (w1 is None or (i + 1 < len(W) and W[i + 1][1] == w1))]
    if c:
        t = min(c, key=lambda t: abs(t - x)); a["m2sm_sung_onset"] = round(t, 2); a["first_word"] = w0
for l in LY["lines"]:
    out["lyric_lines"].append({"text": l["text"], "m2sm_start": l["start_full"], "m2sm_end": l["end_full"], "backing": l["backing"], "whisper": l["whisper"]})
json.dump(out, open("time_map.json", "w"), indent=1, ensure_ascii=False)
print("anchors", len(A))
