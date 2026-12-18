#!/bin/bash
# approve_script.sh NAME MARKER
# Approves ONLY Codex prompts whose command is exactly "[PYTHONPATH=work/codex/<x>_deps] python3 work/codex/NAME.py <plain words>"
# and only while that script contains no process, network or delete calls. Anything else: stop and show it.
cd "${PROJ:-$PWD}"   # run from the project dir, or set PROJ=; [ -n "$1" ] && [ -n "$2" ] || exit 2
re="^(PYTHONPATH=work/codex/[a-z0-9_]+_deps )?python3 work/codex/$1\.py( [A-Za-z0-9_.]+)*\s*$"
while true; do
  sleep 5
  grep -q "$2" review/codex.log && { echo FINISHED; tail -1 review/codex.log; break; }
  pane=$(tmux capture-pane -p -J -t moongazing:0.1)
  echo "$pane" | grep -qE "Press enter to confirm" || continue
  cmd=$(echo "$pane" | grep -E '^\s*\$ ' | tail -1 | sed 's/^\s*\$ //')
  if echo "$cmd" | grep -qE "$re" \
     && ! grep -qE "subprocess\.|socket|urllib|requests|os\.system|rmtree|os\.remove|unlink|http" work/codex/$1.py \
     && echo "$pane" | grep -q "Would you like to run the following command"; then
    echo "APPROVED: $cmd"; tmux send-keys -t moongazing:0.1 Enter; sleep 3
  elif echo "$pane" | grep -q "Would you like to make the following edits" \
     && echo "$pane" | tr -d '\n ' | grep -qE "Destination:$(pwd)/(media/keyframes_public/|work/codex/|render/src/|review/scrub_report)"; then
    echo "APPROVED EDIT: $(echo "$pane" | grep -A2 Destination | tr -d '\n' | cut -c1-160)"; tmux send-keys -t moongazing:0.1 Enter; sleep 3
  else
    echo "NEEDS REVIEW:"; echo "$pane" | tail -34; break
  fi
done
