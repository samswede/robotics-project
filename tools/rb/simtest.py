"""L3 — local MuJoCo physics verification (runs natively on Apple Silicon).

The 5-second test from CLAUDE.md:
  1. settle under gravity holding zero targets  → no explosion, no deep penetration
  2. sweep each actuated joint in turn (one sine period each, others hold 0)
                                                 → tracking error, torque saturation, speed
  3. contact sensors                             → register during the run
  4. viewport montage PNG                        → Claude inspects rig alignment
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import mujoco
import numpy as np


def _targets(model, t, t0, sim):
    """Joint i sweeps during [t0 + i*T, t0 + (i+1)*T]; it starts and ends at 0 (clipped into limits)."""
    q = np.zeros(model.nu)
    for i in range(model.nu):
        jid = model.actuator_trnid[i, 0]
        lo, hi = model.jnt_range[jid] if model.jnt_limited[jid] else (-math.pi, math.pi)
        c = min(max(0.0, lo), hi)
        q[i] = c
    if t < t0:
        return q
    T = sim["sweep_period_s"]
    i = int((t - t0) // T)
    if i < model.nu:
        jid = model.actuator_trnid[i, 0]
        lo, hi = model.jnt_range[jid] if model.jnt_limited[jid] else (-math.pi, math.pi)
        c, frac = q[i], sim["sweep_fraction_of_limits"]
        s = math.sin(2 * math.pi * (t - t0 - i * T) / T)
        q[i] = c + (frac * (hi - c) * s if s >= 0 else frac * (c - lo) * s)
    return q


def run(mjcf: Path, sim: dict, out_dir: Path, render: bool = True) -> dict:
    model = mujoco.MjModel.from_xml_path(str(mjcf))
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    settle = sim["settle_s"]
    dur = settle + model.nu * sim["sweep_period_s"] + 0.5
    steps = int(dur / model.opt.timestep)
    nu = model.nu
    act_joint = [model.actuator_trnid[i, 0] for i in range(nu)]
    qadr = [model.jnt_qposadr[j] for j in act_joint]
    dadr = [model.jnt_dofadr[j] for j in act_joint]
    names = [mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_ACTUATOR, i) for i in range(nu)]
    touch = {mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_SENSOR, i): model.sensor_adr[i]
             for i in range(model.nsensor) if model.sensor_type[i] == mujoco.mjtSensor.mjSENS_TOUCH}

    err_sq = np.zeros(nu)
    n_err = 0
    peak_tau = np.zeros(nu)
    sat_steps = np.zeros(nu)
    min_dist = 0.0
    max_qvel = 0.0
    touch_max = {k: 0.0 for k in touch}
    bad_contacts: dict[str, float] = {}
    # one frame after settling + one at each joint's larger excursion (+peak at T/4, -peak at 3T/4)
    T = sim["sweep_period_s"]
    peak_t, peak_lab = [], []
    for i in range(nu):
        jid = model.actuator_trnid[i, 0]
        lo, hi = model.jnt_range[jid] if model.jnt_limited[jid] else (-math.pi, math.pi)
        c = min(max(0.0, lo), hi)
        pos = (hi - c) >= (c - lo)
        peak_t.append(settle + i * T + (T / 4 if pos else 3 * T / 4))
        peak_lab.append("+peak" if pos else "-peak")
    frames_at = [int(t / model.opt.timestep) for t in [settle * 0.9] + peak_t]
    frames = []
    renderer = None
    if render:
        try:
            renderer = mujoco.Renderer(model, 480, 640)
        except Exception as e:  # no GL context (e.g. CI) — physics still runs
            print(f"   (render skipped: {e})")
    # frame the robot (model.stat.extent would include the floor plane)
    pts = np.array([data.xpos[b] for b in range(1, model.nbody)])
    lo, hi = pts.min(0) - 0.1, pts.max(0) + 0.1
    cam = mujoco.MjvCamera()
    cam.lookat[:] = (lo + hi) / 2
    cam.distance = 1.6 * float(np.linalg.norm(hi - lo))
    cam.azimuth, cam.elevation = 135, -20
    vel_limit = [sim.get("_vel_limits", {}).get(n, None) for n in
                 (mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_ACTUATOR, i) for i in range(nu))]
    peak_vel = np.zeros(nu)

    diverged = None
    for k in range(steps):
        t = data.time
        data.ctrl[:] = _targets(model, t, settle, sim)
        mujoco.mj_step(model, data)
        if not np.all(np.isfinite(data.qpos)) or not np.all(np.isfinite(data.qvel)):
            diverged = f"NaN/Inf state at t={t:.3f}s"
            break
        max_qvel = max(max_qvel, float(np.abs(data.qvel).max()) if model.nv else 0.0)
        for c in data.contact[: data.ncon]:
            min_dist = min(min_dist, float(c.dist))
            if c.dist < -sim["max_penetration_mm"] / 1000:
                b1 = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, model.geom_bodyid[c.geom1]) or "world"
                b2 = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, model.geom_bodyid[c.geom2]) or "world"
                key = f"{b1}↔{b2}"
                bad_contacts[key] = min(bad_contacts.get(key, 0.0), float(c.dist))
        for i in range(nu):
            tau = abs(data.actuator_force[i])
            peak_tau[i] = max(peak_tau[i], tau)
            if tau >= 0.98 * model.actuator_forcerange[i, 1]:
                sat_steps[i] += 1
            peak_vel[i] = max(peak_vel[i], abs(float(data.qvel[dadr[i]])))
        if t > settle + 0.3:  # skip the transient at sweep start
            e = data.ctrl[:] - data.qpos[qadr]
            err_sq += e**2
            n_err += 1
        for name, adr in touch.items():
            touch_max[name] = max(touch_max[name], float(data.sensordata[adr]))
        if renderer is not None and k in frames_at:
            renderer.update_scene(data, cam)
            frames.append(renderer.render().copy())

    rms_deg = np.degrees(np.sqrt(err_sq / max(n_err, 1)))
    sat_pct = 100 * sat_steps / max(steps, 1)
    joints = {
        names[i]: {
            "rms_tracking_error_deg": round(float(rms_deg[i]), 2),
            "peak_torque_nm": round(float(peak_tau[i]), 3),
            "torque_limit_nm": round(float(model.actuator_forcerange[i, 1]), 3),
            "saturated_pct_of_time": round(float(sat_pct[i]), 1),
            "peak_speed_rad_s": round(float(peak_vel[i]), 2),
            "speed_limit_rad_s": vel_limit[i],
        } for i in range(nu)
    }
    failures, warnings = [], []
    if diverged:
        failures.append(f"simulation diverged: {diverged}")
    if max_qvel > sim["max_joint_speed_rad_s"]:
        failures.append(f"max joint speed {max_qvel:.1f} rad/s > {sim['max_joint_speed_rad_s']} (exploding?)")
    for k, d in bad_contacts.items():
        failures.append(f"penetration {-d*1000:.1f} mm between {k} (limit {sim['max_penetration_mm']} mm)")
    for n, j in joints.items():
        if j["rms_tracking_error_deg"] > sim["tracking_tol_deg"]:
            failures.append(f"{n}: RMS tracking error {j['rms_tracking_error_deg']}° > {sim['tracking_tol_deg']}°")
        if j["saturated_pct_of_time"] > 5:
            warnings.append(f"{n}: torque-saturated {j['saturated_pct_of_time']}% of the run (peak {j['peak_torque_nm']} N·m) — actuator undersized or gains too high")
        elif j["peak_torque_nm"] > 0.6 * j["torque_limit_nm"]:
            warnings.append(f"{n}: peak torque {j['peak_torque_nm']} N·m is >60% of stall — little safety margin")
        if j["speed_limit_rad_s"] and j["peak_speed_rad_s"] > j["speed_limit_rad_s"]:
            warnings.append(f"{n}: peak speed {j['peak_speed_rad_s']} rad/s exceeds the actuator's "
                            f"{j['speed_limit_rad_s']} rad/s — the real servo will lag; slow the sweep or pick a faster actuator")
    for name, v in touch_max.items():
        if v <= 0:
            warnings.append(f"contact sensor {name} never registered contact")

    report = {"mjcf": str(mjcf), "duration_s": round(data.time, 3), "deepest_contact_mm": round(-min_dist * 1000, 2),
              "max_joint_speed_rad_s": round(max_qvel, 2), "joints": joints,
              "touch_max_N": {k: round(v, 3) for k, v in touch_max.items()},
              "failures": failures, "warnings": warnings, "ok": not failures}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "sim_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if frames:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, len(frames), figsize=(4 * len(frames), 3.4))
        labels = ["settled"] + [f"{n} {lab}" for n, lab in zip(names, peak_lab)]
        for ax, img, k, lab in zip(np.atleast_1d(axes), frames, frames_at, labels):
            ax.imshow(img)
            ax.set_title(f"{lab}  (t = {k * model.opt.timestep:.2f} s)", fontsize=9)
            ax.axis("off")
        fig.suptitle(f"{mjcf.stem}: gravity settle + joint sweep (MuJoCo)", fontsize=10)
        fig.tight_layout()
        png = out_dir / f"{mjcf.stem}_sim.png"
        fig.savefig(png, dpi=100)
        plt.close(fig)
        report["screenshot"] = str(png)
    return report
