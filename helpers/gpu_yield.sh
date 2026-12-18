#!/bin/bash
# Low-priority GPU gate for the COLLAB ears agent (Jade 2026-12-07: other Claude has GPU priority).
# usage: tools/collab/gpu_yield.sh <render.sh> GLB SHOTS.json OUTDIR [LOOK.json]
# Waits until nobody else holds or waits on /tmp/vibesong-gpu.lock and no other Godot
# render is running, continuously for QUIET seconds, then runs ONE render at nice 19.
# Keep each call small (<= ~30 shots) so the other session never waits long.
set -u
QUIET=${QUIET:-20}
busy() {
  fuser /tmp/vibesong-gpu.lock >/dev/null 2>&1 && return 0
  pgrep -f 'Godot_v4.*--glb' >/dev/null 2>&1 && return 0
  return 1
}
calm=0
while [ "$calm" -lt "$QUIET" ]; do
  if busy; then calm=0; else calm=$((calm+2)); fi
  sleep 2
done
exec nice -n 19 "$@"
