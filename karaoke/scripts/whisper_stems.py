#!/usr/bin/env python
"""Transcribe stems with whisper large-v3 (no lyric prompt, so nothing is hallucinated from a prompt).
usage: whisper_stems.py OUTDIR name=path [name=path ...]      (run with a python that has faster_whisper + librosa)
Writes OUTDIR/<name>.json: segments with word times and probabilities."""
import json, sys, os, librosa
from faster_whisper import WhisperModel
out = sys.argv[1]
try:
    m = WhisperModel("large-v3", device="cuda", compute_type="float16")
    list(m.transcribe(librosa.load(sys.argv[2].split("=", 1)[1], sr=16000, mono=True, duration=5)[0])[0])
except Exception as e:
    print("cuda failed (%s); cpu" % e, flush=True)
    m = WhisperModel("large-v3", device="cpu", compute_type="int8", cpu_threads=20)
for a in sys.argv[2:]:
    name, path = a.split("=", 1)
    v, _ = librosa.load(path, sr=16000, mono=True)
    segs, _ = m.transcribe(v, language="en", word_timestamps=True, vad_filter=False, condition_on_previous_text=False, beam_size=5)
    res = []
    print("==", name, flush=True)
    for s in segs:
        res.append({"start": s.start, "end": s.end, "text": s.text, "no_speech": s.no_speech_prob, "avg_logprob": s.avg_logprob,
                    "words": [{"word": w.word, "start": w.start, "end": w.end, "p": w.probability} for w in (s.words or [])]})
        print(f"{s.start:7.2f}-{s.end:7.2f} [{s.avg_logprob:5.2f}] {s.text}", flush=True)
    json.dump({"segments": res}, open(os.path.join(out, name + ".json"), "w"), indent=1)
