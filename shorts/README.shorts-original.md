# Shorts

Vertical YouTube Shorts (1080×1920) cut from the four finished music videos, to bring science-minded
viewers (vlogbrothers, NileRed, Kurzgesagt, melodysheep) to the full videos. Each Short opens on a true,
surprising line of text from the film's own research, starts on a strong musical moment, and runs 15–35 s.

The source repos are only read. Nothing here writes outside `shorts/`.

## Layout of this folder

| Path | What |
|---|---|
| `specs/<id>.json` | one Short: source, segments, layout, caption text. Field reference in `specs/README.md` |
| `tools/build_short.py` | builds a spec → `out/<id>.mp4` + `review/<id>_sheet.jpg` |
| `tools/makingof.py` / `tools/replay.py` | making-of Shorts: source over film in sync / one shot replayed once per stage |
| `out/` | the Shorts (H.264 CRF 18, AAC 256k, 24 fps) |
| `review/` | 8-frame sheets and other check images |
| `status/` | each worker's progress notes, decisions, and the source of every factual caption |
| `DECISIONS.md` | open questions for Jade, and what to do before posting |
| `work/` | rendered caption layers and the ffmpeg command for each Short (scratch) |

```bash
.venv/bin/python tools/build_short.py specs/orbital-airlock.json            # final
.venv/bin/python tools/build_short.py specs/orbital-airlock.json --preview  # fast check
```

`.venv` was made with `uv venv` + `uv pip install pillow numpy imageio-ffmpeg`; ffmpeg comes from
imageio-ffmpeg (the system has none, and this build has no drawtext, so captions are PNG layers drawn with Pillow).

## Sources

| Film | File used | Why |
|---|---|---|
| Orbital Sunrise | `orbital-sunrise-video/video/out/masters/Orbital_Sunrise_extended_original_artwork_4K_master.mp4` | the published 4K cut |
| Rare Earth | `rare-earth-techno-remix/out/rare_earth_1080p.mp4` | the release cut |
| Moongazing | `moongazing-public-version/review/moongazing_public_v10_1080p.mp4` | public cut v10 (final) |
| Rewind | `rewind-take-two/deliverables/rewind_v10b_master_1080p_sfx.mp4` | v10b is final: the Bean reflection shows her neck (Jade, 2026-10-22) |

## QA and review page

After rendering, run these commands from any directory:

```bash
/home/jade/Documents/1-music-shipped/shorts/.venv/bin/python -B /home/jade/Documents/1-music-shipped/shorts/tools/qa.py
/home/jade/Documents/1-music-shipped/shorts/.venv/bin/python -B /home/jade/Documents/1-music-shipped/shorts/tools/gallery.py
```

Open `/home/jade/Documents/1-music-shipped/shorts/review/index.html` in a browser for the offline video gallery,
captions, source segments, QA badges, HOLD reasons, and contact-sheet links. The checker writes
`/home/jade/Documents/1-music-shipped/shorts/review/QA.md` and
`/home/jade/Documents/1-music-shipped/shorts/review/qa.json` using six parallel workers. To check selected
videos, pass their absolute MP4 paths to `qa.py`; that run replaces the report with those selected results.
Preview renders are excluded. Files modified less than 20 seconds ago are marked SKIP; re-run both commands
once renders finish. FAIL results give the checker a nonzero exit code. HOLD means review the spec's reason
before publishing; automated QA does not clear a HOLD.
