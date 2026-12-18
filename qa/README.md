# qa/ - checks for generated clips, lip-sync, take stability, tracking

D = /home/jade/Documents, M = D/1-music-shipped. Status: ready / needs generalising / pattern only.
Venvs used by the originals: hard-shots venv `~/.local/share/hard-shots/venv/bin/python` (OpenCV + MediaPipe + PyYAML; exists on this machine; used by motioncheck and gen.py's collect hook via `HARDSHOTS_PY`); halys venv `D/halys-video/.venv` (numpy, scipy, librosa, soundfile, cv2); mediapipe venv `D/1-music-shipped/orbital-sunrise-video/video/out/.venv` (default `MP_PY` of lipsync*.py); holdfire `work/venv/mp312` (t2sync); rare-earth `pipeline/sync/.venv` (anime-face cascade). Re-exec idiom: several scripts re-run themselves under `MP_PY` when mediapipe is missing.

## generated-video/  (from D/proof/tools/kf, all 2026-11-30)
| file | what | deps | hardcoding | status |
|---|---|---|---|---|
| motioncheck.py | did a generated clip move only what should (static regions must stay static; new-stroke "growth", sliding, floating prints, hand pop-in); id map from layout `--modes objid`, DIS flow, MediaPipe hands, optional Haiku VLM (~$0.02/clip); exit 0 PASS, 3 WARN, 2 FAIL | hard-shots venv, tools/gen cf (VLM), spec json/yaml | spec paths `media/gen/...`, objid set/shot names | needs generalising |
| motioncheck_synthcam.py | synthetic camera-motion test for the above | same | - | ready |
| motionspecs/ | 3 of 270 example specs (`ah_market_r1_FB_F1`, `animnext_BR6`, `lipsync_r2_BR6`: shot, tag, start image, objid, mover boxes, materials/static_strict) | - | song/shot specific | pattern only |
| destutter.py | undo Seedance held/duplicated frames, same length/fps (interpolates with vfi) | cv2, vfi | - | ready |
| stutter_scan.py | find held-frame stutters in a clip | cv2 | - | ready |
| trim_still_tail.py | trim a frozen tail, re-time with DIS flow so length is kept | vfi (imports `closet_r22/vfi.py` relative: kept at that path) | - | ready |
| closet_r22/vfi.py | frame interpolation helper (read frames, DIS-flow VFI) | cv2 | - | ready |

## lipsync/  (three generations; see the table)
| subfolder | copied from (mtime) | what | status |
|---|---|---|---|
| chaosmonkey/lipsync.py | M/chaosmonkey-video/tools/review (2026-11-17) | automatic measure: mouth opening (MediaPipe FaceMesh inner-lip gap/inter-ocular; Haar fallback) vs vocal stem 1-3 kHz envelope, +-lag correlation, suggests retime; `BIAS_MS=-60` calibrated | needs generalising: `MP_PY` default = orbital venv; thresholds in docstring |
| chaosmonkey/lipsync_gate.py | same (2026-11-18, 27 KB) | pass/fail gate for a singing take (`TAKE --t0 T [--shift N] [--check] [--log]`), JSON log + plots, imports lipsync | needs generalising |
| chaosmonkey/lipsync_v4.py, ls4_eval.py, ls6_offset.py, sing_onset_v4.py | same (11-18/19) | v4 take generation placement; table of all finished takes; constant picture-vs-sound offset per shot (+`--retrack`); audit that the mouth moves when words are sung (ls6 and ls4 depend on sing_onset_v4/gate) | pattern only (read lipsync_gate first) |
| holdfire/ (common, mouth, mouth_color, mouthline, lag_curve, lipframes_check, lipmeasure, lipstrip, lipsync, wordstrip, remouth, t2sync, intake_sung) | M/holdfire/tools/sync (2026-10-31) | anime-take lip-sync: lag for a take played "on twos" (frame_on_twos rule in common.py), word strips = mouth crops at word onsets with rows = lags (wordstrip), remouth = retime the mouth separately from the body | needs generalising: reads `work/stems/vocals.wav`, `render/data/timing.json`; t2sync re-execs `work/venv/mp312`; remouth needs librosa/av/scipy |
| rare-earth/ (mouth, mouth_color, vocal, measure, lag_curve, mouthstrip, playstrip, filmstrip, facestrip, stillsheet, relip, relipqa, liveportrait, trackcache, install, specview + lbpcascade_animeface.xml 247 KB) | D/rare-earth-alt-pop/pipeline/sync (2026-11-21/22) | generic parts of the Rare Earth sync set: mouth openness, vocal envelope, lag measure, strips/sheets, hand re-mouthing by DP + Poisson clone (relip), install chosen takes. Cascade is nagadomi's lbpcascade_animeface (MIT) | needs generalising: `measure.py`/`relip.py` docstrings use `D/halys-video/.venv`; relip needs LivePortrait; install.py edits `pipeline/selects.json` and `render/src/selects.js` |
Not copied from rare-earth sync: lagnudge_page.py (review page; belongs to review-pages), lags.json, lipsheet.json, tracks/, vocal_100hz.npz, and 576 MB of media in that folder. Older: D/rare-earth-ddr-publish/pipeline/sync (score, sync_report, wordstrip, mouthline, remouth).

## take-qa/  (from M/moongazing/tools, 2026-10-07/08)
| file | what | deps | status |
|---|---|---|---|
| ffcheck.py | does a take start on its keyframe (Pearson r of thumbnails, writes `ff_r` into sidecars) | av, numpy, PIL, `<repo>/.venv` | ready (path conventions: `media/...` sidecars) |
| take_steady.py | remove model camera shake from a take | cv2; `FFMPEG=<root>/.venv/bin/ffmpeg`; `MPY` = orbital venv | needs generalising |
| tracker.py | regenerate the production-tracker md from script + keyframes + takes | - | pattern only |

## tracking/
| file | what | copied from | status |
|---|---|---|---|
| flowtrack.py | feature-track continuity check (`halys-video` venv) | M/chaosmonkey-video/tools/review/flowtrack.py (2026-11-19) | needs generalising |
| track_quad.py | planar corner-pin tracker: `VIDEO --corners x1,y1,...,x4,y4 [--frame F]` | M/rewind-take-two/tools/sectionA/track_quad.py (2026-10-11); venv `tools/engrave/.venv` | ready |

## Self-containment (2026-12-07)
Python = toolkit env (mediapipe scripts default `MP_PY` to `sys.executable`; `generated-video/motioncheck.py` hand model copied to `generated-video/models/hand_landmarker.task`, 7.8 MB, Google MediaPipe). `take_steady.py` uses imageio ffmpeg; `lipsync` ffmpeg from PATH. Per-song/rare-earth lipsync scripts keep their project-relative `pipeline/sync/` layout.
