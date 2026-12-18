# karaoke/ : stems, hand-marked karaoke mix, lyric burn-in

Copied verbatim (`cp -p`, mtimes preserved) from the projects named in each row; sources are read-only. No media, venv, or model
weights. Privacy: the karaoke videos on YouTube are unlisted
vocal-practice uploads; these tools are fine to reuse, the uploads are not to be bulk-processed.

## The main route (newest, Nov 2026): Suno stems + hand-marked mix
Layout the tools assume (ROOT = this folder, as in `/home/jade/Documents/1-music-shipped/karaoke/`):
`<song>/source.wav` (48 kHz), `<song>/stems/{instrumental,lead,backing}.wav`, `<song>/{song.json,lyrics.json,marks.json}`; python = the toolkit env.
1. **Stems come from Suno** (Suno MCP `audio-stems-create`), not from local separation. Map them to the three files the tools expect: `stems/instrumental.wav` = the `two`-mode instrumental stem; `stems/lead.wav` = the vocals stem and `stems/backing.wav` = the backing-vocals stem from a `twelve`-mode split (rename on download; resample to 48 kHz to match `source.wav`). Check they sum to `source.wav` (null test) and share its length before rendering; this mapping is untested.
2. (Local separation steps were here; removed, see note below.)
3. Lyrics timing: `scripts/whisper_stems.py OUTDIR name=path ...` (faster-whisper word times per stem) then `scripts/align_lyrics.py <song> LINES.json WHISPER.json` (wav2vec2 CTC per vocal window -> `<song>/work/align.json`). English only.
4. `tool/make_song_data.py` (template) writes `song.json` + `lyrics.json` from an SRT / timing.json; `tool/make_rare_earth_data.py` is the align.json-based variant.
5. `python3 tool/serve.py` (port 8765, stdlib) -> open `tool/index.html`: play stems + video, mark "keep lead" and "cut backing" regions, beat snapping, autosave `marks.json`, "Render video" button.
6. `render.py <song> [--marks f] [--no-video] [--video path --suffix _x]`: instrumental + backing*(1-cut) + lead*keep with raised-cosine fades, AAC 256k, soft SRT track, fails on duration/frame mismatch. Re-execs into `<root>/.venv` or `tool/.venv`.
`marks.json` = `{"version":1,"fade_ms":30,"lead_keep":[[s,e]..],"backing_cut":[[s,e]..]}`; `lyrics.json` = list of `{start,end,text,kind: lyric|vocalise|caption, words:[[t,word]]}`. Details in `README_original.md`.

## Tool table (status: ready / needs generalising / pattern only)
| Subfolder/file | What it does | Copied from (mtime) | Dependencies | Hardcoding to change for a new song | Status |
|---|---|---|---|---|---|
| `tool/index.html`, `tool/serve.py` | marking UI + stdlib server (song list = directory scan) | `/home/jade/Documents/1-music-shipped/karaoke/tool/` (2026-11-22) | python3 stdlib; browser | layout relative to its own folder; skips dirs tool/out/models/scripts | ready |
| `tool/make_song_data.py` | build `song.json`+`lyrics.json` (SRT parse, ffprobe duration, beats/sections) | same (2026-11-22) | ffprobe | per-song blocks reference `../orbital-sunrise-video/video/data/timing.json` and moongazing/orbital paths; keep `parse_srt`/`write` helpers | needs generalising (template) |
| `tool/make_rare_earth_data.py` | same from `work/align.json` | same | imports make_song_data | `/home/jade/Documents/rare-earth-alt-pop` paths, END_CAP and WORD_FIX per line | pattern only |
| `render.py` | stem mix + mux, fades, clip guard | `/home/jade/Documents/1-music-shipped/karaoke/` (2026-11-22) | numpy, soundfile, ffmpeg/ffprobe | none; assumes `out/` and `.venv` beside it | ready |
| `scripts/align_lyrics.py`, `whisper_stems.py` | CTC forced alignment of lines to the lead stem; whisper per stem | same | torch, torchaudio, librosa, faster_whisper (GPU, CPU fallback) | `language="en"`, wav2vec2 960h English labels, lead path `stems/lead.wav` | ready (English) |
| `lyric-ass-simple/make_ass.py`, `render.sh` | simple karaoke video: blurred cover background + ASS (previous / current with `\kf` fill / next 2 lines, countdown dots in gaps) from `lyrics_timed.json` + audio | `/home/jade/Documents/proof/tools/karaoke/` (2026-11-23) | ffmpeg with libass, ffprobe | cover path `analysis/cover.jpg` (render.sh), 1920x1080, fonts | ready (needs a lyrics_timed.json) |
| `film-v6/` | newer Proof pipeline: word-timed lyrics burned over the finished 1080p film, placed to avoid faces and the film's own lettering, listen-lines (lead kept) in italics, two audio tracks; `build_karaoke_film.sh` runs the whole chain | `/home/jade/Documents/proof/tools/karaoke/` (2026-12-05..07) | python Pillow, ffmpeg (libass), the film mp4; EB Garamond fonts (OFL, copied in `fonts/`) | Proof file names (`media/final/Proof_1080p.mp4`, `inputs/karaoke/...`), `PY` venv path `/home/jade/Documents/video-toolkit/.venv/bin/python` (venv deleted 2026-12-06: pass `PY=`), OVERRIDE tables in `decide_shown.py`, source `media/karaoke_v2/lyrics_timed.json` | pattern only (strong template) |

`film-v6` files: `build_lyrics_v6.py` (timed lyrics from the word timing), `film_occupancy.py` (faces + lettering per 0.25 s), `onscreen_words.py` + `decide_shown.py` (skip lines the film already shows), `make_karaoke_film.py ass|video|mux|stills|all`, `verify_timing.py`, `onset_check.py`; `lyrics_v6_timed.json`, `Proof_karaoke_v6.ass`, `Proof_karaoke_v6_placement.txt`, `shown_lines.json`, `baked_lettering.json` are Proof outputs/data kept as format examples. Older Proof karaoke generations (`render_v2.py`, `build_lyrics.py`, `build_lyrics_v2.py`, `make_guide_v2.py`) were not copied.

## Stem separation was removed (do not re-add)
Deleted on purpose (Jade: local separation creates artifacts; use Suno stems): `scripts/{separate.py,finalize_generic.py,run_all.sh}`, `models/` (audio-separator configs),
`STEMS_REPORT.md`, `live-export/` (Kim_Vocal_2 / UVR route) and `lead-only-backing/` (UVR KARA_2 subtraction). `README_original.md` still describes them historically.
`film-v6` and `lyric-ass-simple` need no stems from this folder.

## Not copied
`analyze.py` / `extra.py` (moongazing/orbital candidate comparison against SRT cues), `tool/screenshot.png`, per-song `<song>/` dirs, `out/`, `logs/`, `.venv`, all model weights. Karaoke data of unlisted videos is untouched.

## Provenance (every copied file)
| Destination (under karaoke/) | Source | mtime |
|---|---|---|
| tool/index.html | /home/jade/Documents/1-music-shipped/karaoke/tool/index.html | 2026-11-22 |
| tool/serve.py | /home/jade/Documents/1-music-shipped/karaoke/tool/serve.py | 2026-11-22 |
| tool/make_song_data.py | /home/jade/Documents/1-music-shipped/karaoke/tool/make_song_data.py | 2026-11-22 |
| tool/make_rare_earth_data.py | /home/jade/Documents/1-music-shipped/karaoke/tool/make_rare_earth_data.py | 2026-11-22 |
| render.py | /home/jade/Documents/1-music-shipped/karaoke/render.py | 2026-11-22 |
| README_original.md | /home/jade/Documents/1-music-shipped/karaoke/README.md | 2026-11-22 |
| scripts/align_lyrics.py | /home/jade/Documents/1-music-shipped/karaoke/scripts/align_lyrics.py | 2026-11-22 |
| scripts/whisper_stems.py | /home/jade/Documents/1-music-shipped/karaoke/scripts/whisper_stems.py | 2026-11-22 |
| lyric-ass-simple/make_ass.py | /home/jade/Documents/proof/tools/karaoke/make_ass.py | 2026-11-23 |
| lyric-ass-simple/render.sh | /home/jade/Documents/proof/tools/karaoke/render.sh | 2026-11-23 |
| film-v6/build_karaoke_film.sh | /home/jade/Documents/proof/tools/karaoke/build_karaoke_film.sh | 2026-12-07 |
| film-v6/make_karaoke_film.py | /home/jade/Documents/proof/tools/karaoke/make_karaoke_film.py | 2026-12-07 |
| film-v6/build_lyrics_v6.py | /home/jade/Documents/proof/tools/karaoke/build_lyrics_v6.py | 2026-12-07 |
| film-v6/film_occupancy.py | /home/jade/Documents/proof/tools/karaoke/film_occupancy.py | 2026-12-05 |
| film-v6/onscreen_words.py | /home/jade/Documents/proof/tools/karaoke/onscreen_words.py | 2026-12-05 |
| film-v6/decide_shown.py | /home/jade/Documents/proof/tools/karaoke/decide_shown.py | 2026-12-05 |
| film-v6/verify_timing.py | /home/jade/Documents/proof/tools/karaoke/verify_timing.py | 2026-12-05 |
| film-v6/onset_check.py | /home/jade/Documents/proof/tools/karaoke/onset_check.py | 2026-12-05 |
| film-v6/baked_lettering.json | /home/jade/Documents/proof/tools/karaoke/baked_lettering.json | 2026-12-05 |
| film-v6/shown_lines.json | /home/jade/Documents/proof/tools/karaoke/shown_lines.json | 2026-12-07 |
| film-v6/lyrics_v6_timed.json | /home/jade/Documents/proof/tools/karaoke/lyrics_v6_timed.json | 2026-12-07 |
| film-v6/Proof_karaoke_v6.ass | /home/jade/Documents/proof/tools/karaoke/Proof_karaoke_v6.ass | 2026-12-07 |
| film-v6/Proof_karaoke_v6_placement.txt | /home/jade/Documents/proof/tools/karaoke/Proof_karaoke_v6_placement.txt | 2026-12-07 |
| film-v6/fonts/EBGaramondKaraoke-Medium.ttf | /home/jade/Documents/proof/tools/karaoke/fonts/EBGaramondKaraoke-Medium.ttf | 2026-11-24 |
| film-v6/fonts/EBGaramondKaraoke-MediumItalic.ttf | /home/jade/Documents/proof/tools/karaoke/fonts/EBGaramondKaraoke-MediumItalic.ttf | 2026-11-24 |
| film-v6/fonts/OFL.txt | /home/jade/Documents/proof/tools/karaoke/fonts/OFL.txt | 2026-11-24 |

## Self-containment (2026-12-07)
`render.py` re-execs into the toolkit env first. `film-v6/` fonts are in `film-v6/fonts/` (script-relative); its scripts need project-local `make_review`, `tools.kf.comp` (missing) and the Proof film. `tool/make_rare_earth_data.py` project dir via `RARE_EARTH_ALT_POP=`.
