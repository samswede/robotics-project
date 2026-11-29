"""L3 — turn specs.yaml (mm/g/deg) + CAD mass properties into a robot model in SI units,
then write URDF (Isaac Sim / ROS 2) and MJCF (MuJoCo, local Mac sim).

ALL mm→m and g→kg conversion for the CAD→sim boundary happens in this file, via the
constants in rb.specs. Mesh files stay in mm and are scaled by 0.001 in the XML.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np

from . import specs as S

MM, G, GMM2 = S.MM_TO_M, S.G_TO_KG, S.G_MM2_TO_KG_M2


@dataclass
class Collision:
    kind: str            # box | cylinder | sphere
    size: list[float]    # SI: box full extents; cylinder [radius, length]; sphere [radius]
    pos: list[float]
    rpy: list[float]


@dataclass
class Link:
    name: str
    mass: float                      # kg
    com: np.ndarray                  # m, link frame
    inertia: np.ndarray              # kg·m², about CoM, link-frame axes
    mesh: str | None = None          # STL filename (mm units)
    collisions: list[Collision] = field(default_factory=list)
    contact_sensor: bool = False


@dataclass
class Joint:
    name: str
    type: str
    parent: str
    child: str
    xyz: list[float]
    rpy: list[float]
    axis: list[float]
    limit: tuple[float, float] | None
    effort: float
    velocity: float
    actuated: bool


@dataclass
class Robot:
    name: str
    links: dict[str, Link]
    joints: list[Joint]
    root: str
    base_fixed: bool
    base_pos: list[float]
    contact_sensors: list[str]
    base_rail: str | None = None     # "x" | "y" | "z": passive slider test stand


# ── mass composition ────────────────────────────────────────────────────────
def _box_inertia(m, sx, sy, sz):
    return np.diag([m / 12 * (sy**2 + sz**2), m / 12 * (sx**2 + sz**2), m / 12 * (sx**2 + sy**2)])


def _combine(bodies):
    """bodies: list of (mass, com[3], I_com[3x3]) in one frame → combined (mass, com, I_com)."""
    M = sum(b[0] for b in bodies)
    com = sum(b[0] * np.asarray(b[1]) for b in bodies) / M
    I = np.zeros((3, 3))
    for m, c, Ic in bodies:
        d = np.asarray(c) - com
        I += Ic + m * (np.dot(d, d) * np.eye(3) - np.outer(d, d))  # parallel-axis theorem
    return M, com, I


def _rpy_matrix(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr],
    ])


def _quat_wxyz(rpy):
    r, p, y = rpy
    cr, sr = math.cos(r / 2), math.sin(r / 2)
    cp, sp = math.cos(p / 2), math.sin(p / 2)
    cy, sy = math.cos(y / 2), math.sin(y / 2)
    return [cr * cp * cy + sr * sp * sy, sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy]


def _collisions(spec, mass_json) -> list[Collision]:
    if spec in (None, "auto"):
        if not mass_json:
            return []
        lo, hi = np.array(mass_json["bbox_min_mm"]), np.array(mass_json["bbox_max_mm"])
        return [Collision("box", list((hi - lo) * MM), list((hi + lo) / 2 * MM), [0, 0, 0])]
    out = []
    for c in spec if isinstance(spec, list) else [spec]:
        pos = [x * MM for x in c.get("pos_mm", [0, 0, 0])]
        rpy = [math.radians(x) for x in c.get("rpy_deg", [0, 0, 0])]
        if "box" in c:
            out.append(Collision("box", [x * MM for x in c["box"]], pos, rpy))
        elif "cylinder" in c:  # [diameter, length] in mm
            out.append(Collision("cylinder", [c["cylinder"][0] / 2 * MM, c["cylinder"][1] * MM], pos, rpy))
        elif "sphere" in c:    # diameter in mm
            out.append(Collision("sphere", [c["sphere"] / 2 * MM], pos, rpy))
        else:
            raise S.SpecError(f"collision entry needs box/cylinder/sphere: {c}")
    return out


def build_model(project: str) -> Robot:
    specs = S.load(project)
    r = specs.get("robot")
    if not r:
        raise S.SpecError("no robot: section in specs.yaml")
    mass_dir = S.exports_dir(project, "mass")
    joints_spec = r.get("joints", [])

    # Actuator bodies add mass to the link they are bolted to (default: parent).
    extra: dict[str, list] = {}
    for j in joints_spec:
        if "actuator" not in j:
            continue
        a = S.actuator(specs, j["actuator"])
        on = j.get("actuator_mount", "parent")
        base = np.array(j.get("origin_mm", [0, 0, 0])) if on == "parent" else np.zeros(3)
        if on == "parent":
            R = _rpy_matrix(*[math.radians(x) for x in j.get("rpy_deg", [0, 0, 0])])
            off = R @ np.array(j.get("actuator_offset_mm", [0, 0, 0]))
        else:
            off = np.array(j.get("actuator_offset_mm", [0, 0, 0]))
        m_g = a["mass_g"]
        bx = a.get("body_mm", [20, 20, 20])
        extra.setdefault(j[on], []).append((m_g * G, (base + off) * MM, _box_inertia(m_g * G, *(np.array(bx) * MM))))

    links: dict[str, Link] = {}
    for l in r["links"]:
        bodies, mesh, mj = [], None, None
        if "part" in l:
            f = mass_dir / f"{l['part']}.json"
            if not f.exists():
                raise S.SpecError(f"link '{l['name']}': no mass data for part '{l['part']}' — run `rb build {project}` first")
            mj = json.loads(f.read_text(encoding="utf-8"))
            bodies.append((mj["mass_g"] * G, np.array(mj["com_mm"]) * MM, np.array(mj["inertia_g_mm2_about_com"]) * GMM2))
            mesh = f"{l['part']}.stl"
        if "mass_g" in l:  # explicit override / non-CAD link (modelled as a small box)
            bx = np.array(l.get("box_mm", [20, 20, 20])) * MM
            bodies = [(l["mass_g"] * G, np.array(l.get("com_mm", [0, 0, 0])) * MM, _box_inertia(l["mass_g"] * G, *bx))]
        for em in l.get("extra_masses", []):
            bodies.append((em["mass_g"] * G, np.array(em.get("pos_mm", [0, 0, 0])) * MM,
                           _box_inertia(em["mass_g"] * G, *(np.array(em.get("box_mm", [10, 10, 10])) * MM))))
        bodies += extra.get(l["name"], [])
        M, com, I = _combine(bodies)
        links[l["name"]] = Link(l["name"], M, com, I, mesh, _collisions(l.get("collision", "auto"), mj),
                                bool(l.get("contact_sensor", False)))

    joints = []
    for j in joints_spec:
        a = S.actuator(specs, j["actuator"]) if "actuator" in j else {}
        lim = j.get("limit_deg")
        joints.append(Joint(
            name=j["name"], type=j.get("type", "revolute"), parent=j["parent"], child=j["child"],
            xyz=[x * MM for x in j.get("origin_mm", [0, 0, 0])],
            rpy=[math.radians(x) for x in j.get("rpy_deg", [0, 0, 0])],
            axis=j.get("axis", [0, 0, 1]),
            limit=(math.radians(lim[0]), math.radians(lim[1])) if lim else None,
            effort=a.get("stall_torque_nm", 0.0), velocity=a.get("max_speed_rad_s", 0.0),
            actuated=bool(a),
        ))
    children = {j.child for j in joints}
    root = next(n for n in links if n not in children)
    base = r.get("base", {})
    rail = base.get("rail")
    if rail and rail not in ("x", "y", "z"):
        raise S.SpecError(f"robot.base.rail must be x, y or z, got {rail!r}")
    return Robot(r.get("name", project), links, joints, root, base.get("fixed", True) and not rail,
                 [x * MM for x in base.get("pos_mm", [0, 0, 0])],
                 [n for n, l in links.items() if l.contact_sensor], rail)


def check_model(robot: Robot) -> list[str]:
    """Mass/inertia integrity rules from CLAUDE.md §Simulation."""
    errs = []
    for l in robot.links.values():
        if l.mass <= 0.001:
            errs.append(f"link '{l.name}': mass {l.mass*1000:.2f} g ≤ 1 g")
        ev = np.linalg.eigvalsh(l.inertia)
        if ev.min() <= 0:
            errs.append(f"link '{l.name}': inertia not positive-definite (eig {ev})")
        elif ev[0] + ev[1] < ev[2] * (1 - 1e-6):
            errs.append(f"link '{l.name}': inertia violates triangle inequality (eig {ev})")
        if not l.collisions:
            errs.append(f"link '{l.name}': no collision primitive")
    return errs


# ── writers ─────────────────────────────────────────────────────────────────
def _f(v):
    return " ".join(f"{x:.6g}" for x in v)


def write_urdf(robot: Robot, out: Path) -> Path:
    L = [f'<?xml version="1.0"?>', f"<!-- GENERATED by `rb sim` from specs.yaml + CAD. Do not edit. SI units. -->",
         f"<robot name={quoteattr(robot.name)}>"]
    if robot.base_rail or robot.base_fixed:
        # anchor to a world link so the base pose (and test-stand rail) survive import
        axis = {"x": "1 0 0", "y": "0 1 0", "z": "0 0 1"}.get(robot.base_rail or "", "")
        L.append('  <link name="world"/>')
        if robot.base_rail:
            L.append(f'  <joint name="base_rail" type="prismatic"><parent link="world"/><child link="{robot.root}"/>'
                     f'<origin xyz="{_f(robot.base_pos)}"/><axis xyz="{axis}"/>'
                     f'<limit lower="-1" upper="1" effort="0" velocity="10"/></joint>')
        else:
            L.append(f'  <joint name="base_fixed" type="fixed"><parent link="world"/><child link="{robot.root}"/>'
                     f'<origin xyz="{_f(robot.base_pos)}"/></joint>')
    for l in robot.links.values():
        I = l.inertia
        L.append(f'  <link name="{l.name}">')
        L.append(f'    <inertial><origin xyz="{_f(l.com)}" rpy="0 0 0"/><mass value="{l.mass:.6g}"/>'
                 f'<inertia ixx="{I[0,0]:.6g}" ixy="{I[0,1]:.6g}" ixz="{I[0,2]:.6g}" iyy="{I[1,1]:.6g}" iyz="{I[1,2]:.6g}" izz="{I[2,2]:.6g}"/></inertial>')
        if l.mesh:
            L.append(f'    <visual><geometry><mesh filename="../stl/{l.mesh}" scale="0.001 0.001 0.001"/></geometry></visual>')
        for c in l.collisions:
            if c.kind == "box":
                geo = f'<box size="{_f(c.size)}"/>'
            elif c.kind == "cylinder":
                geo = f'<cylinder radius="{c.size[0]:.6g}" length="{c.size[1]:.6g}"/>'
            else:
                geo = f'<sphere radius="{c.size[0]:.6g}"/>'
            L.append(f'    <collision><origin xyz="{_f(c.pos)}" rpy="{_f(c.rpy)}"/><geometry>{geo}</geometry></collision>')
        L.append("  </link>")
    for j in robot.joints:
        L.append(f'  <joint name="{j.name}" type="{j.type}"><parent link="{j.parent}"/><child link="{j.child}"/>'
                 f'<origin xyz="{_f(j.xyz)}" rpy="{_f(j.rpy)}"/><axis xyz="{_f(j.axis)}"/>')
        if j.limit:
            L.append(f'    <limit lower="{j.limit[0]:.6g}" upper="{j.limit[1]:.6g}" effort="{j.effort:.6g}" velocity="{j.velocity:.6g}"/>')
        L.append("  </joint>")
    L.append("</robot>")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def write_mjcf(robot: Robot, sim: dict, out: Path) -> Path:
    kids: dict[str, list[Joint]] = {}
    for j in robot.joints:
        kids.setdefault(j.parent, []).append(j)

    def half(c: Collision, pad: float = 0.0) -> list[float]:
        """MJCF sizes: box half-extents, cylinder [radius, half-length], sphere [radius]."""
        if c.kind == "box":
            return [s / 2 + pad for s in c.size]
        if c.kind == "cylinder":
            return [c.size[0] + pad, c.size[1] / 2 + pad]
        return [c.size[0] + pad]

    def geoms(l: Link, ind: str) -> list[str]:
        g = []
        if l.mesh:
            g.append(f'{ind}<geom class="visual" type="mesh" mesh="{l.name}_mesh"/>')
        for i, c in enumerate(l.collisions):
            size = half(c)
            g.append(f'{ind}<geom name="{l.name}_col{i}" class="collision" type="{c.kind}" size="{_f(size)}" '
                     f'pos="{_f(c.pos)}" quat="{_f(_quat_wxyz(c.rpy))}"/>')
        if l.contact_sensor and l.collisions:
            c = l.collisions[0]
            # touch sensors need a site volume slightly larger than the geom they watch
            size = half(c, pad=0.002)
            stype = "ellipsoid" if c.kind == "sphere" else c.kind
            if c.kind == "sphere":
                size = [size[0]] * 3
            g.append(f'{ind}<site name="{l.name}_touch" type="{stype}" size="{_f(size)}" pos="{_f(c.pos)}" quat="{_f(_quat_wxyz(c.rpy))}" rgba="1 0.3 0.3 0.3"/>')
        return g

    def inertial(l: Link, ind: str) -> str:
        I = l.inertia
        return (f'{ind}<inertial pos="{_f(l.com)}" mass="{l.mass:.6g}" '
                f'fullinertia="{I[0,0]:.6g} {I[1,1]:.6g} {I[2,2]:.6g} {I[0,1]:.6g} {I[0,2]:.6g} {I[1,2]:.6g}"/>')

    def body(j: Joint, depth: int) -> list[str]:
        ind = "  " * depth
        l = robot.links[j.child]
        b = [f'{ind}<body name="{l.name}" pos="{_f(j.xyz)}" quat="{_f(_quat_wxyz(j.rpy))}">', inertial(l, ind + "  ")]
        rng = f' range="{j.limit[0]:.6g} {j.limit[1]:.6g}"' if j.limit else ""
        jt = {"revolute": "hinge", "continuous": "hinge", "prismatic": "slide"}[j.type]
        b.append(f'{ind}  <joint name="{j.name}" type="{jt}" axis="{_f(j.axis)}"{rng}/>')
        b += geoms(l, ind + "  ")
        for k in kids.get(l.name, []):
            b += body(k, depth + 1)
        b.append(f"{ind}</body>")
        return b

    root = robot.links[robot.root]
    X = [f'<mujoco model="{robot.name}">',
         "  <!-- GENERATED by `rb sim` from specs.yaml + CAD. Do not edit. SI units. -->",
         '  <compiler angle="radian" meshdir="../stl" autolimits="true"/>',
         f'  <option timestep="{sim["timestep_s"]}" gravity="0 0 -9.81" integrator="implicitfast"/>',
         "  <default>",
         f'    <joint damping="{sim["joint_damping"]}" armature="{sim["joint_armature"]}"/>',
         '    <geom friction="0.8 0.02 0.001"/>',
         '    <default class="visual"><geom contype="0" conaffinity="0" group="2" density="0" rgba="0.35 0.6 0.9 1"/></default>',
         # stiffer than MuJoCo's default contact (solref 0.02) so a hard printed part reads as hard
         '    <default class="collision"><geom group="3" solref="0.004 1" rgba="1 0.5 0.1 0.4"/></default>',
         "  </default>",
         "  <visual><headlight diffuse=\"0.7 0.7 0.7\" ambient=\"0.3 0.3 0.3\"/><global offwidth=\"1280\" offheight=\"960\"/></visual>",
         "  <asset>",
         '    <texture name="grid" type="2d" builtin="checker" width="512" height="512" rgb1="0.2 0.25 0.3" rgb2="0.3 0.35 0.4"/>',
         '    <material name="grid" texture="grid" texrepeat="8 8" reflectance="0.1"/>']
    for l in robot.links.values():
        if l.mesh:
            X.append(f'    <mesh name="{l.name}_mesh" file="{l.mesh}" scale="0.001 0.001 0.001"/>')
    X += ["  </asset>", "  <worldbody>",
          '    <light pos="0.5 -0.5 1.5" dir="-0.3 0.3 -1"/>',
          '    <geom name="floor" type="plane" size="2 2 0.05" material="grid"/>',
          f'    <body name="{root.name}" pos="{_f(robot.base_pos)}">']
    if robot.base_rail:
        axis = {"x": "1 0 0", "y": "0 1 0", "z": "0 0 1"}[robot.base_rail]
        X.append(f'      <joint name="base_rail" type="slide" axis="{axis}" damping="0.5"/>')
    elif not robot.base_fixed:
        X.append('      <freejoint name="base_free"/>')
    X.append(inertial(root, "      "))
    X += geoms(root, "      ")
    for k in kids.get(root.name, []):
        X += body(k, 3)
    # Adjacent links always overlap at their joint. MuJoCo's automatic parent/child filter does not
    # apply when the parent is welded to the world (fixed base), so exclude every joint pair explicitly.
    X += ["    </body>", "  </worldbody>", "  <contact>"]
    X += [f'    <exclude body1="{j.parent}" body2="{j.child}"/>' for j in robot.joints]
    X += ["  </contact>", "  <actuator>"]
    for j in robot.joints:
        if j.actuated:
            fr = j.effort
            ctrl = f' ctrlrange="{j.limit[0]:.6g} {j.limit[1]:.6g}"' if j.limit else ""
            X.append(f'    <position name="{j.name}" joint="{j.name}" kp="{sim["servo_kp"]}" kv="{sim["servo_kv"]}" '
                     f'forcerange="{-fr:.6g} {fr:.6g}"{ctrl}/>')
    X += ["  </actuator>", "  <sensor>"]
    for j in robot.joints:
        X.append(f'    <jointpos name="{j.name}_pos" joint="{j.name}"/>')
        if j.actuated:
            X.append(f'    <actuatorfrc name="{j.name}_torque" actuator="{j.name}"/>')
    for n in robot.contact_sensors:
        X.append(f'    <touch name="{n}_touch" site="{n}_touch"/>')
    X += ["  </sensor>", "</mujoco>"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(X) + "\n", encoding="utf-8")
    return out
