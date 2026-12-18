# gen/ - image/video generation, painting, outside review

Everything is copied verbatim from the source projects (read-only originals). Paths are absolute under /home/jade/Documents (call it D).
Status values: ready / needs generalising / pattern only.

## cloudflare/  (Cloudflare unified-catalog client + relay video queue + spend cap)

Layout assumption (all scripts): they live at `<project>/tools/gen/` (ROOT = three dirs up from cfauth.py). Copy the folder to `<newproject>/tools/gen/` or fix `ROOT` in cfauth.py.
Python: the toolkit env `/home/jade/Documents/video-toolkit/.venv/bin/python` (hard-shots venv no longer needed: `gen.py` runs `motioncheck.py` with its own interpreter, `HARDSHOTS_PY` overrides; `kf.py`/`gemini_review.py` find `cf` in `gen/cloudflare/`; Codex tmux scripts `cd "${PROJ:-$PWD}"`, tmux session names still hardcoded) (stdlib + urllib only for cf/gen/spend; ffmpeg from /usr/bin/ffmpeg via `FFMPEG` env). Needs `wrangler login` (OAuth token in ~/.config/.wrangler/config/default.toml, read at call time, never printed).
Secrets/ids NOT copied: `work/cf_account_id.txt`, `work/gen_kv_ns.txt` (or env `CF_ACCOUNT_ID`, `GEN_KV_NS`), secondlaw's env.sh.

Version choice (diffed md5 across 7 copies): gen.py, cf.py, spend.py, catalog.py, cfauth.py, sheet_cut.py from **proof/tools/gen** (newest: gen.py 11-29 has the motioncheck-on-collect hook and the `reference_video` string fix; spend.py 11-30). vgen.py from **secondlaw** (11-27: adds `last` frame interpolation + `seed`; its GEN dir is `assets/generated/video`, proof/chaosmonkey use `media/gen`, so check the `GEN` constant against gen.py `OUT`). watchdog/bakeoff/lookgen from chaosmonkey-video (only copy; bakeoff also in halys-video). Older/equal copies not taken: chaosmonkey (11-16/17), holdfire (10-31), halys-video (11-14), moongazing (10-06, vgen 50 KB with shot registry inline), secondlaw cf.py (identical to proof except LOG path `assets/generated/video/genlog.jsonl`).

| file | what it does | copied from (mtime) | deps | hardcoding to change | status |
|---|---|---|---|---|---|
| cfauth.py | wrangler OAuth token + account id + KV ns id lookup | D/proof/tools/gen/cfauth.py (2026-11-22) | wrangler login; work/*.txt or env | ROOT depth; id files | ready |
| cf.py | sync client: images/TTS/ASR/music via catalog; cost log; `--allow-video` guard | D/proof/tools/gen/cf.py (2026-11-22) | cfauth, catalog docs | LOG = `ROOT/media/genlog.jsonl`; docstring venv | ready |
| gen.py | async video job queue via relay Worker + KV: spec/submit/status/collect/wait/requeue, audio-ref, ref-image, motioncheck on collect | D/proof/tools/gen/gen.py (2026-11-29) | relay Worker deployed; ffmpeg; hard-shots venv (`HARDSHOTS_PY`, default ~/.local/share/hard-shots/venv) + `tools/kf/motioncheck.py` for the collect hook (disable `GEN_MOTIONCHECK=0`) | `RELAY="rare-earth-v3-relay"` (worker name); `PREFIX="proof/"` (KV job-id namespace; taken: halys/ holdfire/ moongazing/ rewind/ rewind2/ mergemain/ chaosmonkey/ secondlaw/ proof/); `OUT=media/gen` | needs generalising (PREFIX, paths) |
| vgen.py | per-shot take rounds, sidecar JSON, contact sheets, spend-cap check, first+last frame | D/secondlaw/second-law/tools/gen/vgen.py (2026-11-27) | gen, spend, `shots.py` registry | `GEN=assets/generated/video`; imports project `shots.SHOTS` (see shots.py.example); docstring venv | needs generalising |
| shots.py.example | shot registry example (secondlaw); each shot: image, refs, last, prompt... | D/secondlaw/second-law/tools/gen/shots.py (2026-11-27) | - | whole content is song-specific | pattern only |
| spend.py | running total across genlog.jsonl, gen/spend.jsonl, docs/spend_ledger.jsonl; hard cap | D/proof/tools/gen/spend.py (2026-11-30) | - | `DEFAULT_CAP_USD=50.0` (neutral default), env `SPEND_CAP_USD` (or `PROOF_CAP`); log paths `media/genlog.jsonl`, `media/gen/spend.jsonl` | ready (set cap + env name) |
| catalog.py | refresh Cloudflare model cards from cloudflare-docs, probe model names | D/proof/tools/gen/catalog.py (2026-11-22) | network | docstring venv | ready |
| watchdog.py | requeue stuck jobs (cron-side watchdog) | D/1-music-shipped/chaosmonkey-video/tools/gen/watchdog.py (2026-11-16) | gen | uses gen.PREFIX | ready |
| bakeoff.py | writes a bake-off spec: same keyframe -> many video models | D/1-music-shipped/chaosmonkey-video/tools/gen/bakeoff.py (2026-11-16) | gen/cf | model list | ready |
| lookgen.py | image-model table (incl. gpt2) + look/still generation helper | D/1-music-shipped/chaosmonkey-video/tools/gen/lookgen.py (2026-11-17) | cf | model table, paths | needs generalising |
| sheet_cut.py | cut a character/pose sheet on paper into single figures | D/proof/tools/gen/sheet_cut.py (2026-11-22; identical to chaosmonkey) | PIL/cv2/numpy | - | ready |
| relay/relay_worker.js | the Worker the queue talks to: cron-bucket job queue (`job:<minute>:<id>` in KV -> env.AI.run) + webhook sink `/hook/<HOOK_SECRET>/<id>` + media mirror into KV. This is the `rare-earth-v3-relay` family that gen.py expects | D/1-music-shipped/rare-earth-techno-remix/pipeline/relay/relay_worker.js (2026-10-04) | wrangler deploy, bindings `AI`, KV `JOBS`, secret `HOOK_SECRET`, cron `* * * * *` | worker name, KV ns id (gitignored elsewhere) | ready (deploy as a new worker if you want your own namespace) |
| relay/halys-relay-variant/worker.js, relay.py | different design (webhook-only, chunked 20 MiB mirror into KV, 10-min cron to finish mirrors) + deploy script (find/create KV by title, keep hook secret, set cron). NOT compatible with gen.py's cron-bucket protocol; relay.json (holds account+KV ids) deliberately not copied | D/halys-video/refs/halys-music-video/tools/relay/ (2026-11-14) | CF API token | worker name `halys-relay` | pattern only |

Note: the relay Worker queue was the only way the build sandbox could wait on >30 s generations; on Jade's own machine the worker is still the path gen.py uses.

## codex/  (Codex-in-tmux painter pattern + exec wrappers)

Codex route rule (CLAUDE.md): image generation goes through Codex (plan tokens), one job at a time under `flock`, prompt string before `-i` flags, stdin from /dev/null. Binary hardcoded `/home/jade/.local/bin/codex` in some, `codex` in others.

| file | what it does | copied from (mtime) | deps | hardcoding | status |
|---|---|---|---|---|---|
| bc_F1p_run.sh | simplest template: `flock /tmp/<proj>-codex.lock codex exec -s workspace-write --skip-git-repo-check "$(cat prompt)" -i ref... </dev/null > log` | D/1-music-shipped/chaosmonkey-video/work/codex/bc_F1p_run.sh (2026-11-18) | codex, flock | cd path, lock name, prompt/ref names | pattern only |
| wait.sh / wait_prompt.sh | poll a log or tmux pane for a marker / an approval prompt | D/1-music-shipped/moongazing-public-version/work/codex/ (2026-10-09 / 10-11) | tmux | session:pane (`moongazing:0.1`, `public-cut:0.1`), log path, marker | needs generalising |
| approve_script.sh, approve_script2.sh, approve_repaint2.sh | auto-approve ONLY Codex prompts that match an exact command regex (`python3 work/codex/NAME.py <plain words>`) and contain no process/network/delete calls | same dir (2026-10-09) | tmux, grep | cd path, pane names, regex | pattern only (read the safety regex before reuse) |
| kf.py | keyframe painter: one image from prompt + refs; routes gpt26 / gpt2 / codex-in-tmux (tmux session `proof-kf`, one window per job, <=5 refs); placecheck afterwards | D/proof/tools/kf/kf.py (2026-11-29) | tmux, codex, `tools/gen` cf (sys.path inserted), r4lib | `KF_SESSION` default `proof-kf`, ROOT layout, cast/face-crop tables, spend caps | needs generalising |
| r4lib.py | prompt blocks (framing/gaze/wear/holds from layout sidecar JSON, Codex <=5-ref rule); kf.py imports it | D/proof/tools/kf/r4lib.py (2026-11-28) | - | Proof cast, clothing rules, set names | pattern only |
| placecheck.py | VLM check that painted furniture/props match the 3D model (uses objid render) | D/proof/tools/kf/placecheck.py (2026-11-29) | cf (VLM), cv2/PIL | set names, paths | needs generalising |
| faceless.py, face_crops.py | strip/blank faces for set plates; crop character faces for refs | D/proof/tools/kf/ (2026-11-27) | PIL/cv2 | cast table | needs generalising |
| art_gen.py | small art helper used with kf | D/proof/tools/kf/art_gen.py (2026-11-26) | cf | paths | pattern only |
| kf_README.md | docs for kf/comp tools | D/proof/tools/kf/README.md (2026-11-26) | - | - | doc |

Skipped: attic kfcodex*.py (older), proof bridge_r2/*/paint.sh and ah_market_r1 (per-round one-offs), moongazing-public-version/work/codex bulk (27 MB: contains vendored PIL repaint2_deps and images).

## review/

| file | what it does | copied from | deps | hardcoding | status |
|---|---|---|---|---|---|
| gemini_review.py | outside review of a render by Gemini through cf.py: cuts <=60 s 480p chunks with a song-time strip, asks for 8 concrete timestamped problems | D/1-music-shipped/holdfire/tools/review/gemini_review.py (2026-10-31) | ffmpeg, tools/gen/cf | ROOT layout, prompt text mentions the film | needs generalising |
