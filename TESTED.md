# video-toolkit smoke test (2026-12-07)

| Tool | Test | Result | Note |
|---|---|---|---|
| all 213 .py (excl. review-pages) | compile with .venv python | PASS | 0 syntax errors |
| all 117 .mjs/.js (excl. node_modules, review-pages) | node --check | PASS | 0 errors |
| edit/contact-sheets/sheet.py | `sheet` (6 frames) and `frame` on 8 s mp4 | PASS | |
| qa/generated-video/stutter_scan.py | 8 s mp4 | PASS | JSON summary OK |
| qa/generated-video/motioncheck.py | `--no-vlm` on 8 s mp4 | PASS | wrote json + jpg (mediapipe/TFLite loaded) |
| audio/timing/beat_this_run.py | 20 s excerpt, GPU | PASS | 22 beats / 6 downbeats, 5 s |
| audio/timing/features.py | 20 s excerpt (song.wav copied as every stem) | PASS | env/bandflux/loudness npz written |
| audio/timing/beatgrid.py | same excerpt | FAIL (expected) | argmax of empty sequence: grid_cfg.json bar anchors are HALYS-specific, fall beyond a 20 s excerpt. Needs the real song |
| audio/transcribe/transcribe.py | faster-whisper large-v3 on 20 s wav (file path) | FAIL | (1) `TypeError: av.open() got unexpected kwarg metadata_errors`: av 19.0.2 vs faster-whisper 1.2.1 (it needs av 11-16-style API). (2) after bypassing (1) with numpy input: `libcublas.so.12 not found`, the venv has nvidia/*/lib wheels but they are not on LD_LIBRARY_PATH. With LD_LIBRARY_PATH=.venv/.../site-packages/nvidia/*/lib + numpy input, GPU transcription WORKS (correct lyrics). Fix = pin av<17 (check) and export LD_LIBRARY_PATH in a wrapper/activate |
| karaoke/lyric-ass-simple/make_ass.py | tiny made-up lyrics_timed.json (lines/words w,start,end) | PASS | 7 events |
| subtitles/youtube-captions/build.py | `--check fr` on 2-cue file, in copied project layout | PASS | expects ROOT/design/subtitles/{cues.json,tr/<lang>.json} |
| shorts/tools/build_short.py | minimal stack-mode spec on 4 s of a 360p mp4, run from a scratch copy (fonts symlinked) | FAIL (partial) | mp4 + overlay built fine. Review-sheet step crashes: ffmpeg 9.0.2 (imageio_ffmpeg) removed `-vsync`; line 284 must use `-fps_mode vfr`. Only that line; `-vsync` appears nowhere else. Same on orbital-airlock spec with --sheet-only (source absent anyway) |
| render/layout/render.mjs | `--set mv10 --modes line` | FAIL (expected) | node + playwright-core + Chrome + static server + three OK; page then 404s on `sets/mv10/build.js`. sets/ holds only helper modules (_art/_cast/_hold/_props) and mv10/{settled.js,settle.mjs}; set build.js/shots.js (attic88, bed26, car26, office91, ...) were story-specific and not copied. README table still lists them |
| gen/cloudflare/{cf,cfauth,catalog}.py, gen/review/gemini_review.py | import only (CF_ACCOUNT_ID=dummy) | PASS | without CF_ACCOUNT_ID they sys.exit with a clear message (intended) |
| gen/cloudflare/spend.py, subtitles/yt_upload.py, helpers/gpulock.py, gen/codex/{kf,placecheck}.py | import only | PASS | |
| gen/cloudflare/gen.py | import only | SKIPPED-ish | exits asking for GEN_KV_NS (relay KV id deliberately not in toolkit) |
| Not run | stutter fixes, align/asr_whisper/fuse/events/verify/build_timing (need stems, lyrics, models), karaoke/render + film-v6, qa/lipsync, tracking, edit/pipeline, render/timeline-engine, review-pages (off limits), any paid API | SKIPPED | need project data / paid services |

Test inputs: /tmp/claude-1000/s/746225028720/scratchpad/smoke/in/ (20 s Chaos Monkey wav excerpt, 8 s mp4 excerpt; read-only sources). Nothing was written into the toolkit or the old projects.

## Follow-up fixes (2026-12-07, after this table)
- faster-whisper: `av` pinned 15.1.0 + CUDA preload (`sitecustomize`) → large-v3 on GPU from a file path now passes.
- shorts/tools/build_short.py: `-vsync vfr` → `-fps_mode vfr` (ffmpeg 7+); review sheet step fixed (not re-run end to end).
- render/layout: added `assets/` (rigged bodies, CC props, textures, fonts, 97 MB, from proof/layout/assets) and the
  `mtest` + `bodytest` sets → `node layout/render.mjs --set mtest --modes line,flat` and
  `--set bodytest --body mesh --modes form` render correctly.

## hard-shots (2026-12-17)

| tool | test | result | notes |
|---|---|---|---|
| hard-shots/tools/motioncheck.py | Proof BR6_lipsync_nd2.mp4, `--root proof --no-vlm`, run from scratch dir | WARN, identical json to Proof's own copy | |
| hard-shots/tools/placecheck.py | Proof K7_nc1_f012.png vs kitchen90/K7r5_step, `--root`, `--runs 1` | PASS 8.0 % (same as Proof's 3-run result) | $0.02 |
| hard-shots/tools/contourfit.py | Proof F3_point_r18_t1 vs F3_point_contour, ROI jade7.R | FAIL (same as Proof's record) | |
| hard-shots/tools/regcomp.py | self-paste with `--box` | exit 0 | |
| hard-shots/tools/handsearch | imports in ~/.local/share/hard-shots/venv, py_compile | PASS | rank not rerun |
