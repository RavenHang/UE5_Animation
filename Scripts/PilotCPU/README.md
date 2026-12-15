# UE 5.9 原生 AnimGen 小规模训练（独立实验）

课程展示用的是 [TrajectoryLab 的条件扩散轨迹模型](../../TrajectoryLab/README.md) 和既有步态。本实验单独验证原生 AnimGen 能否在小样本上完成训练、蒸馏、保存和重新加载。课程演示没有使用这套控制器。实验中未留出测试集，尚未评价动作质量或控制泛化能力。

在 UE 5.9.0（CL 61469031）中打开 `/Game/AnimGenLab/Pilot`。训练脚本复制了 [Native 的三个配置资产](../NativeAnimGen.md)，将所有训练引用指向副本。原配置仍可独立使用。

| 资产 | 训练内容 |
| --- | --- |
| `ADB_UEFN_Locomotion_Pilot` | 25 个 UEFN Mannequin 动作，93 根骨骼，30 fps 下共 2,662 帧 |
| `AE_UEFN_Locomotion_Pilot` | 对 708 维姿态向量进行编码和重建，潜变量 32 维，隐藏层宽度 128，训练 2,500 步 |
| `AGC_UEFN_Trajectory_Pilot` | 24 维轨迹控制。每段裁去最后 1 秒后共 1,912 帧。条件流匹配训练 4,000 步，再以 4 步欧拉积分生成教师目标，联合蒸馏 1,200 步 |

自编码器与控制器的权重保存在各自的 `.uasset` 中。运行时控制器使用蒸馏后的 LOD0、LOD1、LOD2 网络，隐藏层宽度分别为 128、96、64。训练时使用 CPU、批量 32、随机种子 1234、预热 100 步、初始设定学习率 0.001。

[training.json](training.json) 记录了优化器实际更新次数和 UE 轮询到的训练损失。每对数据依次为迭代编号和插件返回的移动平均损失。采样由编辑器帧率决定，最后一次采样可能早于训练完成。两个模型均通过单独启动的 UE 进程重新加载和原生有效性检查。

## 复核与重训

在含有 `UE5_Animation.uproject` 的目录下运行以下命令。可通过 `UE_EDITOR` 指定 UE 5.9 的 `UnrealEditor-Cmd` 路径。已存在完整资产时，脚本只读取并验证。看到 `PILOT_REOPENED` 即为通过。

```bash
bash Scripts/train_pilot_mac.sh
```

如需完整重训，使用独立目录 `/Game/AnimGenLab/PilotReplica`。首次运行前，请确认项目的 `Intermediate/PipInstall/bin/python3` 可用。实测 Python 3.13、PyTorch 2.11.0、NumPy 2.3.5 和 smart-open 7.3.0。可以复用已有的同架构 Python 3.13 包路径。以下命令假定外部 `python3.13` 环境已装好这些依赖。

```bash
export ANIMGEN_PILOT_LIBS="$(python3.13 -c 'import os, site; print(os.pathsep.join([site.getusersitepackages(), *site.getsitepackages()]))')"
PYTHONPATH="$ANIMGEN_PILOT_LIBS" Intermediate/PipInstall/bin/python3 -c 'import torch, numpy, smart_open'
ANIMGEN_PILOT_REPLICA=1 bash Scripts/train_pilot_mac.sh
```

日志中 `PILOT_SAVED` 后是本次记录所在的 `Intermediate/AnimGen/pilot-*` 目录。再次执行同一命令可复核副本。若同名文件仅有一部分，脚本会停止以避免覆盖。

本项目只在原生训练子进程中加载 [sitecustomize.py](sitecustomize.py)。它把包含中文路径的 UTF-16 配置另存成 UTF-8 临时副本，处理 Mac 上 CPU 的锁页内存兼容问题，并用 PyTorch 步后钩子统计更新。训练逻辑来自引擎自带的 `AnimGen/Content/Python`，无需修改引擎文件。
