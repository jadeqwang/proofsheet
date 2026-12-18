#!/bin/bash
# wait until Codex asks for approval, finishes the job, or goes idle; then show the pane (the caller reads it and decides)
cd "${PROJ:-$PWD}"   # run from the project dir, or set PROJ=
for i in $(seq 1 ${1:-90}); do
  sleep 4
  grep -q "RENDER_V10_DONE" review/codex.log && { echo "== LOG: $(tail -1 review/codex.log)"; break; }
  pane=$(tmux capture-pane -p -J -t public-cut:0.1)
  echo "$pane" | grep -qE "Would you like to|Press enter to confirm|Allow command" && { echo "== PROMPT"; break; }
  echo "$pane" | grep -q "esc to interrupt" || { echo "== IDLE"; break; }
done
tmux capture-pane -p -J -t public-cut:0.1 | grep -v "^\s*$" | tail -${2:-28}
