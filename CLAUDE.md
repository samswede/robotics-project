# CLAUDE.md: robotics workspace (mechanical, print, sim, electronics, firmware)

This is a multi-project monorepo for code-first robot development. Each robot lives in its own
folder under `projects/<name>/`. All projects share one toolchain (`uv run rb …`) and one
team-wide spec file (`shared/specs.yaml`). You (Claude) drive the inner iteration loop: edit,
run the layer's check, **look at the artifacts**, fix, and repeat. Humans own the outer loop:
printing, wiring, bench tests and review gates.

Read `docs/ITERATION_LOOP.md` before your first task in a session. When you work on a project,
also read `projects/<name>/CLAUDE.md` and the top of `projects/<name>/LOG.md`.

## 1. Layout

```
shared/specs.yaml            team-wide SSOT: units, materials, fasteners, inserts, DFM rules, actuator catalogue, sim defaults
projects/<name>/
  specs.yaml                 project SSOT: parts, kinematics (links/joints), mass budget, PCB interfaces
  CLAUDE.md  LOG.md          project notes for Claude · iteration log (newest first)
  cad/build123d/*.py         parametric parts, one build(specs, **params) per file
  cad/fusion/  cad/vendor/   Fusion exports / vendor STEP files (Git LFS), optional
  electronics/<board>/       KiCad 10 projects
  firmware/                  MCU code + generated/robot_config.{h,py} (from specs)
  sim/                       hand-written sim code (Isaac Lab tasks, controllers)
  exports/                   GENERATED, git-ignored: step/ stl/ 3mf/ mass/ renders/ urdf/ sim/ pcb/ print/
templates/project/           what `rb new` copies
tools/rb/                    the CLI: specs, cad, render, model (URDF/MJCF), simtest, layers
tools/isaac/                 scripts to run on the remote NVIDIA machine (Isaac Sim / Isaac Lab)
```

`projects/arm` (3-DOF servo arm) and `projects/leg` (2-DOF leg on a vertical-rail test stand)
are complete working examples. Copy their patterns.

## 2. Global conventions (NEVER VIOLATE)

**Units**
- CAD (build123d, Fusion) and KiCad use **mm, g, deg**. Sim (URDF, MJCF, USD, Isaac) and ROS 2 use **m, kg, rad, N, N·m**.
- Do the CAD→sim conversion only in `tools/rb/model.py`, using the constants in `tools/rb/specs.py`
  (`MM_TO_M = 0.001`, `G_TO_KG = 0.001`). Meshes stay in mm and get `scale="0.001 0.001 0.001"`.
  Never convert by hand in a part script or in specs.yaml.
- Name units in keys: `length_mm`, `mass_g`, `limit_deg`, `stall_torque_nm`.

**Coordinate frames (REP-103):** +X forward, +Y left, +Z up.
- Model every link part in its **link frame**: the origin is on the proximal joint axis and **+Z is along that axis**.
  The link extends along +X. A joint's `rpy_deg` rotates the link into place. Example: `[90, 0, 0]` turns a
  horizontal-extending link into a pitch joint. A non-+Z `axis` is allowed only as an explicit override in specs.yaml
  (`rb spec` warns about it).
- The renders draw the link-frame triad at the origin (X red, Y green, Z blue). Check it.

**Single source of truth**
- Never hardcode a mechanical interface in a part script: hole spacings, bolt circles, servo bodies,
  insert sizes, PCB standoffs, joint limits. Read them from `specs` (project) or `specs["shared"]` (team).
  Put a new interface in specs.yaml first, then use it.
- Firmware joint limits and channels come from `rb firmware` (generated). URDF/MJCF come from `rb sim`
  (generated). Never hand-edit anything in `exports/` or `firmware/generated/`.
- `shared/specs.yaml` affects every team. Change it only when the task needs it, and say so clearly in
  the PR (CODEOWNERS requires review from every project owner).

## 3. The iteration loop

Run the narrowest layer that covers your change, then `uv run rb verify <project>` before you
report done. Every layer writes artifacts. **Read the PNGs with the Read tool. Do not trust the
numbers alone.**

| Layer | Command | You must check |
|---|---|---|
| L0 spec | `uv run rb spec P` | zero errors |
| L1 CAD | `uv run rb build P [part…]` | every part is 1 valid solid; open `exports/renders/<part>_preview.png` and confirm no floating bodies, inverted booleans or blocked holes, the frame triad on the joint axis, and sensible mass/CoM |
| L2 print | `uv run rb print P` | overhang 0 mm² in `print_rpy_deg`, bed contact > 0; slicer time/mass if OrcaSlicer + profiles exist |
| L3 sim | `uv run rb sim P` | no FAIL lines; open `exports/sim/<robot>.mjcf_sim.png` and confirm the pose looks right with no interpenetration; read torque/speed warnings as sizing feedback |
| L4 PCB | `uv run rb pcb P` | envelope clears the chassis; ERC = 0 and DRC = 0 errors when a KiCad project exists |
| L5 firmware | `uv run rb firmware P` | regenerated config committed with the specs change |
| all | `uv run rb verify P` | read `exports/verify_report.md`; FAIL = not done |

L6 (Isaac Sim / Isaac Lab on a remote NVIDIA machine) and L7 (hardware bench test) are human-run.
See `docs/ITERATION_LOOP.md`.

**Reporting rule:** when you finish, state the verify status per layer, the numbers that changed
(mass, tracking error, peak torque) and the artifact paths you inspected. A WARN is acceptable only
if you name it and say why. Add an entry to `projects/<name>/LOG.md` for every iteration that
changed something real.

## 4. Domain rules

### A. Mechanical CAD: build123d (primary, works on every OS)
- Use builder mode (`with BuildPart() as p:`) and return the builder or a Part from `build(specs, **params)`.
- Use `tools/rb/cadlib.py` for interface features: `insert_holes`, `clearance_holes`, `teardrop_hole`,
  `sliding_fit_dia`, `wall`, `bolt_circle`. Add a new reusable feature there, not in a project file.
- build123d builders do not pass sketches to a parent builder across function calls. Inside helpers,
  build faces from topology (`Face`, `Wire`, `Edge`) as `teardrop_hole` does.
- Register every part in `parts:` with `script`, `material` and `params`, plus `print_rpy_deg` if it prints flipped.
- Mass properties = CAD volume × density × `effective_fill` (shared materials). Replace them with measured
  or slicer masses when you have them (`extra_masses` or `mass_g` on the link).
- **Fusion 360 is not available on the lead laptop.** Teammates with Fusion export STEP to
  `projects/<p>/cad/fusion/` (Git LFS). Import it in build123d with `import_step` for interference checks.
  Never make a Fusion-only file the source of truth for an interface. That belongs in specs.yaml.

### B. 3D printing / DFM (FDM, 0.4 mm nozzle). Numbers live in `shared/specs.yaml → dfm`
- Sliding fit: +0.2 mm radial. Press fit: 0 to -0.05 mm. Heat-set inserts: use the `heat_set_inserts`
  table (M3 = Ø4.0 × 5.7 mm with a 0.5 mm lead-in).
- Overhangs ≤ 45°. Horizontal holes > Ø5 mm get teardrops with the roof pointing **up on the bed**
  (`roof="-Z"` if the part prints flipped). Load-bearing walls are multiples of 0.42 mm (`wall(specs, n)`).
- 3MF is the print deliverable (units and orientation preserved). STL is only for sim meshes.

### C. Simulation
- **Local (Mac, every iteration):** MuJoCo via `rb sim`. Collision geometry is **primitives only**
  (box/cylinder/sphere in specs, or `auto` = the CAD bounding box). Visual meshes are the CAD STL.
- Every link must have mass > 1 g and a positive-definite inertia that obeys the triangle inequality
  (`rb sim` enforces this). Actuator masses come from the shared catalogue and are added to the parent link.
- The test: settle under gravity, then sweep each joint in turn → tracking error, penetration, torque
  saturation, speed vs the actuator limit, touch sensors. Treat saturation and speed warnings as
  actuator-sizing feedback. Fix them by changing the design or the actuator, not by raising sim gains.
- Test stands: `robot.base` takes `{fixed: true}`, `{rail: z}` (passive vertical slider, good for legs)
  or `{fixed: false}` (free body).
- **Remote (NVIDIA GPU, Linux/Windows only):** Isaac Sim / Isaac Lab consume the generated URDF.
  `tools/isaac/` has the remote check. If NVIDIA's agent skills are installed, they are linked under
  `.claude/skills/` by `scripts/link-isaac-skills.sh`. Follow them for USD authoring, physics tuning and Isaac Lab RL.

### D. Electronics: KiCad 10
- Every board is registered in `electronics.boards` (outline, mount holes, `mounted_in` part, pose).
  Edge.Cuts and the mounting holes in KiCad must match specs.yaml. The chassis part reads the same
  numbers (see `projects/arm/cad/build123d/base_plate.py`).
- **Commit before** an auto-router run, a major re-route, or overwriting a routed `.kicad_pcb`.
- ERC and DRC must have 0 errors before a PCB task is complete (`rb pcb` runs both, plus the STEP export,
  the interference check and a render).
- **Flag for human review, never self-approve:** traces carrying > 2 A, motor-driver gate drives,
  reverse-polarity and battery protection. List them in the PR.

### E. Firmware
- `firmware/generated/` comes from specs. Regenerate it with `rb firmware P` whenever joints change.
  Firmware uses SI units (rad, N·m).

## 5. Git and collaboration
- Branch per change: `<project>/<layer>-<topic>` (e.g. `leg/cad-knee-bracket`). Keep PRs small and in one layer when possible.
- Commit working states before multi-file refactors, URDF/kinematics changes and PCB re-routes.
- Do not commit `exports/`. CI regenerates it and attaches the renders and sim montage to the PR run.
- Use the PR template's layer checklist. CI runs `rb verify --no-render` for every project.
- Binary CAD (STEP, F3D, STL in `cad/vendor` or `cad/fusion`) goes through Git LFS (see `.gitattributes`).

## 6. Quick reference
```bash
uv sync                                  # install / update the toolchain
uv run rb list                           # projects
uv run rb new gripper --from arm         # new project (from template or an existing project)
uv run rb build arm upper_arm            # one part
uv run python projects/arm/cad/build123d/link.py   # same, run from the part file
uv run rb verify leg                     # whole loop → projects/leg/exports/verify_report.md
uv run mjpython -m mujoco.viewer --mjcf=projects/leg/exports/urdf/leg.mjcf.xml   # interactive sim viewer (macOS)
kicad-cli pcb export step --subst-models -o out.step board.kicad_pcb
```
