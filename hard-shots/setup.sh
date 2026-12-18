#!/usr/bin/env bash
# Idempotent setup for the hard-shots tools.
#  - placecheck / motioncheck / contourfit / regcomp run on the shared toolkit venv (../.venv: OpenCV, MediaPipe, PyYAML,
#    Pillow, numpy). Build that first with ../setup_env.sh.
#  - handsearch needs CLIP + DINOv2 (CPU torch, open_clip, transformers): its own venv under $HARD_SHOTS_HOME
#    (default ~/.local/share/hard-shots), so the toolkit's CUDA torch pin is left alone. Skip with --no-handsearch.
#  - the MediaPipe hand model goes to models/hand_landmarker.task (Google, Apache-2.0).
#  - placecheck and motioncheck's judge call the `claude` CLI (Claude Code) on PATH; --no-vlm skips motioncheck's judge.
set -euo pipefail
cd "$(dirname "$0")"
HS_HOME="${HARD_SHOTS_HOME:-$HOME/.local/share/hard-shots}"
MODEL_URL=https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task

if [ ! -x ../.venv/bin/python ]; then echo "toolkit venv missing: run ../setup_env.sh first" >&2; exit 1; fi
../.venv/bin/python -c 'import cv2, mediapipe, yaml, PIL, numpy' || { echo "toolkit venv lacks cv2/mediapipe/yaml/PIL: rerun ../setup_env.sh" >&2; exit 1; }

mkdir -p models
[ -s models/hand_landmarker.task ] || curl -fL -o models/hand_landmarker.task "$MODEL_URL"

if [ "${1:-}" != "--no-handsearch" ]; then
  [ -x "$HS_HOME/venv/bin/python" ] || uv venv -p 3.12 "$HS_HOME/venv"
  VIRTUAL_ENV="$HS_HOME/venv" uv pip install --index-strategy unsafe-best-match -r tools/handsearch/requirements.txt
  mkdir -p "$HS_HOME/models"
  [ -s "$HS_HOME/models/hand_landmarker.task" ] || cp models/hand_landmarker.task "$HS_HOME/models/"
fi
command -v claude >/dev/null || echo "note: 'claude' CLI not on PATH; placecheck and the motioncheck judge need it" >&2
echo "hard-shots ready"
