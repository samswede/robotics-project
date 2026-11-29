"""L1 — build build123d parts, export STEP/STL/3MF, compute mass properties, render.

Part script contract (projects/<p>/cad/build123d/<script>.py):

    def build(specs: dict, **params) -> Part | BuildPart

    - Model in millimetres, in the LINK frame: origin on the proximal joint axis,
      +Z along that axis (see CLAUDE.md "Coordinate frames").
    - Read every interface dimension from `specs` (never hardcode M3 spacing etc.).
    - `params` come from the part's `params:` entry in specs.yaml.
    - Running the script directly should call rb.cad.main_for_script(__file__).
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from build123d import CenterOf, Mesher, Part, export_step, export_stl

from . import specs as S


@dataclass
class PartResult:
    name: str
    ok: bool
    messages: list[str] = field(default_factory=list)
    mass: dict | None = None
    files: dict = field(default_factory=dict)


def _load_script(path: Path):
    spec = importlib.util.spec_from_file_location(f"rb_part_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    if not hasattr(mod, "build"):
        raise S.SpecError(f"{path} has no build(specs, **params) function")
    return mod


def make_part(project: str, pname: str, specs: dict | None = None) -> Part:
    specs = specs or S.load(project)
    pdef = specs["parts"][pname]
    script = S.project_dir(project) / "cad" / "build123d" / pdef.get("script", f"{pname}.py")
    obj = _load_script(script).build(specs, **(pdef.get("params") or {}))
    part = getattr(obj, "part", obj)  # accept a BuildPart builder or a Part
    if part is None:
        raise S.SpecError(f"{script.name}: build() produced no solid")
    return part


def mass_properties(part: Part, specs: dict, material_name: str) -> dict:
    mat = S.material(specs, material_name)
    rho = mat["density_g_cm3"] * mat["effective_fill"] / 1000.0  # g/mm³
    vol = part.volume
    com = part.center(CenterOf.MASS)
    inertia = np.array(part.matrix_of_inertia) * rho  # about CoM, g·mm²
    bb = part.bounding_box()
    return {
        "material": material_name,
        "density_g_mm3_effective": rho,
        "volume_mm3": vol,
        "mass_g": vol * rho,
        "com_mm": [com.X, com.Y, com.Z],
        "inertia_g_mm2_about_com": inertia.tolist(),
        "bbox_min_mm": [bb.min.X, bb.min.Y, bb.min.Z],
        "bbox_max_mm": [bb.max.X, bb.max.Y, bb.max.Z],
        "size_mm": [bb.size.X, bb.size.Y, bb.size.Z],
        "solids": len(part.solids()),
    }


def build_one(project: str, pname: str, specs: dict, render: bool = True) -> PartResult:
    res = PartResult(pname, ok=True)
    pdef = specs["parts"][pname]
    try:
        part = make_part(project, pname, specs)
    except Exception as e:  # surface script errors as a failed part, keep building others
        return PartResult(pname, ok=False, messages=[f"build failed: {type(e).__name__}: {e}"])

    # Geometry sanity — catches most "floating body" and broken-boolean bugs automatically.
    n_solids = len(part.solids())
    if n_solids != 1:
        res.ok = False
        res.messages.append(f"{n_solids} disconnected solids (floating bodies?) — expected 1")
    if not part.is_valid:
        res.ok = False
        res.messages.append("OCC reports invalid geometry (bad boolean / self-intersection)")
    if part.volume <= 0:
        res.ok = False
        res.messages.append("zero/negative volume (inverted boolean?)")

    m = mass_properties(part, specs, pdef.get("material", "PLA"))
    res.mass = m

    out = S.exports_dir(project)
    step = out / "step" / f"{pname}.step"
    stl = out / "stl" / f"{pname}.stl"
    tmf = out / "3mf" / f"{pname}.3mf"
    for p in (step, stl, tmf):
        p.parent.mkdir(parents=True, exist_ok=True)
    export_step(part, str(step))
    export_stl(part, str(stl), tolerance=0.05, angular_tolerance=0.2)
    mesher = Mesher()
    mesher.add_shape(part, linear_deflection=0.05, angular_deflection=0.2)
    mesher.write(str(tmf))
    (out / "mass").mkdir(exist_ok=True)
    (out / "mass" / f"{pname}.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    res.files = {"step": step, "stl": stl, "3mf": tmf}

    if render:
        from .render import render_part
        png = out / "renders" / f"{pname}_preview.png"
        render_part(part, png, title=f"{project}/{pname}  ({pdef.get('material', 'PLA')}, {m['mass_g']:.1f} g)")
        res.files["png"] = png
    return res


def build(project: str, parts: list[str] | None = None, render: bool = True) -> list[PartResult]:
    specs = S.load(project)
    names = parts or list((specs.get("parts") or {}).keys())
    results = []
    for n in names:
        if n not in (specs.get("parts") or {}):
            results.append(PartResult(n, ok=False, messages=[f"'{n}' not under parts: in specs.yaml"]))
            continue
        results.append(build_one(project, n, specs, render=render))
    return results


def print_results(results: list[PartResult]) -> None:
    for r in results:
        status = "OK  " if r.ok else "FAIL"
        line = f"[{status}] {r.name}"
        if r.mass:
            m = r.mass
            I = np.array(m["inertia_g_mm2_about_com"])
            line += (f"  mass={m['mass_g']:.1f} g  vol={m['volume_mm3']:.0f} mm³"
                     f"  CoM=({m['com_mm'][0]:.1f}, {m['com_mm'][1]:.1f}, {m['com_mm'][2]:.1f}) mm"
                     f"  size={'×'.join(f'{s:.1f}' for s in m['size_mm'])} mm"
                     f"\n         I_com diag=({I[0,0]:.0f}, {I[1,1]:.0f}, {I[2,2]:.0f}) g·mm²")
        print(line)
        for msg in r.messages:
            print(f"         ! {msg}")
        for k, f in r.files.items():
            print(f"         {k}: {f.relative_to(S.ROOT)}")


def main_for_script(script_file: str) -> None:
    """Let `python projects/<p>/cad/build123d/foo.py` build every part that uses foo.py."""
    path = Path(script_file).resolve()
    project = path.parents[2].name
    specs = S.load(project)
    names = [n for n, p in specs.get("parts", {}).items() if p.get("script", f"{n}.py") == path.name]
    if not names:
        print(f"no part in projects/{project}/specs.yaml uses {path.name}")
        return
    results = build(project, names, render="--no-render" not in sys.argv)
    print_results(results)
    sys.exit(0 if all(r.ok for r in results) else 1)


# ── L2 helper: overhang analysis in print orientation ────────────────────────
def overhang_report(part: Part, specs: dict, print_rpy_deg=(0, 0, 0)) -> dict:
    """Area of downward faces steeper than the allowed overhang, in print orientation.

    Cylindrical faces up to dfm.teardrop_above_dia (small holes and bosses) are skipped: they bridge.
    """
    from build123d import GeomType, Rot
    dfm = specs["shared"]["dfm"]
    p = Rot(*print_rpy_deg) * part if any(print_rpy_deg) else part
    zmin = p.bounding_box().min.Z
    zmax = p.bounding_box().max.Z
    limit = -math.sin(math.radians(90 - dfm["max_overhang_deg"]))
    over = bed = total = 0.0
    for f in p.faces():
        verts, tris = f.tessellate(0.1, 0.3)
        if not tris:
            continue
        v = np.array([[q.X, q.Y, q.Z] for q in verts])
        t = np.array(tris)
        a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
        n = np.cross(b - a, c - a)
        area = np.linalg.norm(n, axis=1) / 2
        nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
        total += area.sum()
        flat_on_bed = np.all(np.abs(np.stack([a[:, 2], b[:, 2], c[:, 2]]) - zmin) < 0.05, axis=0)
        bed += area[flat_on_bed].sum()
        if f.geom_type == GeomType.CYLINDER and 2 * f.radius <= dfm["teardrop_above_dia"]:
            continue
        over += area[(nz < limit) & ~flat_on_bed].sum()
    return {
        "print_rpy_deg": list(print_rpy_deg),
        "overhang_area_mm2": float(over),
        "total_area_mm2": float(total),
        "bed_contact_area_mm2": float(bed),
        "height_mm": float(zmax - zmin),
    }
