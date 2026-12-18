# audio/ : timing, alignment, stems-to-notes, master mapping

Reusable audio-analysis tools gathered from the song/video projects. Everything here was copied verbatim with `cp -p`
(mtimes preserved); sources are read-only. Nothing is generalised yet: per-song data and paths are called out below.
No media, venvs, model weights or secrets are included. Exact per-file source paths and mtimes: see "Provenance" at the end.

## Which timing chain is canonical, and why
**`timing/` = halys-video/tools/audio (2026-11-14).** It is the only chain with a README run table, a venv/model setup recipe,
a beat grid (`beatgrid.py` + `grid_cfg.json`), two forced aligners fused with a per-word override file (`overrides.json`),
a verification step (click tracks) and plot/markdown outputs. holdfire's chain (2026-10-31) is its ancestor (halys `align.py`,
`asr_whisper.py`, `beat_this_run.py`, `ctc.py` are byte-identical to holdfire's where they exist); chaosmonkey's chain
(2026-11-16) is a duet/Mandarin adaptation of halys with no single-voice improvements to the core, and a different
section-wise `fuse.py`/`events.py`, so only its genuinely different pieces are kept in `timing-extras/chaosmonkey/`.

## Stem separation was removed (do not re-add)
Local separation (BS-RoFormer, htdemucs, Kim_Vocal_2 / MDX) creates artifacts, so `timing/stems.py` and `retime-orbital/vocal_stem.py`
were deleted. Stems come from Suno's stem separation (Suno MCP `audio-stems-create`: `two` = vocals + instrumental, `twelve` = 12 parts).
Scripts that mention `vocals_demucs`, `vocal_stem.py` or BS-RoFormer in comments/filenames (`timing/fuse.py`, `features.py`, `retime-orbital/retime.py`,
`timing-extras/chaosmonkey/`, `master-map/`, `notes/`) are historical: point them at the Suno stems or drop the second-stem (`dm`) pass.
`mandarin-english/*` now read `work/stems/vocals.wav` (was a demucs path).

## Recommended run order (the `timing/` chain; full table with outputs in `timing/README.md`)
Layout it expects (project root = ROOT, scripts in `tools/audio/`): `inputs/<song>.wav`, `work/`, `analysis/`, `docs/`.
1. Get Suno stems (Suno MCP `audio-stems-create`) -> `work/stems/vocals.wav` + `instrumental.wav` (local separation was removed on purpose; see note below)
2. `features.py` (5 ms envelopes, band flux, loudness)
3. `beat_this_run.py` (neural beats/downbeats) -> `beatgrid.py` (variable-tempo bar grid; `grid_cfg.json`)
4. `asr_whisper.py <vocals.wav> rf` (Whisper large-v3 word times; cross-check, no lyric prompt)
5. `align.py <stem> <tag>` (global NeMo CTC via `ctc.py` + MMS wav2vec2 pass) on `vocals` (the old second `vocals_demucs` pass is gone with local separation; trim `dm` from `fuse.py` `STEMS`)
6. `fuse.py` (merge aligners; hand decisions in `overrides.json`) -> `events.py` (non-vocal hits/transitions)
7. `build_timing.py` -> `analysis/timing.json`; `verify.py` (click tracks); `build_timing.py` again
8. `plot_overview.py`, `build_md.py` (AUDIO_MAP.md), optional `plot_lines.py`
For a duet or Mandarin song: swap in `timing-extras/chaosmonkey/align.py` (MMS_FA, pinyin) and `singer.py`.
For extra independent checking: `timing-extras/holdfire/{verify_lines,spotcheck,syllable_onsets,asr_parakeet,ctc_global}.py`.
For a quick YAML-driven song: use `timing-lite/` instead of the whole chain.

## Tool table
Status: **ready** = runs on a new song with only config/data edits; **needs generalising** = song-specific constants/paths in code;
**pattern only** = read and adapt, do not run as is.

| Subfolder/file | What it does | Copied from (mtime) | Dependencies | Hardcoding to change for a new song | Status |
|---|---|---|---|---|---|
| `dub-comp/` | compare several human-dub vocal takes against a Suno lead stem per lyric line (locate on the song timeline, lyrics/pitch/timing/breaks/sustain scores, picks, retake list, audition clips, comped vocal + mix); see `dub-comp/README.md` | written in the toolkit 2026-12-15 (first run: proof/work/dub) | torch+CUDA, torchaudio MMS_FA, faster-whisper, torchcrepe, librosa, soundfile, ffmpeg | none: one config JSON per song | ready |
| `timing/features.py` | 5 ms onset/RMS envelopes, band flux, loudness -> npz | same | librosa, scipy, pyloudnorm | docstring only (HALYS) | ready |
| `timing/beat_this_run.py`, `beatgrid.py`, `grid_cfg.json` | neural beats -> variable-tempo bar grid with anchors | same | beat_this (CPJKU), torch | `grid_cfg.json` segments/bar anchors are per song | ready (config) |
| `timing/asr_whisper.py` | faster-whisper large-v3 word timestamps on a stem | same | faster-whisper (HF cache) | none | ready |
| `timing/align.py`, `ctc.py` | global forced alignment: NeMo conformer-CTC via sherpa-onnx + MMS wav2vec2 | same | sherpa-onnx, kaldi-native-fbank, torchaudio; NeMo conformer model in `work/models` (curl line in README) | reads lines from `sung.py` | ready (after `sung.py`) |
| `timing/sung.py` | the lyric sheet as sung: aligner spellings, syllables, singer | same | none | ENTIRE FILE is per-song data (Halys words, ALIGN/DISPLAY maps) | needs generalising (data) |
| `timing/fuse.py` | merge aligner outputs + vocal onsets with `overrides.json` hand decisions | same | numpy, scipy | `overrides.json` is per-song | ready (config) |
| `timing/events.py` | non-vocal events (hits, risers, transitions) in search windows | same | numpy, librosa | search windows inside the file are per-song | needs generalising |
| `timing/build_timing.py` | assemble `analysis/timing.json` (sections, lines, words, beats, frame24) | same | numpy | SRC path, section table, 'Halys' strings | needs generalising |
| `timing/verify.py` | click tracks + `verification.json` to check alignment by ear/numbers | same | soundfile, numpy | SRC path | needs generalising |
| `timing/plot_overview.py`, `plot_lines.py` | overview figure and per-line word review plots | same | matplotlib | title string | ready |
| `timing/build_md.py` | writes `docs/AUDIO_MAP.md` from timing.json | same | none | prose mentions Halys file and 121.84 s | needs generalising |
| `timing/README.md` | the original run table + venv recipe (verbatim) | same | | | reference |
| `timing/overrides.json` | example hand overrides (word times with reasons) | same | | per-song | example data |
| `timing-extras/chaosmonkey/align.py` | MMS_FA two-pass alignment incl. echoes, Mandarin via pinyin | `/home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/` (2026-11-16) | torchaudio MMS_FA, pypinyin | MMS_FA from ~/.cache/torch/hub; reads its own `sung.py` (not copied; use halys-style one) | needs generalising |
| `timing-extras/chaosmonkey/fuse.py`, `events.py` | per-section sequential re-alignment with inline echoes; richer event classes (hits, fills, chops, suona, risers, width/filter) | same | numpy, scipy, librosa | section/event tables, stem names | pattern only |
| `timing-extras/chaosmonkey/singer.py` | LDA singer ID (two timbres) + F0 | same | numpy (own LDA), soundfile, librosa | labels come from its `sung.py` | pattern only |
| `timing-extras/chaosmonkey/energy.py`, `onsets.py` | per-stem RMS/width/centroid/rolloff; drum/other onsets + band descriptors | same | numpy, librosa | stem paths | ready |
| `timing-extras/chaosmonkey/greedy.py`, `local_align.py`, `check_stems.py` | diagnostics: free CTC decode, window re-align, supplied-vs-song stem drift check | same | torch | stem filenames | ready (diagnostic) |
| `timing-extras/chaosmonkey/README.md` | chaosmonkey's own run table (verbatim); venv was halys's | same | | | reference |
| `timing-extras/holdfire/asr_parakeet.py` | independent local ASR: parakeet-tdt-0.6b-v2 int8 ONNX via sherpa-onnx | `/home/jade/Documents/1-music-shipped/holdfire/tools/audio/` (2026-10-31) | sherpa-onnx 2.0, librosa; model from k2-fsa release `asr-models` | model dir | ready |
| `timing-extras/holdfire/ctc_global.py` | one global Viterbi CTC pass of the whole sung script (cannot put a line in the wrong chorus) | same | sherpa-onnx NeMo CTC | imports `sung`, `ctc` | ready (with sung.py) |
| `timing-extras/holdfire/transcribe_song.py`, `verify_lines.py`, `spotcheck.py`, `syllable_onsets.py` | independent checks: windowed whole-song ASR, per-line re-transcribe score, plosive onset spot-check on a second stem, syllable-onset candidates | same | faster-whisper, parakeet, librosa | stem paths, `sung`/`textnorm` imports | ready (with sung.py) |
| `timing-extras/holdfire/stt.py` | Workers AI Whisper turbo on <=30 s windows, logs spend | same | `cf`/`cfauth` helpers from holdfire tools/gen (NOT copied; token never printed) | genlog/ledger paths | pattern only |
| `timing-extras/holdfire/textnorm.py`, `voices.py`, `hits.py` | token normalisation shared by aligners; per-line voice clustering; count-word hit detector | same | numpy, librosa | hits.py is Hold Fire specific | textnorm ready; others pattern only |
| `timing-extras/holdfire/retime_v2.py` + `retime_v2_cfg.json` | retime a finished timing.json to a new, differently-drifting render of the same song via anchors | same | numpy | cfg anchors, absolute paths | pattern only |
| `timing-lite/` (`align, ctc_align, analyze, features, acoustics, build_timing, check_timing, audio_checks`.py, `corrections.yaml`, `sections_params.yaml`, `REPORT.md`, `lyrics.lrc`) | lighter YAML-driven chain: Suno alignment + MMS CTC + stable-ts reconciled with vocal features -> `lyrics_words.json`, `.lrc`, `sections.yaml`; listening snippets | `/home/jade/Documents/secondlaw/second-law/timing/` (2026-11-27/28) | torchaudio MMS_FA, stable-ts, librosa, pyyaml | `inputs/lyrics.txt`, `inputs/stems/vocals.wav`, Suno alignment json in `raw/`, the two yaml files; REPORT.md/lyrics.lrc are example outputs | ready (cleanest to adapt) |
| `mandarin-english/` (`align, ctc_align, transcribe, transcribe_windows, assemble_lyrics, arbitrate, refine_lyrics`.py) | Mandarin+English lyric chain: faster-whisper (en+zh) -> stable-ts and MMS CTC (pypinyin) per line -> arbitrate against vocal onsets -> assemble `lyrics_timed.json` | `/home/jade/Documents/vibesong/tools/` (2026-10-14) | stable_whisper, faster-whisper, pypinyin, torchaudio, librosa, imageio_ffmpeg | whisper HF cache path under /home/jade/.cache, demucs vocals path `work/demucs/htdemucs_ft/song/vocals.wav`, `work/*.json` names, lyric-line windows | needs generalising |
| `transcribe/transcribe.py` | `transcribe.py <wav> <out.json>`: faster-whisper large-v3 word timestamps | `/home/jade/Documents/proof/analysis/` (2026-11-22) | faster-whisper | none | ready |
| `notes/build_notes.py`, `verify_slots.py`, `README.md` | merge Suno stem MIDI downloads into `song_notes.json` + `.mid` with audio confidence per note; sixteenth-slot verification | `/home/jade/Documents/proof/media/audio/notes/` (2026-11-30) | mido (path to a mido install is argv[1]), librosa, numpy | STEMS table (Suno stem MIDI filenames + clip ids), `media/audio/notes/` and `analysis/m2sm/stems/...` paths, master wav name; README documents Suno quirks (0.151 s grid, 120 BPM tick base) | needs generalising |
| `master-map/dtw.py`, `remap.py`, `build_map.py`, `line_lag.py` | map times between two masters of the same song (e.g. re-generated or pitch-shifted): chroma DTW -> anchors -> `time_map.json`; `remap.py` converts times/shots.js; `line_lag.py` per-window vocal-envelope lag | `/home/jade/Documents/proof/analysis/m2sm/` (2026-11-25) | librosa, numpy, soundfile | master wav paths in dtw.py (/home/jade/Documents/proof/inputs/...), anchor table in build_map.py, +2 semitone chroma rotation, shots.js format in remap | needs generalising (remap most reusable) |
| `retime-orbital/timing_edit.py` | edit/check timing.json (beats, sections, lines, words) for an alternate/longer mix | `/home/jade/Documents/1-music-shipped/orbital-sunrise-video/tools/` (2026-10-04) | numpy, faster-whisper | `video/data/timing.json` layout | pattern only |
| `retime-orbital/compare_mix.py` | map song time between two mixes by log-spectrum matching | same | numpy, ffmpeg | CLI args only | ready |
| `retime-orbital/retime.py`, `timemap.py`, `ritardando.py` | retime film data via editmap; install ritardando timemap; synthesize a slowing outro | same | numpy, scipy, librosa, sherpa-onnx, ffmpeg | Orbital Sunrise paths and NEW_LINES | pattern only |
| `sfx-dsp/dsp.py` | numpy/scipy synth + filters + synthetic reverb + BS.1770-4 loudness/true peak | `/home/jade/Documents/halys-video/tools/audio/sfx/` (2026-11-14) | numpy, scipy | none (docstring) | ready |

## Not copied (and why)
- chaosmonkey `build_timing/build_md/verify/stems/features/asr_whisper/beat_this_run/sung/plots` and `timing_v4.py`, `yes_*_v4.py`: near-duplicates of halys files or hand-set Chaos Monkey data (`/home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/`).
- holdfire `sfx.py`, `sfx_t2.py` (65/47 KB project SFX builders), `lipsync_v2_check.py`, `vocal_stem_mdx.py` (a path variant of retime-orbital/vocal_stem.py), `lyrics.py`, `onset_envs.py`, `t2_events.mjs`.
- halys `sfx/` builders (`build_layer*, gen_sources*, sounds.py`): song-specific cue libraries; only `dsp.py` kept. rewind-take-two's `tools/sfx/dsp.py` (2026-10-11) is an older variant of the same file.
- vibesong tools for beat grids/keys/cutscenes/etc. (`beatgrid*, key_track, sections, final_grid, ...`): the halys grid supersedes them.
- Models: NeMo conformer, whisper, MMS_FA, parakeet all download or live in other projects; see dependency column.
- The old halys venv is gone; scripts now point at the toolkit env `/home/jade/Documents/video-toolkit/.venv` (2026-12-07). Cross-imports `sung`/`ctc` (timing-extras -> `timing/`) are wired by an appended `sys.path` entry; `timing-extras/holdfire/stt.py` finds `cf` in `gen/cloudflare/`. Note `sung.py` is per-song data: a song's own `sung.py` earlier on the path wins.

## Provenance (every copied file: destination, source, source mtime)
| Destination (under audio/) | Source | mtime |
|---|---|---|
| timing/features.py | /home/jade/Documents/halys-video/tools/audio/features.py | 2026-11-14 |
| timing/beat_this_run.py | /home/jade/Documents/halys-video/tools/audio/beat_this_run.py | 2026-11-14 |
| timing/beatgrid.py | /home/jade/Documents/halys-video/tools/audio/beatgrid.py | 2026-11-14 |
| timing/asr_whisper.py | /home/jade/Documents/halys-video/tools/audio/asr_whisper.py | 2026-11-14 |
| timing/align.py | /home/jade/Documents/halys-video/tools/audio/align.py | 2026-11-14 |
| timing/ctc.py | /home/jade/Documents/halys-video/tools/audio/ctc.py | 2026-11-14 |
| timing/fuse.py | /home/jade/Documents/halys-video/tools/audio/fuse.py | 2026-11-14 |
| timing/events.py | /home/jade/Documents/halys-video/tools/audio/events.py | 2026-11-14 |
| timing/build_timing.py | /home/jade/Documents/halys-video/tools/audio/build_timing.py | 2026-11-14 |
| timing/verify.py | /home/jade/Documents/halys-video/tools/audio/verify.py | 2026-11-14 |
| timing/plot_overview.py | /home/jade/Documents/halys-video/tools/audio/plot_overview.py | 2026-11-14 |
| timing/plot_lines.py | /home/jade/Documents/halys-video/tools/audio/plot_lines.py | 2026-11-14 |
| timing/build_md.py | /home/jade/Documents/halys-video/tools/audio/build_md.py | 2026-11-14 |
| timing/sung.py | /home/jade/Documents/halys-video/tools/audio/sung.py | 2026-11-14 |
| timing/grid_cfg.json | /home/jade/Documents/halys-video/tools/audio/grid_cfg.json | 2026-11-14 |
| timing/overrides.json | /home/jade/Documents/halys-video/tools/audio/overrides.json | 2026-11-14 |
| timing/README.md | /home/jade/Documents/halys-video/tools/audio/README.md | 2026-11-14 |
| sfx-dsp/dsp.py | /home/jade/Documents/halys-video/tools/audio/sfx/dsp.py | 2026-11-14 |
| timing-extras/chaosmonkey/align.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/align.py | 2026-11-16 |
| timing-extras/chaosmonkey/fuse.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/fuse.py | 2026-11-16 |
| timing-extras/chaosmonkey/events.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/events.py | 2026-11-16 |
| timing-extras/chaosmonkey/onsets.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/onsets.py | 2026-11-16 |
| timing-extras/chaosmonkey/energy.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/energy.py | 2026-11-16 |
| timing-extras/chaosmonkey/singer.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/singer.py | 2026-11-16 |
| timing-extras/chaosmonkey/greedy.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/greedy.py | 2026-11-16 |
| timing-extras/chaosmonkey/local_align.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/local_align.py | 2026-11-16 |
| timing-extras/chaosmonkey/check_stems.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/check_stems.py | 2026-11-16 |
| timing-extras/chaosmonkey/README.md | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/audio/README.md | 2026-11-16 |
| timing-extras/holdfire/asr_parakeet.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/asr_parakeet.py | 2026-10-31 |
| timing-extras/holdfire/ctc_global.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/ctc_global.py | 2026-10-31 |
| timing-extras/holdfire/stt.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/stt.py | 2026-10-31 |
| timing-extras/holdfire/transcribe_song.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/transcribe_song.py | 2026-10-31 |
| timing-extras/holdfire/verify_lines.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/verify_lines.py | 2026-10-31 |
| timing-extras/holdfire/spotcheck.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/spotcheck.py | 2026-10-31 |
| timing-extras/holdfire/syllable_onsets.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/syllable_onsets.py | 2026-10-31 |
| timing-extras/holdfire/textnorm.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/textnorm.py | 2026-10-31 |
| timing-extras/holdfire/voices.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/voices.py | 2026-10-31 |
| timing-extras/holdfire/hits.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/hits.py | 2026-10-31 |
| timing-extras/holdfire/retime_v2.py | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/retime_v2.py | 2026-10-31 |
| timing-extras/holdfire/retime_v2_cfg.json | /home/jade/Documents/1-music-shipped/holdfire/tools/audio/retime_v2_cfg.json | 2026-10-31 |
| timing-lite/acoustics.py | /home/jade/Documents/secondlaw/second-law/timing/acoustics.py | 2026-11-27 |
| timing-lite/align.py | /home/jade/Documents/secondlaw/second-law/timing/align.py | 2026-11-27 |
| timing-lite/analyze.py | /home/jade/Documents/secondlaw/second-law/timing/analyze.py | 2026-11-27 |
| timing-lite/audio_checks.py | /home/jade/Documents/secondlaw/second-law/timing/audio_checks.py | 2026-11-27 |
| timing-lite/build_timing.py | /home/jade/Documents/secondlaw/second-law/timing/build_timing.py | 2026-11-27 |
| timing-lite/check_timing.py | /home/jade/Documents/secondlaw/second-law/timing/check_timing.py | 2026-11-27 |
| timing-lite/ctc_align.py | /home/jade/Documents/secondlaw/second-law/timing/ctc_align.py | 2026-11-27 |
| timing-lite/features.py | /home/jade/Documents/secondlaw/second-law/timing/features.py | 2026-11-27 |
| timing-lite/corrections.yaml | /home/jade/Documents/secondlaw/second-law/timing/corrections.yaml | 2026-11-27 |
| timing-lite/sections_params.yaml | /home/jade/Documents/secondlaw/second-law/timing/sections_params.yaml | 2026-11-28 |
| timing-lite/REPORT.md | /home/jade/Documents/secondlaw/second-law/timing/REPORT.md | 2026-11-27 |
| timing-lite/lyrics.lrc | /home/jade/Documents/secondlaw/second-law/timing/lyrics.lrc | 2026-11-28 |
| mandarin-english/align.py | /home/jade/Documents/vibesong/tools/align.py | 2026-10-14 |
| mandarin-english/ctc_align.py | /home/jade/Documents/vibesong/tools/ctc_align.py | 2026-10-14 |
| mandarin-english/transcribe.py | /home/jade/Documents/vibesong/tools/transcribe.py | 2026-10-14 |
| mandarin-english/transcribe_windows.py | /home/jade/Documents/vibesong/tools/transcribe_windows.py | 2026-10-14 |
| mandarin-english/assemble_lyrics.py | /home/jade/Documents/vibesong/tools/assemble_lyrics.py | 2026-10-14 |
| mandarin-english/arbitrate.py | /home/jade/Documents/vibesong/tools/arbitrate.py | 2026-10-14 |
| mandarin-english/refine_lyrics.py | /home/jade/Documents/vibesong/tools/refine_lyrics.py | 2026-10-14 |
| transcribe/transcribe.py | /home/jade/Documents/proof/analysis/transcribe.py | 2026-11-22 |
| notes/build_notes.py | /home/jade/Documents/proof/media/audio/notes/build_notes.py | 2026-11-30 |
| notes/verify_slots.py | /home/jade/Documents/proof/media/audio/notes/verify_slots.py | 2026-11-30 |
| notes/README.md | /home/jade/Documents/proof/media/audio/notes/README.md | 2026-11-30 |
| retime-orbital/timing_edit.py | /home/jade/Documents/1-music-shipped/orbital-sunrise-video/tools/timing_edit.py | 2026-10-04 |
| retime-orbital/retime.py | /home/jade/Documents/1-music-shipped/orbital-sunrise-video/tools/retime.py | 2026-10-04 |
| retime-orbital/timemap.py | /home/jade/Documents/1-music-shipped/orbital-sunrise-video/tools/timemap.py | 2026-10-04 |
| retime-orbital/compare_mix.py | /home/jade/Documents/1-music-shipped/orbital-sunrise-video/tools/compare_mix.py | 2026-10-04 |
| retime-orbital/ritardando.py | /home/jade/Documents/1-music-shipped/orbital-sunrise-video/tools/ritardando.py | 2026-10-04 |
| master-map/dtw.py | /home/jade/Documents/proof/analysis/m2sm/dtw.py | 2026-11-25 |
| master-map/remap.py | /home/jade/Documents/proof/analysis/m2sm/remap.py | 2026-11-25 |
| master-map/build_map.py | /home/jade/Documents/proof/analysis/m2sm/build_map.py | 2026-11-25 |
| master-map/line_lag.py | /home/jade/Documents/proof/analysis/m2sm/line_lag.py | 2026-11-25 |
