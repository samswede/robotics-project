# robotics-project

A code-first, **Claude-driven** robotics workspace. Mechanical CAD (build123d), 3D-print checks, simulation
(MuJoCo locally, Isaac Sim remotely), electronics (KiCad 10) and firmware all live in one repo and are tied
together by one spec file per robot. Several robots and several teams can work side by side.

```
spec ─► CAD ─► print check ─► sim ─► PCB ─► firmware config        (inner loop: Claude, seconds)
  ▲                                                                   │
  └──── measured masses, tuned gains, failures ◄── Isaac / hardware ◄─┘  (outer loop: humans, hours)
```

| Example | What it shows |
|---|---|
| [`projects/arm`](projects/arm) | 3-DOF servo arm: shared actuator catalogue, PCB standoffs driven from the board spec, torque-sizing warnings |
| [`projects/leg`](projects/leg) | 2-DOF leg on a vertical-rail test stand: gravity drop, foot touch sensor, a part printed upside down |

## Start here
1. **Install:** [INSTALL.md](INSTALL.md) (`./scripts/setup.sh`, about 2 min)
2. **The loop:** [docs/ITERATION_LOOP.md](docs/ITERATION_LOOP.md): layers L0–L7, what each checks, what to look at
3. **Working as a team:** [docs/TEAM_WORKFLOW.md](docs/TEAM_WORKFLOW.md): ownership, branches, parallel Claude sessions
4. **Rules for Claude (and humans):** [CLAUDE.md](CLAUDE.md)

## The `rb` CLI
```bash
uv run rb list                          # projects
uv run rb new gripper --from template   # new robot (or --from arm to fork one)
uv run rb build arm [part]              # L1 CAD → STEP/STL/3MF, mass properties, 4-view PNG renders
uv run rb print arm                     # L2 overhang check in print orientation (+ OrcaSlicer if set up)
uv run rb sim leg                       # L3 URDF + MJCF + MuJoCo settle & per-joint sweep + montage PNG
uv run rb pcb arm                       # L4 board envelope vs chassis, KiCad ERC/DRC/STEP/interference
uv run rb firmware arm                  # L5 generate joint config (C header + MicroPython)
uv run rb verify leg                    # all of the above → projects/leg/exports/verify_report.md
```

## Layout
```
shared/specs.yaml        team-wide: units, materials, fasteners, inserts, DFM, actuators, sim defaults
projects/<robot>/        specs.yaml · CLAUDE.md · LOG.md · cad/ · electronics/ · firmware/ · sim/ · exports/ (generated)
templates/project/       what `rb new` copies
tools/rb/                the toolchain       tools/isaac/   remote Isaac Sim check
.claude/                 skills (robot-loop, cad-part, sim-check, pcb-check, new-robot), design-reviewer agent, hook
.github/                 CI (rb verify for every project, artifacts uploaded), PR/issue templates, CODEOWNERS
```
