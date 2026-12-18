#!/usr/bin/env python3
"""Word-timed lyrics for the song, in SONG time = FILM time (the final film plays the song from t = 0).

    python3 build_lyrics_v6.py

In : media/karaoke_v2/lyrics_timed.json (word timing; full-mix fields *_full)
     inputs/karaoke/kept_lead.json (optional; lines where the karaoke track keeps the lead vocal -> "listen" style)
Out: lyrics_v6_timed.json, lyrics_v6_timed.txt (next to this file)

Patches applied on top of the source timing (fill in for your song; the values below are a made-up example):
  * BRIDGE: lines whose words were re-sung in an edit -> new text, new word onsets, end of the last word.
  * CORRECT: word onsets where the source timing disagreed with forced alignment on the lead stem.
  * LINE_END: held last words whose line end must move with the corrections.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "media", "karaoke_v2", "lyrics_timed.json")
KEPT = os.path.join(ROOT, "inputs", "karaoke", "kept_lead.json")
OUT = os.path.join(HERE, "lyrics_v6_timed.json")
SONG = os.environ.get("SONG_WAV", "inputs/song.wav")
DURATION = float(os.environ.get("SONG_DURATION", "268.40"))

# --- replaced lines: old text -> (new text, [(word, onset)], end of the last word). Example (made up):
BRIDGE = {
    "Paper boats along the gutter": (
        "Paper boats along the river",
        [("Paper", 8.50), ("boats", 8.95), ("along", 9.40), ("the", 9.90), ("river", 10.10)], 11.80),
}

# --- corrected onsets: (word, source onset) -> new onset. Example (made up):
CORRECT = {
    ("Racing", 12.50): 12.62,
}
# held last words whose line end must move with the corrections (line first-word onset -> new end of last word)
LINE_END = {}

# Lines where the karaoke track keeps the lead vocal, used until inputs/karaoke/kept_lead.json exists.
KEPT_DEFAULT = []


def norm(s):
    return re.sub(r"[^a-z ]", "", s.lower().replace("’", "'").replace("'", "")).split()


def kept_lines():
    """-> (texts, sung time ranges, source). The AL-audio json lists each kept line with the spans where its words
    are sung; words whose onset falls in one of those spans get the listen style (text matching is the fallback)."""
    if not os.path.exists(KEPT):
        return KEPT_DEFAULT, [], "default (KEPT_DEFAULT)"
    d = json.load(open(KEPT))
    items = d if isinstance(d, list) else d.get("kept_lead") or d.get("lines") or []
    texts, spans = [], []
    for it in items:
        if isinstance(it, str):
            texts.append(it)
            continue
        texts.append(it.get("text") or it.get("line") or "")
        spans += [tuple(x) for x in it.get("sung", [])]
    return [x for x in texts if x], spans, os.path.relpath(KEPT, ROOT)


def main():
    d = json.load(open(SRC))
    lines = []
    for L in d["lines"]:
        text = L["text"]
        words = [{"w": w["w"], "s": w["s_full"], "e": w["e_full"], **({"i": w["i"]} if "i" in w else {})} for w in L["words"]]
        if text in BRIDGE:
            text, ws, end = BRIDGE[text]
            words = [{"w": w, "s": s} for w, s in ws]
            words[-1]["e"] = end
        else:
            first = words[0]["s"]
            for w in words:
                k = (w["w"], round(w["s"], 2))
                if k in CORRECT:
                    w["s"] = CORRECT[k]
            if round(first, 2) in LINE_END:
                words[-1]["e"] = LINE_END[round(first, 2)]
        nl = {"section": L["section"], "text": text, "words": words,
              "backing": L.get("backing", False), "whisper": L.get("whisper", False)}
        if "unsure" in L and not L["section"].startswith("Chorus"):   # the chorus doubts are resolved above
            nl["unsure"] = L["unsure"]
        lines.append(nl)
    # contiguous highlight inside a line; clamp ends before the next line
    for i, L in enumerate(lines):
        ws = L["words"]
        for k in range(len(ws) - 1):
            ws[k]["e"] = ws[k + 1]["s"]
        nxt = lines[i + 1]["words"][0]["s"] - 0.05 if i + 1 < len(lines) else DURATION
        ws[-1]["e"] = round(min(max(ws[-1]["e"], ws[-1]["s"] + 0.2), nxt), 3)
        for w in ws:
            w["s"], w["e"] = round(w["s"], 3), round(w["e"], 3)
        assert all(ws[k]["s"] < ws[k]["e"] for k in range(len(ws))), L["text"]
        if i:
            assert ws[0]["s"] > lines[i - 1]["words"][-1]["e"] - 1e-6, L["text"]
    # listen (kept lead) words
    kept, spans, kept_src = kept_lines()
    for L in lines:
        for w in L["words"]:
            if any(a0 - 0.15 <= w["s"] <= a1 for a0, a1 in spans):
                w["listen"] = True
        toks = [norm(w["w"]) for w in L["words"]]
        flat = [t for ts in toks for t in ts]
        owner = [k for k, ts in enumerate(toks) for _ in ts]
        for kl in kept:
            q = norm(kl)
            for j in range(len(flat) - len(q) + 1):
                if q and flat[j:j + len(q)] == q:
                    for k in set(owner[j:j + len(q)]):
                        L["words"][k]["listen"] = True
        L["listen"] = all(w.get("listen") for w in L["words"])
        if L["whisper"]:
            L["listen"] = True
            for w in L["words"]:
                w["listen"] = True
        L["start"], L["end"] = L["words"][0]["s"], L["words"][-1]["e"]
    secs = [{"name": s["name"], "start": s["start_full"]} for s in d["sections"]]
    json.dump({"song": SONG, "timebase": "song time = film time (s)", "duration": DURATION, "kept_lead_source": kept_src,
               "kept_lead": kept, "kept_lead_sung": spans, "sections": secs, "lines": lines}, open(OUT, "w"), indent=1, ensure_ascii=False)
    with open(OUT.replace(".json", ".txt"), "w") as f:
        f.write("# word onsets in song time (= film time); [L] = listen (lead kept in the karaoke track)\n")
        for L in lines:
            tag = "[L] " if L["listen"] else ("[l] " if any(w.get("listen") for w in L["words"]) else "    ")
            f.write("%02d:%05.2f  %s%-58s %s\n" % (L["start"] // 60, L["start"] % 60, tag, L["text"],
                                                  " ".join("%s@%.2f" % (w["w"], w["s"]) for w in L["words"])))
    print("wrote", OUT, "| kept lead from", kept_src)


if __name__ == "__main__":
    main()
