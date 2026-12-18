#!/bin/bash
# BED+CAR F1 hand-fix keyframes via Codex image_gen (route rule: Codex first). One job at a time under the shared lock.
cd "${PROJ:-$PWD}"   # run from the project dir, or set PROJ=
R=design/characters/refs
for n in point blade; do
  flock /tmp/chaosmonkey-codex.lock codex exec -s workspace-write --skip-git-repo-check "$(cat work/codex/bc_F1p_$n.prompt)" -i media/kf/v4/bedcar/F1c_t4.jpg -i $R/child_heads_v3.jpg -i $R/child_heads_v3_hand.jpg < /dev/null > work/codex/bc_F1p_$n.log 2>&1
  echo "$n exit $? $(ls -la media/kf/v4/bedcar/F1p_${n}_codex.png 2>&1)"
done
