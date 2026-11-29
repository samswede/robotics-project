---
name: sim-check
description: Run and interpret the L3 MuJoCo simulation check (rb sim) — URDF/MJCF generation, gravity settle, per-joint sweeps, torque/speed sizing, contacts — and decide what to change. Use when sim fails/warns or after mass/geometry/joint changes.
---

# L3 simulation check

`uv run rb sim P` builds the model from specs plus CAD mass data (run `rb build P` first if parts changed),
writes `exports/urdf/<robot>.urdf` and `.mjcf.xml`, and then runs:
settle under gravity (`settle_s`) → sweep each actuated joint in turn for one sine period (`sweep_period_s`)
→ report. The test parameters live in `shared/specs.yaml → sim`; a project can override them under `sim:`.

## Read the montage
**Read** `exports/sim/<robot>.mjcf_sim.png`. Check that the settled frame is the intended zero pose, that each
joint frame moves the right link in the right direction (positive = right-hand rule about +Z of the joint frame),
and that nothing passes through anything else.

## Interpreting lines
| line | meaning | typical fix |
|---|---|---|
| `✗ link 'x': mass ≤ 1 g` / inertia not PD | bad CAD part or `mass_g` override | fix the part, or give a realistic `mass_g` + `box_mm` |
| `✗ simulation diverged` / max joint speed high | exploding contacts or tiny inertia | check collision primitives overlap at rest, check masses |
| `✗ penetration … between A↔B` | links collide in the sweep or at rest | change the limits, the geometry, or the collision primitive; for world↔link, raise the base or change the pose |
| `✗ RMS tracking error` | joint can't follow | usually comes with saturation: see next row |
| `! torque-saturated N%` | actuator too weak for this geometry/mass | lighter or shorter links, a better actuator from the catalogue, slower motion. **Do not** raise `servo_kp` to hide it |
| `! peak torque >60% of stall` | low safety margin | acceptable for a demo; say so explicitly |
| `! peak speed exceeds` | real servo will lag | increase `sweep_period_s` only if the real task is slower |
| `! contact sensor never registered` | foot never touches | check base height or rail, and the collision primitive position |

## Conventions that matter here
- Collision geometry is primitives only (`collision:` in specs, or `auto` = the CAD bounding box). Prefer explicit
  primitives for links whose bounding box is a poor fit (U-brackets, L-shapes).
- Adjacent links never collide (they are excluded automatically). Everything else does.
- Base options: `{fixed: true}`, `{rail: z}` (passive vertical slider test stand), `{fixed: false}` (free body).
- Interactive look (macOS): `uv run mjpython -m mujoco.viewer --mjcf=projects/P/exports/urdf/<robot>.mjcf.xml`.

The URDF is what Isaac Sim / Isaac Lab (L6) consumes on the NVIDIA machine. If you change model.py, keep the
URDF and MJCF consistent.
