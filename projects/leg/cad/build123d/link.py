"""Flat link plate: driven by a servo horn at its origin, carries the next servo at the far end.

Link frame (CLAUDE.md convention): origin on the proximal joint axis, +Z = joint axis,
the link extends along +X. Thickness is along Z, so it prints flat with no supports.
The distal servo pocket is placed so the servo's output shaft lands on the next joint axis.
"""
from build123d import (Align, BuildPart, BuildSketch, Cylinder, Locations, Mode, Plane, Rectangle,
                       SlotCenterToCenter, extrude)

from rb.cad import main_for_script
from rb.cadlib import bolt_circle, clearance_holes, insert_holes


def build(specs, length_mm=150.0, width_mm=28.0, thickness_mm=8.0, horn_bolt_circle_mm=14.0,
          distal_actuator="servo_std", foot_dia_mm=0.0):
    act = specs["shared"]["actuators"].get(distal_actuator) if distal_actuator else None
    with BuildPart() as p:
        with BuildSketch():
            with Locations((length_mm / 2, 0)):
                SlotCenterToCenter(length_mm, width_mm)
            if act:  # pad around the next servo: body + flange holes + 4 mm margin each side
                bl, bw = act["body_mm"][0], act["body_mm"][1]
                pad_l = max(bl, 2 * max(abs(h[0]) for h in act["mount_holes_mm"])) + 8
                pad_w = max(bw, 2 * max(abs(h[1]) for h in act["mount_holes_mm"])) + 8
                body_c = (length_mm, -act.get("shaft_offset_mm", 0))   # servo long axis along -Y
                with Locations(body_c):
                    Rectangle(pad_w, pad_l)
                    Rectangle(act["body_mm"][1] + 0.4, act["body_mm"][0] + 0.4, mode=Mode.SUBTRACT)
            if length_mm > 3 * width_mm:  # lightening slot between the joints
                with Locations((length_mm / 2 - 0.3 * width_mm, 0)):
                    SlotCenterToCenter(length_mm - 3.2 * width_mm, width_mm * 0.4, mode=Mode.SUBTRACT)
        extrude(amount=thickness_mm)
        if foot_dia_mm:  # round foot boss, axis along Z so it prints flat (add a TPU sock for grip)
            with Locations((length_mm, 0, 0)):
                Cylinder(foot_dia_mm / 2, 2 * thickness_mm, align=(Align.CENTER, Align.CENTER, Align.MIN))
        top = Plane.XY.offset(thickness_mm)
        with Locations(top):
            # proximal: servo-horn bolt pattern + horn-screw clearance
            clearance_holes(specs, "M2_5", bolt_circle(horn_bolt_circle_mm, 4, 45))
            clearance_holes(specs, "M3", [(0, 0)])
            # distal: heat-set inserts for the next servo's flange (pattern from shared specs)
            if act:
                pts = [(length_mm + y, -act.get("shaft_offset_mm", 0) + x) for x, y in act["mount_holes_mm"]]
                insert_holes(specs, act["mount_hole_fastener"], pts)
    return p


if __name__ == "__main__":
    main_for_script(__file__)
