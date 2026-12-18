# shorts/ - spec-driven vertical Shorts (1080x1920) cut from finished 16:9 films

D = /home/jade/Documents, S = D/1-music-shipped/shorts. All copied verbatim (sources 2026-10-22 .. 11-09); `README.shorts-original.md` is S/README.md (project workflow), `specs/README.md` is the full spec field reference. Status: ready / needs generalising / pattern only.
Python: S/.venv made with `uv venv` + `uv pip install pillow numpy imageio-ffmpeg` (ffmpeg comes from imageio-ffmpeg: the system ffmpeg here lacks drawtext, so captions are Pillow PNG layers). Run `.venv/bin/python tools/build_short.py specs/X.json [--preview|--sheet-only]` from the shorts root (ROOT = parent of tools/).

| file | what | copied from (mtime) | hardcoding to change | status |
|---|---|---|---|---|
| tools/build_short.py | spec -> `out/<id>.mp4` + 8-frame `review/<id>_sheet.jpg`; stack/fill layouts, eased pan, blurred bg, Pillow caption layers, audio fades/bed, H.264 CRF18 + AAC 256k | S/tools (2026-10-22) | `FONTS` dict points at `SHIPPED / "<film>/render/fonts/..."` (SHIPPED = ROOT.parent): retarget to `shorts/fonts/` (copied here with the same basenames); spec `source` paths are relative to shorts/ (`../orbital-sunrise-video/...`) | needs generalising (FONTS) |
| tools/makingof.py | "how it was made" Short: source plate (video take/still/card) above + finished film below, in sync; `--sync t1,t2,..` probe | same (2026-11-09) | imports build_short | needs generalising |
| tools/replay.py | one shot replayed once per production stage (take/frames/blend/split/film kinds) over film music; adds `sans-sc`/`kai-sc`/`serif-sc` font keys from shorts/fonts | same (2026-11-09) | as above | needs generalising |
| tools/qa.py | checks rendered Shorts (duration limits, loudness/silence/black frames; 6 workers; writes review/QA.md + qa.json; HOLD reasons from spec; nonzero exit on FAIL) | same (2026-10-22) | `FFMPEG = ROOT/.venv/lib/python3.12/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v7.0.2` -> use `imageio_ffmpeg.get_ffmpeg_exe()` | needs generalising |
| tools/gallery.py | static offline review/index.html gallery (players, hook caption, segments, PASS/HOLD/FAIL badges, contact sheets), grouped by film prefix | same (2026-10-22) | GROUPS prefixes orbital-/rare-earth-/moongazing-/rewind-/makingof- | needs generalising |
| specs/README.md | spec field reference | S/specs (2026-10-22) | - | doc |
| specs/orbital-airlock.json | example: single-segment stack-layout Short with captions (source = the Orbital Sunrise 4K master) | S/specs (2026-10-22) | source path | pattern only |
| specs/makingof-orbital.json | example: making-of Short for makingof.py | S/specs (2026-11-09) | plate/source paths | pattern only |
| README.shorts-original.md | original shorts/README.md | S/README.md (2026-11-09) | - | doc |

## fonts/ (21 files, 7.2 MB; each < 2 MB; licences in fonts/licences/)
Collected from the `FONTS` dict, same basenames as the originals. All open licences: OFL-*.txt copied for Anton, Archivo, Big Shoulders Display, Cormorant Garamond, IBM Plex Mono, IM Fell English, Instrument Serif, JetBrains Mono, Noto Serif Display, Overpass, Press Start 2P, Reenie Beanie, Space Mono, Unbounded. Oswald (Oswald_normal_700.ttf from orbital-sunrise-video/video/fonts) has no licence file in its source folder; it is OFL (Google Fonts), add the notice if redistributing. Sources, all under D/1-music-shipped: orbital-sunrise-video/video/fonts, rare-earth-techno-remix/render/assets/fonts, moongazing/render/fonts, rewind-take-two/render/fonts.
NOT copied (> 2 MB): `NotoSerifSC-VF.ttf` (25 MB) and `MaShanZheng-Regular.ttf` (5.9 MB) in moongazing/render/fonts, and S/fonts/{LXGWWenKai-Medium.ttf 18.5 MB, NotoSansSC-Black.otf 8.9 MB, NotoSerifSC-Bold.otf 12 MB} used for the Chinese captions (`sans-sc`/`kai-sc`/`serif-sc`/`notoserif-sc`/`mashanzheng`). Copy from those paths when making zh Shorts.
Skipped from shorts/: tools/f4_seq.mjs (one-off Rewind Bean mirror check), tools/node (14 MB), 22 other specs (copy from S/specs as needed), DECISIONS.md, rednote_posts.md, out/, review/, work/, status/.

## Self-containment (2026-12-07)
`tools/build_short.py` `FONTS` now point at `shorts/fonts/` (script-relative). Not copied (big CJK): `notoserif-sc` (NotoSerifSC-VF.ttf) and `mashanzheng` (MaShanZheng-Regular.ttf) still point at the old `1-music-shipped/moongazing/render/fonts/` and fall back to system Droid Sans Fallback (plain CJK, no calligraphy). `qa.py` uses `imageio_ffmpeg.get_ffmpeg_exe()`.
