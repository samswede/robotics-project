# The iteration loop

Robot development here runs as **layers**. Each layer has one command, produces artifacts, and has
a pass/fail gate. Claude runs layers L0–L5 on its own, as fast inner loops (seconds to minutes).
Humans run L6–L7, the slow outer loops (hours to days), and feed what they learn back into
`specs.yaml`. Every layer reads from the same spec, so a change made once shows up everywhere.

```mermaid
flowchart TD
    S[("specs.yaml<br/>shared + project<br/>mm · g · deg")]
    S --> L0
    subgraph inner["Inner loop: Claude, seconds to minutes, on the Mac"]
        L0["L0 spec<br/>rb spec"] --> L1["L1 CAD<br/>rb build<br/>STEP · STL · 3MF · mass · PNG"]
        L1 --> L2["L2 print / DFM<br/>rb print<br/>overhangs · slicer"]
        L1 --> L3["L3 sim (MuJoCo)<br/>rb sim<br/>URDF · MJCF · settle + sweep"]
        L1 --> L4["L4 electronics<br/>rb pcb<br/>envelope · ERC · DRC · STEP"]
        S --> L5["L5 firmware config<br/>rb firmware"]
    end
    subgraph outer["Outer loop: humans, hours to days"]
        L6["L6 Isaac Sim / Isaac Lab<br/>remote NVIDIA box<br/>USD · RL"]
        L7["L7 hardware<br/>print · assemble · bench test"]
    end
    L3 -->|URDF| L6
    L2 -->|3MF| L7
    L4 -->|gerbers| L7
    L5 --> L7
    L6 -->|tuned params| S
    L7 -->|measured masses, real limits, failures| S
```

## Layers in detail

| | Layer | Command | Artifacts (in `projects/<p>/exports/`) | Gate |
|---|---|---|---|---|
| L0 | **Spec** | `rb spec P` | (none) | links/joints form one tree, parts and actuators exist, limits valid |
| L1 | **Part CAD** | `rb build P [part]` | `step/`, `stl/`, `3mf/`, `mass/*.json`, `renders/*_preview.png` | each part is 1 valid solid with volume > 0; **render inspected**; under mass budget |
| L2 | **Manufacturability** | `rb print P` | `print/<part>/*.gcode` (with Orca) | 0 mm² overhang > 45° in print orientation, has bed contact; slicer succeeds |
| L3 | **Assembly + local sim** | `rb sim P` | `urdf/<robot>.urdf`, `urdf/<robot>.mjcf.xml`, `sim/sim_report.json`, `sim/<robot>.mjcf_sim.png` | mass/inertia valid; no divergence; penetration < 3 mm; RMS tracking < tol; **montage inspected** |
| L4 | **Electronics** | `rb pcb P` | `pcb/<board>_{erc,drc}.json`, `pcb/<board>.step`, `pcb/<board>_top.png` | board envelope clears its chassis part; ERC = DRC = 0 errors; real board STEP has no interference |
| L5 | **Firmware config** | `rb firmware P` | `firmware/generated/robot_config.{h,py}` | regenerated whenever joints change |
| L6 | **High-fidelity sim / RL** | `tools/isaac/` on an NVIDIA machine | USD, Isaac Lab runs | 5 s drop + joint sweep stable in PhysX; RL policy trains |
| L7 | **Hardware** | humans | photos, measurements, video in `notes/` | bench test passes; measured values fed back into specs |

`rb verify P` runs L0–L5 in order and writes `exports/verify_report.md`. If L0 or L1 fails it stops,
because everything after them depends on the geometry.

## How a typical change flows

**"Make the elbow stronger"** (mechanical):
1. L0: change `params:` or add an interface to `specs.yaml`.
2. L1: `rb build arm forearm`, then read `renders/forearm_preview.png`.
3. L2: `rb print arm forearm`. Still no overhangs?
4. L3: `rb sim arm`. Mass went up, so check that shoulder torque saturation did not get worse.
5. Log it in `LOG.md`, commit on branch `arm/cad-forearm-rib`, open a PR. CI re-runs verify.

**"The shoulder servo saturates in sim"** (sizing, flows backwards to the spec):
L3 warning → choose a stronger actuator in `shared/specs.yaml → actuators` (needs review from both teams),
or shorten or lighten the links → L1 → L3 again until the warning clears with margin.

**"The real leg is heavier than sim"** (outer loop → spec):
L7: weigh the printed parts → put the measured mass in `mass_g` or `extra_masses` on the link → L3 → L6.

## Fast vs slow loops

| Loop | Typical time | Who | Trigger to go outward |
|---|---|---|---|
| L1 part edit → render | 5–20 s | Claude | part looks right and passes L2 |
| L1 → L3 sim | 10–30 s | Claude | no FAILs, warnings understood |
| L4 KiCad edit → ERC/DRC | 5–30 s | Claude + human | 0 errors, human reviewed the power paths |
| L6 Isaac run | minutes–hours | human on GPU box | stable, or RL reward plateau |
| L7 print + test | hours | human | it works, or you learned what is wrong |

The point of the inner loop is that **most mistakes get caught before anything is printed**:
floating bodies, blocked holes, servo pockets that intrude, joints that hit the floor, actuators
that cannot hold the pose. Only send a part outward once it passes.

## What Claude checks visually (and why)

The numbers miss some things a picture shows immediately:
- **Part renders** (4-view): missing holes, a teardrop pointing the wrong way, a pad that does not
  join the body, the link-frame triad not sitting on the joint axis.
- **Sim montage**: the zero pose is the pose you intended, links do not pass through each other,
  the leg actually lands on its foot, the arm does not dive into the table.
- **PCB render**: connector orientation, and whether mounting holes match the standoffs.
