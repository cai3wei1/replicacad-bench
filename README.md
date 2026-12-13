# replicacad-bench

给视觉几何算法用的**室内图像基准**：真实公寓扫描 + 真实家具，每一帧都带
**精确已知的相机位姿**和**精确已知的墙面夹角**。

一句话：**真值是算出来的，不是标出来的。**

> 本仓库**只含代码**，不含任何数据集文件。数据由 `bench.py fetch` 在你本机下载。
> 原因见 [docs/LICENSES.md](docs/LICENSES.md)——ReplicaCAD 的许可声明本身有矛盾，
> 因此不在此再分发。

---

## 为什么需要它

用消失点估计"机器狗与墙的夹角"这类算法时，最大的麻烦是**没有真值**：

- 图库照片没有真值，不知道焦距、不知道拍摄朝向
- 真机上量真值要卷尺、铅垂线，一次只能量几个角度
- 自己画 3D 场景又不像真的

这个基准解决的是这件事：**在真实公寓扫描里，把相机放到任意已知位姿，渲染出来，
把位姿和夹角一起给你。** 真值的误差是 0（是算出来的），可以扫 −180°…+180° 全范围。

---

## 快速开始

```bash
pip install -r requirements.txt

# 无显示器的机器必须先设这个，否则 pyrender 会尝试开窗然后失败
export PYOPENGL_PLATFORM=egl

python bench.py fetch  --scene apt_0           # 下载约 130 MB 素材
python bench.py walls  --scene apt_0           # 看看识别出哪些墙
python bench.py render --scene apt_0 --yaw-step 15 --out out
```

产物：

```
out/apt_0_x+0.95_y-1.67_yaw+000.0.jpg     ← 渲染图
out/apt_0_x+0.95_y-1.67_yaw+015.0.jpg
...
out/ground_truth.json                     ← 每帧的位姿与真值角度
```

---

## 真值格式

`ground_truth.json` 里每帧包含：

| 字段 | 含义 |
|---|---|
| `file` | 图像文件名 |
| `x`, `y`, `z` | 相机位置（米，Z 轴向上） |
| `yaw_deg` | 相机朝向（度，从 +x 逆时针） |
| **`psi_deg`** | **墙面法线与相机朝向的夹角**——消失点算法要复现的就是这个 |
| `wall_distance_m` | 朝向射线打到的墙的距离 |
| `wall_angle_deg` | 那面墙自身的走向角 |
| `mean_px`, `clipped_frac` | 图像统计，用于发现过曝帧 |

### 夹角定义

```
psi = atan2( n × h , n · h )

h  = 相机在水平面上的朝向单位向量
n  = 墙面法线，指向相机那一侧（即指向房间内侧）
逆时针为正

psi = 0°    正对墙面（沿法线）
psi = ±90°  与墙平行
```

**注意 180° 歧义**：单条法线无法区分"面朝墙"和"背对墙"。
这是几何性质，不是本工具的缺陷。单族消失点也只能确定到这一步，
所以消费方必须自己携带这个歧义（例如用一个 `ambiguous` 标志），
不能把 `psi_deg` 直接当有向角用于转向决策。

### 相机参数

| 项目 | 默认值 | 说明 |
|---|---|---|
| 水平视场 | 95.33° | Unitree Go2 相机实测值；`--hfov` 可改 |
| 眼高 | 0.385 m | Go2 站立时相机高度；`--eye-height` 可改 |
| 分辨率 | 640×360 | `--width/--height` 可改 |
| 主点 | 图像中心 | |
| 畸变 | 无 | 针孔模型 |

`ground_truth.json` 里同时给出 `focal_px`，可直接用于
`psi = atan2(u - cx, f)` 那类反解。

---

## 场景内容

- 房间：真实公寓扫描，7.26 × 13.0 m，层高 3.13 m，带扫描纹理
- 家具：113 个实例 / 80 种模型，位置与朝向来自数据集标注
- 灯光：数据集自带 7 盏点光源
- 可选布置：`apt_0` … `apt_5`（同一户型，家具摆法不同）

---

## 命令行

```
python bench.py fetch   [--scene apt_0] [--assets assets] [--workers 8]
python bench.py walls   [--scene apt_0] [--json walls.json]
python bench.py render  [--scene apt_0] [--yaw-step 15] [--out out]
                        [--width 640] [--height 360] [--hfov 95.33]
                        [--eye-height 0.385] [--x X] [--y Y]
                        [--exposure 12] [--ambient 0.12] [--format JPEG|PNG]
python bench.py all     ...   # fetch + walls + render
```

指定位置（默认取房间中心）：

```bash
python bench.py render --x -1.68 --y 0.34 --yaw-step 10
```

---

## 作为库使用

```python
import sys; sys.path.insert(0, ".")
from src import fetch, scene, walls, render

info = fetch.ensure_scene("apt_0")
built = scene.build(info["config"], info["stage"], info["lighting"], "assets")
ws = walls.dedupe_walls(walls.extract_walls(built.stage))

print(walls.psi_for_pose(ws, x=0.0, y=0.0, yaw_deg=30))
# {'psi_deg': 12.7, 'wall_distance_m': 2.41, ...}

doc = render.render_sweep(built, "out", [{"x": 0, "y": 0, "yaw_deg": 0}],
                          wall_list=ws)
```

---

## 已知局限

没有阴影、贴近物体会被裁切、少数家具浮空、曝光是实测选出来的、
只支持一个户型的六个布置。逐条说明与实测数据见
[docs/LIMITATIONS.md](docs/LIMITATIONS.md)。

---

## 许可与引用

- **本仓库代码**：MIT，见 [LICENSE](LICENSE)
- **数据集**：不随仓库分发，由使用者自行下载；请阅读
  [docs/LICENSES.md](docs/LICENSES.md)，其中记录了 ReplicaCAD 许可声明之间的矛盾
  以及本仓库采取的处理方式

使用 ReplicaCAD 请引用：

```bibtex
@inproceedings{szot2021habitat,
  title     = {Habitat 2.0: Training Home Assistants to Rearrange their Habitat},
  author    = {Andrew Szot and Alex Clegg and Eric Undersander and Erik Wijmans and
               Yili Zhao and John Turner and Noah Maestre and Mustafa Mukadam and
               Devendra Chaplot and Oleksandr Maksymets and Aaron Gokaslan and
               Vladimir Vondrus and Sameer Dharur and Franziska Meier and
               Wojciech Galuba and Angel Chang and Zsolt Kira and Vladlen Koltun and
               Jitendra Malik and Manolis Savva and Dhruv Batra},
  booktitle = {Advances in Neural Information Processing Systems (NeurIPS)},
  year      = {2021}
}
```

---

## English

### What this is

An **indoor image benchmark for visual geometry algorithms**: real apartment scans
with real furniture, where every frame comes with an **exactly known camera pose**
and an **exactly known angle to the nearest wall**.

In one line: **the ground truth is computed, not measured with a protractor.**

This repository contains **code only**; no dataset files are redistributed.
`bench.py fetch` downloads them on your machine. See
[docs/LICENSES.md](docs/LICENSES.md) — ReplicaCAD's own licence is self-contradictory,
which is why nothing is shipped here.

### Why it exists

Estimating the angle between a robot and a wall from vanishing points is hard to
evaluate because ground truth is hard to obtain: stock photos have no true pose or
focal length, measuring a real robot needs a tape measure and a plumb line, and
hand-built 3D scenes do not look real.

This benchmark puts a camera at any known pose inside a scanned apartment, renders
the frame, and gives you the pose and the angle alongside it. The ground truth has
zero error — it is computed from geometry — and you can sweep the full −180°…+180°
range.

### Quick start

```bash
pip install -r requirements.txt
export PYOPENGL_PLATFORM=egl        # required on a headless machine
python bench.py fetch  --scene apt_0
python bench.py render --scene apt_0 --yaw-step 15 --out out
```

### Output

One image per pose plus `out/ground_truth.json`, which records for each frame:
position `x, y, z`, heading `yaw_deg`, **`psi_deg`** (the angle a vanishing-point
estimator should reproduce), the distance to the wall hit, that wall's own
orientation, and image statistics.

### Angle convention

```
psi = atan2( n × h , n · h )
```

`h` is the camera heading in the floor plane, `n` the wall normal pointing towards
the camera, positive counterclockwise seen from above. `psi = 0°` means facing the
wall head on; `psi = ±90°` means parallel to it.

A single wall normal is only determined up to **180°** — facing the wall versus
facing away from it. That is a property of geometry, not a defect of this tool, and
consumers must carry the ambiguity themselves rather than treating `psi_deg` as a
signed steering angle.

### Camera defaults

95.33° horizontal FOV, 0.385 m eye height, 640×360, pinhole, no distortion,
principal point at the image centre. All configurable; `focal_px` is written into
the ground truth file.

### Scene contents

A scanned apartment, 7.26 × 13.0 m, 3.13 m ceiling, with scanned textures;
113 furniture instances across 80 templates placed from the dataset annotations;
7 point lights from the dataset's lighting configuration. Six furnished variants
(`apt_0` … `apt_5`) share the same architecture.

### Known limitations

No shadows (pyrender has no shadow mapping or global illumination), near-plane
clipping when the camera is very close to an object, a few floating objects, an
exposure chosen by measurement rather than calibration, and one apartment layout.
Details and measured numbers: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

### Licence

Code: MIT ([LICENSE](LICENSE)). Dataset: downloaded by the user, not redistributed;
see [docs/LICENSES.md](docs/LICENSES.md). Please cite Habitat 2.0 / ReplicaCAD if you
use this.
