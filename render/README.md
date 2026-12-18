# render/ - frame renderers, 3D guide renderer, encode/assembly

D = /home/jade/Documents, M = D/1-music-shipped. Status: ready / needs generalising / pattern only.
Common deps (none are copied): `node` + `playwright-core` (existing installs: `M/moongazing/render/node_modules/playwright-core`, `M/rewind-take-two/render/engine` after `npm install`; playwright 1.56.1 pinned by the rewind engine), `three` (r170 at `D/layout-deps/node_modules/three` or `D/merge-me-back-to-main/engine/node_modules/three`; the rewind/holdfire engines want r186: `npm install` in their folder), Chrome `/opt/google/chrome/chrome` (env `CHROME`), ffmpeg/ffprobe, ImageMagick `montage` (layout sheets). The `.venv` referenced by the verified-render scripts is `<repo>/.venv` (Python with numpy/PIL; moongazing's).

## browser-frame-renderer/  (three.js/Canvas page -> frame-accurate mp4; page exposes `window.renderAt(t)` / `window.__ready`)
Source: D/rare-earth-alt-pop/render/tools (newest of the family, 2026-11-20/22). Older: D/rare-earth-ddr-publish/render/tools (2026-10-05).
| file | what | mtime | hardcoding | status |
|---|---|---|---|---|
| render.mjs | N parallel headless browsers, resume, stills, framedir, GPU or SwiftShader; `--v5dot` style scene flags | 2026-11-22 | SONG_END=169.96, layouts yt/live, scene flags, output names | needs generalising |
| browser.mjs | shared Chromium launcher (finds playwright chromium or Chrome) | 2026-11-20 | - | ready |
| serve.mjs | static server for the render page | 2026-11-22 | repo layout | ready |
| profile.mjs | per-frame cost profile | 2026-11-20 | - | ready |
| shots.mjs | dump the shot table JSON from the page | 2026-11-20 | scene globals | needs generalising |
| thumbnail.mjs | thumbnail still from the page | 2026-11-20 | playwright-core | needs generalising |
| encode_release.sh | two-pass x264 from f_%05d.jpg + audio to fit under a size cap (100 MB GitHub limit); `.m4a` audio is stream-copied | 2026-11-20 | 24 fps, default 5500 kbps | ready |
Skipped: render/tools/mcdonald (2.4 MB of character-specific frames/model).

## timeline-engine/  (rewind-take-two render engine: shots declared in timeline files, three.js r186 GPU, parallel workers, ffmpeg)
Source: M/rewind-take-two/render (engine 2026-10; newest of three engine generations; older: M/rare-earth-techno-remix/render, M/orbital-sunrise-video/video). Read `engine/README.md` first (flags `--list --still --stills --sheet --range --preview --verify --track --serve`).
| path | what | status |
|---|---|---|
| engine/ (README.md, render.mjs, lib/{prepare,server}.mjs, src/*.js, page/index.html, modules/ (pin/etch/ribbon/ghostpop/motes/lyric/title/slate/... effect modules), data/timing.stub.json, demo/{kit,timeline}.js, tools/{make_demo_media,make_stub_timing}.py, package.json (playwright-core 1.56.1, three 0.186.1)) | the engine. Excluded: node_modules, demo_stills (4.6 MB media) | needs generalising (modules are Rewind-look; src/ core is generic) |
| timeline/_TEMPLATE.js | blank timeline to start a new section | ready |
| three-harness/ (README, harness.html, lib, scenes, tools/capture.mjs, canvas) | older standalone three.js scene harness the engine grew from. Excluded: vendor (2.1 MB), stills (1.9 MB) | pattern only |
| fonts/ | fonts bundled by the engine with their OFL licences (Anton, JetBrains Mono, CMU Serif, IBM Plex Mono, IM Fell English, Overpass, Press Start 2P, Reenie Beanie); 1.9 MB total, all OFL/open | ready |
Hardcoding: `CHROME` default `/opt/google/chrome/chrome`; Rewind timing/lyrics paths in timelines; `render/timeline*.js` per-section files NOT copied (song specific: A.js ... in M/rewind-take-two/render/timeline, 500 KB). Needs `npm install` (playwright-core + three) in engine/ before running; ANGLE/Vulkan flags for the RTX 3090 are in render.mjs `flagsFor`; keep Chrome temp on disk (not the 16 GB tmpfs).

## holdfire-renderer/  (deterministic `renderAt(t)` renderer scaffold: render, serve, storyboard, cut checks)
Source: M/holdfire/render/tools/*.mjs (2026-10-31) + M/holdfire/docs/RENDERER.md guide + package.json.holdfire (three ^0.186.1, playwright 1.63.0). The engine proper (src/) is art-specific and NOT copied.
| file | what | status |
|---|---|---|
| render.mjs | pipes JPEG frames straight into per-job ffmpeg, `--jobs`, chunks, TL=testtimeline | ready (best frame piping) |
| serve.mjs, profile.mjs, bench.mjs | server / profile / benchmark | ready |
| storyboard.mjs | one labelled still per shot via the renderer | needs generalising |
| check_cuts.mjs | cut vs onset anchor error | needs generalising |
| shots_json.mjs | production tracker from timeline | needs generalising |
| lipcheck.mjs, plate_windows.mjs, lookdev.mjs | lip/plate/look checks | pattern only |
| chess_check.mjs, chess_lens.mjs | Hold Fire chess scene checks | pattern only (film-specific) |
Hardcoding: imports `playwright` (not -core), `window.renderAt`, 24 fps, song-time maps.

## verified-render/  (two-pass determinism + flicker check; from M/moongazing/render/tools, 2026-10-08/09)
| file | what | status |
|---|---|---|
| render_verified.sh | renders each range twice + majority vote on a third, flags A-B-A flicker; exit 1 on unresolved | ready (needs `<repo>/.venv/bin/python`, `render/tools/render.mjs`) |
| ranges_verified.sh | driver for several ranges | ready |
| flicker_check.py | A-B-A flicker detector on a frame dir | ready |
| order_check.mjs | proves a frame does not depend on previously drawn frames | needs generalising (playwright-core path) |
| chrome_args.mjs | shared headless Chrome flags | ready |
| render_moongazing.mjs | moongazing's render.mjs (framedir mode `--frames --workers --resume --scale --encode`) which the above call as render.mjs; `FFMPEG` default `<repo>/.venv/bin/ffmpeg` | needs generalising |

## shot-lint/  (from M/moongazing/render/tools, 2026-10-07..09; read shots from `src/sections/*.js`)
lint_shots.mjs (cuts land on beats/accents, coverage no gaps/overlaps), shot_table.mjs (print shot table), take_len_check.mjs (does each take have enough frames), audio_info.mjs (pick master audio, write data/audio.json duration). Status: needs generalising (shot data format).

## segments/
render_segments.sh - restart-safe full render in 12 s frame-exact segments, skip done, lossless concat + audio mux. From M/holdfire/tools/t2/render_segments.sh (2026-10). Usage `NAME W H CRF [AUDIO]`; hardcodes 24 fps, `render/data/timing.json` duration, default audio `inputs/Hold Fire.mp3`, `cd render && node tools/render.mjs`. Status: ready.

## encode/  (orbital-sunrise-video release encodes, all 2026-10-04, from M/orbital-sunrise-video/tools)
encode_release.sh (release master), encode_youtube.sh (YouTube upload master; python `$ROOT/video/out/.venv`), encode_uploads.py (two-pass H.264 upload encodes: `youtube`, `x`), package_hls.sh (HLS ladder), verify_upload_master.py (check the master/upload files). Hardcoding: orbital file names, `video/out/.venv`, song name. Status: needs generalising (read before reuse). Skipped: encode_artwork_master.py, splice_release.py (orbital-specific).

## layout/  (three.js 3D guide renderer: sets + figures + cameras -> line/flat/depth/label/lit/objid/form/contour/light/colour PNG guides + JSON sidecars)
**Version choice: D/proof/layout (newest, 2026-12-02..04).** It is the superset of M/chaosmonkey-video/layout (origin, Nov 17-20): adds humanMesh.js rigged human body, hand/grasp/wrist/gaze/glasses/brows/torso/anatomy/paint/figure2 modules, clipcheck/holdcheck, viewer, gallery.py, extra render modes, and the **left-hand fix (`handFrame()` in engine/mannequin.js + body.js)**, `spec.costume`, a mask-shader line in render.js, `--exclude` in render.mjs. Per proof's HANDOFF/STATUS none of this was ported back to chaosmonkey; the toolkit copy is now the one place with all of it. From chaosmonkey only camera_table_v4.py was added (not in proof). chaosmonkey-only files not taken: sheet.sh, sheets_v3.sh, sheets_v4.sh (superseded by sets/_sheet.sh + sheets.sh).
Needs: `THREE_DIR` (default hardcoded `D/merge-me-back-to-main/engine/node_modules/three`), `PLAYWRIGHT_CORE` (default hardcoded `M/moongazing/render/node_modules/playwright-core`), `CHROME` (default /opt/google/chrome/chrome), `RAPIER_DIR` for settle (default `D/layout-deps/node_modules/@dimforge/rapier3d-compat`; layout-deps/package.json copied as package.json.layout-deps: rapier3d-compat ^0.21, three ^0.170, three-mesh-bvh ^0.8.3), ImageMagick for sheets. Not copied: assets/ (190 MB: art 46, bodies 49, paint 48, props 40, fonts 6.4, textures 2.1 - body GLBs, prop models, textures; re-fetch/regenerate per project), `sets/<story>/` (shots.js, build.js, layout.js - story-specific; ~3.7 MB for 20 sets), __pycache__.
| path | what | status |
|---|---|---|
| README.md, CAST.md | usage, cast format and body conventions | doc |
| render.mjs | `node layout/render.mjs --set S --shots ... --modes line,flat,depth,label,lit,objid,form,contour,light,colour` | needs generalising (env paths above) |
| serve.mjs, serve_viewer.mjs, viewer.html, index.html | static server + interactive viewer | ready |
| gallery.py | builds media/layout/index.html gallery of rendered guides | needs generalising |
| sheets.sh, review.sh, sets/_sheet.sh | contact sheets via montage / review | needs generalising |
| engine/ (core, body, mannequin, humanMesh, hand, grasp, wrist, gaze, glasses, brows, torso, anatomy, paint, figure2, props, render, stage, main, aim, book, lap, clipdump, viewer .js; clipcheck.mjs, holdcheck.mjs) | the engine. Per user rule people must be rigged human meshes (humanMesh.js), not mannequin capsules | ready |
| sets/_cast.js, _props.js, _beam.js, _hold.js, _art.js | shared set modules (cast placement, props loader, light beams, hold/grasp helper, wall art) | ready |
| sets/<set>/settle.mjs | physics pattern: Rapier rigid-body settle of props onto surfaces, writing a settled.js the set imports (the example set is story-specific and not published; see render/layout/.gitignore) | not shipped |
| vendor/jolt-physics/ | vendored Jolt wasm-compat build + LICENSE (cloth/soft bodies) | ready |
| props_pipeline/ | from proof/layout/assets/props/_pipeline (160 KB): per-prop prep scripts (norm.py, install.py, grip.py, phdl.py, *_prep.py, cfg.json, picks.json) that turn downloaded library models into scaled, gripped, split props | needs generalising |
| camera_table_v4.py | from chaosmonkey layout: camera table builder | pattern only |
| package.json.layout-deps | dependency list | doc |

## Self-containment (2026-12-07)
`layout/` defaults: `THREE_DIR`, `PLAYWRIGHT_CORE`, `RAPIER_DIR` -> `video-toolkit/node_modules/...` (env overrides kept). `holdfire-renderer/*.mjs` import `playwright-core` and default Chrome to `/usr/bin/google-chrome` (`CHROME=`). ffmpeg = `FFMPEG` env or PATH in `timeline-engine`, `verified-render`, `shot-lint`, `encode`. `props_pipeline/install.py` needs `PROPS_WORK=` (scratch dir) and optional `PROPS_DST=`.
`timeline-engine/` is a project-layout tree: copy `engine/` to `<project>/render/engine/`, `fonts/` to `render/fonts/`, `timeline/` to `render/timeline/` (its URLs assume that layout; fonts are already vendored here). `encode/` needs project-local `artwork_frames.py` (missing).

## layout assets + example sets (added 2026-12-07)
`layout/assets/` = proof/layout/assets minus the story art/paint: `bodies/` (rigged GLB body meshes incl. generic
adult_f/adult_m and a set of rigged bodies by age; see bodies/README.md), `props/` (67 library props, each with LICENSE; credits in assets/CREDITS.md),
`textures/` (with LICENSE), `fonts/` (OFL), `monkey_silhouette.json`. `layout/sets/mtest` (mannequin/hand-shape sheet)
and `layout/sets/bodytest` (rigged body checks) are the runnable examples; new films add their own `sets/<name>/build.js`
+ shots. Verified: `cd render && node layout/render.mjs --set bodytest --body mesh --modes form --nojson --out <dir>`.
