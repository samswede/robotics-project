"""Example part: L-bracket that mounts an actuator face-on (bolt circle + shaft bore from specs).

Link frame: origin on the motor shaft axis, +Z along the shaft. The base flange sits on the
XY plane at z = -flange_offset and gets heat-set inserts for bolting to a chassis.
Copy this file as a starting point for new parts.
"""
from build123d import Align, Box, BuildPart, Locations, Plane

from rb.cad import main_for_script
from rb.cadlib import bolt_circle, clearance_holes, insert_holes, sliding_fit_dia, teardrop_hole, wall


def build(specs, actuator="bldc_5010_cycloidal", plate_mm=40.0, flange_len_mm=30.0):
    act = specs["shared"]["actuators"][actuator]
    t = wall(specs, 12)                       # 5.04 mm — a whole number of extrusion lines
    with BuildPart() as p:
        # face plate in the YZ plane (motor bolts on from +X)
        with Locations((t / 2, 0, 0)):
            Box(t, plate_mm, plate_mm)
        # base flange along +X, under the face plate
        with Locations((flange_len_mm / 2, 0, -plate_mm / 2 + t / 2)):
            Box(flange_len_mm, plate_mm, t)
        # shaft bore: horizontal and > 5 mm → teardrop (prints support-free with the flange on the bed)
        teardrop_hole(sliding_fit_dia(specs, act["shaft_dia"]) + 4, 3 * t, center=(t / 2, 0, 0), axis="X")
        with Locations(Plane.YZ.offset(t)):
            clearance_holes(specs, act["mount_hole_fastener"], bolt_circle(act["bolt_circle_dia"], 4, 45))
        with Locations(Plane.XY.offset(-plate_mm / 2 + t)):
            insert_holes(specs, "M3", [(flange_len_mm - 7, y) for y in (-plate_mm / 2 + 7, plate_mm / 2 - 7)])
    return p


if __name__ == "__main__":
    main_for_script(__file__)
