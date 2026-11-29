"""The iteration-loop layers. Each returns a LayerResult; `rb verify` runs them in order.

  L0 spec      specs.yaml is structurally valid
  L1 cad       parts build as single valid solids → STEP/STL/3MF + mass props + PNG renders
  L2 print     overhang check in print orientation; OrcaSlicer slice if installed
  L3 sim       URDF + MJCF generated from specs+CAD; MuJoCo gravity settle + joint sweep
  L4 pcb       board envelope vs chassis; KiCad ERC/DRC/STEP/render if a KiCad project exists
  L5 firmware  joint config headers generated from specs.yaml
(L6 remote Isaac Sim / Isaac Lab and L7 hardware tests are run by humans — see docs/ITERATION_LOOP.md)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import specs as S

PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"


@dataclass
class LayerResult:
    layer: str
    status: str
    lines: list[str] = field(default_factory=list)
    artifacts: list[Path] = field(default_factory=list)

    def worst(self, status: str):
        order = [PASS, SKIP, WARN, FAIL]
        if order.index(status) > order.index(self.status):
            self.status = status


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(S.ROOT))
    except ValueError:
        return str(p)


# ── L0 ───────────────────────────────────────────────────────────────────────
def spec(project: str) -> LayerResult:
    r = LayerResult("L0 spec", PASS)
    try:
        sp = S.load(project)
    except Exception as e:
        return LayerResult("L0 spec", FAIL, [f"could not load specs: {e}"])
    errs, warns = S.validate(sp, project)
    for e in errs:
        r.lines.append(f"✗ {e}")
        r.worst(FAIL)
    for w in warns:
        r.lines.append(f"! {w}")
        r.worst(WARN)
    if not errs:
        r.lines.append(f"{len(sp.get('parts') or {})} parts, "
                       f"{len((sp.get('robot') or {}).get('joints', []))} joints, "
                       f"{len((sp.get('electronics') or {}).get('boards') or {})} boards")
    return r


# ── L1 ───────────────────────────────────────────────────────────────────────
def cad(project: str, parts: list[str] | None = None, render: bool = True) -> LayerResult:
    from .cad import build
    r = LayerResult("L1 cad", PASS)
    results = build(project, parts, render=render)
    total = 0.0
    for p in results:
        if not p.ok:
            r.worst(FAIL)
        m = p.mass
        r.lines.append(("✓ " if p.ok else "✗ ") + p.name +
                       (f": {m['mass_g']:.1f} g, CoM ({', '.join(f'{c:.1f}' for c in m['com_mm'])}) mm, "
                        f"bbox {' × '.join(f'{s:.1f}' for s in m['size_mm'])} mm" if m else ""))
        r.lines += [f"    {msg}" for msg in p.messages]
        if m:
            total += m["mass_g"]
        if "png" in p.files:
            r.artifacts.append(p.files["png"])
    sp = S.load(project)
    act = sum(S.actuator(sp, j["actuator"])["mass_g"] for j in (sp.get("robot") or {}).get("joints", []) if "actuator" in j)
    budget = sp["project"].get("mass_budget_g")
    if parts is None:
        line = f"printed parts {total:.0f} g + actuators {act:.0f} g = {total + act:.0f} g"
        if budget:
            line += f" (budget {budget} g)"
            if total + act > budget:
                r.worst(WARN)
                line = "! " + line + " — OVER BUDGET"
        r.lines.append(line)
    if r.artifacts:
        r.lines.append("→ inspect renders: " + ", ".join(_rel(a) for a in r.artifacts))
    return r


# ── L2 ───────────────────────────────────────────────────────────────────────
def _orca_bin() -> str | None:
    for c in (os.environ.get("ORCA_SLICER"), "/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer",
              shutil.which("orca-slicer"), shutil.which("OrcaSlicer")):
        if c and Path(c).exists():
            return c
    return None


def print_check(project: str, parts: list[str] | None = None) -> LayerResult:
    from .cad import make_part, overhang_report
    r = LayerResult("L2 print", PASS)
    sp = S.load(project)
    names = parts or list(sp.get("parts") or {})
    for n in names:
        pdef = sp["parts"][n]
        try:
            rep = overhang_report(make_part(project, n, sp), sp, pdef.get("print_rpy_deg", [0, 0, 0]))
        except Exception as e:
            r.lines.append(f"✗ {n}: {e}")
            r.worst(FAIL)
            continue
        frac = rep["overhang_area_mm2"] / max(rep["total_area_mm2"], 1)
        flag = "✓"
        if rep["overhang_area_mm2"] > 50:
            flag = "!"
            r.worst(WARN)
        if rep["bed_contact_area_mm2"] < 20:
            flag = "!"
            r.worst(WARN)
        r.lines.append(f"{flag} {n} (print rpy {rep['print_rpy_deg']}): overhang >"
                       f"{sp['shared']['dfm']['max_overhang_deg']}° = {rep['overhang_area_mm2']:.0f} mm² ({100*frac:.1f}%), "
                       f"bed contact {rep['bed_contact_area_mm2']:.0f} mm², height {rep['height_mm']:.1f} mm")
    out = S.exports_dir(project, "print")
    orca = _orca_bin()
    prof = Path(os.environ.get("ORCA_PROFILE_DIR", S.ROOT / "shared" / "print_profiles"))
    machine, process, filament = (prof / "machine.json", prof / "process.json", prof / "filament.json")
    if not orca:
        r.lines.append("· OrcaSlicer not installed → slicing skipped (brew install --cask orcaslicer)")
    elif not all(p.exists() for p in (machine, process, filament)):
        r.lines.append("· no shared/print_profiles/{machine,process,filament}.json → slicing skipped "
                       "(see shared/print_profiles/README.md)")
    else:
        for n in names:
            tmf = S.exports_dir(project, "3mf") / f"{n}.3mf"
            if not tmf.exists():
                r.lines.append(f"! {n}: no 3MF — run `rb build {project}` first")
                continue
            cmd = [orca, "--slice", "0", "--load-settings", f"{machine};{process}", "--load-filaments", str(filament),
                   "--orient", "0", "--arrange", "1", "--outputdir", str(out / n), str(tmf)]
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            gcodes = sorted((out / n).glob("*.gcode"))
            if p.returncode != 0 or not gcodes:
                r.lines.append(f"✗ {n}: OrcaSlicer failed (exit {p.returncode}): {(p.stderr or p.stdout)[-300:]}")
                r.worst(FAIL)
                continue
            stats = {}
            for line in gcodes[0].read_text(encoding="utf-8", errors="ignore").splitlines():
                low = line.lower()
                if low.startswith("; total estimated time") or low.startswith("; estimated printing time"):
                    stats["time"] = line.split("=", 1)[-1].strip()
                elif "filament used [g]" in low or "total filament weight" in low:
                    stats["filament_g"] = line.split("=", 1)[-1].strip()
                elif "support" in low and "volume" in low:
                    stats["support"] = line.split("=", 1)[-1].strip()
            r.lines.append(f"✓ {n}: sliced → {_rel(gcodes[0])} {stats}")
    return r


# ── L3 ───────────────────────────────────────────────────────────────────────
def sim(project: str, render: bool = True) -> LayerResult:
    from . import model, simtest
    r = LayerResult("L3 sim", PASS)
    sp = S.load(project)
    if not sp.get("robot"):
        return LayerResult("L3 sim", SKIP, ["no robot: section"])
    try:
        robot = model.build_model(project)
    except S.SpecError as e:
        return LayerResult("L3 sim", FAIL, [f"✗ {e}"])
    for e in model.check_model(robot):
        r.lines.append(f"✗ {e}")
        r.worst(FAIL)
    tot = sum(l.mass for l in robot.links.values())
    r.lines.append(f"model: {len(robot.links)} links, {len(robot.joints)} joints, total {tot:.3f} kg")
    urdf = model.write_urdf(robot, S.exports_dir(project, "urdf") / f"{robot.name}.urdf")
    mjcf = model.write_mjcf(robot, sp["sim"], S.exports_dir(project, "urdf") / f"{robot.name}.mjcf.xml")
    r.lines.append(f"wrote {_rel(urdf)} (Isaac Sim / ROS 2) and {_rel(mjcf)} (MuJoCo)")
    if r.status == FAIL:
        return r
    simcfg = {**sp["sim"], "_vel_limits": {j.name: j.velocity for j in robot.joints if j.actuated}}
    rep = simtest.run(mjcf, simcfg, S.exports_dir(project, "sim"), render=render)
    for n, j in rep["joints"].items():
        r.lines.append(f"  {n}: rms err {j['rms_tracking_error_deg']}°, peak {j['peak_torque_nm']}/{j['torque_limit_nm']} N·m, "
                       f"saturated {j['saturated_pct_of_time']}%, peak speed {j['peak_speed_rad_s']}/{j['speed_limit_rad_s']} rad/s")
    r.lines.append(f"  deepest contact {rep['deepest_contact_mm']} mm, max joint speed {rep['max_joint_speed_rad_s']} rad/s"
                   + (f", touch peaks {rep['touch_max_N']}" if rep["touch_max_N"] else ""))
    for f in rep["failures"]:
        r.lines.append(f"✗ {f}")
        r.worst(FAIL)
    for w in rep["warnings"]:
        r.lines.append(f"! {w}")
        r.worst(WARN)
    if rep.get("screenshot"):
        r.artifacts.append(Path(rep["screenshot"]))
        r.lines.append(f"→ inspect sim montage: {_rel(rep['screenshot'])}")
    r.lines.append(f"  interactive viewer: uv run mjpython -m mujoco.viewer --mjcf={_rel(mjcf)}")
    return r


# ── L4 ───────────────────────────────────────────────────────────────────────
def _kicad_cli() -> str | None:
    for c in (os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"),
              "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"):
        if c and Path(c).exists():
            return c
    return None


def pcb(project: str) -> LayerResult:
    from build123d import Align, Box, Location, import_step
    from .cad import make_part
    r = LayerResult("L4 pcb", PASS)
    sp = S.load(project)
    boards = (sp.get("electronics") or {}).get("boards") or {}
    if not boards:
        return LayerResult("L4 pcb", SKIP, ["no electronics.boards in specs.yaml"])
    pdir = S.project_dir(project)
    out = S.exports_dir(project, "pcb")
    kc = _kicad_cli()
    for name, b in boards.items():
        # 1) envelope check — works before any KiCad file exists
        if b.get("mounted_in"):
            chassis = make_part(project, b["mounted_in"], sp)
            w, d = b["outline_mm"]
            h = b.get("thickness_mm", 1.6) + b.get("keepout_top_mm", 0)
            x, y, z = b["pose_mm"]
            env = Location((x, y, z)) * Box(w, d, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
            inter = (chassis & env)
            vol = inter.volume if inter else 0.0
            if vol > 0.5:
                r.lines.append(f"✗ {name}: board envelope intersects {b['mounted_in']} by {vol:.1f} mm³")
                r.worst(FAIL)
            else:
                r.lines.append(f"✓ {name}: envelope {w}×{d}×{h:.1f} mm clears {b['mounted_in']}")
        # 2) KiCad checks
        kp = pdir / b.get("kicad_project", f"electronics/{name}/{name}.kicad_pro")
        sch, brd = kp.with_suffix(".kicad_sch"), kp.with_suffix(".kicad_pcb")
        if not kp.exists():
            r.lines.append(f"· {name}: no KiCad project at {_rel(kp)} yet → ERC/DRC skipped")
            continue
        if not kc:
            r.lines.append(f"! {name}: kicad-cli not found (brew install --cask kicad) → ERC/DRC skipped")
            r.worst(WARN)
            continue
        steps = []
        if sch.exists():
            steps.append(("ERC", [kc, "sch", "erc", "--exit-code-violations", "--format", "json",
                                  "-o", str(out / f"{name}_erc.json"), str(sch)]))
        if brd.exists():
            steps += [
                ("DRC", [kc, "pcb", "drc", "--exit-code-violations", "--schematic-parity", "--format", "json",
                         "-o", str(out / f"{name}_drc.json"), str(brd)]),
                ("STEP", [kc, "pcb", "export", "step", "--subst-models", "-f", "-o", str(out / f"{name}.step"), str(brd)]),
                ("render", [kc, "pcb", "render", "--side", "top", "-o", str(out / f"{name}_top.png"), str(brd)]),
            ]
        for label, cmd in steps:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if p.returncode == 0:
                r.lines.append(f"✓ {name} {label}")
            elif label in ("ERC", "DRC"):
                r.lines.append(f"✗ {name} {label}: violations — see {_rel(out / f'{name}_{label.lower()}.json')}")
                r.worst(FAIL)
            else:
                r.lines.append(f"! {name} {label} failed: {(p.stderr or p.stdout).strip()[-200:]}")
                r.worst(WARN)
        if (out / f"{name}_top.png").exists():
            r.artifacts.append(out / f"{name}_top.png")
        # 3) real board STEP vs chassis
        step = out / f"{name}.step"
        if step.exists() and b.get("mounted_in"):
            try:
                board = import_step(str(step))
                bb = board.bounding_box()
                placed = Location((b["pose_mm"][0] - bb.center().X, b["pose_mm"][1] - bb.center().Y,
                                   b["pose_mm"][2] - bb.min.Z)) * board
                vol = sum(s.volume for s in (chassis & placed).solids()) if (chassis & placed) else 0.0
                if abs(bb.size.X - b["outline_mm"][0]) > 0.5 or abs(bb.size.Y - b["outline_mm"][1]) > 0.5:
                    r.lines.append(f"! {name}: KiCad board is {bb.size.X:.1f}×{bb.size.Y:.1f} mm but specs say "
                                   f"{b['outline_mm'][0]}×{b['outline_mm'][1]} — re-sync Edge.Cuts or specs")
                    r.worst(WARN)
                r.lines.append(("✗" if vol > 0.5 else "✓") + f" {name}: real board STEP vs {b['mounted_in']}: "
                               f"{vol:.1f} mm³ interference")
                if vol > 0.5:
                    r.worst(FAIL)
            except Exception as e:
                r.lines.append(f"! {name}: could not check board STEP: {e}")
                r.worst(WARN)
        if b.get("high_current_nets"):
            r.lines.append(f"! HUMAN REVIEW: {name} high-current nets {b['high_current_nets']}, gate drives, "
                           "reverse-polarity protection")
    return r


# ── L5 ───────────────────────────────────────────────────────────────────────
def firmware(project: str) -> LayerResult:
    import math
    sp = S.load(project)
    joints = (sp.get("robot") or {}).get("joints", [])
    if not joints:
        return LayerResult("L5 firmware", SKIP, ["no joints"])
    out = S.project_dir(project) / "firmware" / "generated"
    out.mkdir(parents=True, exist_ok=True)
    h = ["// GENERATED by `rb firmware` from specs.yaml — do not edit.", "#pragma once", "#include <stdint.h>", "",
         f"#define RB_NUM_JOINTS {len(joints)}", "",
         "typedef struct { const char* name; int8_t channel; float min_rad; float max_rad; float max_torque_nm; } rb_joint_t;",
         "", "static const rb_joint_t RB_JOINTS[RB_NUM_JOINTS] = {"]
    py = ["# GENERATED by `rb firmware` from specs.yaml — do not edit.", "JOINTS = ["]
    for j in joints:
        lo, hi = (math.radians(x) for x in j.get("limit_deg", [-180, 180]))
        ch = (j.get("hw") or {}).get("channel", -1)
        tq = S.actuator(sp, j["actuator"])["stall_torque_nm"] if "actuator" in j else 0.0
        h.append(f'    {{"{j["name"]}", {ch}, {lo:.6f}f, {hi:.6f}f, {tq:.3f}f}},')
        py.append(f'    {{"name": "{j["name"]}", "channel": {ch}, "min_rad": {lo:.6f}, "max_rad": {hi:.6f}, "max_torque_nm": {tq:.3f}}},')
    h.append("};")
    py.append("]")
    (out / "robot_config.h").write_text("\n".join(h) + "\n", encoding="utf-8")
    (out / "robot_config.py").write_text("\n".join(py) + "\n", encoding="utf-8")
    return LayerResult("L5 firmware", PASS, [f"wrote {_rel(out / 'robot_config.h')} and robot_config.py ({len(joints)} joints)"])


LAYERS = {"spec": spec, "cad": cad, "print": print_check, "sim": sim, "pcb": pcb, "firmware": firmware}


def report(project: str, results: list[LayerResult]) -> Path:
    md = [f"# Verify report — {project}", "", "| layer | status |", "|---|---|"]
    md += [f"| {r.layer} | {r.status} |" for r in results]
    for r in results:
        md += ["", f"## {r.layer} — {r.status}", ""] + [f"    {l}" for l in r.lines]
    p = S.exports_dir(project) / "verify_report.md"
    p.write_text("\n".join(md) + "\n", encoding="utf-8")
    (S.exports_dir(project) / "verify_report.json").write_text(json.dumps(
        [{"layer": r.layer, "status": r.status, "lines": r.lines, "artifacts": [_rel(a) for a in r.artifacts]} for r in results],
        indent=2), encoding="utf-8")
    return p
