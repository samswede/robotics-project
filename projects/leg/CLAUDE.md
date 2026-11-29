# Project: leg

> Project notes for Claude. The root `CLAUDE.md` rules always apply.

## What we are building
A 2-DOF leg (hip pitch, knee pitch) for a future walker. For now it is tested on a **vertical-rail test stand**:
the hip mount slides freely in Z (`robot.base: {rail: z}`), so the sim does a gravity drop and the leg carries
its own weight on the foot. The foot is a round boss with a cylinder collision primitive and a touch sensor.

## Current state (update every session)
- All of L0–L5 run. L3 = WARN: hip peaks at ~0.9 N·m of the 1.0 N·m stall during the drop and sweep (low margin).
- Knee convention: negative = foot swings backward (human-like), limits [-130°, 5°].
- The hip mount prints upside down (`print_rpy_deg: [180, 0, 0]`), so its pivot teardrop uses `roof="-Z"`.
- Next: add the body mass the leg must carry (as `extra_masses` on `hip`), re-size the actuators, add a board.

## Owners
- Mechanical: · Electronics: · Firmware/sim:
