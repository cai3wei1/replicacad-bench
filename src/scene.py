"""
scene.py -- build a renderable pyrender scene from ReplicaCAD.

Two coordinate facts drive the whole file:

  * ReplicaCAD poses are Y-up (glTF); the robot world is Z-up. Every instance pose
    and light is composed as R_x(+90) @ pose_Yup, and the stage mesh is rotated the
    same way. Getting this wrong produces a scene that renders but is lying down.
  * A pyrender camera looks along -z of its own frame, so a pose that looks along
    world +x has x=right, y=up, z=-forward.

Exposure is a real parameter, not a detail: the dataset's point-light intensities
are in habitat units, and multiplying them by 45 with ambient 0.30 clipped 20-30%
of pixels to white. The values below were chosen by measuring the clipped-pixel
fraction (see docs/LIMITATIONS.md).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pyrender
import trimesh
from trimesh.transformations import quaternion_matrix, rotation_matrix, translation_matrix

R_UP = rotation_matrix(math.pi / 2, [1, 0, 0])

# Chosen by measurement: 6 -> too dark, 12 -> clipped 0.3-1.6%, 25 -> clipped 21-29%.
EXPOSURE = 12.0
AMBIENT = 0.12


@dataclass
class BuiltScene:
    scene: pyrender.Scene
    cam_node: object
    camera: pyrender.PerspectiveCamera
    stage: trimesh.Scene
    bounds: np.ndarray
    floor_z: float
    n_objects: int
    n_lights: int


def camera_pose(x: float, y: float, z: float, yaw_deg: float) -> np.ndarray:
    """Pose matrix for a camera at (x, y, z) looking along yaw in the floor plane."""
    yaw = math.radians(yaw_deg)
    fwd = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    up = np.array([0.0, 0.0, 1.0])
    right = np.cross(fwd, up)
    up2 = np.cross(right, fwd)
    pose = np.eye(4)
    pose[:3, 0] = right
    pose[:3, 1] = up2
    pose[:3, 2] = -fwd
    pose[:3, 3] = [x, y, z]
    return pose


def perspective(yfov_deg: float, aspect: float) -> pyrender.PerspectiveCamera:
    return pyrender.PerspectiveCamera(yfov=np.radians(yfov_deg), aspectRatio=aspect)


def vfov_from_hfov(hfov_deg: float, width: int, height: int) -> float:
    """Vertical FOV that gives the requested horizontal FOV at this aspect."""
    hfov = math.radians(hfov_deg)
    return math.degrees(2 * math.atan(math.tan(hfov / 2) * (height / width)))


def focal_px(hfov_deg: float, width: int) -> float:
    """Pin-hole focal length in pixels for a horizontal FOV."""
    return (width / 2.0) / math.tan(math.radians(hfov_deg) / 2.0)


def build(config_path: Path, stage_path: Path, lighting_path: Path,
          assets: Path, width: int = 640, height: int = 360,
          hfov_deg: float = 95.33, eye_height: float = 0.385,
          exposure: float = EXPOSURE, ambient: float = AMBIENT,
          skip_articulated: bool = True) -> BuiltScene:
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    lighting = json.loads(Path(lighting_path).read_text(encoding="utf-8"))

    stage = trimesh.load(str(stage_path), force="scene")
    stage.apply_transform(R_UP)

    scene = pyrender.Scene(bg_color=[0.93, 0.94, 0.96, 1.0], ambient_light=[ambient] * 3)
    for node in stage.graph.nodes_geometry:
        transform, geom_name = stage.graph[node]
        scene.add(pyrender.Mesh.from_trimesh(stage.geometry[geom_name], smooth=False),
                  pose=transform)

    # object meshes, cached by template
    meshes: dict[str, trimesh.Trimesh] = {}
    for inst in cfg.get("object_instances", []):
        tpl = inst["template_name"]
        if tpl not in meshes:
            path = Path(assets) / (tpl.split("/")[-1] + ".glb")
            if not path.exists():
                continue
            try:
                meshes[tpl] = trimesh.load(str(path), force="mesh")
            except Exception:  # noqa: BLE001
                continue

    placed = 0
    for inst in cfg.get("object_instances", []):
        tpl = inst["template_name"]
        if tpl not in meshes:
            continue
        pose_yup = translation_matrix(np.array(inst["translation"], float)) @ \
            quaternion_matrix(inst["rotation"])          # rotation is [w, x, y, z]
        scene.add(pyrender.Mesh.from_trimesh(meshes[tpl], smooth=False),
                  pose=R_UP @ pose_yup)
        placed += 1

    n_lights = 0
    for spec in (lighting.get("lights") or {}).values():
        if spec.get("type") != "point":
            continue
        p = (R_UP @ np.append(np.array(spec["position"], float), 1.0))[:3]
        pose = np.eye(4)
        pose[:3, 3] = p
        scene.add(pyrender.PointLight(
            color=np.array(spec.get("color", [1, 1, 1]), float),
            intensity=float(spec.get("intensity", 1.0)) * exposure), pose=pose)
        n_lights += 1

    cam = perspective(vfov_from_hfov(hfov_deg, width, height), width / height)
    cam_node = scene.add(cam, pose=camera_pose(0.0, 0.0, eye_height, 0.0))

    bounds = np.array(stage.bounds)
    return BuiltScene(scene=scene, cam_node=cam_node, camera=cam,
                      stage=stage, bounds=bounds, floor_z=float(bounds[0][2]),
                      n_objects=placed, n_lights=n_lights)
