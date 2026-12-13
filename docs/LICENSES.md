# 数据与第三方许可

本仓库的**代码**是 MIT（见根目录 `LICENSE`）。
**数据集不随本仓库分发**，由 `bench.py fetch` 在使用者本机下载。原因如下。

---

## ReplicaCAD 的许可存在矛盾

| 来源 | 声明 |
|---|---|
| 数据集内的 `LICENSE.txt` | **CC BY-NC 4.0**（禁止商业使用），Copyright (c) Facebook, Inc. |
| 数据集 `README.md` 元数据 | `license: cc-by-4.0` |
| HuggingFace 数据集卡片 | `license: cc-by-4.0` |

同一份数据，许可证文件写"非商业"，README 与卡片写"可商业"。

**本仓库的立场：按更严格的 BY-NC 处理，不在此再分发任何数据。**

这样做的直接后果：

- 仓库里没有任何 `.glb`、纹理或数据集文件（见 `.gitignore`）
- 渲染出来的图像**也不入库**（`out/` 已被忽略），因为它们是该素材的衍生作品
- 使用者运行 `bench.py fetch` 时，是以自己的名义从 HuggingFace 取得数据，
  并自行遵守当时的许可条款

如果你打算把这个基准用于**商业用途**，请先自行与数据发布方确认许可，
或改用其它素材。本文档不对许可的法律解释负责。

---

## 引用要求

使用 ReplicaCAD 请引用其论文：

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

数据集主页：<https://aihabitat.org/datasets/replica_cad/>

---

## 依赖的库许可

| 库 | 许可 | 用途 |
|---|---|---|
| numpy | BSD-3-Clause | 数值 |
| Pillow | HPND | 图像读写 |
| trimesh | MIT | 网格加载、剖切 |
| pyrender | MIT | 离屏渲染 |
| PyOpenGL | BSD-3-Clause | GL 绑定 |

---

## 可选：烘焙光照版本

`ai-habitat/ReplicaCAD_baked_lighting`（约 525 MB）把全局光照烘焙进纹理，
有间接光和接触阴影，比交互版真实得多。本仓库当前只支持交互版。
若要用，需要把 `src/fetch.py` 里的 `BASE` 换到该数据集，并调整文件名映射。
