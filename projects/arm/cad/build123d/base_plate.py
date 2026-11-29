"""Arm base: holds the shoulder-yaw servo (output shaft on the origin, +Z up) and the
main PCB on printed standoffs. PCB hole pattern and pose come from specs.yaml
electronics.boards.mainboard, so the KiCad board and this part cannot drift apart.
"""
from build123d import Align, Box, BuildPart, BuildSketch, Cylinder, Locations, Mode, Plane, Rectangle, extrude

from rb.cad import main_for_script
from rb.cadlib import clearance_holes, insert_holes


def build(specs, size_mm=(160.0, 120.0), center_x_mm=-20.0, thickness_mm=6.0,
          standoff_dia_mm=7.0, yaw_actuator="servo_std", board="mainboard"):
    act = specs["shared"]["actuators"][yaw_actuator]
    off = act.get("shaft_offset_mm", 0)
    bl, bw = act["body_mm"][0], act["body_mm"][1]
    with BuildPart() as p:
        with BuildSketch():
            with Locations((center_x_mm, 0)):
                Rectangle(*size_mm)
            with Locations((-off, 0)):                       # servo body pocket, long axis along X
                Rectangle(bl + 0.4, bw + 0.4, mode=Mode.SUBTRACT)
        extrude(amount=thickness_mm)
        top = Plane.XY.offset(thickness_mm)
        with Locations(top):
            insert_holes(specs, act["mount_hole_fastener"], [(-off + x, y) for x, y in act["mount_holes_mm"]])
            sx, sy = size_mm[0] / 2 - 8, size_mm[1] / 2 - 8      # table-mount holes in the corners
            clearance_holes(specs, "M4", [(center_x_mm + a * sx, b * sy) for a in (-1, 1) for b in (-1, 1)])

        b = specs["electronics"]["boards"][board]
        bx, by, bz = b["pose_mm"]
        h = bz - thickness_mm
        pts = [(bx + x, by + y) for x, y in b["mount_holes_mm"]]
        with Locations(*[(x, y, thickness_mm) for x, y in pts]):
            Cylinder(standoff_dia_mm / 2, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations(Plane.XY.offset(bz)):
            insert_holes(specs, b["mount_hole_fastener"], pts)
    return p


if __name__ == "__main__":
    main_for_script(__file__)
