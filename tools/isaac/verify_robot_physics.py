"""L6 — Isaac Sim check for a generated URDF: import → USD, gravity drop + joint sweep, screenshot.

Run ON THE NVIDIA MACHINE (Isaac Sim needs Linux/Windows + an RTX GPU; it does not run on macOS):

    ${ISAAC_SIM_DIR}/python.sh tools/isaac/verify_robot_physics.py projects/leg/exports/urdf/leg.urdf

Get the URDF there via git (run `uv run rb sim <project>` first; exports/ is git-ignored, so either
run rb on that machine too, or copy exports/urdf + exports/stl).

Written against the Isaac Sim 4.5 / 5.x Python API (isaacsim.* namespaces). NOT exercised from the
Mac this repo was set up on. Expect to adjust import names for your exact Isaac Sim version;
NVIDIA's own agent skills (scripts/link-isaac-skills.sh) are the reference.
"""
import argparse
import json
import math
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("urdf")
ap.add_argument("--seconds", type=float, default=5.0)
ap.add_argument("--gui", action="store_true")
args = ap.parse_args()

from isaacsim import SimulationApp  # noqa: E402  (must come before other omni imports)

app = SimulationApp({"headless": not args.gui})

import numpy as np  # noqa: E402
import omni.kit.commands  # noqa: E402
from isaacsim.core.api import World  # noqa: E402
from isaacsim.core.prims import SingleArticulation  # noqa: E402
from isaacsim.core.utils.types import ArticulationAction  # noqa: E402

urdf = Path(args.urdf).resolve()
usd_out = urdf.parent.parent / "usd" / f"{urdf.stem}.usd"
usd_out.parent.mkdir(parents=True, exist_ok=True)

_, cfg = omni.kit.commands.execute("URDFCreateImportConfig")
cfg.merge_fixed_joints = False
cfg.fix_base = False          # our URDF anchors fixed/rail bases to a 'world' link itself
cfg.make_default_prim = True
cfg.create_physics_scene = True
cfg.collision_from_visuals = False   # collisions = the primitives rb generated, never the meshes
# Position drives so the sweep can track. Gains are a starting point: tune them to match the
# real actuator (stall torque is already the URDF effort limit) and keep them close to MuJoCo's servo_kp.
try:
    from isaacsim.asset.importer.urdf import _urdf
    cfg.default_drive_type = _urdf.UrdfJointTargetType.JOINT_DRIVE_POSITION
    cfg.default_drive_strength = 20.0
    cfg.default_position_drive_damping = 0.5
except (ImportError, AttributeError) as e:  # names differ between Isaac Sim releases
    print(f"warning: could not set drive defaults ({e}); set joint drives in the USD instead")
_, prim_path = omni.kit.commands.execute(
    "URDFParseAndImportFile", urdf_path=str(urdf), import_config=cfg, dest_path=str(usd_out),
    get_articulation_root=True)

world = World(stage_units_in_meters=1.0, physics_dt=1 / 240, rendering_dt=1 / 60)
world.scene.add_default_ground_plane()
robot = world.scene.add(SingleArticulation(prim_path=prim_path, name="robot"))
world.reset()

n = robot.num_dof
lo, hi = robot.dof_properties["lower"], robot.dof_properties["upper"]
names = robot.dof_names
steps = int(args.seconds / world.get_physics_dt())
settle = steps // 5
per = max((steps - settle) // max(n, 1), 1)
err_sq, cnt, max_v, diverged = np.zeros(n), 0, 0.0, None

for k in range(steps):
    tgt = np.clip(np.zeros(n), lo, hi)
    if k >= settle:
        i = min((k - settle) // per, n - 1)
        ph = ((k - settle) % per) / per
        amp_hi, amp_lo = 0.6 * (hi[i] - tgt[i]), 0.6 * (tgt[i] - lo[i])
        s = math.sin(2 * math.pi * ph)
        tgt[i] += amp_hi * s if s >= 0 else amp_lo * s
    robot.apply_action(ArticulationAction(joint_positions=tgt))
    world.step(render=args.gui)
    q, v = robot.get_joint_positions(), robot.get_joint_velocities()
    if not (np.all(np.isfinite(q)) and np.all(np.isfinite(v))):
        diverged = f"NaN at step {k}"
        break
    max_v = max(max_v, float(np.abs(v).max()))
    if k > settle:
        err_sq += (tgt - q) ** 2
        cnt += 1

rms = np.degrees(np.sqrt(err_sq / max(cnt, 1)))
report = {"urdf": str(urdf), "usd": str(usd_out), "diverged": diverged, "max_joint_speed_rad_s": max_v,
          "rms_tracking_error_deg": dict(zip(names, map(float, rms)))}
print(json.dumps(report, indent=2))
(urdf.parent.parent / "sim" / "isaac_report.json").write_text(json.dumps(report, indent=2))
app.close()
sys.exit(1 if diverged or max_v > 50 else 0)
