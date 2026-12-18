#!/bin/bash
set -eu
# Join the shared lock only while enough memory is free. Check again after competing waiters.
while :; do
  if [ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)" -lt 11500 ]; then
    exec 9>/tmp/vibesong-gpu.lock
    if flock -w 3 9; then
      if [ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)" -lt 11500 ]; then
        exec nice -n 10 "$@"
      fi
      flock -u 9
    fi
  fi
  sleep 3
done
