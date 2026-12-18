#!/bin/bash
# Rebuild the karaoke film from scratch: lyrics -> film occupancy -> .ass -> video -> mux -> checks.
#   bash tools/karaoke/build_karaoke_film.sh            (everything)
#   bash tools/karaoke/build_karaoke_film.sh mux        (only re-mux, e.g. after a new karaoke WAV)
# See docs/edits/al_karaoke_NOTES.md.
set -e
cd "$(dirname "$0")/../.."
PY="${PY:-/home/jade/Documents/video-toolkit/.venv/bin/python}"   # toolkit env; override with PY=...
if [ "$1" = "mux" ]; then $PY tools/karaoke/make_karaoke_film.py mux; exit; fi
$PY tools/karaoke/build_lyrics_v6.py                       # tools/karaoke/lyrics_v6_timed.json (+ .txt)
$PY tools/karaoke/film_occupancy.py                        # work/karaoke_v3/occupancy.json (faces + film lettering, every 0.25 s)
$PY tools/karaoke/onscreen_words.py                        # work/karaoke_v3/onscreen.json (which lyric words the film already shows; ~3 min)
$PY tools/karaoke/decide_shown.py                          # tools/karaoke/shown_lines.json (draw only lines not on screen; re-check OVERRIDE after a new cut)
$PY tools/karaoke/make_karaoke_film.py ass                 # tools/karaoke/Proof_karaoke_v6.ass + _placement.txt
$PY tools/karaoke/make_karaoke_film.py video               # work/karaoke_v3/Proof_karaoke_video.mp4 (~1.5 min)
$PY tools/karaoke/make_karaoke_film.py mux                 # media/final/Proof_karaoke_1080p.mp4
$PY tools/karaoke/verify_timing.py                         # work/karaoke_v3/verify_timing.txt
[ -f inputs/karaoke/Proof_lead_v6.wav ] && $PY tools/karaoke/onset_check.py inputs/karaoke/Proof_lead_v6.wav | head -1
