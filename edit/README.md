# edit/ - shot table, picks, assemble, grade, contact sheets

D = /home/jade/Documents, M = D/1-music-shipped. NB: all halys-video mtimes are 2026-11-14 (bulk checkout), so mtime does not date those files. Status: ready / needs generalising / pattern only.
Python used everywhere: the toolkit env `/home/jade/Documents/video-toolkit/.venv` (docstrings still say `.venv/bin/python tools/edit/...` = project layout; `cut-chaosmonkey` uses PATH ffmpeg/ffprobe, `matte.py` finds `assemble` in `pipeline/`), with numpy, Pillow, opencv (cv2), ffmpeg/ffprobe on PATH. All scripts assume a project layout `docs/{shots.json,picks.json,grade.json,credits.json}`, `analysis/timing.json`, `inputs/<song>.wav`, `work/edit/<name>/`, run from the project root.

## pipeline/  (copied from D/halys-video/tools/edit)
The Chaos Monkey copy (M/chaosmonkey-video/tools/edit, 2026-11-16) is the same code renamed (common.py SONG path and `halys_`->`chaosmonkey_` output names only; check_cuts.py, slowmo.py, title_card.py are byte-identical, contact.py differs slightly). So halys is kept as canonical; the three that chaosmonkey is listed for are therefore already here.
| file | what | deps | hardcoding | status |
|---|---|---|---|---|
| common.py | paths, frame rule, timing.json anchors, timecode, shots/picks loading | - | `SONG = inputs/Halys (trailer version, -2 st).wav`, ROOT, HALYS docstrings | needs generalising (SONG) |
| build_shots.py | `shots_src.yaml` -> `docs/shots.json` + report | PyYAML | shot ids | ready |
| check_cuts.py | cut/timing consistency vs timing.json | common | - | ready |
| merge_picks.py, animatic_picks.py | merge `picks*.json` fragments; animatic from keyframes | common | file names | ready |
| assemble.py | per-shot cached H.264 renders (slate for missing picks) + concat + song; profiles animatic/preview/master; burn-in, grade, grain, letterbox, BT.709 tags; `--range --only` | ffmpeg, numpy, PIL, grade/ | output `halys_<name>.mp4`, title, fonts | needs generalising |
| contact.py | first/mid/last per shot and every-0.5 s sheets of an assembled cut | common, PIL | - | ready |
| slowmo.py | slow-motion/retime a clip (minterpolate) | ffmpeg | - | ready |
| title_card.py | title/date card renderer | PIL, typeset | Halys title text, card designs | needs generalising |
| typeset.py | font registry + text layout (FONTS dir with Archivo-VF, OpenSans-VF - font files NOT copied) | PIL | `refs/fonts`-style FONTS path | needs generalising |
| credits.py | derives credits.json fields, prints the walk | - | Halys credits | pattern only |
| README.md | pipeline docs | | | doc |

## grade/  (copied from D/halys-video/tools/grade, 2026-11-14)
| file | what | status |
|---|---|---|
| look.py | readable look params (exposure/temp/tint/curve/split-tone/qualifiers) -> colour transform baked to a 3D LUT | ready |
| build.py | reads docs/grade.json, writes LUTs + picks phase_grades + docs/picks_grade.json | needs generalising (docs layout, paths) |
| matte.py | mattes (SAM 2.1 via tools/comp/seg.py, which is NOT copied) for qualifiers | needs generalising |

## cut-chaosmonkey/  (copied from M/chaosmonkey-video/tools/cut, 2026-11-17..19)
A second, simpler assembler lineage (`assemble.py` 23 KB, exact-frame per-shot H.264 -> concat + song audio; `--lyrics`, `--calligraphy` options via lyrics.py LyricLayer; common/contact/build). Copied whole because assemble.py imports `common, lyrics, roomcal`. Prefer pipeline/ for new work; use this for burned lyric layer ideas.
| file | what | hardcoding | status |
|---|---|---|---|
| assemble.py, common.py, contact.py, build.py | cut assembly (ROOT/FPS/FONT/SONG constants) | `FONT = refs/fonts/lxgw-wenkai/*.ttf`, Chaos Monkey song | needs generalising |
| lyrics.py, lyric_still.py, lyric_scan.py (WCAG legibility of burned lyrics), roomcal.py, splice.py, credits.py | burned lyric layer, room calibration, splice, credits | story-specific | pattern only |
| README.md | docs | | doc |

## contact-sheets/  (best one or two kept; others for reference)
| file | what | copied from | diff / note | status |
|---|---|---|---|---|
| sheet.py | **best generic**: `sheet CLIP OUT --n --cols --w --t=a,b --from/--to`, 1:1 `crop` at several times, single frame; cv2+PIL; DejaVuSans-Bold at /usr/share/fonts/truetype/dejavu | D/halys-video/tools/review/sheet.py (2026-11-14) | byte-identical to M/chaosmonkey-video/tools/review/sheet.py (2026-11-16) | ready |
| review_sheets.py | cut-by-cut review: 3 frames before/after every cut (6 cuts/sheet, new-shot frame labelled red) + every 6th frame; input = shot table text (from render/shot-lint/shot_table.mjs) + frame dir f_%06d.jpg | M/moongazing/render/tools/review_sheets.py (2026-10-09) | different purpose from sheet.py (frame-dir based) | ready |
| board.py | `board.py OUT.jpg ITEM...` keyframe board, 640 px tiles x3 | M/moongazing-public-version/work/engine/tools/board.py (2026-10-09) | extra, tiny | ready |
| bakeoff_grid.py, bakeoff_intake.py, bakeoff_sheets.py | side-by-side video-model bake-off grid, intake facts/drift/flicker, sheets (pair with gen/cloudflare/bakeoff.py) | D/halys-video/tools/review/ (2026-11-14) | names tied to bake-off shot dirs | needs generalising |
Not copied: halys tools/comp, tools/sky, tools/astro (other scopes), chaosmonkey tools/edit/contact.py (slightly different variant of pipeline/contact.py).

## Self-containment (2026-12-07)
Shebangs -> `#!/usr/bin/env python3`; `cut-chaosmonkey` ffmpeg/ffprobe from PATH. Fonts `refs/fonts/lxgw-wenkai` (CJK, not copied; system alternative: `/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf`, plain CJK only) and `eb-garamond` stay project-relative in `cut-chaosmonkey/{common,lyrics}.py`. Missing project modules: `tools/ink/*` (roomcal), `tools/comp/seg` (grade/matte).
