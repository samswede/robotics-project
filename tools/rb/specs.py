"""Load, merge and validate specs (shared/specs.yaml + projects/<name>/specs.yaml).

Scripts receive one merged dict: the project's own keys at top level and the
team-wide file under specs["shared"].
"""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = ROOT / "projects"
SHARED_SPECS = ROOT / "shared" / "specs.yaml"

# The only place unit conversion constants live. CAD is mm/g/deg; sim is m/kg/rad.
MM_TO_M = 0.001
G_TO_KG = 0.001
G_MM2_TO_KG_M2 = 1e-9


class SpecError(Exception):
    pass


def list_projects() -> list[str]:
    return sorted(p.name for p in PROJECTS.iterdir() if (p / "specs.yaml").exists())


def project_dir(name: str) -> Path:
    d = PROJECTS / name
    if not (d / "specs.yaml").exists():
        raise SpecError(f"no project '{name}' (expected {d}/specs.yaml). Projects: {list_projects()}")
    return d


def exports_dir(name: str, sub: str = "") -> Path:
    d = project_dir(name) / "exports" / sub
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(name: str) -> dict:
    shared = yaml.safe_load(SHARED_SPECS.read_text(encoding="utf-8"))
    proj = yaml.safe_load((project_dir(name) / "specs.yaml").read_text(encoding="utf-8")) or {}
    proj["shared"] = shared
    proj.setdefault("project", {}).setdefault("name", name)
    # Project-level sim overrides on top of shared defaults.
    proj["sim"] = {**shared.get("sim", {}), **(proj.get("sim") or {})}
    return proj


def actuator(specs: dict, name: str) -> dict:
    cat = specs["shared"].get("actuators", {})
    if name not in cat:
        raise SpecError(f"actuator '{name}' not in shared/specs.yaml actuators: {list(cat)}")
    return cat[name]


def material(specs: dict, name: str) -> dict:
    mats = specs["shared"].get("materials", {})
    if name not in mats:
        raise SpecError(f"material '{name}' not in shared/specs.yaml materials: {list(mats)}")
    return mats[name]


def validate(specs: dict, name: str) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for structural problems in a project's specs."""
    errors: list[str] = []
    warnings: list[str] = []
    pdir = project_dir(name)

    parts = specs.get("parts") or {}
    for pname, p in parts.items():
        script = pdir / "cad" / "build123d" / p.get("script", f"{pname}.py")
        if not script.exists():
            errors.append(f"part '{pname}': script {script.relative_to(pdir)} does not exist")
        try:
            material(specs, p.get("material", "PLA"))
        except SpecError as e:
            errors.append(f"part '{pname}': {e}")

    robot = specs.get("robot")
    if robot:
        links = {l["name"]: l for l in robot.get("links", [])}
        children = set()
        for j in robot.get("joints", []):
            jn = j.get("name", "?")
            for key in ("parent", "child"):
                if j.get(key) not in links:
                    errors.append(f"joint '{jn}': {key} '{j.get(key)}' is not a link")
            if j.get("child") in children:
                errors.append(f"link '{j['child']}' has more than one parent joint")
            children.add(j.get("child"))
            if j.get("type", "revolute") == "revolute":
                lim = j.get("limit_deg")
                if not lim or len(lim) != 2 or lim[0] >= lim[1]:
                    errors.append(f"joint '{jn}': limit_deg must be [lower, upper] with lower < upper")
            if "actuator" in j:
                try:
                    actuator(specs, j["actuator"])
                except SpecError as e:
                    errors.append(f"joint '{jn}': {e}")
            else:
                warnings.append(f"joint '{jn}': no actuator — it will be passive in sim")
            axis = j.get("axis", [0, 0, 1])
            if axis != [0, 0, 1]:
                warnings.append(f"joint '{jn}': axis {axis} overrides the +Z joint-axis convention")
        roots = [n for n in links if n not in children]
        if len(roots) != 1:
            errors.append(f"robot must have exactly one root link, found {roots}")
        for ln, l in links.items():
            if "part" in l and l["part"] not in parts:
                errors.append(f"link '{ln}': part '{l['part']}' is not listed under parts:")
            if "part" not in l and "mass_g" not in l:
                errors.append(f"link '{ln}': needs a CAD 'part' or an explicit 'mass_g'")
    else:
        warnings.append("no robot: section — sim layer will be skipped")

    for bname, b in (specs.get("electronics", {}) or {}).get("boards", {}).items() or []:
        if b.get("mounted_in") and b["mounted_in"] not in parts:
            errors.append(f"board '{bname}': mounted_in '{b['mounted_in']}' is not a part")
    return errors, warnings
