# Project: arm

> Project notes for Claude. The root `CLAUDE.md` rules always apply.

## What we are building
A 3-DOF desktop arm with shoulder yaw, shoulder pitch and elbow pitch, driven by standard hobby servos
(`servo_std` in shared/specs.yaml). The links are flat PETG plates printed on their face. A 40 g gripper
placeholder sits at the forearm tip until the real gripper exists. The main PCB sits on standoffs on
the base plate, and its pose and holes are in `electronics.boards.mainboard`.

## Current state (update every session)
- All of L0–L5 run. L3 = WARN: `shoulder_pitch` saturates (~6 % of the sweep) and `shoulder_yaw` peaks at stall.
- Elbow limit narrowed to [-25°, 135°] because lower angles drive the forearm into the table (found in L3).
- No KiCad project yet (`electronics/mainboard/` is empty), so L4 only runs the envelope check.
- Next: fix the shoulder margin (lighter forearm/gripper, or the `servo_smart_sts3215`), then start the mainboard.

## Frames
- base: origin on the yaw axis at floor level. turret: origin at the top of the base plate.
- upper_arm / forearm: origin on their proximal pitch axis, extending along +X; +angle lifts.

## Owners
- Mechanical: · Electronics: · Firmware/sim:
