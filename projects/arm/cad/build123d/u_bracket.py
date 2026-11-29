"""U-bracket: a round plate with two cheeks carrying a horizontal pivot (along Y).

Used as the arm's turret (pivot above the plate) and the leg's hip mount (pivot
below the plate, pivot_height_mm < 0). Link frame: origin at the centre of the
plate's lower face, which sits on the axis of the joint that drives this link (+Z).
"""
from build123d import Align, Box, BuildPart, Cylinder, Locations, Plane

from rb.cad import main_for_script
from rb.cadlib import bolt_circle, clearance_holes, sliding_fit_dia, teardrop_hole, wall


def build(specs, pivot_height_mm=50.0, plate_dia_mm=64.0, plate_t_mm=6.0, cheek_len_mm=30.0,
          horn_bolt_circle_mm=14.0, pivot_dia_mm=8.0, actuator="servo_std"):
    act = specs["shared"]["actuators"][actuator]
    cheek_t = wall(specs, 10)                      # 4.2 mm = 10 extrusion lines
    inner_gap = act["body_mm"][1] + 2.0            # servo body + 1 mm each side
    cheek_y = inner_gap / 2 + cheek_t / 2
    h = pivot_height_mm
    # cheeks run from the plate to just past the pivot (up for a turret, down for a hip)
    z_lo, z_hi = (0.0, h + cheek_len_mm / 2) if h >= 0 else (h - cheek_len_mm / 2, plate_t_mm)

    with BuildPart() as p:
        Cylinder(plate_dia_mm / 2, plate_t_mm, align=(Align.CENTER, Align.CENTER, Align.MIN))
        for y in (-cheek_y, cheek_y):
            with Locations((0, y, (z_lo + z_hi) / 2)):
                Box(cheek_len_mm, cheek_t, z_hi - z_lo)
        # horn / mounting bolt pattern through the plate + horn-screw clearance
        with Locations(Plane.XY.offset(plate_t_mm)):
            clearance_holes(specs, "M2_5", bolt_circle(horn_bolt_circle_mm, 4, 45), depth=plate_t_mm)
            clearance_holes(specs, "M3", [(0, 0)], depth=plate_t_mm)
        # pivot bore: horizontal and > 5 mm → teardrop, prints without supports.
        # The plate always goes on the bed, so a hanging (h < 0) bracket prints flipped: roof → -Z.
        teardrop_hole(sliding_fit_dia(specs, pivot_dia_mm), 2 * cheek_y + cheek_t + 2,
                      center=(0, 0, h), axis="Y", roof="+Z" if h >= 0 else "-Z")
    return p


if __name__ == "__main__":
    main_for_script(__file__)
