# UE 5.9 原生 AnimGen 训练配置

在内容浏览器中打开 `/Game/AnimGenLab/Native`。这里有一份动作数据库和两份训练配置。它们用于在 Unreal Editor 中复现实验性 AnimGen 插件的训练流程。脚本不启动训练，这两个网络资产不含已训练的原生模型权重。另行训练的原生模型位于 [Pilot](PilotCPU/README.md)。课程实验的轨迹模型及权重独立保存在 [TrajectoryLab](../TrajectoryLab/)。

| 资产 | 用途 | 关键设置 |
| --- | --- | --- |
| `ADB_UEFN_Locomotion` | 提供动作片段和骨架 | UEFN Mannequin，30 帧/秒，无镜像扩增 |
| `AE_UEFN_Locomotion` | 训练姿态自编码器 | 读取上述数据库，使用全部片段 |
| `AGC_UEFN_Trajectory` | 训练轨迹跟随控制器 | 使用同一数据库及自编码器。Trajectory Follow 向前看 1 秒，取 4 个样本 |

## 数据选择

脚本从项目内 `/Game/Characters/UEFN_Mannequin` 读取动作。25 段动作中，1 段为站立待机。走和跑各有 8 段方向循环（F、FL、FR、LL、RR、B、BL、BR），另外各有 4 段正向起步和停止，区分左右脚。数据库按片段独立采样。控制器会裁去每段末尾缺少未来轨迹的 1 秒，再提取连续的 9 帧窗口。

用 UE 5.9.0（CL 61469031）新建后重新打开验证，数据库共 93 根骨骼、2,662 个采样帧，片段时长合计 87.90 秒。每段首尾均计入帧数，因此总时长为 (2,662 − 25) / 30 秒。这些数字只描述原生训练配置的数据来源。课程中的条件扩散模型使用独立生成的平面轨迹数据，详见 [训练与评估](../TrajectoryLab/README.md)。

## 创建或复核

确保 Git LFS 已下载源动画和骨架。用 UE 5.9 打开工程，执行菜单中的 Python 脚本 `Scripts/setup_animgen.py`。也可在关闭工程后，从包含 `UE5_Animation.uproject` 的目录运行以下 macOS 命令。若本机安装位置不同，调整首行。

```bash
UE="$HOME/Desktop/Epic/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd"
"$UE" "$PWD/UE5_Animation.uproject" -run=pythonscript \
  -script="$PWD/Scripts/setup_animgen.py" -unattended -NoP4 -NullRHI -nosound \
  -DisablePlugins=AllToolsets,AnimationAssistantToolset,SlateInspectorToolset,ConversationToolset,MetaSoundToolset,MVVMToolset,EditorToolset \
  -EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities,SequencerScripting \
  '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRunPipInstallOnStartup=False' \
  -stdout -FullStdOutLogOutput
```

命令只在本次启动中跳过无关的助手工具集，以减少初始化时间。日志出现 `ANIMGEN_SETUP_OK` 表示脚本已检查骨架、动画类型、全部条目、帧数、训练输入和轨迹参数。首次创建时为 `created=3 reused=0`。再次运行应为 `created=0 reused=3`。脚本只保存新建资产。遇到同名但关键配置不相符的资产会停止，不会重置已经训练或修改的内容。

## 若继续训练原生插件

1. 先在编辑器的 Python 插件设置中允许安装项目依赖，重启编辑器并检查输出日志。上面的命令仅在复核时跳过启动安装。原生训练子进程依赖项目的 Python 环境、PyTorch、NumPy 和 smart-open。该版本训练脚本检测到 CUDA 时可以使用 GPU，在本机 Mac 上会选择 CPU。
2. 打开 `AE_UEFN_Locomotion`，检查动画预览和训练数据，启动训练。确认损失和迭代记录正常，训练完成且自编码器有效后保存资产。
3. 打开 `AGC_UEFN_Trajectory`，核对数据库、自编码器及 Trajectory Follow，启动控制器训练和蒸馏。分别检查两个阶段的日志和损失，确认控制器有效后保存。仅凭进程退出无法判断训练成功。

原生控制器以先前姿态和控制信号为条件，用流匹配学习噪声到未来第 1、2、4、8 帧姿态编码的速度场，再蒸馏到三个计算开销不同的网络。实现见本机引擎 `Engine/Plugins/Experimental/Animation/AnimGen/Content/Python/train_autoencoder.py` 和 `train_controller.py`。两个脚本由编辑器生成配置并通过共享内存提供输入。离线文本生成插件 Kimodo 不参与这条训练流程。
