---
name: cad-part
description: Create or modify a build123d part script in projects/*/cad/build123d/ following the workspace conventions (link frames, specs-driven interfaces, FDM rules) and verify it by rendering. Use whenever touching part geometry.
---

# Writing / editing a build123d part

## Contract
```python
from build123d import *
from rb.cad import main_for_script
from rb.cadlib import insert_holes, clearance_holes, teardrop_hole, sliding_fit_dia, wall, bolt_circle

def build(specs, length_mm=100.0, ...):          # params come from specs.yaml parts.<name>.params
    act = specs["shared"]["actuators"]["servo_std"]    # interfaces ALWAYS from specs
    with BuildPart() as p:
        ...
    return p

if __name__ == "__main__":
    main_for_script(__file__)
```
Register it in `projects/P/specs.yaml`:
`parts: {my_part: {script: my_part.py, material: PETG, params: {...}, print_rpy_deg: [0,0,0]}}`.
One script can serve several parts with different params (see `link.py`, used by upper_arm and forearm).

## Frame
Origin on the **proximal joint axis**, +Z along it, link extending along +X (CLAUDE.md §2). The render
draws this triad, so confirm it sits where the joint is.

## FDM rules (values in shared/specs.yaml → dfm)
- Choose the print orientation first. Flat links print on their XY face.
- Horizontal holes > Ø5 mm → `teardrop_hole(..., roof="+Z")`, or `"-Z"` if `print_rpy_deg` flips the part.
- Walls: `wall(specs, n_lines)`. Rotating fits: `sliding_fit_dia(specs, d)`. Inserts: `insert_holes(specs, "M3", pts)`.
- Avoid geometry below the bed plane in the print orientation (the L2 check reports bed contact).

## build123d gotchas
- Inside helper functions, don't open `BuildSketch` / `Circle` builders. A sketch made in another function frame
  is not handed to the caller's BuildPart. Build `Face`/`Wire`/`Edge` objects and pass them to `extrude(face, ...)`.
- `Hole(radius, depth=None)` drills from the current workplane downward (-Z). Use `Locations(Plane.XY.offset(top_z))`.
- Disconnected pads or bosses become a second solid and `rb build` FAILs ("floating bodies").

## Verify (mandatory)
1. `uv run rb build P <part>`: it must say ✓, with a sensible mass, CoM and bbox.
2. **Read** `projects/P/exports/renders/<part>_preview.png`. Check the holes go through where they should,
   no stray bodies, teardrops point up in print orientation, and the triad sits on the joint axis.
3. `uv run rb print P <part>`: 0 mm² overhang.
4. If the part is a robot link, run `uv run rb sim P` (mass changed → torque changed).
