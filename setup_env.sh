#!/usr/bin/env bash
# Idempotent rebuild of the shared toolkit env (python .venv + node_modules).
set -euo pipefail
cd "$(dirname "$0")"
PYV=3.12
export UV_CACHE_DIR="${UV_CACHE_DIR:-/data/uv-cache}" TMPDIR="${TMPDIR:-/data/tmp}"; mkdir -p "$UV_CACHE_DIR" "$TMPDIR"  # / is nearly full; keep cache+tmp on /data
[ -x .venv/bin/python ] || uv venv --python "$PYV" .venv
# torch/torchaudio/torchvision from the CUDA 12.4 index (RTX 3090, driver 550)
uv pip install --python .venv/bin/python --index-url https://download.pytorch.org/whl/cu124 \
  --extra-index-url https://pypi.org/simple torch==2.6.0 torchaudio==2.6.0 torchvision==0.21.0
uv pip install --python .venv/bin/python -r requirements.txt
# beat_this is not on PyPI
.venv/bin/python -c 'import beat_this' 2>/dev/null || \
  uv pip install --python .venv/bin/python https://github.com/CPJKU/beat_this/archive/main.zip
# Node: playwright-core/playwright use system Chrome (/usr/bin/google-chrome); no browser download
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install
# faster-whisper (ctranslate2) needs cuBLAS/cuDNN from the nvidia wheels: lazy preload on import, no LD_LIBRARY_PATH needed
cp sitecustomize_cuda_preload.py .venv/lib/python$PYV/site-packages/sitecustomize.py
