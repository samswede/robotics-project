#!/usr/bin/env bash
# One-shot setup for macOS (Apple Silicon or Intel). Linux: see INSTALL.md.
#   ./scripts/setup.sh            core toolchain (Python, build123d, MuJoCo) + smoke test
#   ./scripts/setup.sh --apps     also install KiCad 10 and OrcaSlicer (large downloads)
set -euo pipefail
cd "$(dirname "$0")/.."

want_apps=false
[[ "${1:-}" == "--apps" ]] && want_apps=true

if [[ "$(uname)" != "Darwin" ]]; then
  echo "This script targets macOS. On Linux follow INSTALL.md (uv + apt/flatpak for KiCad/Orca)."; exit 1
fi
command -v brew >/dev/null || { echo "Install Homebrew first: https://brew.sh"; exit 1; }

echo "==> CLI tools (uv, git-lfs, gh)"
brew list uv >/dev/null 2>&1 || brew install uv
brew list git-lfs >/dev/null 2>&1 || brew install git-lfs
brew list gh >/dev/null 2>&1 || brew install gh
git lfs install --local >/dev/null

if $want_apps; then
  echo "==> KiCad 10 + OrcaSlicer"
  brew list --cask kicad >/dev/null 2>&1 || brew install --cask kicad
  brew list --cask orcaslicer >/dev/null 2>&1 || brew install --cask orcaslicer
fi

echo "==> Python environment (build123d, MuJoCo, …)"
uv sync

echo "==> Optional apps"
for p in "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli:KiCad (L4 PCB checks)" \
         "/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer:OrcaSlicer (L2 slicing)"; do
  [[ -x "${p%%:*}" ]] && echo "   ✓ ${p#*:}" || echo "   · ${p#*:} not installed — run ./scripts/setup.sh --apps"
done

echo "==> Smoke test: full loop on the example arm (no renders)"
uv run rb verify arm --no-render >/dev/null && echo "   ✓ arm verify ran" || echo "   ! arm verify reported FAIL — run 'uv run rb verify arm' to see why"

echo
echo "Done. Next: 'claude' in this folder, then ask: \"read docs/ITERATION_LOOP.md and run the loop on projects/leg\""
