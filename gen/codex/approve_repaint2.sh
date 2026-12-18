#!/bin/bash
# Approves ONLY Codex prompts whose command is exactly "[PYTHONPATH=work/codex/repaint2_deps] python3 work/codex/repaint2.py <words>"
# and only while that script contains no process, network or delete calls. Anything else: stop and show it.
cd "${PROJ:-$PWD}"   # run from the project dir, or set PROJ=
while true; do
  sleep 5
  grep -q "REPAINT2_" review/codex.log && { echo FINISHED; tail -1 review/codex.log; break; }
  pane=$(tmux capture-pane -p -J -t moongazing:0.1)
  echo "$pane" | grep -qE "Press enter to confirm" || continue
  cmd=$(echo "$pane" | grep -E '^\s*\$ ' | tail -1 | sed 's/^\s*\$ //')
  nxt=$(echo "$pane" | grep -A1 -E '^\s*\$ ' | tail -1)
  if echo "$cmd" | grep -qE '^(PYTHONPATH=work/codex/repaint2_deps )?python3 work/codex/repaint2\.py( [a-z0-9_]+)*\s*$' \
     && ! grep -qE "subprocess|socket|urllib|requests|os\.system|rmtree|os\.remove|unlink|http" work/codex/repaint2.py \
     && echo "$pane" | grep -q "Would you like to run the following command"; then
    echo "APPROVED: $cmd"; tmux send-keys -t moongazing:0.1 Enter; sleep 3
  else
    echo "NEEDS REVIEW:"; echo "$pane" | tail -30; break
  fi
done
