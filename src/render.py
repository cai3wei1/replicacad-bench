"""
render.py -- render a sweep of known poses and write the ground truth beside them.

The output is deliberately boring: one image per pose, plus one JSON file holding
everything needed to score an estimator without touching any simulator.

Ground truth per frame:
    x, y, z          camera position in the room frame (metres, Z up)
    yaw_deg          camera heading in the floor plane (degrees, CCW from +x)
    psi_deg          true angle between the wall normal and the heading, per the
                     convention in walls.py; None when no wall is within range
    wall_distance_m  distance to the wall the heading ray hits

`psi_deg` is the quantity a vanishing-point estimator should reproduce. `yaw_deg`
is supplied too, because an estimator working from two orthogonal line families
recovers the wall direction rather than the wall normal, and converting between
them needs the wall's own orientation, which is also recorded.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable, Optional, Sequence

import numpy as np
import pyrender
from PIL import Image

from . import walls as walls_mod
from .scene import BuiltScene, camera_pose


def render_sweep(built: BuiltScene, out_dir: Path,
                 poses: Iterable[dict],
                 width: int = 640, height: int = 360,
                 hfov_deg: float = 95.33,
                 image_format: str = "JPEG", quality: int = 92,
                 wall_list: Optional[Sequence[walls_mod.Wall]] = None,
                 scene_name: str = "apt_0") -> dict:
    """Render each pose and return the ground-truth document."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if wall_list is None:
        wall_list = walls_mod.dedupe_walls(walls_mod.extract_walls(built.stage))

    renderer = pyrender.OffscreenRenderer(width, height)
    frames: list[dict] = []
    suffix = ".jpg" if image_format.upper() == "JPEG" else ".png"
    try:
        for pose in poses:
            x, y = float(pose["x"]), float(pose["y"])
            yaw = float(pose["yaw_deg"])
            z = float(pose.get("z", built.floor_z + 0.385))
            built.scene.set_pose(built.cam_node, pose=camera_pose(x, y, z, yaw))
            colour, _depth = renderer.render(built.scene)

            name = f"{scene_name}_x{x:+.2f}_y{y:+.2f}_yaw{yaw:+06.1f}{suffix}"
            path = out_dir / name
            img = Image.fromarray(colour)
            if suffix == ".jpg":
                img.save(path, format="JPEG", quality=quality)
            else:
                img.save(path, format="PNG")

            truth = walls_mod.psi_for_pose(wall_list, x, y, yaw)
            # A single line family can only recover the wall normal up to 180 deg,
            # so an estimator folds its answer into [-90, 90]. Scoring a folded
            # estimate against an unfolded ground truth would silently count a
            # 180 deg difference as an error, so both forms are recorded.
            psi = truth.get("psi_deg")
            folded = None
            if psi is not None:
                # Folding is modulo 180, not 360: a normal and its opposite describe
                # the same wall, so 135 deg folds to -45, not to -225.
                folded = psi - 180.0 if psi > 90.0 else (psi + 180.0 if psi < -90.0 else psi)
            frames.append({
                "file": name,
                "x": round(x, 4), "y": round(y, 4), "z": round(z, 4),
                "yaw_deg": yaw,
                **truth,
                "psi_folded_deg": None if folded is None else round(folded, 4),
                "mean_px": round(float(colour.mean()), 2),
                "clipped_frac": round(float((colour >= 250).mean()), 4),
            })
    finally:
        renderer.delete()

    doc = {
        "generator": "replicacad-bench",
        "version": "0.1.0",
        "scene": scene_name,
        "image": {"width": width, "height": height, "format": suffix[1:]},
        "camera": {
            "model": "pinhole",
            "hfov_deg": hfov_deg,
            "vfov_deg": round(2 * math.degrees(
                math.atan(math.tan(math.radians(hfov_deg) / 2) * height / width)), 4),
            "focal_px": round((width / 2.0) / math.tan(math.radians(hfov_deg) / 2), 3),
            "eye_height_m": 0.385,
            "principal_point": [width / 2.0, height / 2.0],
        },
        "angle_convention": {
            "psi": "atan2(n x h, n . h)",
            "n": "wall normal pointing towards the camera",
            "h": "camera heading in the floor plane",
            "positive": "counterclockwise seen from above",
            "psi_0": "heading along the wall normal (facing the wall)",
            "psi_90": "heading parallel to the wall",
            "ambiguity": "a single wall normal is only determined up to 180 degrees",
            "folding": "psi_folded_deg wraps psi into [-90, 90]; compare an estimator "
                       "that can only see one line family against that field, not psi_deg",
        },
        "walls": [
            {"p0": [round(w.p0[0], 3), round(w.p0[1], 3)],
             "p1": [round(w.p1[0], 3), round(w.p1[1], 3)],
             "length_m": round(w.length, 3),
             "angle_deg": round(w.angle_deg, 2)}
            for w in wall_list
        ],
        "frames": frames,
    }
    (out_dir / "ground_truth.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return doc


def suggest_poses(built: BuiltScene, n: int = 5, radius: float = 1.2,
                  yaw_step: float = 15.0) -> list[dict]:
    """Poses spread around the room centre, for a quick sanity sweep."""
    lo, hi = built.bounds[0], built.bounds[1]
    cx, cy = float((lo[0] + hi[0]) / 2), float((lo[1] + hi[1]) / 2)
    poses = []
    for i in range(n):
        ang = 2 * math.pi * i / max(1, n)
        for k in range(int(360 / yaw_step)):
            poses.append({
                "x": cx + radius * math.cos(ang),
                "y": cy + radius * math.sin(ang),
                "yaw_deg": -180.0 + k * yaw_step,
            })
    return poses
