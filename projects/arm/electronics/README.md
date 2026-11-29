# Electronics (KiCad 10)

One folder per board: `electronics/<board>/<board>.kicad_pro` (+ `.kicad_sch`, `.kicad_pcb`).
Register every board under `electronics.boards` in `../specs.yaml`. That entry defines the board's
outline, mounting holes, the part it is mounted in and its pose. `rb pcb` checks that envelope against
the CAD part, so do this before you draw Edge.Cuts.

Loop (`uv run rb pcb <project>`):
1. ERC: `kicad-cli sch erc --exit-code-violations`. You need zero errors.
2. DRC: `kicad-cli pcb drc --exit-code-violations --schematic-parity`. You need zero errors.
3. STEP export (`--subst-models`): the real board is checked for interference with the chassis part.
4. A top-side render PNG for visual review.

Human gates: commit before any auto-router run or major re-route. A person must review
high-current traces (over 2 A), motor-driver gate drives and reverse-polarity protection.
