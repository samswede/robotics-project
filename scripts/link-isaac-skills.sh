#!/usr/bin/env bash
# Link agent skills that ship with an Isaac Sim / Isaac Lab install into .claude/skills/
# so Claude Code picks them up. Run this on the NVIDIA machine (Isaac Sim does not run on macOS).
#   ISAAC_SIM_DIR=~/isaacsim ./scripts/link-isaac-skills.sh
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ISAAC_SIM_DIR:?set ISAAC_SIM_DIR to your Isaac Sim install}"
found=0
for src in "$ISAAC_SIM_DIR/skills" "$ISAAC_SIM_DIR/.claude/skills" "${ISAACLAB_DIR:-/nonexistent}/.claude/skills"; do
  [[ -d "$src" ]] || continue
  for s in "$src"/*/; do
    [[ -f "$s/SKILL.md" ]] || continue
    name="isaac-$(basename "$s")"
    ln -sfn "$s" ".claude/skills/$name" && echo "linked $name" && found=1
  done
done
[[ $found == 1 ]] || echo "No SKILL.md folders found under \$ISAAC_SIM_DIR (or \$ISAACLAB_DIR). Nothing linked."
echo "Linked skills are machine-local: .claude/skills/isaac-* is git-ignored."
