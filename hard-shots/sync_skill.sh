#!/usr/bin/env bash
# Regenerate the Claude skill from the master playbook: ~/.claude/skills/hard-shots/SKILL.md = frontmatter + PLAYBOOK.md (+ private/PROOF_NOTES.md when present: local only, not in git).
# The skill holds no tools of its own; they are in this folder.
set -euo pipefail
cd "$(dirname "$0")"
DEST="${HARD_SHOTS_SKILL_DIR:-$HOME/.claude/skills/hard-shots}"
mkdir -p "$DEST"
{ cat skill_frontmatter.md; echo; cat PLAYBOOK.md; [ -f private/PROOF_NOTES.md ] && { echo; cat private/PROOF_NOTES.md; }; } > "$DEST/SKILL.md"
echo "wrote $DEST/SKILL.md"
