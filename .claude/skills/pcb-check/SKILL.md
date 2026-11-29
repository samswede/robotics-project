---
name: pcb-check
description: KiCad 10 electronics layer (L4) — register a board in specs, keep Edge.Cuts/mount holes synced with CAD, run ERC/DRC/STEP/interference via rb pcb, and flag power paths for human review. Use for any electronics/PCB task.
---

# L4 electronics

## Before drawing anything
1. Register the board in `projects/P/specs.yaml → electronics.boards.<name>`: `outline_mm`, `thickness_mm`,
   `mount_holes_mm` (relative to the board centre), `mount_hole_fastener`, `mounted_in` (a CAD part),
   `pose_mm` (board centre x, y and bottom-face z in that part's frame), `keepout_top_mm`, `high_current_nets`.
2. Make the chassis part read the same numbers (see `projects/arm/cad/build123d/base_plate.py`) and run `rb build`.
3. `uv run rb pcb P` → the envelope check must pass before any layout work.

## KiCad project
- Path: `projects/P/electronics/<board>/<board>.kicad_pro` (or set `kicad_project:` in specs).
- In KiCad: set Edge.Cuts to `outline_mm` centred on the origin and place mounting holes at `mount_holes_mm`.
- Use the KiCad MCP server if one is configured (`.mcp.json`) to query nets and footprints; otherwise use `kicad-cli`.

## Verify
`uv run rb pcb P` runs: ERC (`--exit-code-violations`), DRC (`--schematic-parity`), the STEP export
(`--subst-models`), an interference check of the real board STEP against `mounted_in`, an outline-size check against
specs, and a top render. **0 ERC and 0 DRC errors** are required. Read `exports/pcb/<board>_{erc,drc}.json` for details
and **Read** `exports/pcb/<board>_top.png`.

## Human gates (never self-approve)
- `git commit` before running an auto-router, re-routing, or overwriting a routed `.kicad_pcb`.
- List for human review: every net in `high_current_nets` and any trace carrying > 2 A, motor-driver gate drive
  loops, and reverse-polarity / battery protection. Put the list in the PR description.
