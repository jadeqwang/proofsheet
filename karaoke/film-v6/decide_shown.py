#!/usr/bin/env python3
"""Which lyric lines the karaoke film draws: only the words that aren't already on screen.

    python3 decide_shown.py

In : work/karaoke_v3/onscreen.json (tools/karaoke/onscreen_words.py: coverage of each line by the film's own lettering,
     drawn as text by the film's code, plus tesseract OCR of the frame for painted words)
Out: tools/karaoke/shown_lines.json  (make_karaoke_film.py draws only lines with show = true)

Rule: a line is hidden when >= 80 % of its words are on screen while it is sung; otherwise the WHOLE line is shown
(a fragment alone is harder to sing from than the full line). OVERRIDE holds the calls checked by eye on frames of the
current final (contact sheet: media/keyframes/r4/_al_karaoke/hidden_lines_r2.jpg); re-check them when the cut changes.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "work", "karaoke_v3", "onscreen.json")
OUT = os.path.join(HERE, "shown_lines.json")
HIDE_AT = 0.8

# line start (s) -> (show, why); calls checked by eye on frames of the current final. Example (made up):
OVERRIDE = {
    28.50: (False, "lettered on the wall behind her (baked into the clip; OCR missed the italic)"),
}
# words of a shown line that are lettered on screen while sung are left out; the rest keep their gold fill. Example:
DROP = {
    32.50: ["name"],
}
WHY = {}


def main():
    d = json.load(open(SRC))
    out = []
    for i, L in enumerate(d):
        k = round(L["start"], 2)
        if k in OVERRIDE:
            show, why = OVERRIDE[k]
        elif L["cov"] >= HIDE_AT:
            show, why = False, WHY.get(i) or ("lettered / caption on screen (%d%% of words%s)" % (
                round(100 * L["cov"]), "; not shown: " + " ".join(L["missing"]) if L["missing"] else ""))
        else:
            show = True
            seen = round(100 * L["cov"])
            why = "not on screen" if seen == 0 else "only part on screen (%d%%; missing: %s) - whole line shown" % (seen, " ".join(L["missing"]))
        r = {"start": L["start"], "end": L["end"], "text": L["text"], "listen": L["listen"], "coverage": L["cov"],
             "show": show, "why": why}
        if show and k in DROP:
            r["drop"] = DROP[k]
            r["why"] = why + "; shown without " + " ".join(DROP[k]) + " (lettered on screen)"
        out.append(r)
    json.dump({"rule": "hide when >= 80% of the line's words are on screen while sung (film lettering, captions, painted "
                       "words); else show the whole line; OVERRIDE = checked by eye", "lines": out},
              open(OUT, "w"), indent=1, ensure_ascii=False)
    for r in out:
        print("%7.2f  %-5s %s  [%s]" % (r["start"], "SHOW" if r["show"] else "hide", r["text"], r["why"]))
    print("shown %d, hidden %d -> %s" % (sum(r["show"] for r in out), sum(not r["show"] for r in out), OUT))


if __name__ == "__main__":
    main()
