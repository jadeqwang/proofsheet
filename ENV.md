# Shared environment

Built 2026-12-07. One venv + one node_modules for the whole toolkit.

## Canonical paths
- PY=/home/jade/Documents/video-toolkit/.venv/bin/python   (Python 3.12, uv-managed)
- THREE_DIR=/home/jade/Documents/video-toolkit/node_modules/three   (r170, 0.170.0)
- PLAYWRIGHT_CORE=/home/jade/Documents/video-toolkit/node_modules/playwright-core   (1.56.1; `playwright` 1.56.1 also installed for the tools that import it)
- Chrome: /usr/bin/google-chrome (no browsers are downloaded)

Activate: `source /home/jade/Documents/video-toolkit/.venv/bin/activate` (or call $PY directly).

## Rebuild
`/home/jade/Documents/video-toolkit/setup_env.sh` (idempotent): creates the venv, installs torch 2.6.0 / torchaudio 2.6.0 / torchvision 0.21.0 from the cu124 index (RTX 3090, driver 550, CUDA 12.4), then requirements.txt, then beat_this (GitHub zip, not on PyPI), then `npm install`.
Note: the root disk is ~100% full, so the script puts the uv cache and TMPDIR on /data (/data/uv-cache, /data/tmp). Keep it that way.

## Verified (all import OK)
numpy scipy soundfile soxr librosa pyloudnorm faster_whisper stable_whisper pypinyin cv2 mediapipe PIL imageio_ffmpeg matplotlib yaml requests av fontTools jsonschema sherpa_onnx onnxruntime(-gpu: TensorRT/CUDA/CPU providers) torch torchaudio torchvision beat_this.
torch 2.6.0+cu124, cuda.is_available() = True; torchaudio.pipelines.MMS_FA loads its bundle (weights download on first use); torchvision raft_large importable (slowmo.py).
Node: require('playwright-core'), require('playwright'), import('three') (REVISION 170), three/addons/controls/OrbitControls.js all OK.

## Deliberately excluded
Stem separation: audio-separator, demucs, onnx separation models, diffq, julius, onnx2torch (stems come from Suno).

## Not installed
- bpy / mathutils: Blender's own Python only (Blender scripts).
- `liveportrait` (qa/lipsync/rare-earth/relip.py): a local/external repo module, not a pip package.
- rendering engines that want three r186 / playwright 1.63 (rewind/holdfire engines) keep their own `npm install` in their folder; the root install is r170 / 1.56.1.
- No failed installs.

## Fixes after smoke test (2026-12-07)
- `av` pinned to 15.1.0: faster-whisper 1.2.1 calls `av.open(..., metadata_errors=)`, which av 16+ removed.
- `sitecustomize_cuda_preload.py` → `.venv/.../sitecustomize.py`: preloads cuBLAS/cuDNN from the nvidia wheels the first
  time `ctranslate2` is imported, so faster-whisper runs on GPU via `.venv/bin/python` without `LD_LIBRARY_PATH`.
  Verified: large-v3 float16 on CUDA transcribed a 20 s excerpt from a file path.
- `@dimforge/rapier3d-compat` 0.21 added (layout physics checks).
