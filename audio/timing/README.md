# tools/audio: rebuilding the timing map

Builds `analysis/timing.json`, `analysis/verification.json`, `analysis/audio_overview.png`, `docs/AUDIO_MAP.md`, the stems in
`work/stems/` and the click tracks in `work/audio_check/` from `inputs/Halys (trailer version, -2 st).wav` (never modified).

Setup (once; the venv is gitignored). The GPU driver is CUDA 12.4, so torch comes from the cu124 index:

```
uv venv .venv --python 3.12
VIRTUAL_ENV=.venv uv pip install --index-url https://download.pytorch.org/whl/cu124 --extra-index-url https://pypi.org/simple torch==2.6.0 torchaudio==2.6.0
VIRTUAL_ENV=.venv uv pip install audioread librosa soundfile soxr scipy matplotlib pyloudnorm \
    sherpa-onnx kaldi-native-fbank onnxruntime-gpu faster-whisper "beat_this @ https://github.com/CPJKU/beat_this/archive/main.zip"
# NeMo conformer-CTC (for ctc.py):
mkdir -p work/models && curl -sSL https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-ctc-en-conformer-large.tar.bz2 | tar xj -C work/models
```

Run in order (`P=.venv/bin/python`):

| Step | Command | Writes |
|---|---|---|
| 1 | get Suno stems (Suno MCP `audio-stems-create`, mode `two` = vocals + instrumental, `twelve` = drums/bass/etc. too) | `work/stems/vocals.wav` + `instrumental.wav` (48 kHz, sample-aligned to `work/audio/song.wav`, which you write from the master; add `drums/bass/other.wav` from the twelve-stem split if you want `events.py`/`features.py` to use them) |
| 2 | `$P tools/audio/features.py` | `work/audio/env.npz`, `bandflux.npz`, `loudness.npz` |
| 3 | `$P tools/audio/beat_this_run.py` | `work/audio/beat_this.json` |
| 4 | `$P tools/audio/beatgrid.py` | `work/audio/grid.json` (segments and bar anchors: `grid_cfg.json`) |
| 5 | `$P tools/audio/asr_whisper.py work/stems/vocals.wav rf` | `work/asr/whisper_rf.json` |
| 6 | `$P tools/audio/align.py work/stems/vocals.wav rf` (the old second pass `... vocals_demucs.wav dm` has no stem now: `fuse.py` `STEMS` and `features.py` `SRC` still list `dm`/`vocals_demucs`; drop those entries, untested) | `work/asr/align_rf.json` (global NeMo + MMS passes) |
| 7 | `$P tools/audio/fuse.py` | `work/audio/words.json`, `vocal_onsets.npz`, `work/asr/local_align.json` (manual decisions: `overrides.json`) |
| 8 | `$P tools/audio/events.py` | `work/audio/events.json` |
| 9 | `$P tools/audio/build_timing.py` | `analysis/timing.json` |
| 10 | `$P tools/audio/verify.py` | `work/audio_check/click_check.wav`, `click_words.wav`, `analysis/verification.json` |
| 11 | `$P tools/audio/build_timing.py` (again, to copy the verification summary in) | `analysis/timing.json` |
| 12 | `$P tools/audio/plot_overview.py` | `analysis/audio_overview.png` |
| 13 | `$P tools/audio/build_md.py` | `docs/AUDIO_MAP.md` |
| opt. | `$P tools/audio/plot_lines.py [LINE ...]` | `work/audio_check/lines/line_NN.png` per-line word review plots |

Files: `sung.py` (the words as sung, aligner spellings, syllables), `ctc.py` (NeMo CTC aligner, copied from holdfire), `grid_cfg.json`
(grid segments, bar anchors, no-pulse stretches), `overrides.json` (hand-set word times with reasons). Search windows for events are in
`events.py`; every time inside them is measured. Steps 5 and 6 use the GPU; 

**Stem separation was removed from the toolkit on purpose** (`stems.py` BS-RoFormer/htdemucs deleted): local separation leaves artifacts. Stems come from Suno's own stem separation. Do not re-add a local separator.
