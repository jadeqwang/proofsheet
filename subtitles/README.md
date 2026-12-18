# subtitles/ : YouTube caption tracks, Rednote burned-in Chinese, SRT export

Copied verbatim (`cp -p`) from the projects named below; sources are read-only. No media, no secrets (`yt_upload.py` reads an OAuth
`client_secret.json` you pass on the command line and stores its token in `~/.config/yt-captions/token.json`; neither is here).
Translations are per-song data and live in each song's project (e.g. `design/subtitles/tr/<lang>.json` for chaosmonkey).

## Output naming conventions (seen in `/home/jade/Documents/1-music-shipped/`)
- `youtube-subtitles/<song>/<song>.<lang>.srt`, one folder per song (slugs: `chaos-monkey, hold-fire, moongazing, orbital-sunrise, rare-earth, rewind`).
  `<lang>` = the YouTube language code. Standard 11: `en, es, fr, pt-BR, ru, ar, hi, id, uk, zh-Hans, zh-Hant`. Chaos Monkey adds `de, it, ja, ko, vi` (16).
  `en` is the master: every other track must have the identical cue count and timestamps (checked byte for byte by `check_subtitles.py`).
  UTF-8, no BOM, LF only; max 2 lines per cue, about 42 chars/line (18-20 for Chinese); Arabic gets RLM (U+200F); French gets no-break spaces before `; : ! ?`.
  `yt_upload.py` takes any `<anything>.<lang>.srt`, so this convention uploads as is. The unlisted karaoke uploads are not in scope.
- `rednote-subtitles/<song>_rednote_zh-Hans_1080p.mp4` (Chinese burned in, audio copied), `<song>_post_text.txt` (Rednote post: `标题：` title line, then `正文：` body starting with `《Title》（English title）` and the artist line), `covers/<song>_cover_3x4.jpg` (only rare-earth present). Slugs as above.
- Per-song working naming: `subtitles/<slug>.zh-Hans.srt` as the base for the burn-in, `rednote/<slug>_zh-Hans.ass` as the generated ASS, `deliverables/subtitles/<slug>.<lang>.srt` (holdfire).
- Bilingual release set (moongazing): `<song>.zh-en.srt` / `.zh-en.vtt` (original line + translation), `<song>.en.srt`, `<song>.zh.srt`.
- Stills (voyager-stills): `<song>_<m>m<ss>s_<description>.png`.

## Tool table
Status: ready / needs generalising / pattern only.

| Subfolder/file | What it does | Copied from (mtime) | Dependencies | Hardcoding to change for a new song | Status |
|---|---|---|---|---|---|
| `youtube-captions/base_cues.py` | song timing lines -> `design/subtitles/cues.json` (min dur 1.2, linger 0.35, gap 0.04; skips parenthetical echoes) | `/home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/subs/` (2026-11-22) | stdlib; project's `tools/cut/lyrics.py` (RAP_ENGLISH) | `analysis/timing_v4.json`, the lyrics import, caption policy | needs generalising |
| `youtube-captions/build.py` | `cues.json` + `design/subtitles/tr/<lang>.json` -> `previews/subtitles/<song>.<lang>.srt` (+ .vtt); `--check ja ko` validates ids, line count, line length, reading speed | same | stdlib | `ROOT/design/subtitles`, output name `chaosmonkey` | needs generalising (small) |
| `youtube-captions/zh_from_screen.py` | Chinese tracks from the Chinese already on screen (zh-Hans verbatim, zh-Hant via char table `HANT`) | same | stdlib | `MAP` cue-id -> text key, `design/text/lyrics_zh_v7.txt`, HANT table | pattern only |
| `youtube-captions/yt_upload.py` | upload/replace caption tracks via YouTube Data API v3 (stdlib only, OAuth desktop flow, `--dry-run`, `--only`) | same | stdlib; Google Cloud OAuth client (Desktop) with YouTube Data API v3; ~400 quota units per track | none (video id and dir are CLI args) | ready |
| `youtube-captions-holdfire/subtitles.py` | per-line cues from `timing.json` + `subtitles_lyrics.json` (11 languages); cue = first word to last word + 0.8 s, never < 1 s; line breaking, French nbsp, Arabic RLM | `/home/jade/Documents/1-music-shipped/holdfire/tools/t2/` (2026-10-31) | stdlib | `render/data/timing.json`, `tools/t2/subtitles_lyrics.json` (not copied: 39 KB Hold Fire text, defines the schema), output `hold_fire.<lang>.srt` | needs generalising (more generic than chaosmonkey's) |
| `youtube-captions-holdfire/check_subtitles.py` | validator: encoding, block structure, en-master identity, overlaps, leftover English, mojibake, Simplified in zh-Hant, Arabic RLM/commas, 2-line and length limits, last cue inside media | same | stdlib (imports `subtitles.py`); ffprobe for `--media` | `hold_fire` names, English word lists | ready after renaming |
| `rednote-burnin/make_ass.py` | build ASS from `zh-Hans.srt` with per-cue overrides (DROP table for HUD labels, per-cue x/y/text/style, 【】 stripping, 《》 for book titles) and `--render` to burn in with libass | `/home/jade/Documents/1-music-shipped/rewind-take-two/rednote/` (2026-10-31; most developed; same lineage as orbital-sunrise-video, rare-earth-techno-remix, moongazing-public-version `rednote/make_ass.py`, 74-79 differing lines each) | ffmpeg with libass, Noto Sans CJK SC Medium (OFL; `REDNOTE_FONTSDIR`) | `ARTIST_NAME, SLUG, SOURCE, SRT, VF_PRE, CRF, SIZE...`, `DROP`, `CUES`, `EXTRA` tables | needs generalising (config at top) |
| `rednote-burnin/rewind_zh-Hans.ass` | example output | same | | | example |
| `rednote-burnin-holdfire/rednote_zh.py` + `rednote_zh.json`, `rednote_zh_tags.json` | newer variant: placement and on-screen text per cue from json, `--track` finds moving on-screen tags (chess kings) in the master's frames and rides Chinese on them, `--test START DUR`, stops on missing glyphs or off-frame text | `/home/jade/Documents/1-music-shipped/holdfire/tools/t2/` (2026-10-31/11-01) | fontTools, opencv (cv2), numpy, ffmpeg libass, Noto Sans CJK SC | json files are per-song (Hold Fire cues and tag colours); paths `deliverables/subtitles/hold_fire.zh-Hans.srt` | pattern only (use for moving-tag cases; `make_ass.py` is simpler) |
| `srt-export/export_subtitles.py` | export aligned lyrics (`lyrics_timing.json`) as plain UTF-8 SRT + WebVTT | `/home/jade/Documents/1-music-shipped/moongazing-public-version/review/subtitles/` (2026-10-12) | stdlib | `SOURCE = work/engine/analysis/lyrics_timing.json` | ready (small) |
| `srt-export/make_subs_bilingual.py` (+ `README_moongazing_subs.md`) | bilingual zh/en SRT+VTT, en-only and zh-only from lyrics_timing.json + card timings; italics for on-screen text | `/home/jade/Documents/1-music-shipped/moongazing/release/subs/` (2026-10-09) | stdlib | card timings from `render/src/sections`, translations inline, repo layout | pattern only |

## Not copied
`orbital-sunrise-video`, `rare-earth-techno-remix`, `moongazing-public-version` `rednote/make_ass.py` (variants of the rewind one, differing in config blocks only), holdfire `check`/placement data other than listed, all `.srt`/`.mp4` outputs (they stay in `1-music-shipped/youtube-subtitles` and `rednote-subtitles`, which have no scripts of their own).

## Provenance (every copied file)
| Destination (under subtitles/) | Source | mtime |
|---|---|---|
| youtube-captions/base_cues.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/subs/base_cues.py | 2026-11-22 |
| youtube-captions/build.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/subs/build.py | 2026-11-22 |
| youtube-captions/zh_from_screen.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/subs/zh_from_screen.py | 2026-11-22 |
| youtube-captions/yt_upload.py | /home/jade/Documents/1-music-shipped/chaosmonkey-video/tools/subs/yt_upload.py | 2026-11-22 |
| rednote-burnin/make_ass.py | /home/jade/Documents/1-music-shipped/rewind-take-two/rednote/make_ass.py | 2026-10-31 |
| rednote-burnin/rewind_zh-Hans.ass | /home/jade/Documents/1-music-shipped/rewind-take-two/rednote/rewind_zh-Hans.ass | 2026-10-31 |
| youtube-captions-holdfire/subtitles.py | /home/jade/Documents/1-music-shipped/holdfire/tools/t2/subtitles.py | 2026-10-31 |
| youtube-captions-holdfire/check_subtitles.py | /home/jade/Documents/1-music-shipped/holdfire/tools/t2/check_subtitles.py | 2026-10-31 |
| rednote-burnin-holdfire/rednote_zh.py | /home/jade/Documents/1-music-shipped/holdfire/tools/t2/rednote_zh.py | 2026-10-31 |
| rednote-burnin-holdfire/rednote_zh.json | /home/jade/Documents/1-music-shipped/holdfire/tools/t2/rednote_zh.json | 2026-11-01 |
| rednote-burnin-holdfire/rednote_zh_tags.json | /home/jade/Documents/1-music-shipped/holdfire/tools/t2/rednote_zh_tags.json | 2026-11-01 |
| srt-export/export_subtitles.py | /home/jade/Documents/1-music-shipped/moongazing-public-version/review/subtitles/export_subtitles.py | 2026-10-12 |
| srt-export/make_subs_bilingual.py | /home/jade/Documents/1-music-shipped/moongazing/release/subs/make_subs.py | 2026-10-09 |
| srt-export/README_moongazing_subs.md | /home/jade/Documents/1-music-shipped/moongazing/release/subs/README.md | 2026-10-07 |

## Self-containment (2026-12-07)
`youtube-captions/base_cues.py` finds `lyrics` in `edit/cut-chaosmonkey/`. `rednote-burnin*` download Noto Sans CJK SC Medium into a work dir (`REDNOTE_FONTSDIR=`); `rednote_zh.json` `out` path is per project.
