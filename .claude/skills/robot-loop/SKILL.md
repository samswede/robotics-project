---
name: robot-loop
description: Drive a robot design change through the layered iteration loop (spec → CAD → print → sim → PCB → firmware) with verification and logging. Use for any change to a project under projects/ — "make X lighter/stronger", "fix the sim warning", "add a part", "change a joint".
---

# Robot iteration loop

You are running the inner loop for one project. Humans own printing and bench tests. Your job is
to bring the design to a state where everything up to L5 passes and the artifacts look right.

## 1. Orient (every time)
1. `uv run rb list`. Identify the project `P`.
2. Read `projects/P/CLAUDE.md` and the top 3 entries of `projects/P/LOG.md`.
3. Run `uv run rb verify P --no-render` for the baseline, and note the current WARN/FAIL lines and key numbers.
4. Restate the goal as a **gate**, for example "elbow peak torque < 0.6 N·m and L1–L3 pass". If the user gave no
   measurable gate, propose one.

## 2. Change at the lowest layer that owns it
- An interface, dimension, limit, actuator or material → `specs.yaml` (project) or `shared/specs.yaml` (team; say so loudly).
- Geometry → `cad/build123d/<part>.py` (use the **cad-part** skill).
- Never patch generated files (`exports/`, `firmware/generated/`).

## 3. Verify outward, narrowest first
| changed | run | then look at |
|---|---|---|
| a part | `uv run rb build P <part>` | `exports/renders/<part>_preview.png` (Read it) |
| part printability | `uv run rb print P <part>` | overhang mm², bed contact |
| mass / geometry / joints | `uv run rb sim P` | `exports/sim/<robot>.mjcf_sim.png` (Read it) + torque/speed lines (**sim-check** skill) |
| board / chassis near board | `uv run rb pcb P` | ERC/DRC JSON, `pcb/<board>_top.png` (**pcb-check** skill) |
| joints | `uv run rb firmware P` | the diff of `firmware/generated/` |

Then run `uv run rb verify P` once at the end (with renders).

## 4. Iterate
If a gate fails: form a hypothesis from the numbers and the picture, make ONE change, re-run the
narrowest layer, and compare. Stop after about 5 iterations without progress and report what you learned.

## 5. Close out
- Add an entry at the top of `projects/P/LOG.md`:
  `## YYYY-MM-DD — <layer> — <change>` with why / result (numbers before → after) / artifacts.
- Update "Current state" in `projects/P/CLAUDE.md` if it moved.
- Report to the user: the status per layer, the numbers that moved, the PNGs you inspected and what you saw, and every
  remaining WARN with a reason. Flag anything that needs a human: a print, a measurement, or electrical review.
- If asked to commit: branch `P/<layer>-<topic>`, and do not commit `exports/`.
