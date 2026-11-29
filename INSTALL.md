# Installation

The core loop (CAD → print check → MuJoCo sim → firmware config) needs only **uv** and runs on
macOS (Apple Silicon or Intel), Linux and Windows/WSL. KiCad and OrcaSlicer are optional and add
layers L4 and L2-slicing. Isaac Sim runs on a separate NVIDIA machine.

| Tool | Needed for | Mac? | Install |
|---|---|---|---|
| git, gh, git-lfs | everything | ✓ | `brew install gh git-lfs && git lfs install` |
| uv (Python 3.12 managed for you) | the `rb` toolchain | ✓ | `brew install uv` |
| build123d, MuJoCo, numpy, matplotlib | L1–L3 | ✓ | `uv sync` (from `pyproject.toml`) |
| **Claude Code** | the agent | ✓ | https://claude.com/claude-code, then run `claude` in the repo |
| KiCad 10 (`kicad-cli`) | L4 ERC/DRC/STEP | ✓ | `brew install --cask kicad` |
| OrcaSlicer | L2 slicing | ✓ | `brew install --cask orcaslicer` + profiles, see `shared/print_profiles/README.md` |
| Fusion 360 | optional organic CAD | ✗ *not on the lead laptop* | teammates export STEP into `projects/<p>/cad/fusion/` |
| Isaac Sim / Isaac Lab | L6 high-fidelity sim + RL | ✗ (Linux/Windows + RTX GPU) | NVIDIA docs; then `scripts/link-isaac-skills.sh` |

## 1. Clone and set up (macOS)
```bash
gh repo clone samswede/robotics-project
cd robotics-project
./scripts/setup.sh            # uv, git-lfs, gh, Python env, smoke test
./scripts/setup.sh --apps     # optional: also KiCad 10 + OrcaSlicer (several GB)
```
Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`, then `uv sync`. Get KiCad 10 from your distro's
PPA or flatpak and OrcaSlicer from its AppImage. Point `KICAD_CLI` / `ORCA_SLICER` at the binaries if they are
not on PATH.

## 2. Check it works
```bash
uv run rb list
uv run rb verify leg          # ~20 s → projects/leg/exports/verify_report.md
open projects/leg/exports/renders/thigh_preview.png projects/leg/exports/sim/leg.mjcf_sim.png
uv run mjpython -m mujoco.viewer --mjcf=projects/leg/exports/urdf/leg.mjcf.xml   # interactive (macOS needs mjpython)
```
You should see PASS for L0/L1/L2/L5, WARN for L3 (deliberate sizing warnings; see the project CLAUDE.md),
and SKIP for L4 on the leg.

## 3. Claude Code
```bash
claude            # in the repo root
```
Claude Code loads `CLAUDE.md`, the project skills in `.claude/skills/` (robot-loop, cad-part, sim-check,
pcb-check, new-robot), the `design-reviewer` agent, and `.claude/settings.json`. That file pre-approves
the `rb` commands and has a hook that reminds Claude which check to run after each edit.
A good first prompt:

> Read docs/ITERATION_LOOP.md. Then, on projects/arm, get rid of the shoulder_pitch saturation warning without
> shortening the reach. Iterate through L1–L3 and log what you tried.

## 4. Optional integrations
**KiCad MCP server.** Lets Claude query nets and footprints inside KiCad. The CLI loop (`rb pcb`) works
without it. Install a KiCad MCP server you trust (for example the community `KiCAD-MCP-Server`) by following its
README. Then copy `.mcp.json.example` to `.mcp.json` (git-ignored, machine-local) and fill in the command,
or run `claude mcp add --scope local kicad -- <command>`.

**OrcaSlicer headless slicing.** Export your printer, process and filament presets to `shared/print_profiles/`
(see the README there). After that, `rb print` reports print time and filament mass.

**Isaac Sim (NVIDIA machine).** Clone the repo there, run `uv sync && uv run rb sim <project>` to generate the URDF, then:
```bash
${ISAAC_SIM_DIR}/python.sh tools/isaac/verify_robot_physics.py projects/leg/exports/urdf/leg.urdf
ISAAC_SIM_DIR=... ./scripts/link-isaac-skills.sh     # link NVIDIA's agent skills, if your install ships them
```
The Isaac script targets the Isaac Sim 4.5/5.x API and has **not** been run from this Mac, so expect to adjust
import names for your version.

**Fusion 360 (another machine).** Export STEP (and optionally F3D) to `projects/<p>/cad/fusion/`. These go through
Git LFS. Use them in build123d with `import_step(...)` for interference checks. Interfaces stay in specs.yaml.

## Troubleshooting
- `UnicodeDecodeError ... ascii`: your shell locale is ASCII. `rb` always reads files as UTF-8; set `LANG=en_US.UTF-8` for other tools.
- `render skipped: …` in `rb sim`: no OpenGL context (SSH/CI). Physics still runs. On Linux set `MUJOCO_GL=egl` or `osmesa`.
- `no mass data for part …`: run `uv run rb build <project>` before `rb sim`.
- MuJoCo viewer on macOS must be launched with `mjpython`, not `python`.
