# node-houdini

Houdini 22 的实验性布料工具。

**旧版迁移**　原 AI Cloth 文件名和菜单名已停用。新工程按 Tab 搜索 `node-houdini`。旧工程若直接引用旧库路径，请先在副本中重新指定对应的同版本库。不要同时加载新旧同版本库。节点类型 `aic::`、`aic_pkg::` 和 `AI_CLOTH_*` 环境变量保持不变。

**新工程**　优先选用 [Materials M2](hda/node-houdini_Materials_M2.hda)、[Review M3](hda/node-houdini_Review_M3.hda) 和 [Deform 0.2](hda/node-houdini_Deform_0_2.hda)。下文旧版 Solver 0.2–0.6、Garments M1、Deform 0.1、Inspect 0.1 与 Contact Repair 0.1 仅用于旧工程兼容和复现实例，新工程无需安装。

## 功能与版本

各 SOP 均可独立使用，无需运行 MCP 服务。

- **NeDO GPU Examples 0.1** 调用 [NeDO 官方示例](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933/examples/configs)，在 Houdini 中回放缓存、对照两次求解并定位日志中的峰值。
- **Prepare 0.1** 依次清理衣片、重新划分三角网格，保留原始服装供变形传递使用。
- **Fit VOP 0.1** 通过原生 SOP 和 Attribute VOP 调整衣服的首帧位置。可单独分发，使用时无需外部 Python、GPU 环境或 NeDO 权重。
- **Collider 0.1** 用两组局部偏移为布料留出初始空间，再逐渐恢复到输入的动画表面。
- **Deform 0.1** 用原生 Point Deform 将代理的运动传回原始服装，可按代理平均边长设置捕获半径。
- **Repair 1.1.2** 对已有布料动画进行 CPU 局部修复，使用 [NeDO](https://github.com/zhojyu/nedo) 的预训练优化器，保留遮罩外的点位置。
- **Constraints、Pack、Unpack 0.1** 支持逐件绘制与编辑约束，用原生 Merge 组装。配合 **Solver 0.6** 和 **Contact Repair 0.4** 联合烘焙。各件共用 Solver 的一组物理材质。
- **Constraints、Pack、Unpack 0.2 与 Solver 0.7** 支持逐件设置面密度和弯曲刚度。所有衣物共用同一次接触求解。
- **Solver 0.5** 用自有模型驱动 NeDO GPU，支持多件衣服联合解算、层属性和面组、单件复制叠层、固定点、缝合线、人体附着与可变形碰撞体。保留旧版本供已有工程使用。
- **Inspect 0.1** 独立扫描布料与碰撞体的相交、穿入深度和布料自交，可跳转到问题采样。
- **Contact Repair 0.5 和 Inspect 0.2** 支持指定衣物返修、回退上一版、对回传或手工修形结果重新检测，核验采样覆盖并导出诊断记录。
- **Contact Repair 0.7** 保留 0.6 的回传修形，增加层内局部调整、独立衣片分离、修正位移的时间平滑及残留分类。
- **Contact Repair 0.8** 可单独构建，在已有返修结果上收缩层内相交线，并可参考首个采样分开紧贴的表面。
- **Contact Repair 0.1** 对已解算的布料做局部几何修复，分别标记人体接触、衣层交叉和衣片内部自交，保护固定点与人体附着点。该节点单独构建。

## 直接使用预构建 HDA

在 Houdini 22 的 **Install Asset Library** 中按需加载 [hda 目录](hda/) 下的库。下文构建命令使用的 `build/` 是本地输出目录，已有同名 HDA 时可以跳过相应构建步骤。

- 多层解算选 [Materials M2](hda/node-houdini_Materials_M2.hda)，含 Solver 0.7。原衣回传可用 [Deform 0.2](hda/node-houdini_Deform_0_2.hda)，检查和返修可用 [Review M3](hda/node-houdini_Review_M3.hda)。
- 外部解算需要另配 NeDO、权重及 Python 环境。将 `AI_CLOTH_ROOT` 指向仓库根目录，`AI_CLOTH_GPU_PYTHON` 指向 GPU 环境的 Python。旧版 CPU Repair 使用 `AI_CLOTH_PYTHON`。
- [安装版库](hda/package/node-houdini.hda) 含 Solver 0.8，依赖完整安装包的脚本和清单。可按下文构建安装包，已有预构建库时直接运行 `hython scripts/build_distribution.py build/release/node-houdini_0.4.1 --assets hda`。构建器会重新组装安装版库。

## Houdini 22 安装包

在 Windows 上把完整 ZIP 解压到独立目录。打开 Houdini 22 的命令行工具，进入含 `manifest.json` 的目录。示例在本机生成，使用未占用的 HIP 名称。安装命令只写当前用户 Houdini 的 packages 目录。若使用自定义偏好目录，每次执行管理命令都要传入相同的 `--packages 目录`。

### 只看缓存

```powershell
hython scripts/manage_package.py verify
hython scripts/manage_package.py install --viewer
hython scripts/create_cloth_examples.py two.hip
hython scripts/create_cloth_examples.py four.hip --case four
```

每条 hython 命令使用新进程。重启 Houdini 后进入几何网络，按 Tab 搜索 node-houdini，选择 Solver 0.8 和带 [Package] 的节点。安装版复用的节点使用独立的 `aic_pkg` 命名空间，以免覆盖旧 HIP 内嵌定义。缓存可直接拖动播放。不需要 GPU、MCP 或开发目录。此模式下点击 Solver 0.8 的检查运行环境会提示配置方法。保留解压目录，示例使用已安装的 HDA。已有的内嵌旧版场景请另存副本后再迁移。

### 配置计算环境

另行准备 NVIDIA GPU、驱动、Python 3.12 环境和 [NeDO 固定版本](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933)。上游需含 checkpoints/2026-12-05.pt。安装包不带第三方仓库、权重、解释器、驱动或依赖。先核对 THIRD_PARTY_NOTICES.md。manifest.json 列出实测版本和文件摘要。

以下是本机验证的外部环境组合。在独立的 Python 3.12 虚拟环境中安装，按显卡和驱动选择兼容版本。勿安装到 Houdini 自带 Python。顶层 requirements.txt 仅用于另配旧版 CPU Repair，可用 `--cpu-python` 指定。

```powershell
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu126
python -m pip install triton-windows==3.2.0.post21 warp-lang==1.20.1 libigl==2.6.3 numpy==2.3.5 scipy==1.18.1 trimesh==5.2.5 PyYAML==6.0.5
```

在解压目录中运行。用本机实际路径替换下列三个示意参数。路径含空格时保留引号。首次安装也可直接配置计算环境。

Windows 上建议给 `--cache` 指定完整路径只含 ASCII 字符的可写目录。Warp 1.20.1 在本机无法写入含中文的 CUDA 编译缓存。解压目录和 HIP 路径可以含中文，编译缓存可单独指定。若遇到此类错误，重新运行下面的安装命令，改用英文缓存路径，短测成功后再重启 Houdini。

```powershell
hython scripts/manage_package.py install --replace --gpu-python "外部环境的 python.exe" --nedo "NeDO 根目录" --cache "可写缓存目录" --smoke
hython scripts/manage_package.py check --smoke
hython scripts/create_cloth_examples.py two_live.hip --gpu
hython scripts/create_cloth_examples.py four_live.hip --case four --gpu
```

检查覆盖脚本及上游文件、权重、CUDA、PyTorch、Warp、Triton、libigl 的 CGAL 接口与缓存写入。加 `--smoke` 运行 4 步真实接触测试。仅查看模式的 check 会报告缺少计算环境。若切换机器后提示旧缓存失效，用 `--gpu` 重烘焙或 `--template` 生成空缓存接线。Solver 0.8 使用安装包指定的脚本，并将外部进程的作业和编译缓存放在配置目录。

### 双衣物练习与四件参考

1. 进入双衣物场景的 `/obj/JOINT_CLOTH`。切换 SWAP_OUTER 更换外衣，保留旁路的 MANUAL_EDIT 供手工编辑。直算时把原网格接 Constraints。手工代理时先分支保留原网格，解算代理需稳定点号，回传用 Deform 或原生 Point Deform。换拓扑后重查本地点号、缝线端点和遮罩。
2. PIN_PAINT 的 hold 可换成 Attribute Paint 的浮点权重，OUTER_CONSTRAINTS 通过阈值选固定点。ATTACH_PAINT 的 anchor 选择内衣人体附着点。两件各自 Pack，经 Merge、Unpack 接入 SOLVE。点击 CHECK_AND_REPAIR 的烘焙修复，再到 FINAL_REVIEW 扫描范围并核验。双衣物检查 1–9 整帧。
3. 四件场景进入 `/obj/MATERIALS`。裤子、衬衫、外套和围巾各自设置 FABRIC 参数。PREVIEW_PIECE 选单件，切回 0 联合解算。REPAIR 仅允许移动外套。FINAL_EDIT 可手工修形。FINAL_REVIEW 检查 1–12 帧的 45 个时刻。代理回传后应另接 Inspect 检查实际成片。任何缺失或残留都需要复查，有限采样不能保证连续无穿插。
4. 在最终核验通过后可写 BGEO 序列并回读。使用新的输出目录。在下列命令中去掉 `--write` 可在另一进程复核。扣件需解包为多边形，用 `--fastener-group 组名` 替换 `--no-fasteners`。

```powershell
hython scripts/verify_delivery.py two_live.hip /obj/JOINT_CLOTH/FINAL_REVIEW samples --no-fasteners --write
```

### 层内返修

0.4.1 安装包保留 Contact Repair 0.5 和 0.6。双衣物示例使用 0.5，四件示例的 REPAIR 使用 0.7，限定外套，启用 1 毫米层内调整和平滑修正位移。需要处理回传结果时，从 Point Deform 之后另接 0.7，重新指定原网格上的衣物和保护区。仅在内外关系明确时启用分层与回传半径，并关闭旧的松弛自交褶皱。

在残留相交视图中，黄色表示相交双方均被锁定。面组 `contact_initial` 表示首个输入采样已有的相交对，`contact_later` 表示首个采样未见的相交对。组 `contact_locked` 可能与两者重叠。插值时刻计数为 -1。检查成片时将 Inspect 0.2 接在最终输出之后，重新扫描实际使用的时刻。

### 独立验收

在目标工作站上使用新的输出目录。以下命令在独立的偏好目录中演练安装、仅查看、故障、换路径、重启、换模、真实 GPU 烘焙、导出回读、回退和卸载。结果在输出目录的 acceptance.json，日志只供本机排障，可能含本机路径。不会切换艺术家现有的安装配置。

```powershell
hython scripts/accept_package.py acceptance --gpu-python "外部环境的 python.exe" --nedo "NeDO 根目录" --cache "可写的英文缓存路径"
```

### 迁移、回退与卸载

移动目录时先保留旧目录，在新目录再次执行 install --replace 并提供完整配置，检查通过后重启。使用 `hython scripts/manage_package.py rollback` 恢复上次配置。卸载用 `hython scripts/manage_package.py uninstall`，重启后生效。卸载保留禁用配置、用户工程、外部依赖及缓存，刚卸载后可用 rollback 恢复。安装器不会接管同名的非本工具配置。

从 0.4.0 升级时，保留两份独立解压目录。用 0.4.1 的管理脚本执行升级和回退。回退前另存使用 0.6 或 0.7 的场景，旧包没有这两种定义。

## 从源码生成本地安装包

开发环境需有上文的 GPU 依赖、`AI_CLOTH_GPU_PYTHON` 和指定版本的 NeDO。通过 `AI_CLOTH_NEDO` 指向上游，或放在项目的 third_party/nedo。请使用尚未占用的构建目录。安装包构建会真实执行短接触测试、双衣物和四件衣物 GPU 烘焙、修复和复查。仅在全部成功后生成目录与同名 ZIP。

```powershell
hython scripts/build_bilingual.py --aligned build/package_sources/node-houdini_Bilingual_0_3.hda
hython scripts/build_fit.py build/package_sources/node-houdini_Fit_VOP.hda
hython scripts/build_garments.py build/package_sources/node-houdini_Garments_M1.hda
hython scripts/build_garments.py --materials build/package_sources/node-houdini_Materials_M2.hda
hython scripts/build_review.py build/package_sources/node-houdini_Review_M3.hda
hython scripts/build_review.py --transfer build/package_sources/node-houdini_Transfer_0_6.hda
hython scripts/build_review.py --folds build/package_sources/node-houdini_Folds_0_7.hda
hython scripts/build_distribution.py build/release/node-houdini_0.4.1 --assets build/package_sources
```

本地包只选用材质、衣物、返修、准备及回传节点所需定义。Solver 0.8 从当前源码单独构建。公开仓库仅收录经过审核的 HDA。请勿提交本地 HIP、安装包、机器配置、外部依赖或测试日志。

## 简体中文与 English

双语套件包含 7 个 SOP，Contact Repair 另有独立的双语 HDA。每个节点顶部的 **语言 / Language** 菜单可在简体中文与 English 之间切换，默认简体中文，选择随 HIP 保存。参数、按钮、选项卡、菜单和悬停提示随之切换，接线口同时标注中英文。参数内部名称、案例标识、文件路径和缓存字段保持原样。NeDO 案例的检查报告支持双语，底层诊断、其他节点的部分状态消息及上游日志仍使用英文。

在可调用 Houdini 22 的 hython 的环境中，从项目根目录运行以下命令。

```powershell
hython scripts/build_bilingual.py
hython tests/check_bilingual.py
hython scripts/build_example_hip.py --bilingual
```

- 直接打开 `build/node-houdini_NeDO_GPU_Bilingual.hip`，进入 `/obj/NEDO_GPU/NEDO_EXAMPLES` 切换语言。工程内嵌双语案例节点，继续读取 `NeDO_Official` 和 `NeDO_GPU_Repeat`。缓存和 GPU 环境的准备方法见下文。
- 在其他工程中用 Install Asset Library 加载 `build/node-houdini_Bilingual.hda`，按 Tab 搜索 `node-houdini`，选择名称带中文的节点。双语类型在原类型名后加 `_bilingual`，不会替换原有英文节点。
- 在 Python 中设置语言后要触发菜单回调。例如 `node.parm("language").set(1)` 后调用 `node.parm("language").pressButton()`。0 为简体中文，1 为 English。

## 接入原生 Vellum

Prepare、Collider 和 Deform 仅需要 Houdini 22。用独立的 hython 在项目根目录运行以下命令。构建器会保留已有文件，重新构建时可把新 HDA 路径作为最后一个参数传给构建和检查脚本。

```powershell
hython scripts/build_prepare.py
hython scripts/build_collider.py
hython scripts/build_deform.py
hython tests/check_prepare.py
hython tests/check_collider.py
hython tests/check_deform.py
hython tests/check_vellum.py
```

在 Houdini 的 Install Asset Library 加载 `build/node-houdini_Prepare_0_1.hda`、`build/node-houdini_Collider_0_1.hda`、`build/node-houdini_Deform_0_1.hda`。几何使用同一空间和米制单位。

| 节点 | 输入 | 输出 |
| --- | --- | --- |
| `aic::cloth_prepare::0.1` | 1 原始服装，2 可选外部解算模型 | 1 解算代理，2 原始服装 |
| `aic::cloth_collider::0.1` | 1 碰撞体 | 1 调整后的碰撞体，2 原始碰撞体 |
| `aic::cloth_deform::0.1` | 1 原始服装，2 解算后的代理，3 可选独立动画代理 | 1 变形后的服装 |
| `aic::cloth_deform::0.2` | 1 原始动画服装，2 解算后的代理，3 可选独立动画代理 | 1 按参考帧权重保留部分原动画的服装 |

需要保留袖口等非解算区域时，运行 `hython scripts/build_deform.py --animation-mask` 单独构建 0.2，用 `hython tests/check_deform.py --animation-mask` 检查，并安装 `build/node-houdini_Deform_0_2.hda`。旧版定义保持独立。

先在参考帧原衣服上画浮点属性，例如 `animweight`，用对应分组在**解算代理**上删掉非解算区域，再处理交界处的动画约束。将完整的原动画接回传节点第一口，填写「保留动画权重」。权重 1 完整保留当前原动画位置，0 使用 Point Deform 结果，中间值用于过渡。留空沿用全件回传。启用权重时原衣服须保持三角面或四边面、点序和连接关系稳定，权重取自参考帧。遮罩只改变回传位置，不能代替上游删面。后续修形也应保护该区域，最后重算法线和速度。

1. Prepare 默认在第 1 帧固定解算代理。三个 Remove Faces 按顺序应用，每次使用上一步输出的面号或面组，留空即跳过。目标边长默认 0.01 米。检查 `prep_mean_edge`、`prep_boundary_edges` 和 `prep_nonmanifold_edges`。调整拓扑后重新核对绘制属性。
2. 从 Prepare 输出 1 接 Attribute Paint，再接 Vellum Cloth。固定点和缝合可用原生 Vellum Constraints。将 Collider 输出 1 接 Vellum Cloth 第三输入。Collider 在 Hold Until Frame 前保持两组局部偏移，之后平滑衰减，Restore at Frame 时恢复输入位置。空点组不参与变形。可选的三角扇封口仅适用于简单边界，需检查补面。闭合检查不能排除自交或布料初始穿插。
3. 将 Prepare 输出 2 接 Deform 输入 1，Vellum Solver 的布料输出接 Deform 输入 2。Deform 从同一 Rest Frame 提取原衣和静止代理。若另接输入 3，输入 2 仅供静止代理使用，输入 3 提供动画。静止和动画代理必须点序、拓扑一致。
4. 捕获半径默认 0.01 米。Use Mean Rest Edge Length 可按静止代理的实际多边形边长估算一次，四边形对角线不参与计算。检查前襟、袖口、开衩和分层区域。小半径可能减少跨片影响，也可能在边缘产生自交。建议分别检查代理输出和 Deform 的最终服装。

## Repair 本地构建

在项目根目录创建独立 Python 3.10 环境，以下示例使用 PowerShell。请使用可信来源的上游代码和权重。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
git clone https://github.com/zhojyu/nedo.git third_party/nedo
git -C third_party/nedo checkout 7fdfb8c074c44d8257089f992e37cb431ed58933
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_PYTHON = (Resolve-Path .venv/Scripts/python.exe).Path
```

确认上游目录含 checkpoints/2026-12-05.pt。已有 NeDO 检出可设置 AI_CLOTH_NEDO 指向相同版本。在可用 Houdini 22 命令的环境中运行以下步骤。构建会拒绝覆盖已有的同名资产，请先另存旧版本。

```powershell
hython scripts/build_hda.py
hython tests/check_hda.py
.venv/Scripts/python.exe -m unittest discover -s tests
.venv/Scripts/python.exe tests/check_sleeve.py
```

`check_hda.py` 使用合成网格检查回放和缓存。配置外部 Python、NeDO 和权重后，还会模拟进程失败并检查上一版缓存。`check_sleeve.py` 会加载模型，验证两个运动袖口中只有指定区域可以移动。

## Repair 使用

1. 在同一环境中启动 Houdini，使用 Install Asset Library 加载 build/node-houdini_Repair_v1_1_2.hda。创建 node-houdini Repair | Mesh（类型 aic::garment_repair::1.1.2）。若没有继承环境变量，将 External Python 指向外部环境的 Python，将 Worker Script 指向 scripts/solve.py。1.1.2 修正了从多输出节点读取碰撞体时的端口选择。从 1.0 或 1.1 迁移时保留旧节点，在新节点连接相同输入并重新烘焙。
2. 第一口接布料，第二口接封闭的碰撞体。可接入多个彼此分离的封闭网格，每个网格内部的面朝向须一致。工具会按首帧分别校正各网格的整体朝向。两路均需固定拓扑、相同空间和米制单位。使用已解包的三角形或凸四边形。
3. 设置首尾帧、接触间距、采样密度和可选位移上限。上限单位为毫米，0 表示关闭。可用首帧浮点点属性遮罩锁定局部，零表示保护。点击 Bake Repair。
4. 对照 hits_before、hits_after、repair_mm、gap_after_mm 和 new_self_hits 检查输出。最小顶点间距为正时，三角面仍可能穿插。unresolved_samples 为整段未解决的采样数。
5. 导出前点 Verify Entire Clip，核对整段输入、参数、模型和残留问题。交付时勾选 Strict Export，逐次检查全段，发现过期、缺样或未解决的碰撞会阻止输出。另存结果，保留原输入。

## 小数帧和回放

Samples per Frame 默认 4，在相邻整帧之间额外计算 0.25、0.5、0.75 三个时刻。可在 Extra Offsets 中填写额外快门偏移，例如 `0.125 0.875`。范围外透传，范围内未采样的时刻会报错。下游要读取相同的时间样本，单独导出整数帧后再线性插值会丢失帧间修复。

布料默认在相邻整帧间按点线性插值，碰撞体始终在实际时刻采样。上游已提供准确小数帧动画时，打开 Use Native Cloth Subframes。遮罩锁定与位移上限以所选输入采样方式为准。整帧使用 NeDO 局部优化，帧间插值修复位移，随后检测接触并局部校正。

写入前会检查数值、保护区和位移上限，失败时保留原缓存。普通预览校验当前样本的点位、速度与诊断数据，并检查关联整帧输入、首帧参考、参数和拓扑。只改动远处的输入帧时，需执行全段检查。外部求解文件缺失时可以离线预览旧缓存，无法通过严格导出。Strict Export 每次重新采样整段，并校验所有缓存样本，速度较慢。

**限制**　只验证实际采样的时刻。未实现连续时间碰撞检测。新增布料自交会被报告，暂不自动解缠。

## 独立的 NeDO GPU 环境检查

以下命令在已安装上游 CUDA 依赖的 Python 3.12 或更高版本环境中运行。可与 Repair 的 Python 环境分开。先按上文检出 NeDO 并确认权重文件存在。

Windows 上的一组实测组合为 RTX 2060 SUPER、Python 3.12、PyTorch 2.6.0+cu126、triton-windows 3.2.0.post21 和 warp-lang 1.20.1。使用其他显卡时请按 [Triton Windows 兼容说明](https://github.com/woct0rdho/triton-windows#1-gpu) 选择版本。

```text
python scripts/check_backend.py
python scripts/check_backend.py --smoke
python scripts/check_backend.py --reference build/sphere-reference
```

第一条检查当前 Python、CUDA、依赖和权重校验值。第二条使用官方 infer.py 执行短接触测试并检查接触能量。第三条使用原始 sphere.yaml 检查五层布料的 1,800 步和 181 个输出样本，需指定尚不存在的目录。只有实际运行并验证了接触，contact_verified 才会为 true。这些测试不能替代 Houdini Solver 的数值对照。

## 在 Houdini 中运行 NeDO 官方案例

先按上文检出 NeDO，配置独立 GPU 环境。使用该版本的原始 `infer.py`、YAML、权重和案例数据。球体与两组梁无需外部序列。其余案例请从 [NeDO 项目](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) 获取示例数据，将 `nedo-examples` 放在 NeDO 检出目录的旁边。例如 `third_party/nedo-examples/two-layers/garment.npz` 和 `body.npz` 应在同一层。示例数据、生成的工程和缓存仅保留在本机。

在已激活 GPU 环境且能调用 Houdini 22 的 hython 时，从项目根目录运行以下命令。两个构建脚本要求输出文件名尚未使用。只想测试球体时，将两处 `--all` 改成 `--cases sphere`，最后一条命令加 `--case sphere`。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
python scripts/run_examples.py --all
python scripts/run_examples.py --all --verify
hython scripts/build_examples.py
hython tests/check_examples.py
hython scripts/build_example_hip.py
```

1. 打开 `build/node-houdini_NeDO_GPU.hip`，选中 `/obj/NEDO_GPU/NEDO_EXAMPLES`。节点类型为 `aic::nedo_examples::0.1`，无需输入。工程内嵌 HDA，缓存另存于 `build/NeDO_Official`。已有缓存时可离线回放。单独安装节点可使用 `build/node-houdini_NeDO_Examples_0_1.hda`。
2. 在 **NeDO Example** 选择案例，按 **Match Scene FPS and Range** 设置整个工程的帧率、播放范围和起始帧。未点击时保持现有时间轴，按秒读取缓存。原始时间之间采用线性插值，区间外保持首尾姿态。输出依次为组合预览、模拟网格和碰撞体。无碰撞体时第三口为空。体积案例的模拟网格还保留内部点。
3. **Run NeDO GPU** 调用外部 GPU 进程。首次成功校验后建立基准，后续结果写入 `runs/<案例>/<编号>`，成功后自动切换。**Use Baseline Cache** 切回基准。普通回放不会启动求解。项目自有角色请使用下节的 Solver。
4. **Check Rollout** 检查结果、时间序列、点位、三角面及日志。**Jump to Peak Stretch** 和 **Jump to Peak Body Depth** 跳到日志中的最大边长比和最大正碰撞深度时刻。检查时刻可能落在两个保存时刻之间，此时 `nedo_interpolated` 为 1。日志只覆盖部分时刻，未记录正深度也无法排除穿插或自交。
5. 如需独立重算一组对照，在新目录运行 `python scripts/run_examples.py --all --output build/NeDO_GPU_Repeat`。将 **Comparison Cache Root** 指向该目录。**Playback** 可选当前结果、对照结果或 **Point Difference (mm)**。两组的起始网格、拓扑和时间序列必须一致。深蓝代表零位移差，红色阈值默认 50 毫米。点属性 `nedo_delta_mm` 为同一时刻两组对应点的距离，细节属性 `nedo_rms_mm` 和 `nedo_max_mm` 仅统计模拟点。数值反映两次求解的差异，与穿插深度分别计算。

## 可单独使用的 Fit VOP

用 Houdini 22 的 hython 在项目根目录生成资产和合成示例。构建时使用尚不存在的输出路径。

```powershell
hython scripts/build_fit.py
hython tests/check_fit.py
hython scripts/build_fit_example.py
```

可直接打开 `build/node-houdini_Fit_Demo.hip`，在 `/obj/FIT_VOP_DEMO` 查看左右对照。示例内嵌了资产。在其他场景中安装 `build/node-houdini_Fit_VOP.hda`，按 Tab 搜索 **node-houdini Fit VOP**。

1. 将手工编辑后的多边形衣服接第一口，法线朝外的多边形碰撞体接第二口。先 Unpack 打包几何。场景单位为米，控件单位为毫米。
2. 先调 **最小间距**。**最小外扩** 会连同已满足间距的点一起向外推。**位移上限** 限制单次调整量。可用 **处理点组** 局部控制。如果移动方向反了，先检查碰撞体朝向。
3. 节点清除临时索引并在手工操作后重新三角化。**清理重叠面** 默认关闭，打开会删除重叠面双方和未使用的点。点号可能改变。请在完成拓扑编辑后再设置 `rest`、固定点、缝合线和变形绑定。
4. 进入 `FIT_BY_SURFACE` 查看计算连线。用 XYZ Distance 找最近面，Primitive Attribute 插值位置和法线，再以点积估算带正负号的间距。法线方向上的推移量取间距缺口和最小外扩的较大值，并受位移上限约束。
5. 示例中的 `OUT_FITTED` 提供原坐标空间的贴合结果。`COMPARE` 仅作左右对照。该节点调整初始位置，不能保证消除折叠、自交和层间穿插，解算前仍需检查。切换 Python、VOP 或手工路径后需重新烘焙。

## 相交线修复与相对表面搜索

0.8 是独立的双语 SOP。使用当前源码的 `scripts/repair_contacts.py` 和外部 Python 环境。已生成的 0.4.1 安装包提供至 0.7。先在新支路上试用，保留已有节点和缓存。

```powershell
hython scripts/build_review.py --contours
hython tests/check_folds.py build/node-houdini_Contours_0_8.hda
python -m unittest discover -s tests -p test_contours.py
```

可在第二条命令末尾追加已烘焙的四件合成示例 `build/node-houdini_Review_M3.hip`。测试会核对原有解算、追加返修并独立复查。第三条命令需要安装 NumPy、SciPy 和带 CGAL 的 libigl。

1. 第 1 口接原始待修动画，第 2 口接闭合人体。与已有返修节点并联，使用相同的时间范围、衣物名称、保护区和总位移上限。串接时每个节点都以自己的输入作为位移基准。
2. **相交线修复位移** 默认 0。指定单件衣物后可先试 1 毫米。此值限制在 0.7 处理基础上允许追加的位移，仍遵守相对第 1 口的总上限及点遮罩。算法尝试缩短相交线，并检查三角面朝向、投影面积和全网格接触。部分退化或共面接触没有可用的收缩方向。
3. **相对表面搜索半径** 默认 0。适合有厚度、两侧法线相反且属于同一连通块的区域。仅在启用相交线修复后使用，按首个采样的局部点距选择半径。两侧位置关系不明确时会跳过分离。参数过大可能影响邻近褶皱。
4. 开启 **平滑修正位移** 时，远离相交线的修正会再平滑一次。校验会读取首个采样及最多前后各两个相邻采样。额外修复可能改变局部动作，建议在问题帧附近逐个检查半帧或四分之一帧。需要实际修复插值时刻时，请增加每帧采样数并重新烘焙。
5. 几何详情 `contact_contour_removed` 给出本次追加修复消除的层内三角面对数，`contact_contour_max_mm` 为最大追加位移。未启用或未采样时均为 -1。用 Inspect 0.2 独立检查最终输出，检查结果只覆盖实际检测时刻。

## 层内返修与时间平滑

Contact Repair 0.7 与旧类型并存，独立构建只生成返修节点。成片复查另用 Inspect 0.2。运行外部计算需要 NumPy、SciPy 和带 CGAL 的 libigl。

```powershell
hython scripts/build_review.py --folds
hython tests/check_folds.py build/node-houdini_Folds_0_7.hda
```

已有四件合成 GPU 示例时，可在测试命令末尾追加 `build/node-houdini_Review_M3.hip`。测试会在独立进程内对该示例重新返修和复查，不保存改动。

1. 第 1 口接多层衣物，第 2 口接同一时刻的闭合人体。指定可修衣物与点遮罩，检查 pin 和 attach。先在副本中试烘焙。若上游已处理层间问题，可将回传修形半径设为 0，关闭按首帧分层和松弛自交褶皱，再按需启用新选项。原有的人体接触检查仍然生效。
2. **层内局部位移** 限制同一连通块内的局部调整，填 0 关闭。**分离独立衣片** 单独控制同层较小衣片的移动，仅在指定衣物后可用，跳过含保护点的衣片。两项及回传修形共用相对输入的总位移上限，遮罩会缩小每点预算。
3. **平滑修正位移** 对第一遍返修的位移按前、中、后三个采样加权，权重为 1/4、1/2、1/4。首尾跳过时间平滑。保留上游运动，复查新增相交并撤销冲突区域。首个输入采样或参与平滑的邻帧变动后需重新烘焙。
4. 使用 `contact_initial_pairs`、`contact_later_pairs` 和 `contact_locked_pairs` 查看残留三角面对数，面组见安装包章节。首个采样未见的相交可能来自上游运动或回传。请用相同时刻的输入与输出定位来源。未检查时读数为 -1。烘焙成功仍可能有残留。

## Point Deform 后的局部修形

Contact Repair 0.6 可单独构建，与 0.5 并存。回传修形使用外部 Python 中的 NumPy、SciPy 和 libigl，复用已有动画。安装包 0.4.0 仍提供 0.5。

```powershell
hython scripts/build_review.py --transfer
hython tests/check_transfer.py build/node-houdini_Transfer_0_6.hda
```

已有下节的四件合成 GPU 示例时，可在测试命令末尾追加 `build/node-houdini_Review_M3.hip`。测试会在独立进程里给外套局部施加形变，校验修形效果及固定区、UV 和路径。不会保存测试中的改动。

1. 从 Point Deform 或手工修形结果另接一条支路。第 1 口接合并后的多层原网格，第 2 口接同时刻的闭合人体。检查面上的衣物标识和层属性。若代理与原网格的点数不同，请在原网格上重新确认 `pin`、`attach` 和遮罩。节点不会猜测代理点号的对应关系。
2. 在 **允许返修的衣物** 指定一个完整名称。仅允许一个可移动层。开启 **按首帧相对位置分离衣层**，关闭 **松弛自交褶皱**。选择内外关系清晰的首个采样。碰到参考面两侧都有接触点的情况会跳过该层的方向估计。
3. **回传修形半径** 填 0 沿用常规修复。正值单位为毫米，上限 500。相邻接触区域共用局部仿射变换，平滑区域使用较小范围。最远影响距离为半径的 5/3。**位移上限** 与点遮罩共同限制每个点的实际位移。半径和位移是两个独立参数。
4. 点击 **烘焙修复**。程序复查整张网格，尝试分离裁剪位移时新增的浅层折叠。若新增相交面或人体穿入加深，会撤销相关区域或整个采样的修改。原有层内自交可能保留，不能只看人体和层间计数。
5. 将结果、人体和未修形的同拓扑网格依次接入下节的 Inspect 0.2。独立复查最终输出。各时刻分别修形，需检查动作连贯性和未采样时刻。切回输入或回退上一版即可对照。

## 镜头返修与成片复查

两种新节点在独立的双语库中。构建示例还需要按下节生成的材质库，环境沿用 Solver 0.7。烘焙和检查都从 Houdini 启动外部进程。Inspect 使用该 Python 环境里的 libigl 和 SciPy 做 CPU 检测。构建时请使用未占用的目标路径。

```powershell
hython scripts/build_review.py
hython tests/check_review.py build/node-houdini_Review_M3.hda
hython tests/check_delivery.py build/node-houdini_Review_M3.hda
hython scripts/build_review_example.py
hython tests/check_review_hip.py
```

打开 `build/node-houdini_Review_M3.hip`，进入 `/obj/MATERIALS`。示例对四件衣物联合解算，`REPAIR` 仅允许调整外套。可在 `MANUAL_EDIT` 做手工修形。改完后在 `FINAL_REVIEW` 先点击 **扫描范围**，再点击 **核验交付采样**。普通回放和切换语言不启动外部检测。

| 节点 | 输入 | 操作 |
| --- | --- | --- |
| Contact Repair 0.5 | 1 动画衣服，2 闭合碰撞体 | 显式烘焙。可直连同一个 Solver 的两路输出。按帧段、衣物、点遮罩与位移上限共同授权，始终锁住点组 `pin` 和 `attach`。 |
| Inspect 0.2 | 1 待查布料，2 闭合碰撞体，3 可选同拓扑对照 | 为解算、修复、Point Deform 和最终修形分别接入节点。第三口需有相同的点序、面和衣物标识，接入后报告该时刻的最大点位移。 |

- **指定衣物** 按面字符串 `garment_id`、`layer`、`path` 的优先级取第一个可用字段，精确匹配一个完整值。留空允许全部衣物。点遮罩用 0–1 的标量浮点属性。内层保护按 Solver 的整数点属性 `cloth_layer < N` 锁定。切换输入显示可做前后对比。成功烘焙后保留上一版，回退前逐样本校验上游和帧率，遇到关联或动画参数时保留原通道。
- **独立复查** 使用原始帧率，接收三角面和凸四边形。时间表由帧段、每帧采样数和额外偏移组成。Solver 的小数帧插值会被标记。无来源标识时记为节点取样，只有确认输入缓存包含真实子步时才手动选择该项。检查只说明所测时刻。
- **定位问题** 通过上一个或下一个问题跳转。面组 `review_body`、`review_within`、`review_between` 和点组 `review_inside` 分别表示人体面相交、层内、层间和人体内点。统计的是三角面对数，同一四边形可能贡献多对。缺少层信息时归入单个未标注层。明细 `review_evidence` 中的面、点均为原网格的零基编号，衣物索引对应 `layout.garments`。
- **交付核验** 查看 `review_state` 的 `clear`、`issues`、`missing`、`stale`。仅当前两种状态下 `review_checked=1`。核验按钮会重读所选时段并统计已查、缺失和仍有问题的样本。改帧率后应重新核验。任何残留或缺失都会阻止通过。填写例外原因可另存诊断 JSON，保留时间、原始编号和复核记录，结论不变。

**BGEO 回读** 仅接受复查环节为最终手工修形且核验通过的输出。第一条命令向全新目录写入按采样序号排列的序列和时间清单并回读，第二条在新进程复核。脚本比对帧率、采样范围、拓扑、位置、面路径和点或顶点 UV。有扣件时改用 `--fastener-group 组名` 指定已解包的扣件面组，可重复指定。当前未验证 Alembic 往返或打包扣件。

```powershell
hython scripts/verify_delivery.py build/node-houdini_Review_M3.hip /obj/MATERIALS/FINAL_REVIEW build/review_samples --no-fasteners --write
hython scripts/verify_delivery.py build/node-houdini_Review_M3.hip /obj/MATERIALS/FINAL_REVIEW build/review_samples --no-fasteners
```

## 逐件材质 · Solver 0.7

在已配置 GPU 环境的 Houdini 22 终端中运行。构建和实测报告均需使用新文件名。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
hython scripts/build_garments.py --materials
hython tests/check_materials.py build/node-houdini_Materials_M2.hda --gpu --report build/M2_Panels.json
hython scripts/build_material_example.py --gpu
hython tests/check_material_hip.py --gpu --report build/M2_Outfit.json
```

最后一条命令在内存中对四件衣物分别做单独烘焙，与 HIP 内的联合接触能量对照。省略最后一条的 `--gpu --report build/M2_Outfit.json` 可以离线检查已烘焙 HIP。构建脚本接受自选输出路径，示例脚本依次接收 HDA 和 HIP 路径。

**打开示例。** 进入 `build/node-houdini_Materials_M2.hip` 的 `/obj/MATERIALS`。四条支路是合成的简化裤子、衬衫、外套和围巾。用 `PREVIEW_PIECE` 的 1 至 4 预览单件，切回 0 联合解算。在 `FABRIC_*` 上编辑材质，点击 `SOLVE` 的 **检查换模输入** 核对每件的有效参数，最后在 `REPAIR` 点击 **烘焙修复**。若对单件执行烘焙，该节点会替换自己的上一次成功缓存。

**接入自己的衣服。** 安装 `build/node-houdini_Materials_M2.hda`。沿用下节端口接法，三种衣物节点均选择 `::0.2`，联合 Solver 选 `::0.7`，Contact Repair 仍用 `::0.4`。同一组包使用相同版本。新 Solver 也接受旧 Unpack 输出和普通直连网格，这两种输入仍沿用全局材质。请在场景副本中迁移，旧版 Solver 无法读取新版包。

| 参数 | 作用范围 | 操作及模型读回 |
| --- | --- | --- |
| 面密度 `density`（kg/m²） | 可逐件覆盖 | 在 Constraints 开启 **覆盖本件面密度**。顶点质量由相邻静止三角形面积的三分之一累加，再乘本件面密度。 |
| 弯曲刚度 `edge_ke` | 可逐件覆盖 | 开启 **覆盖本件弯曲刚度**。每条内部共享边的铰链权重等于本件弯曲刚度乘该边静止长度。无铰链的单三角形没有弯曲响应。 |
| 拉伸 `tri_ke`、面积 `tri_ka` | 全局 | NeDO 当前面内能量与梯度使用统一标量，在 Solver 的面料页设置。 |
| 人体摩擦 `friction`、布料摩擦 `cloth_friction` | 全局 | 当前接触计算使用统一系数，不提供逐件或材质对摩擦。 |

关闭某个覆盖开关时，仅该项继承 Solver 默认值。材质 ID 留空时沿用衣物 ID。明确填写同一材质 ID 的各件须使用相同的有效参数。单次烘焙内材质与归属必须稳定。每次解算前核对点序和材质归属，发布缓存前验证质量和弯曲权重。可在 Solver 输出的细节属性 `sim_fabrics` 查看每件的请求值、静止面积、质量、铰链数量、长度与权重总和。代码或模型变化会触发旧解算失效，重算时请先确认解释器和 Worker Script 指向当前版本。

## 逐件约束与联合烘焙 · Solver 0.6 与 Contact Repair 0.4

在已激活 NeDO GPU 环境、可调用 Houdini 22 的 hython 的终端运行。构建会拒绝覆盖已有文件。两个构建入口都接受自选路径，示例构建的两个位置参数依次为 HDA 和新 HIP。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
hython scripts/build_garments.py
hython tests/check_garments.py build/node-houdini_Garments_M1.hda --gpu
hython scripts/build_garment_example.py --gpu
hython tests/check_garment_hip.py --verify
```

省略 `--gpu` 可只做预览测试或生成未烘焙示例。最后一条回放检查需要已烘焙的 HIP，离线回放检查可省略 `--verify`。打开 `build/node-houdini_Garments_M1.hip`，进入 `/obj/JOINT_CLOTH`。示例内嵌五个双语定义。其他工程可单独安装 `build/node-houdini_Garments_M1.hda`。重算时请从已设置环境变量的终端启动 Houdini，或在 Solver 与 Contact Repair 各自的运行环境中指定 GPU Python 和对应脚本。

| 节点 | 输入口 | 输出口 |
| --- | --- | --- |
| `aic::cloth_constraints_bilingual::0.1` | 1 单件工作网格，2 可选局部缝线 | 1 带组和身份的网格，2 按当前点位绘制的局部缝线 |
| `aic::cloth_pack_bilingual::0.1` | 按顺序连接同件 Constraints 的两路输出，无缝线时可省略第二口 | 一个原生 PackedGeometry，保留网格属性、点组和局部约束 |
| 原生 Merge → `aic::cloth_unpack_bilingual::0.1` | 一件或多件 Pack 输出 | 1 联合网格，2 重新编号的缝线，分别接 Solver 第 1、3 口 |
| `aic::cloth_solver_bilingual::0.6` | 1 布料，2 人体，3 缝线，4 可选替代碰撞面 | 1 布料，2 实际使用的人体。保留旧直连输入 |
| `aic::cloth_contact_repair_bilingual::0.4` | 按顺序直连同一 Solver 的两路输出 | 1 修复结果。点击 **烘焙修复** 可按需更新解算 |

1. **划分衣物。** 在 Constraints 之前保留自己的 Prepare、VOP、Python、Paint 或其他 SOP。每条支路接一件衣物，可含多块衣片。用米制、Y 向上、三角形或凸四边形。先拆开跨件共享点，解开打包输入。为每件设置唯一的 `garment_id`，整数 `layer` 从内到外，可同层。已有同名属性需与参数一致。各件 `material_id` 必须相同，刚度、密度及摩擦在 Solver 统一设置。
2. **选择约束。** 保留原来的 `pin`、`attach` 点组，并分别加入指定组和浮点遮罩高于阈值的点。保留原始遮罩值，阈值仅控制开关。两组不能重叠。固定点跟随输入 P。附着需连接闭合人体并设置正的附着刚度，默认在首帧绑定最近三角面。也可提供人体点号 `attach_tri`（int3）、`attach_bary` 和 `attach_offset`（float3）。各有附着的衣物须统一采用显式或自动绑定。
3. **预览缝线。** 开放线点属性 `cloth_id` 引用衣物内唯一、非负的整数 `local_id`，缺省先用点属性 `id`，再用临时点号。用临时点号缝合时先核对端点，点击 **为临时点号绑定当前拓扑**。拓扑变动后需重绑。两点线从起点连到目标点，三点线后两点为目标边，面属性 `stitch_ratio` 在 0 到 1 之间。若用 A/B 绘制，需给每对端点填写同一整数 `pair_id`，每个编号在两侧各选一点。检查第二输出再打包。
4. **检查与换件。** Solver 首帧作为参考帧，使用场景 fps。用 Pack 或 Unpack 的 **查看衣物来源** 和联合网格的 `aic_garments` 明细核对映射。保留面属性 `source_prim`、`path` 与 UV。点号或拓扑编辑放在 Constraints 之前。切换 `SWAP_OUTER` 或调节外层固定阈值后，在 `CHECK_AND_REPAIR` 点击 **烘焙修复**。整份运动重新计算，内层配置保留。只修改修复参数可复用解算。只保留每个节点最后一次成功的缓存。
5. **复查。** `sim_ready=0` 时显示输入。回放检查参考和当前采样，**检查解算结果** 会重采整段动画并核对后端和缓存。修复节点的 `contact_checked=1` 只表示该时刻已检查，仍需查看残留计数。未采样的小数帧为插值。回传原网格后仍需单独检查。

## 自有模型多层布料 · Solver 0.5 与 Contact Repair 0.3

使用 Houdini 22 和上文配置的 NeDO GPU 环境。自有模型无需下载案例数据。以下命令在 GPU Python 环境激活后执行，构建时使用尚未存在的输出路径。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
hython scripts/build_live.py --layers
hython tests/check_layers.py --gpu
```

安装 `build/node-houdini_Layers_0_5.hda`。使用 `aic::cloth_solver_bilingual::0.5` 和 `aic::cloth_contact_repair_bilingual::0.3`。模型直接接入 SOP，两个节点均保留中英文切换。旧资产保持原版本。

1. **准备衣服**。使用米为单位，衣服在首帧穿好。把多件衣服 Merge 后接入 Solver 第一口，或直接接一个包含多件衣服的模型。支持 PolySoup 自动转换，打包的 Alembic 先 Unpack。使用三角形或凸四边形，删除孤立点，层间不共用点。人体接第二口，需闭合且面朝向一致。只解算布料时可省略人体。
2. **指定层**。默认选择 **自有模型**。例如在三个 Primitive Wrangle 中分别写 `i@layer = 0;`、`i@layer = 1;`、`i@layer = 2;`，依次表示裤子、衬衫、外套。分开的外套前片、后片和袖子都标为 2。每件衣服在 Merge 前统一属性级别和类型。布料的 `component_id` 仍用于区分缝合衣片。
3. **核对输入**。打开 **按层着色**，点 **检查换模输入** 查看层名、点数及固定点，再点 **检查首帧穿插** 区分层内自交、层间相交、人体相交与人体内点。报告列出示例面号或点号，在解算器未烘焙的预览几何上检查。密集褶皱和锐角碰撞处可能需要加密代理。
4. **选择首帧处理方式**。默认阻止带有自交的网格起算。需要保留原网格时，先核对衣层标记，再按需开启 **允许首帧层内自交（原网格直算）**。同层已有的折叠可能一直保留。首帧层间相交、人体相交和人体内点仍会停止烘焙。请勿把不同衣物标成同层来跳过层间检查。
5. **烘焙**。仅做模拟时点击 Solver 的 **烘焙解算**。同时做接触修复时，按顺序把同一个 Solver 的两个输出直连 Contact Repair，并接入闭合人体。修改上游后点击 **烘焙修复**。默认开启 **烘焙修复时自动更新失效的解算**，遇到预览输入会先运行 Solver，已有解算仍匹配时只运行修复。要强制重算两步，点击 **重烘焙解算与修复**。
6. **查看残留**。在 Contact Repair 中查看问题汇总。即使烘焙完成，仍可能存在同层自交。**保护内层数量** 只限制修复位移，0 表示允许各层移动，1 表示保护最内层。固定点和附着点始终受保护。用 Point Deform 回传到原网格后，还需在回传结果上检查穿插。

| 服装分层 | 输入及顺序 |
| --- | --- |
| 自动 | 优先指定层属性（默认 `layer`），随后尝试 `path`、`name`，最后按连通块。整数升序，字符串按首次出现，连通块按首个点号排序。 |
| 层属性 | 指定点或面上的整数、字符串属性。可在 **从内到外** 覆盖顺序，例如 `pants,shirt,coat`，需写全每个取值。 |
| 面组分层 | **从内到外** 写入逗号分隔的面组名，每个面须恰好属于其中一组。 |
| 按连通块分层 | 每块断开的网格独立成层，适用于每件衣服各自连通的输入。 |
| 全部作为一层 | 把所有衣片当成同一件服装，仍检测衣片自交。 |
| 沿法线复制叠层 | 输入一件单层服装，设置含原件的总层数和间距。面朝向决定复制方向。复制会保留点组。带缝合线或 `attach_order` 时请自行合并并重建绑定。 |

所有层在同一场 NeDO 模拟里进行布料接触，共用材料参数。层序影响标识、着色和修复保护。自动顺序无法推断实际穿着关系，调整编号不会移开已经穿插的衣服。官方案例仅提供可选的参数预设。对 **自有模型** 点击 **应用参数预设** 会关闭强制 rest、替代碰撞面、衣片对齐、重复缝合、逐子步采样、人体变形和附着刚度，保留材料与帧率。

输出点和面上的 `cloth_layer` 从 0 连续编号，Detail 的 `cloth_layer_names` 和 `cloth_layer_count` 记录对应层名和层数。接触修复输出 `contact_layer_pairs` 记录残留层间相交对。改层序、分组或更换模型后重新烘焙。默认预览模式下分层无效时保留输入并在 `cloth_layer_error` 写出原因，`sim_ready=0` 和 `contact_checked=0` 表示当前几何未经解算和修复验证。

## 换模型 · Solver 0.4 与 Contact Repair 0.2

这两个双语节点单独打包，保留旧版节点供原工程回放。新案例直接读取外部几何，输入不使用 Stash。节点烘焙的解算和修复结果仍随工程保存。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
hython scripts/build_live.py
hython tests/check_live.py --gpu
```

安装 `build/node-houdini_Live_0_4.hda`。新建 `aic::cloth_solver_bilingual::0.4` 和 `aic::cloth_contact_repair_bilingual::0.2`，将 Solver 的两个输出按顺序直接连接到 Contact Repair 的两个输入。

1. 将新衣服接到 **IN_CLOTH** 上方，将配套的闭合人体或人体动画接到 **IN_BODY** 上方。两个 Null 分别连接 Solver 输入 1 和 2。File、Alembic 和 Object Merge 均可作为上游。先解包并转换为三角面或凸四边形。人体动画应保留完整网格和点序，Scatter 点云不能作为碰撞体。
2. 衣服和人体需要在首帧对齐且无初始穿插。自有模型可关闭强制读取 rest，缺少 rest 时使用首帧位置。换拓扑后重新指定 pin 或 attach。使用自动附着时删除旧人体的 attach_tri、attach_bary、attach_offset 和 attach_order。旧模型的缝合线、替代碰撞面和固定点号不可直接沿用。不需要时断开输入 3、4，关闭衣片对齐、替代碰撞面，关闭未使用的附着刚度。
3. 选中 Solver，点击 **检查换模输入**。初查覆盖起始两帧，提示布料与人体点数、固定点、附着点、开口和包围盒分离情况。烘焙时才进行完整采样和初始穿插检查。
4. 需要同时解算和修复时，在 Contact Repair 点击 **重烘焙解算与修复**。该操作先重算并验证 Solver，再烘焙修复。修复范围应位于解算范围内。若只需模拟，可在 Solver 点击 **烘焙解算**。两次烘焙分别更新各自的缓存。
5. 默认启用 **换模型时预览新输入**。缓存与当前输入不符时透传，并保留旧缓存供换回原接线时验证。当前预览的 `sim_ready=0` 表示没有使用解算结果，`contact_checked=0` 表示没有经过该时刻的接触检查。交付前请检查整段解算，确认接触检查覆盖所需采样。关闭预览可使用严格模式。缓存损坏仍会报错。

## Solver 0.3 双语版与 NeDO 参数预设

适用于自定义三角布料。Houdini 负责输入采样和回放，外部进程用上游模型、预训练优化器及求解器重新模拟。请先按上文配置 GPU 环境，安装 PyYAML 和带 CGAL 绑定的 libigl。使用 Houdini 22 的 hython 构建。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
hython scripts/build_bilingual.py --aligned
hython tests/check_alignment.py
hython tests/check_bilingual.py build/node-houdini_Bilingual_0_3.hda
```

安装 `build/node-houdini_Bilingual_0_3.hda`，创建 `aic::cloth_solver_bilingual::0.3`。在运行环境中指定 GPU Python 和 `scripts/simulate_aligned.py`。使用米制、Y 轴向上、固定点序和拓扑，初始布料需无穿插与自交。

| 输入口 | 内容 |
| --- | --- |
| 1 | 初始布料，首帧读取 `P`、`rest`、`v` 和整数点属性 `component_id`。启用强制读取 rest 时，缺少该属性会报错。 |
| 2 | 完整的闭合碰撞体动画。使用人体附着或可变形碰撞体时必须连接。 |
| 3 | 可选缝合线，使用下节的 `cloth_id` 和 `stitch_ratio`。衣片对齐需要缝合约束。伦巴预设允许保留上游的重复缝合约束。 |
| 4 | 可选的替代碰撞三角面。首帧保留输入 2 的全部点、点序和坐标，使用独立的闭合面拓扑。篮球和霹雳舞案例使用上游去掉手部并封口的碰撞面。 |

1. 在布料上创建 `pin` 点组，固定点会跟随输入 1 对应点的动画。要让衣物随人体表面运动，可创建 `attach` 点组并将 **人体附着刚度** 设为正数。同一个点只能属于其中一组。默认用首帧最近的人体三角面绑定并保留局部偏移。也可一起提供三个三分量点属性 `attach_tri`（整型人体点号）、`attach_bary`（重心权重）和 `attach_offset`（局部偏移）。
2. 如需套用上游参数，选择 **NeDO 参数预设** 并点击 **应用 YAML 参数**。单独切换菜单不改变求解。该操作保留当前接线和帧范围，覆盖材料、时间步、碰撞与约束等参数。帧率不符或目标参数被锁定、带动画时会中止。伦巴与踢腿使用 25 fps，其余六个预设使用 30 fps。自有角色应检查预设需要的输入和点组。Sphere 仅提供参数，球体的逐子步运动需自行接入。
3. 设置帧范围，点击 **烘焙解算** 和 **检查解算结果**。输出 1 为布料，输出 2 在开启 **可变形碰撞体** 时返回耦合求解的人体，否则透传输入 2。需要检测替代碰撞面时先将输出 2 的位置传到输入 4 的拓扑上。小数帧采用线性插值。修改附着、缝合、碰撞拓扑或求解参数后需重新烘焙。
4. 默认在检查时发现超过 4 倍的边长拉伸时中止并保留旧缓存。诊断时可开启 **拉伸超过 4 倍时仅警告**，细节属性 `sim_stretched_checks` 记录超限检查次数。检查只覆盖指定时刻，仍需独立复查穿插和自交。同一输入重复 GPU 求解也会出现轨迹差异。

### 从原始角色数据构建可编辑案例

将 `garment.npz` 和 `body.npz` 放在 NeDO 根目录的同级目录 `nedo-examples/<案例名>/` 内。支持 `jump`、`two-layers`、`ballet`、`rumba`、`kick`、`basketball`、`breakdancing`。先构建上面的双语换模库。以下命令在独立 hython 进程内读取原始输入、应用预设、调用 Solver 0.4 烘焙并检查缓存。无需预先生成官方回放。

```powershell
hython scripts/build_solver_case.py jump
hython scripts/build_solver_case.py rumba --warn-stretch --hip build/rumba_diagnostic.hip
```

打开 `build/node-houdini_Live_jump.hip`，进入 `/obj/AI_CLOTH/SOLVER`。工程内嵌节点定义。保留外部 NPZ 文件供上游读取，或将自己的 SOP 接入 IN_CLOTH 与 IN_BODY。人体拓扑和逐帧点位均来自同一个读取节点。用 `--frames 30` 缩短测试，或用 `--no-bake` 仅生成接线。已有文件不会被覆盖，可用 `--hip` 指定新路径。工程、官方数据和缓存仅在本机使用。

## Solver 0.2 本地构建与使用

先在 GPU 环境安装上游依赖及带 CGAL 绑定的 libigl，运行上面的接触测试。以下命令在项目根目录、已激活 GPU 环境并能调用 Houdini 22 的 hython 时运行。GPU Python 与 Repair 的 AI_CLOTH_PYTHON 分开设置。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
hython scripts/build_solver.py
hython tests/check_solver.py
hython tests/check_solver.py --gpu
```

1. 加载 `build/node-houdini_Solver_0_2.hda`，创建 `aic::cloth_solver::0.2`。未继承环境变量时，在 Runtime 中手动指定 GPU Python 和 `scripts/simulate.py`。Check Backend 会启动一次短接触模拟。
2. 输入口 1 接布料，口 2 可选接闭合碰撞体。保持相同空间、米制、Y 轴向上、固定点序和拓扑。使用已解包的三角面或凸四边形，初始布料不得穿插或自交。
3. 布料首帧读取 P、可选的 rest、v 和整型点属性 component_id。默认使用初始点位、零初速和自动连通片编号。固定点放进 pin 点组，按整帧目标线性插值，组成员须固定。未固定点只取初始状态。
4. 设置首尾帧和子步数。每个子步时长为 1 / (场景帧率 × 子步数)。碰撞体默认在整帧间线性插值，开启 Sample Collider at Every Substep 可读取真实子步动画。每帧 10 个子步、30 fps 对应每秒 300 步。
5. Bake Simulation 在外部进程中模拟。进度窗口可取消，失败或取消保留先前缓存。输出口 1 写入 P、v 和模拟信息，口 2 透传碰撞体。小数帧的 P 和 v 由相邻整帧线性插值，标记 `sim_interpolated=1`，不包含真实子步轨迹。范围外透传。Clear Simulation 清除本节点缓存。
6. 回放检查初始数据和当前帧，其他帧的改动、求解代码和权重需点击 Verify Simulation 全段复查。验证范围为输入、缓存和求解配置，不保证动画全程无穿插。

第三个输入可接首帧静态缝合线。每条开放折线的点用整型点属性 `cloth_id` 引用布料点号（从 0 开始）。两点线连接两个布点，三点线把第一点缝到后两点组成的网格边上。浮点面属性 `stitch_ratio` 在 0 到 1 之间，0 对应第二点，1 对应第三点。通过 Stitch Stiffness 调节刚度。缝合保留独立点，过大刚度可能引起自交。尚未接入人体附着。GPU 实测中同一输入重新求解的轨迹存在差异，五层样例未达到逐点数值一致性目标。需保留已确认的烘焙版本。

## Contact Repair 0.1 局部接触修复

推荐接在已烘焙的 NeDO GPU Solver 后。几何检测与局部校正使用外部 Python 环境中的 NumPy、SciPy 和带 CGAL 的 libigl，在 CPU 上执行。新节点不改动原始求解缓存。以下命令使用已激活的 GPU Python 环境。

```powershell
$env:AI_CLOTH_ROOT = (Get-Location).Path
$env:AI_CLOTH_GPU_PYTHON = (Get-Command python).Source
hython scripts/build_contact_repair.py
hython tests/check_contact_repair.py
```

1. 加载 `build/node-houdini_Contact_Repair_Bilingual_0_1.hda`，创建 `aic::cloth_contact_repair_bilingual::0.1`。输入 1 接解算后的布料，输入 2 接最终需要避让的闭合人体。若最终用原始人体渲染，请用原始人体检查。两路均需米制、点序和拓扑固定。支持三角面和凸四边形。
2. 设置帧范围和每帧采样数，点击 **烘焙修复**。默认每帧 1 次，接触偏移 0.55 毫米，单点位移上限 12 毫米。偏移是局部探测点的投射目标，不能保证整张网格都达到该间距。可用浮点属性作为点遮罩，0 至 1 按比例限制最大位移。`pin`、`attach` 点组始终锁定。
3. **按首帧相对位置分离衣层** 按网格连通片区分衣层。两片发生相交时，仅在首个采样的三角面提供明确侧向时尝试分离。首帧应摆放正确。**松弛自交褶皱** 会在同一连通片的自交区域尝试局部平滑，可能改变细褶。对独立缝片可先关闭分层或保护缝边。
4. **接触显示** 可切换输入、修复、位移热图或残留相交。点击 **问题汇总** 查看修复前后有问题的采样数，使用 **上一个问题** 和 **下一个问题** 定位残留。面组 `contact_body` 为红色人体相交，`contact_self` 为紫色布料自交，`contact_layers` 为橙色层间相交子集，`contact_pinched` 为粉红色，表示对应的人体面同时涉及人体自身相交。点属性 `contact_move_mm` 记录位移长度。
5. 每个采样独立校正并重新检测。若出现新自交面片对、新的人体相交布面或更深的负距离，尝试撤回相关区域。无法安全改善时保留原始采样。强挤压、碰撞体自身相交和受保护区域仍可能穿插。仅修改所采样的点位，保留输入速度属性。需要修复后速度时请在下游重算。
6. 未采样的帧间位置使用位移插值，`contact_checked` 为 0，计数为 -1。使用 Inspect 独立复查快速运动或渲染快门时刻。检查逐帧结果时请留意局部跳动。修改上游或遮罩后应重新烘焙。

## 检查和修复

1. 运行 `hython scripts/build_inspect.py`，加载 `build/node-houdini_Inspect_0_1.hda`，创建 `aic::cloth_inspect::0.1`。使用 Repair 的 CPU 环境和 `scripts/scan_contacts.py`。
2. Solver 输出 1 和 2 分别接 Repair 的布料和闭合碰撞体输入。并联一个 Inspect 检查原始结果，再用另一个 Inspect 接 Repair 输出 1 和 Solver 输出 2 检查修复结果。各节点使用相同的帧范围，两个 Inspect 与 Repair 的采样时间保持一致。
3. 先烘焙 Solver，扫描修复前的分支，再烘焙并验证 Repair，最后扫描修复后的分支。输入改变后重新扫描。Inspect 只在已采样时刻显示结果，开启热图会覆盖输出颜色，点位保持原样。
4. 红色表示穿入或所属三角面与碰撞体相交，紫色表示自交，黄色表示接近碰撞体。可用面组 `inspect_body` 和 `inspect_self` 选面，用点属性 `inspect_gap_mm` 查看有符号距离。点未穿入也可能出现面相交。无报错只覆盖已检查的采样。

## 源码

- [参数界面](src/ai_cloth/ui) 与 [Houdini 适配](src/ai_cloth/houdini)
- [模型与几何](src/ai_cloth/core)、[接触检测](src/ai_cloth/collision) 与 [局部修复](src/ai_cloth/repair)
- [GPU 求解适配](src/ai_cloth/solver) 与 [Solver 0.3 预设及约束](src/ai_cloth/alignment)
- [可选 Houdini MCP 接入](integrations/houdini_mcp/SETUP.md)
- [第三方来源与许可](THIRD_PARTY_NOTICES.md)
