# helpers/ - small cross-process GPU etiquette scripts

D = /home/jade/Documents. Several agents/sessions share one RTX 3090; these keep them from colliding.
| file | what | copied from (mtime) | deps | hardcoding | status |
|---|---|---|---|---|---|
| gpulock.py | `GpuSlot` context manager: cross-process GPU semaphore, N slot flock files (env `ENGRAVE_GPU_SLOTS`, default 2); kernel frees locks if a job dies | D/1-music-shipped/rewind-take-two/tools/engrave/gpulock.py (2026-10-11) | python stdlib | `ENGRAVE_*` env names, lock dir `~/.cache/engrave/locks` | ready (rename env to a neutral name) |
| gpu.sh | `gpu.sh CMD...`: waits until GPU memory used < 11500 MiB, takes `flock /tmp/vibesong-gpu.lock`, rechecks, then `exec nice -n 10 CMD` | D/vibesong/work/charlie_r1/gpu.sh (2026-12-04) | nvidia-smi, flock | lock name `/tmp/vibesong-gpu.lock` (change per project), 11500 MiB threshold | ready |
| gpu_yield.sh | low-priority gate: waits until nobody holds/waits on the lock and no Godot render runs for QUIET s (default 20), then runs one command at nice 19; for a session that must yield to another | D/vibesong/tools/collab/gpu_yield.sh (2026-12-06) | fuser, pgrep | same lock path; `pgrep 'Godot_v4.*--glb'` | needs generalising (process pattern) |
Use gpu.sh and gpu_yield.sh with the SAME lock path so they interoperate; gpulock.py uses its own slot files (a different mechanism, for in-Python jobs).

## Self-containment (2026-12-07)
No change needed (stdlib; lock dir `~/.cache/engrave/locks`).
