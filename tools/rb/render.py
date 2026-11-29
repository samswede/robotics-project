"""Headless 4-view PNG renders (isometric + front/side/top) with matplotlib.

No GUI, no OpenGL — works on macOS, Linux CI and over SSH. Claude reads the PNG
to visually verify parts (floating bodies, inverted booleans, blocked holes).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

# (title, elev, azim) — REP-103: +X forward, +Y left, +Z up
VIEWS = [
    ("isometric", 28, -55),
    ("front (from +X)", 0, 0),
    ("left (from +Y)", 0, 90),
    ("top (from +Z)", 90, -90),
]


def _mesh(part, tol=0.1):
    verts, tris = part.tessellate(tol, 0.3)
    v = np.array([[q.X, q.Y, q.Z] for q in verts])
    return v, np.array(tris)


def render_part(part, out: Path, title: str = "", size_px: int = 1400) -> Path:
    v, t = _mesh(part)
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    lo, hi = v.min(0), v.max(0)
    centre, span = (lo + hi) / 2, (hi - lo).max() / 2 * 1.05

    fig = plt.figure(figsize=(size_px / 100, size_px / 100), dpi=100)
    for i, (name, elev, azim) in enumerate(VIEWS):
        ax = fig.add_subplot(2, 2, i + 1, projection="3d", proj_type="ortho")
        e, a = np.radians(elev), np.radians(azim)
        view_dir = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
        light = view_dir + np.array([0.3, 0.3, 0.6])
        light /= np.linalg.norm(light)
        shade = 0.35 + 0.65 * np.clip(np.abs(n @ light), 0, 1)
        colors = np.stack([0.30 * shade, 0.55 * shade, 0.85 * shade, np.ones_like(shade)], axis=1)
        pc = Poly3DCollection(tri, facecolors=colors, edgecolors=(0, 0, 0, 0.08), linewidths=0.2)
        ax.add_collection3d(pc)
        for k, setter in enumerate((ax.set_xlim, ax.set_ylim, ax.set_zlim)):
            setter(centre[k] - span, centre[k] + span)
        ax.set_box_aspect((1, 1, 1))
        ax.view_init(elev=elev, azim=azim)
        ax.set_xlabel("X mm", fontsize=7)
        ax.set_ylabel("Y mm", fontsize=7)
        ax.set_zlabel("Z mm", fontsize=7)
        ax.tick_params(labelsize=6)
        ax.set_title(name, fontsize=10)
        # origin triad = link frame (joint axis is +Z by convention)
        L = span * 0.25
        for vec, col in (((L, 0, 0), "r"), ((0, L, 0), "g"), ((0, 0, L), "b")):
            ax.plot([0, vec[0]], [0, vec[1]], [0, vec[2]], color=col, lw=2)
    size = hi - lo
    fig.suptitle(f"{title}\nbbox {size[0]:.1f} × {size[1]:.1f} × {size[2]:.1f} mm   "
                 f"(triad at link origin: X red, Y green, Z blue)", fontsize=11)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    plt.close(fig)
    return out
