#!/bin/bash
# wait.sh MARKER : exit when review/codex.log has MARKER or Codex shows an approval prompt; print the pane tail
cd "${PROJ:-$PWD}"   # run from the project dir, or set PROJ=
sleep 4
until grep -q "$1" review/codex.log || tmux capture-pane -p -t moongazing:0.1 | grep -qE "Press enter to confirm|Would you like to"; do sleep 5; done
tail -2 review/codex.log; echo ----; tmux capture-pane -p -t moongazing:0.1 | tail -${2:-40}
