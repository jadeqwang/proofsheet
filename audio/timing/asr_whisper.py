"""Local ASR with word timestamps: faster-whisper large-v3 (CTranslate2, GPU, fp16) on a vocal stem.
Two passes: unprompted (independent of the lyric sheet) and prompted with the lyric sheet (better spelling, but can
hallucinate repeats; used only for the text, never as the timing authority).
    .venv/bin/python tools/audio/asr_whisper.py work/stems/vocals.wav rf   -> work/asr/whisper_rf.json
"""
import json, os, sys
import torch  # noqa: F401  (loads the pip CUDA/cuBLAS/cuDNN libraries CTranslate2 needs)
from faster_whisper import WhisperModel
import numpy as np, soundfile as sf, librosa

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROMPT = ("The River Haylees, on the sixth year of the war. Lydians and Medes, slew each other on the shore. "
          "Thaylees foretold the sun would go dark. Throw down your blade.")
voc, tag = sys.argv[1], sys.argv[2]
model = WhisperModel('large-v3', device='cuda', compute_type='float16', download_root=os.path.join(ROOT, 'work/models/whisper'))
y, sr = sf.read(voc); y = y.mean(1) if y.ndim > 1 else y
y16 = librosa.resample(y, orig_sr=sr, target_sr=16000, res_type='soxr_hq').astype(np.float32)   # array input (avoids PyAV)
res = {}
for name, prompt in (('noprompt', None), ('prompt', PROMPT)):
    segs, info = model.transcribe(y16, language='en', word_timestamps=True, initial_prompt=prompt, beam_size=5,
                                  vad_filter=False, condition_on_previous_text=False, temperature=0.0)
    out = []
    for s in segs:
        out.append(dict(start=s.start, end=s.end, text=s.text.strip(),
                        words=[dict(w=w.word.strip(), start=round(w.start, 3), end=round(w.end, 3), p=round(w.probability, 3)) for w in s.words]))
        print(f'{name} {s.start:7.2f}-{s.end:7.2f} {s.text.strip()}', flush=True)
    res[name] = out
os.makedirs(os.path.join(ROOT, 'work/asr'), exist_ok=True)
json.dump(res, open(os.path.join(ROOT, f'work/asr/whisper_{tag}.json'), 'w'), indent=1)
