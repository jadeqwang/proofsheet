# Proofsheet

_Formerly `video-toolkit`; old links redirect here._

Tools for making music videos with AI image and video models, from timing a song to checking the
final cut.

They come out of a series of independent music videos by the musician [Jade Q Wang](https://jadewang.me), made working with Claude Code agents.
You can hear the songs at [jadewang.me](https://jadewang.me). The videos, in release order:

- [Rare Earth](https://www.youtube.com/watch?v=xk2WN7TQn88) (techno remix)
- [Orbital Sunrise](https://www.youtube.com/watch?v=GKVOH-Tjd2U)
- [Moongazing (望明月)](https://www.youtube.com/watch?v=_j_IVgA-pf8)
- [Rewind](https://www.youtube.com/watch?v=BU4htU-Rrog)
- [Hold Fire](https://www.youtube.com/watch?v=pCrO5CFEGuk)
- [Chaos Monkey](https://www.youtube.com/watch?v=y5LVLYV0izo)
- [Proof](https://www.youtube.com/watch?v=OjC0zDVS0dk)

Most shots start as a 3D scene: a guide render is painted by an image model, animated by a video model,
checked by script, and reviewed in small web pages. Every tool here was built for one of those videos and then collected in one place so the next
video doesn't start from scratch.

The album these videos belong to is still a work in progress (follow along at
[jadewang.me](https://jadewang.me)), and so is this toolkit: more tools will be added as the next
videos need them.

**What you'll find**

- **Audio and timing:** beat and section tracking, word-level lyric alignment (English and Mandarin),
  notes from MIDI, karaoke and subtitle builds.
- **Generation:** queues for image and video models (Cloudflare AI Gateway, Codex CLI) with a spend
  cap and a model catalog.
- **3D guides:** a three.js scene renderer with rigged human bodies, physics checks and a library of
  credited props, used to keep sets, people and props the same from shot to shot.
- **Hard shots:** a written method plus automatic checks for what models usually get wrong: hands
  touching or holding things, bodies in contact, objects that drift between takes, video that moves what
  should stay still. Start with `hard-shots/PLAYBOOK.md`.
- **QA, edit and review:** stutter and lip-sync measures, edit assembly and grading, and small HTML pages
  for reviewing takes, cuts and decisions.

**How to use it:** give the link to this repo to your Claude (or another coding agent) along with what
you're making. It can read the READMEs, pick the tools that fit, copy them into your project and adapt
them. These are working scripts rather than a polished library: each folder's README says what a tool
depends on, what is still hardcoded for its original video, and whether it is *ready*, *needs
generalising* or *pattern only*. They assume Linux, Python 3.12, Node, ffmpeg and Chrome (setup in
`ENV.md`); a few want an NVIDIA GPU, and the generation tools need your own accounts and API keys.

**For the maintainer:** start here instead of searching old song folders. When you make a copied tool
more generic, improve the toolkit copy too, so the next project starts from the better version.

## Map

| Need | Go to |
|---|---|
| Decision page (cards, options, recommended, copy answers) | `review-pages/decisions-page/` (proof; single-file template in `template-single-file/`) |
| Sticky song-follow player bar for any page | `review-pages/decisions-page/tools/pages/songfollow.*` |
| Timestamp note player (watch film, note at m:ss) | `review-pages/timestamp-notes-player/` (holdfire page; chaosmonkey `notes_page.py` generator) |
| Keyframe player (stills/clips against song clock) | `review-pages/keyframe-player/` (proof r5 builder + trimmed template) |
| Scene shelf: every scene by stage, loose placement by song section, before a timeline exists | `review-pages/scene-shelf/` |
| Song player: plays the scene shelf with the song, and arranges scenes from your song wall | `review-pages/song-player/` |
| Mark points on video frames | `review-pages/markpoints/` |
| A/B shot / lip-sync / cut / take-verdict review pages | `review-pages/` (ab-sync-player, cut-review-page, lipsync-picker, take-verdict-gallery, clip-review) |
| Song timing: beats, ASR, forced alignment, timing.json | `audio/timing/` (halys chain, README has run order); Mandarin & variants in `audio/timing-extras/`, `audio/mandarin-english/`, `audio/timing-lite/` |
| Suno stem MIDI → notes | `audio/notes/` (see also the `music-notes` skill) |
| Map times between two masters | `audio/master-map/` |
| Human-dub vocal takes: locate, score per lyric line, pick, retake list, clips, comp | `audio/dub-comp/` (one config JSON per song; `dubcomp.py <config> all`) |
| Karaoke (hand-mark tool, render, .ass lyrics, karaoke film) | `karaoke/` |
| Subtitles: YouTube captions build + upload, RedNote burned-in zh | `subtitles/` |
| Image/video generation queue (Cloudflare relay, spend cap, catalog) | `gen/cloudflare/`, worker in `gen/relay/` |
| Codex image gen (exec wrapper, tmux wait/approve, kf painter) | `gen/codex/` |
| Gemini review of a render | `gen/review/` |
| Hard shots (hands, contact, occlusion, continuity): playbook, placement / motion / contour-fit checks, registered paste, hand-photo search | `hard-shots/` (master of the `hard-shots` Claude skill) |
| 3D guide renderer (three.js + Jolt/Rapier, render modes, mannequins, props pipeline) | `render/layout/` (proof version, superset of chaosmonkey's) |
| Browser frame renderer / timeline engine / encodes | `render/` |
| Edit assembly, grade/LUT, contact sheets | `edit/` |
| Generated-video QA (stutter, still tails), lip-sync measure, tracking | `qa/` |
| YouTube Shorts / making-of builder | `shorts/` |
| GPU lock / yield | `helpers/` |

## Things to know

- **Tested:** see `TESTED.md` (smoke test on short real clips: contact sheets, video QA, beat tracking, features, GPU whisper, .ass karaoke, captions build, Shorts, 3D layout render). Untested tools are marked in their READMEs; "ready" there means reads as generic.
- **Toolkit env:** python = `/home/jade/Documents/video-toolkit/.venv/bin/python`, node deps in `node_modules/` (three, playwright-core, rapier; see `ENV.md`).
  Scripts default to it (`PY=` / `THREE_DIR` / `PLAYWRIGHT_CORE` / `RAPIER_DIR` / `FFMPEG` / `CHROME` env vars override). ffmpeg = imageio_ffmpeg's binary or `ffmpeg` on PATH.
- **No local stem separation (on purpose):** BS-RoFormer/demucs/UVR scripts, models and reports were deleted; stems come from Suno (Suno MCP `audio-stems-create`). Do not re-add. See `audio/README.md`, `karaoke/README.md`.
- **Copy-into-project tools:** most scripts compute `ROOT` from their location and expect the old `tools/...` project layout (`work/`, `docs/`, `inputs/`); copy them into a project as before. Tools wired to sibling toolkit modules (cf/cfauth, sung/ctc, vfi, assemble, lyrics) find them via an appended `sys.path` entry.
- **Missing modules (not in the toolkit, were project-local):** `tools/ink/*` (roomcal), `tools/comp/seg` (grade/matte), `tools/kf/comp` + `make_review` (karaoke/film-v6), `artwork_frames` (render/encode), `cfai` (relay variant), `shots.py` (project registry; see gen/cloudflare/shots.py.example). (`av`, `torchvision` are installed in `.venv`.)
- **Saving in review pages:** pages that use `window.claude.use('db')` (notes player, lipsync
  picker, take-verdict gallery, cut page, moongazing decisions builder) work locally via
  `python3 review-pages/_shared/serve.py <root>`: answers are saved as JSON in `<root>/.review-data/`;
  published as artifacts they use the real runtime unchanged. See `review-pages/_shared/README.md`.
- **Per-song settings come from env vars, not code:** `SPEND_CAP_USD` (gen spend cap), `ARTIST`, `SONG_TITLE`,
  `SUNO_CLIP_ID`, `SONG_MP3` / `SONG_WAV` / `SONG_MASTER_WAV`, `SONG_DURATION`, `CARDS_JSON` (decision pages),
  `KF_FORBIDDEN` (ref folders the painter must never read), `PROOFREADERS`, `WHISPER_PROMPT`. Song- and story-specific data
  (lyrics, cast, decision cards, review notes) stays in each project; tools ship with small made-up examples.
- **Licence:** code MIT (`LICENSE`); third-party fonts, 3D assets and models keep their own licences, listed in `CREDITS.md`.
- **Secrets / ids are not here:** Cloudflare account id, KV namespace ids, `env.sh`, OAuth
  client secrets were deliberately left in their projects. `FAL_KEY` lives in `~/.config/fal/env`.
- **Not copied:** media, model weights, other projects' venvs, story-specific sets/shots.
- **playthru** (`/home/jade/Documents/playthru`) is its own repo (cast, motion, Godot, A/B
  review); referenced, not copied.
