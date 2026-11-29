# leg — iteration log

Newest entries on top. Format: see templates/project/LOG.md.

## 2026-11-29 — all layers — initial example project
- why: workspace bootstrap; working reference for the team.
- result: `uv run rb verify leg` runs L0–L5 end to end; L3 has the sizing warnings listed in CLAUDE.md.
- artifacts: exports/renders/*_preview.png, exports/sim/leg.mjcf_sim.png

## 2026-11-29 — L2/L3 — DFM + test-stand fixes found by the loop
- L2: hip_mount prints flipped, so the teardrop roof pointed down (52 mm² overhang) → `roof="-Z"`.
- L2: the spherical foot had no bed contact (30 % overhang) → round boss along Z, cylinder collision.
- L3: fixed hip + preloaded foot stalled the hip → vertical-rail test stand (`base: {rail: z}`), 20 mm drop.
