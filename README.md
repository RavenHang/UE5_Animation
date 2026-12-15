# UE5 AnimGen 与角色绕障轨迹生成

在 Unreal Engine 5.9 中，让同一角色沿两条生成路线绕过圆柱。模型根据圆柱位置、半径和指定方向预测路径。Sequencer 负责角色位移、朝向、步行动画和镜头。另有独立的原生 AnimGen 小规模训练实验。

## 打开工程

仓库以 [UE5_Animation 的 b978a2b 提交](https://github.com/RavenHang/UE5_Animation/tree/b978a2b1d6ba09f06fcebafe2224e25bf969591a) 为基础。Git 版请先安装 Git LFS 并拉取二进制资源。已解压的课程精简版可直接打开。

```bash
git lfs install
git clone --branch animgen-ue59 https://github.com/RavenHang/UE5_Animation.git
cd UE5_Animation
git lfs pull
git lfs fsck
```

1. 用 UE 5.9 打开 `UE5_Animation.uproject`，等待引擎完成首次初始化和着色器编译。
2. 在 `/Game/AnimGenLab/Stage` 点击 **Play**。角色先沿白色点线从左侧绕行，再回到起点沿蓝色点线从右侧绕行。两段各有 121 个位置采样，合计 242 帧，30 fps 循环播放。
3. 打开 `/Game/AnimGenLab/LS_Detour` 可逐帧查看 X、Y 和偏航角，以及独立的相机和动画轨道。演示使用引擎 MoverExamples 提供的 SKM_Manny_Simple 和 MM_Walk_InPlace。播放使用已经写入序列的关键帧，无需重新训练。

Git 版仅更改编辑器启动关卡，原来的 `/Game/Levels/DefaultLevel` 仍是游戏默认关卡。精简版只包含本实验所需资源，游戏和编辑器均默认进入 Stage。

## 三类资源

| 入口 | 用途 |
| --- | --- |
| [TrajectoryLab](TrajectoryLab/README.md) | 含 PyTorch 训练、采样、评估、测试脚本和 [route.pt](TrajectoryLab/route.pt)。条件扩散模型有 36,487 个可训练参数，学习三次 B 样条的 7 个自由系数。 |
| [Native 配置](Scripts/NativeAnimGen.md) | `Content/AnimGenLab/Native` 包含动作数据库、待训练的自编码器和轨迹跟随控制器，供重新配置。 |
| [Pilot 权重和训练记录](Scripts/PilotCPU/README.md) | `Content/AnimGenLab/Pilot` 的 AE、AGC 资产包含实际训练的原生权重。25 段动作合计 87.90 秒。自编码器训练 2,500 步，流匹配训练 4,000 步，蒸馏 1,200 步。 |

Pilot 验证了原生训练、保存与重新加载。其控制器没有驱动演示，也未参与绕障指标计算。角色关节动作自然度、足部滑移和全身碰撞仍需单独测试。

## 生成另一组路线

以下命令在项目根目录执行。轨迹推理使用独立 Python 环境，UE 只读取 JSON。依赖版本和从头训练的命令见 [TrajectoryLab 说明](TrajectoryLab/README.md)。

```bash
python -m pip install -r TrajectoryLab/requirements.txt
python TrajectoryLab/sample.py --x 365 --y -30 --radius 55 --seed 12 --output TrajectoryLab/variant.json
```

关闭当前编辑器后，可用 UE Python 命令行将新路线保存至单独的资产目录。每次选择未使用过的 `STAGE_TAG`，避免覆盖已有编辑。下例适用于 macOS，请按本机安装位置设置 `UE_EDITOR`。

```bash
export UE_EDITOR="$HOME/Desktop/Epic/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd"
STAGE_TAG=Variant01 ROUTE_JSON="$PWD/TrajectoryLab/variant.json" \
"$UE_EDITOR" "$PWD/UE5_Animation.uproject" -run=pythonscript \
 -script="$PWD/Scripts/build_stage.py" -unattended -nosound -NoP4 -NullRHI \
 -DisablePlugins=AllToolsets,AnimationAssistantToolset,SlateInspectorToolset,ConversationToolset,MetaSoundToolset,MVVMToolset,EditorToolset \
 '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRunPipInstallOnStartup=False'
```

看到 `DETOUR_BUILT` 后，打开 `/Game/AnimGenLab/Variant01/Stage`。原始演示仍保留在上一级。生成器只支持训练范围内的单个静态圆柱，会逐段检查净距和绕行方向。

## 复核和渲染

```bash
bash Scripts/check_mac.sh
bash Scripts/render_mac.sh
```

第一条命令在 UE 中核对原生配置和权重，并逐一比对原始演示的 726 个轨迹关键帧、角色、相机轨道和播放范围。成功时显示 `ANIMGEN_PROJECT_OK`。第二条命令使用 Movie Render Queue 和 `DetourRender` 预设生成 1600 × 900 PNG，再用 FFmpeg、FFprobe 编码和检查 H.264 视频。输出在 `Saved/DetourFrames`。重跑前请将旧渲染移至另一目录。macOS 脚本接受 `UE_EDITOR` 环境变量。

## 实验边界

在 1,024 个独立同分布的合成测试场景中，20 步 DDIM 输入真实几何条件时全部通过，固定位置和半径时 779 个通过。确定性几何规划也全部通过。绕障判据为角色的 35 cm 圆形轮廓在整条折线上保持正净距，并在圆柱所在横坐标处从指定侧经过。结果仅适用于当前平面几何测试。完整比较见 [metrics.json](TrajectoryLab/metrics.json)。

本项目基于 UE 5.9 的实验性插件。原生控制器采用 [Flow Matching](https://dev.epicgames.com/documentation/unreal-engine/API/Plugins/AnimGen/UAnimGenController)。独立轨迹模型采用 [DDPM](https://arxiv.org/abs/2006.11239) 的加噪方式和 [DDIM](https://arxiv.org/abs/2010.02502) 采样。
