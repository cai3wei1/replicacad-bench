#!/usr/bin/env python3
"""
bench.py -- command line entry point.

    python bench.py fetch  --scene apt_0
    python bench.py walls  --scene apt_0
    python bench.py render --scene apt_0 --yaw-step 15 --out out
    python bench.py all    --scene apt_0 --yaw-step 15

Rendering needs an OpenGL context. On a headless Linux box set

    PYOPENGL_PLATFORM=egl

before running. Without it pyrender tries to open a window and fails.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src import fetch, render, scene as scene_mod, walls  # noqa: E402


def cmd_fetch(args) -> int:
    print(f"fetching assets for {args.scene} into {args.assets}/")
    info = fetch.ensure_scene(args.scene, Path(args.assets), workers=args.workers)
    print(f"  config   : {info['config']}")
    print(f"  stage    : {info['stage']}")
    print(f"  lighting : {info['lighting']}")
    return 0


def cmd_walls(args) -> int:
    info = fetch.ensure_scene(args.scene, Path(args.assets), verbose=False)
    built = scene_mod.build(info["config"], info["stage"], info["lighting"],
                            Path(args.assets), width=args.width, height=args.height,
                            hfov_deg=args.hfov, eye_height=args.eye_height)
    ws = walls.extract_walls(built.stage)
    deduped = walls.dedupe_walls(ws)
    print(f"objects placed: {built.n_objects}   lights: {built.n_lights}")
    print(f"stage bounds  : {built.bounds[0].round(2)} .. {built.bounds[1].round(2)}")
    print(f"wall segments : {len(ws)} raw, {len(deduped)} after dedupe")
    for w in sorted(deduped, key=lambda w: -w.length)[:12]:
        print(f"  len={w.length:5.2f} m  angle={w.angle_deg:+7.2f} deg  "
              f"p0=({w.p0[0]:+.2f},{w.p0[1]:+.2f}) p1=({w.p1[0]:+.2f},{w.p1[1]:+.2f})")
    if args.json:
        payload = [{"p0": w.p0, "p1": w.p1, "length_m": round(w.length, 3),
                    "angle_deg": round(w.angle_deg, 2)} for w in deduped]
        Path(args.json).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"written {args.json}")
    return 0


def cmd_render(args) -> int:
    info = fetch.ensure_scene(args.scene, Path(args.assets), verbose=False)
    built = scene_mod.build(info["config"], info["stage"], info["lighting"],
                            Path(args.assets), width=args.width, height=args.height,
                            hfov_deg=args.hfov, eye_height=args.eye_height,
                            exposure=args.exposure, ambient=args.ambient)
    wall_list = walls.dedupe_walls(walls.extract_walls(built.stage))
    print(f"objects {built.n_objects}  lights {built.n_lights}  walls {len(wall_list)}")

    if args.x is not None and args.y is not None:
        centres = [(args.x, args.y)]
    else:
        lo, hi = built.bounds[0], built.bounds[1]
        centres = [((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)]

    yaws = []
    k = 0
    while args.yaw_step > 0 and -180.0 + k * args.yaw_step < 180.0:
        yaws.append(-180.0 + k * args.yaw_step)
        k += 1
    if not yaws:
        yaws = [0.0]

    poses = [{"x": x, "y": y, "yaw_deg": yaw} for x, y in centres for yaw in yaws]
    print(f"rendering {len(poses)} frames at {args.width}x{args.height} ...")
    doc = render.render_sweep(built, Path(args.out), poses,
                              width=args.width, height=args.height,
                              hfov_deg=args.hfov, image_format=args.format,
                              quality=args.quality, wall_list=wall_list,
                              scene_name=args.scene)
    n_valid = sum(1 for f in doc["frames"] if f.get("psi_deg") is not None)
    print(f"frames: {len(doc['frames'])}, with a wall in view: {n_valid}")
    print(f"written {Path(args.out) / 'ground_truth.json'}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["fetch", "walls", "render", "all"])
    ap.add_argument("--scene", default="apt_0")
    ap.add_argument("--assets", default="assets")
    ap.add_argument("--out", default="out")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=360)
    ap.add_argument("--hfov", type=float, default=95.33,
                    help="horizontal field of view in degrees (default: the Go2 camera)")
    ap.add_argument("--eye-height", type=float, default=0.385)
    ap.add_argument("--yaw-step", type=float, default=15.0,
                    help="degrees between frames; 0 renders a single frame at 0")
    ap.add_argument("--x", type=float, default=None)
    ap.add_argument("--y", type=float, default=None)
    ap.add_argument("--format", default="JPEG", choices=["JPEG", "PNG"])
    ap.add_argument("--quality", type=int, default=92)
    ap.add_argument("--exposure", type=float, default=scene_mod.EXPOSURE)
    ap.add_argument("--ambient", type=float, default=scene_mod.AMBIENT)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)

    if args.command in ("render", "all") and not os.environ.get("PYOPENGL_PLATFORM"):
        print("note: PYOPENGL_PLATFORM is unset; set it to 'egl' on a headless box",
              file=sys.stderr)

    if args.command == "fetch":
        return cmd_fetch(args)
    if args.command == "walls":
        return cmd_walls(args)
    if args.command == "render":
        return cmd_render(args)
    rc = cmd_fetch(args)
    if rc == 0:
        rc = cmd_walls(args)
    if rc == 0:
        rc = cmd_render(args)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
