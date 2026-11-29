"""Reusable build123d features that read their dimensions from shared/specs.yaml.

Call these inside a `with BuildPart():` context. They never hardcode interface
dimensions — pass the merged specs dict in.

    from rb.cadlib import insert_holes, clearance_holes, teardrop_hole
"""
from __future__ import annotations

import math

from build123d import (
    CounterSinkHole, Edge, Face, Hole, Locations, Mode, Plane, Wire, extrude,
)


def _fastener_key(size: str) -> str:
    return size.replace(".", "_")


def insert_holes(specs: dict, size: str, points, depth: float | None = None):
    """Heat-set insert bores (with lead-in chamfer) drilled down from the current workplane."""
    ins = specs["shared"]["heat_set_inserts"][_fastener_key(size)]
    r = ins["bore_dia"] / 2
    with Locations(*points):
        CounterSinkHole(
            radius=r,
            counter_sink_radius=r + ins["lead_in_chamfer"],
            depth=depth or ins["depth"],
            counter_sink_angle=90,
        )


def clearance_holes(specs: dict, size: str, points, depth: float | None = None):
    """Through (or blind, if depth given) clearance holes for a screw size."""
    d = specs["shared"]["fasteners"][_fastener_key(size)]["clearance_dia"]
    with Locations(*points):
        Hole(radius=d / 2, depth=depth)


def sliding_fit_dia(specs: dict, nominal_dia: float) -> float:
    """Hole diameter for a shaft/pin that must slide/rotate freely."""
    return nominal_dia + 2 * specs["shared"]["dfm"]["sliding_fit_radial"]


def wall(specs: dict, lines: int) -> float:
    """Wall thickness that is an exact multiple of the extrusion line width."""
    return round(lines * specs["shared"]["dfm"]["line_width"], 3)


def teardrop_hole(dia: float, length: float, center=(0, 0, 0), axis: str = "Y", roof: str = "+Z"):
    """Horizontal hole with a 45° roof so it prints without supports.

    axis: "Y" or "X" — the direction the hole runs. Subtracts from the current part.
    roof: "+Z" or "-Z" — which way is UP ON THE PRINT BED, in the part's own frame.
          Use "-Z" for a part whose specs.yaml print_rpy_deg flips it upside down.
    """
    r = dia / 2
    up = 1 if roof == "+Z" else -1
    if axis == "Y":
        plane = Plane(origin=center, x_dir=(up, 0, 0), z_dir=(0, -1, 0))
    elif axis == "X":
        plane = Plane(origin=center, x_dir=(0, up, 0), z_dir=(1, 0, 0))
    else:
        raise ValueError("teardrop_hole axis must be 'X' or 'Y' (vertical holes don't need it)")
    c = r / math.sqrt(2)
    # Built from topology, not builder objects, so it works inside the caller's BuildPart.
    circle = Face(Wire([Edge.make_circle(r)]))
    roof = Face(Wire.make_polygon([(0, 0), (c, c), (0, r * math.sqrt(2)), (-c, c)], close=True))
    profile = plane * circle.fuse(roof).clean().faces()[0]
    extrude(profile, amount=length / 2, both=True, mode=Mode.SUBTRACT)


def bolt_circle(dia: float, n: int, start_deg: float = 0.0) -> list[tuple[float, float]]:
    return [
        (dia / 2 * math.cos(math.radians(start_deg + i * 360 / n)),
         dia / 2 * math.sin(math.radians(start_deg + i * 360 / n)))
        for i in range(n)
    ]
