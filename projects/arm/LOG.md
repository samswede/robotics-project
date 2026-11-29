# arm — iteration log

Newest entries on top. Format: see templates/project/LOG.md.

## 2026-11-29 — all layers — initial example project
- why: workspace bootstrap; working reference for the team.
- result: `uv run rb verify arm` runs L0–L5 end to end; L3 has the sizing warnings listed in CLAUDE.md.
- artifacts: exports/renders/*_preview.png, exports/sim/arm.mjcf_sim.png

## 2026-11-29 — L3 sim — elbow lower limit -135° → -25°
- why: in the sim the forearm drove into the table (world↔forearm penetration 3.8 mm) during the elbow sweep.
- result: penetration gone; L3 FAIL → WARN (shoulder torque margin remains).
