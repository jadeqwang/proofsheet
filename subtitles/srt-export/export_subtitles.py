#!/usr/bin/env python3
"""Export the final cut's aligned lyrics as plain UTF-8 SRT and WebVTT."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / "work/engine/analysis/lyrics_timing.json"

# A None word bound means the start/end of the original lyric line. Splits
# follow actual word/character onsets, including the repeated 'I think of you'.
# English translations of the Mandarin follow the film's glosses; the final
# line spells out the head-lowering gesture that its abbreviated gloss omits.
SEGMENTS = [
    ("L01", None, None, None, "冬日的柳树纤细，"),
    ("L02", None, None, None, "柳条朴素而笔直；"),
    ("L03", None, None, None, "西湖的风在水面轻唱，"),
    ("L04", None, None, None, "如抚平丝绸。午后将尽，"),
    ("L05", None, None, None, "在茶馆里，看着"),
    ("L06", None, None, None, "雪水烹成的茶。那句诗——"),
    ("L07", 0, 5, "I raise my cup to invite the bright Moon;", "举杯邀明月，"),
    ("L07", 5, None, "with my shadow, we make three.", "对影成三人。"),
    ("L08", 0, 4, "I think of you—", "我思念你——"),
    ("L08", 4, None, "homesick with waning", "思乡时，伴着渐亏的"),
    ("L09", None, None, None, "月亮与寂寞的酒。"),
    ("L10", 0, 4, "The moon wanes, the wine is cold—", "月缺酒寒，"),
    ("L10", 4, None, "I miss you.", "我思念你。"),
    ("L11", 0, 4, "I think of you,", "我思念你，"),
    ("L11", 4, None, "I think of you.", "我思念你。"),
    ("L12", None, None, "I raise my cup to invite the bright Moon.", "举杯邀明月。"),
    ("L13", None, None, None, "月亮与寂寞的酒。"),
    ("L14a", None, None, "I raise my head and gaze at the bright Moon,", "举头望明月，"),
    ("L14b", None, None, "I lower my head and think of home.", "低头思故乡。"),
]


def timestamp(seconds, separator):
    total = round(seconds * 1000)
    whole, ms = divmod(total, 1000)
    minutes, sec = divmod(whole, 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour:02d}:{minute:02d}:{sec:02d}{separator}{ms:03d}"


def wrap_caption(body):
    if len(body) <= 42:
        return body
    words = body.split()
    pairs = [(" ".join(words[:i]), " ".join(words[i:]))
             for i in range(1, len(words))]
    pair = min(pairs, key=lambda p: abs(len(p[0]) - len(p[1])))
    if max(map(len, pair)) > 42:
        raise ValueError(f"Caption needs a shorter phrase: {body}")
    return "\n".join(pair)


def build_cues(data):
    lines = {line["id"]: line for line in data["lines"]}
    if set(lines) != {s[0] for s in SEGMENTS}:
        raise ValueError("The lyric line IDs changed; review the export translations.")
    cues = []
    for ident, first, stop, english, chinese in SEGMENTS:
        line = lines[ident]
        a = line["start"] if first is None else line["words"][first]["start"]
        b = line["end"] if stop is None else line["words"][stop]["start"]
        if ident == "L14b":
            # The final word 乡 continues through the documented falsetto tail.
            tail = next(v for v in data["vocalise_and_humming"]
                        if v["type"] == "Falsetto flip / decaying 乡 tail")
            b = tail["end"]
        english = english or line["text"]
        original = line["text"] if first is None and stop is None else (
            chinese if line["lang"] == "zh" else english
        )
        cues.append({"id": ident, "start": a, "end": b, "original": original,
                     "en": english, "zh-Hans": chinese,
                     "bilingual": chinese + "\n" + english})
    for i, cue in enumerate(cues):
        if not 0 <= cue["start"] < cue["end"] <= 215.209:
            raise ValueError(f"Invalid time interval: {cue}")
        if i and cue["start"] < cues[i - 1]["end"]:
            raise ValueError(f"Overlapping cues: {cues[i-1]} / {cue}")
    return cues


def main():
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    cues = build_cues(data)
    for language in ("original", "en", "zh-Hans", "bilingual"):
        for suffix, sep in (("srt", ","), ("vtt", ".")):
            blocks = []
            for i, cue in enumerate(cues, 1):
                body = cue[language]
                if language != "bilingual":
                    body = wrap_caption(body)
                blocks.append(f"{i}\n{timestamp(cue['start'], sep)} --> "
                              f"{timestamp(cue['end'], sep)}\n{body}")
            content = ("WEBVTT\n\n" if suffix == "vtt" else "")
            content += "\n\n".join(blocks) + "\n\n"
            path = OUT / f"moongazing-{language}.{suffix}"
            path.write_text(content, encoding="utf-8", newline="\n")
            print(f"{path.relative_to(ROOT)}: {len(cues)} cues")


if __name__ == "__main__":
    main()
