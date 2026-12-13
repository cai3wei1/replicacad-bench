"""
fetch.py -- download the ReplicaCAD assets this benchmark needs.

Why the data is downloaded rather than shipped: the ReplicaCAD licence is
ambiguous (see docs/LICENSES.md). Its LICENSE.txt says CC BY-NC 4.0
(non-commercial) while its README and HuggingFace card say CC BY 4.0. Treating it
as the stricter of the two means the meshes must not be redistributed, so this
repository contains code only and the data is fetched by the user, under the
licence they accept at download time.

Two details learned the hard way, both encoded below:

  * The HuggingFace mirror answers with a 302 to XetHub storage for objects that
    are stored via Xet. A client that does not follow redirects saves the redirect
    body as if it were the file -- the result is a ~1 KB HTML page starting with
    "Found. Redirecting to ...". Every download is therefore checked for the glTF
    magic bytes and rejected otherwise.
  * Downloads are sequential by default and slow (11 files in twelve minutes on
    the mirror tested). Fetching with a thread pool matters; see
    `ensure_scene(..., workers=8)`.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Iterable

BASE = "https://hf-mirror.com/datasets/ai-habitat/ReplicaCAD_dataset/resolve/main"
GLTF_MAGIC = b"glTF"
USER_AGENT = "replicacad-bench/0.1 (+https://github.com/cai3wei1/replicacad-bench)"

DEFAULT_ASSETS = Path("assets")


class FetchError(RuntimeError):
    pass


def _download(rel: str, dest: Path, timeout: int = 180) -> Path:
    """Fetch one dataset file, following redirects, and verify its type."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    url = f"{BASE}/{urllib.parse.quote(rel)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    if dest.suffix == ".glb" and not data.startswith(GLTF_MAGIC):
        head = data[:60].decode("utf-8", "replace")
        raise FetchError(
            f"{rel}: not a glb (got {len(data)} bytes starting {head!r}). "
            "This usually means a redirect was not followed."
        )
    tmp.write_bytes(data)
    tmp.replace(dest)
    return dest


def get(rel: str, assets: Path = DEFAULT_ASSETS, force: bool = False) -> Path:
    """Path to one dataset file, downloading it if needed."""
    dest = assets / Path(rel).name
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return dest
    return _download(rel, dest)


def get_many(rels: Iterable[str], assets: Path = DEFAULT_ASSETS,
             workers: int = 8) -> list[Path]:
    """Download several files concurrently. Missing files are skipped silently."""
    todo = []
    for rel in rels:
        dest = assets / Path(rel).name
        if not (dest.exists() and dest.stat().st_size > 0):
            todo.append(rel)
    done: list[Path] = []
    if not todo:
        return [assets / Path(r).name for r in rels]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_download, rel, assets / Path(rel).name): rel for rel in todo}
        for fut in as_completed(futures):
            rel = futures[fut]
            try:
                done.append(fut.result())
            except Exception as exc:  # noqa: BLE001
                print(f"  WARN {rel}: {type(exc).__name__}: {exc}")
    return [assets / Path(r).name for r in rels]


def scene_config(scene: str, assets: Path = DEFAULT_ASSETS) -> Path:
    """The scene instance file describing furniture placement."""
    return get(f"configs/scenes/{scene}.scene_instance.json", assets)


def stage_mesh(scene: str, assets: Path = DEFAULT_ASSETS) -> Path:
    """The architectural mesh. Every shipped scene uses the same stage; the
    mapping is in replicaCAD.scene_dataset_config.json, but in practice the
    frl_apartment stage backs all of the apt_* instances."""
    return get("stages/frl_apartment_stage.glb", assets)


def lighting(name: str = "frl_apartment_stage", assets: Path = DEFAULT_ASSETS) -> Path:
    return get(f"configs/lighting/{name}.lighting_config.json", assets)


def ensure_scene(scene: str = "apt_0", assets: Path = DEFAULT_ASSETS,
                 workers: int = 8, verbose: bool = True) -> dict:
    """Download everything needed to render one furnished apartment."""
    cfg_path = scene_config(scene, assets)
    stage = stage_mesh(scene, assets)
    light = lighting("frl_apartment_stage", assets)

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    templates = sorted({i["template_name"] for i in cfg.get("object_instances", [])})
    if verbose:
        print(f"  scene {scene}: {len(cfg.get('object_instances', []))} instances, "
              f"{len(templates)} distinct templates")

    rels = [t + ".glb" for t in templates]
    if verbose:
        print(f"  fetching up to {len(rels)} object meshes with {workers} workers ...")
    get_many(rels, assets, workers=workers)

    return {"config": cfg_path, "stage": stage, "lighting": light, "templates": templates}
