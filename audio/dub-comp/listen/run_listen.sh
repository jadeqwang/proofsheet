#!/bin/bash
# run_listen.sh <work_dir> [N]  : Astra (Codex) listening pass over <work_dir>/clips. Run inside tmux:
#   tmux new-session -d -s dub-astra "/home/jade/Documents/video-toolkit/audio/dub-comp/listen/run_listen.sh <work_dir>; bash"
# Prompt = <work_dir>/astra/prompt_listenN.txt (make it from prompt_template.txt: replace <WORK>, song rules, priorities).
# Done when <work_dir>/astra/astra.log has ASTRA_LISTEN_EXITN. Output: astra/listen.json + listen.md (saved per section).
W=$1; N=${2:-1}; cd "$W" || exit 1
mkdir -p astra/tmp; export TMPDIR=$W/astra/tmp
if [ -s astra/session_id ] && [ "$N" != 1 ]; then
  codex exec resume --skip-git-repo-check -c sandbox_mode=workspace-write --json -o astra/last$N.md "$(cat astra/session_id)" - < astra/prompt_listen$N.txt > astra/run$N.jsonl 2> astra/run$N.err
else
  codex exec --skip-git-repo-check -s workspace-write --json -o astra/last$N.md - < astra/prompt_listen$N.txt > astra/run$N.jsonl 2> astra/run$N.err
  grep -o '"thread_id":"[^"]*"' astra/run$N.jsonl | head -1 | cut -d'"' -f4 > astra/session_id
fi
echo "ASTRA_LISTEN_EXIT$N $?" >> astra/astra.log
