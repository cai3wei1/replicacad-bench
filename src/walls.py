"""
walls.py -- wall geometry, and the true angle between a camera and a wall.

This is what makes the benchmark a ground truth rather than just a picture: the
stage mesh is sliced horizontally, the resulting outline is decomposed into
straight segments, and each segment has an exact direction. A camera pose can then
be scored against real geometry instead of against a human's guess.

Angle convention (kept identical to the consuming project, so numbers are
comparable):

    psi = atan2( n x h , n . h )

    h  unit heading of the robot in the floor plane
    n  unit normal of the wall, pointing towards the robot (into the room)
    positive = counterclockwise seen from above
    psi = 0    heading along the wall normal (facing the wall head on)
    psi = +/-90  heading parallel to the wall

A single wall normal leaves a 180 degree ambiguity (facing the wall versus facing
away from it); that is inherent to a normal, and callers must carry it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
import trimesh


@dataclass(frozen=True)
class Wall:
    p0: tuple[float, float]
    p1: tuple[float, float]
    height: float = 0.0

    @property
    def length(self) -> float:
        return math.hypot(self.p1[0] - self.p0[0], self.p1[1] - self.p0[1])

    @property
    def direction(self) -> tuple[float, float]:
        d = (self.p1[0] - self.p0[0], self.p1[1] - self.p0[1])
        n = math.hypot(*d) or 1.0
        return (d[0] / n, d[1] / n)

    @property
    def angle_deg(self) -> float:
        d = self.direction
        return math.degrees(math.atan2(d[1], d[0]))

    def normal_towards(self, x: float, y: float) -> tuple[float, float]:
        """Unit normal pointing to the same side as the point (x, y)."""
        d = self.direction
        n = (-d[1], d[0])
        # side test: cross product of the wall direction and the offset
        off = (x - self.p0[0], y - self.p0[1])
        if n[0] * off[0] + n[1] * off[1] < 0:
            n = (-n[0], -n[1])
        return n

    def ray_distance(self, x: float, y: float, dx: float, dy: float) -> Optional[float]:
        """Distance from (x, y) along (dx, dy) to this segment, or None."""
        vx, vy = self.p1[0] - self.p0[0], self.p1[1] - self.p0[1]
        denom = dx * vy - dy * vx
        if abs(denom) < 1e-9:
            return None
        t = ((self.p0[0] - x) * vy - (self.p0[1] - y) * vx) / denom
        s = ((self.p0[0] - x) * dy - (self.p0[1] - y) * dx) / denom
        if t <= 0 or not (0.0 <= s <= 1.0):
            return None
        return t


def extract_walls(stage: trimesh.Scene, z: float = 0.8,
                  min_length: float = 0.5) -> list[Wall]:
    """Slice the stage at height z and return its long straight edges.

    The slice is taken above furniture but below door heads, so what remains is
    the room outline. Short segments are dropped: they are usually door reveals or
    trim, and a vanishing point is not what they describe.
    """
    # The geometries inside a Scene are stored in their own local frames; the
    # placement lives on the graph nodes. Concatenating them without applying
    # those transforms slices a cloud of meshes stacked at the origin, which
    # yields nonsense walls -- a bug that produced a bounding box 800 m across.
    parts = []
    for node in stage.graph.nodes_geometry:
        transform, geom_name = stage.graph[node]
        geom = stage.geometry[geom_name].copy()
        geom.apply_transform(transform)
        parts.append(geom)
    if not parts:
        return []
    merged = trimesh.util.concatenate(parts)
    section = merged.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if section is None:
        return []

    walls: list[Wall] = []
    for poly in section.discrete:
        pts = [(float(p[0]), float(p[1])) for p in poly]
        for a, b in zip(pts, pts[1:]):
            w = Wall(a, b)
            if w.length >= min_length:
                walls.append(w)
    return walls


def dedupe_walls(walls: Sequence[Wall], angle_tol_deg: float = 3.0,
                 dist_tol: float = 0.15) -> list[Wall]:
    """Collapse near-duplicate segments (the slice yields both faces of a wall)."""
    kept: list[Wall] = []
    for w in walls:
        dup = False
        for k in kept:
            same_angle = min(abs(w.angle_deg - k.angle_deg),
                             abs(w.angle_deg - k.angle_deg) % 180.0) < angle_tol_deg
            # distance from one wall's midpoint to the other's line
            mx = (w.p0[0] + w.p1[0]) / 2 - k.p0[0]
            my = (w.p0[1] + w.p1[1]) / 2 - k.p0[1]
            d = k.direction
            perp = abs(mx * (-d[1]) + my * d[0])
            if same_angle and perp < dist_tol:
                dup = True
                break
        if not dup:
            kept.append(w)
    return kept


def psi_for_pose(walls: Sequence[Wall], x: float, y: float, yaw_deg: float,
                 max_range: float = 12.0) -> dict:
    """The true psi for a camera at (x, y) looking at yaw_deg.

    The wall that matters is the first one the heading ray meets: that is the wall
    the robot is actually facing, and therefore the one a vanishing point would
    describe.
    """
    yaw = math.radians(yaw_deg)
    h = (math.cos(yaw), math.sin(yaw))
    best: tuple[float, Optional[Wall]] = (float("inf"), None)
    for w in walls:
        t = w.ray_distance(x, y, h[0], h[1])
        if t is not None and t < best[0]:
            best = (t, w)
    dist, wall = best
    if wall is None or dist > max_range:
        return {"psi_deg": None, "wall_distance_m": None,
                "reason": "no wall within range along the heading"}

    n = wall.normal_towards(x, y)
    cross = n[0] * h[1] - n[1] * h[0]
    dot = n[0] * h[0] + n[1] * h[1]
    psi = math.degrees(math.atan2(cross, dot))
    return {
        "psi_deg": psi,
        "wall_distance_m": round(dist, 3),
        "wall_angle_deg": round(wall.angle_deg, 2),
        "wall_length_m": round(wall.length, 2),
    }
