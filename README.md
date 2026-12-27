# Rockbell Studio — SolidWorks 多版本建模向导、体检急救与发厂打包工作台

> **Multi-Version SolidWorks (2018–2026+) Modeling Recipe Coach, Feature Finder, Feature-Tree Cleaner, Pre-Flight Health Auditor, Excel BOM Sync & Batch Release Exporter**

**Rockbell** 是一套面向机械专业学生、机器人竞赛队（如 RoboMaster / 机创大赛）与结构工程师的 **SolidWorks 多版本效率工作室**。

不同于强绑定特定年份 `Interop.dll` 的传统编译型插件，Rockbell 采用 **Python 晚绑定 COM（Late-Bound `IDispatch`）+ 持久单线程套间（STA）自适应降级层**，天然通吃 **SolidWorks 2018 – 2026+**（支持多版本共存切换，仓库 **0 字节官方闭源 DLL**），同时内置**零 CAD 依赖的离线仿真工作区（Demo Mode）**——哪怕电脑上没装 SolidWorks（或在 macOS / Linux 上）也能克隆即跑、完整体验全部功能。

---

## 🧩 模块化按需自选安装（v1.3 新增 · 零冗余内存）

不想被用不到的按钮打扰？Rockbell 支持**像装组件包一样按需选择要装载的功能**：
- **4 套一键场景套餐 + 10 项单功能自由勾选**：
  - `🎓 新手学习轻量版（4项）`：仅保留口语建模步骤向导、菜单秒找/孔径公差表、特征树大扫除、扣分体检；
  - `🏭 出图与发厂交付版（5项）`：规格海报/四视图、发图前体检、Excel BOM 同步、模板发厂打包、离线 3D 展厅；
  - `🛡️ 防蓝屏守护与装配版（4项）`：16G 电脑内存监控释压 + 防崩快照时光机 + 批量转图厂、装配干涉医生、3D 热力图、体检；
  - `✨ 全功能旗舰版（10项）`：装载全部 10 个模块，也可在任意套餐基础上**单独勾选/取消任意一项功能**。
- **真·按需懒加载 & 双端界面同步精简**：未勾选的功能模块**后端 Python 代码完全不导入内存、后台轮询定时器零启动**，且网页工作台左侧栏与 **SolidWorks 右侧内嵌小栏（点击顶部 `⚙ 模块`）同步隐藏未装模块**，随时可一键增删、毫秒级热生效。
- **三种自选方式**：
  1. 双击根目录 **`setup_rockbell.bat`** 打开 Windows 图形化组件自选安装器；
  2. 首次打开网页工作台自动弹出「功能自选向导」（后续随时点左下角 **`🧩 模块管理 / 增删`**）；
  3. 命令行指定：`python app.py --preset starter` 或 `python app.py --modules recipe,finder,viewer3d`。

---

## 核心功能亮点

### 一、面向新手的 9 大「零门槛建模向导 & 交作业防翻车」工具
1. **🧭 双输入框渐进式口语三维建模（23 类主基体 + 26 类连续叠加特征 + 缺参/越界精准诊断）**
   - **彻底区分「① 第 1 步新建主基体」与「② 下一步连续叠加」两个专属输入框**，顶部实时同步当前零件已完成的建模工序轨迹（与 SolidWorks 特征树 `01_`、`02_`、`03_` 一一对应，随时支持高亮定位与 **`↩ 撤销最后一步`**）；
   - **既支持一步步连续叠加，也支持整段大白话连招一次建完**：覆盖圆球/半球、圆柱/圆管、长方体/板件、圆锥/圆台、薄壁翻边漏斗、渐开线直齿轮、一体哑铃、偏心摇臂连杆、十字底盘、工字梁、阶梯传动轴、90° 扫描弯管、L/U/T 型材、法兰端盖等 **23 种参数化主基体**，以及通孔/盲孔/国标沉头孔、圆周/线性孔槽阵列、双腰型长圆槽、平键槽、燕尾槽、倒 T 型卡槽、外圆 V 带槽/密封油槽、半球窝、扳手扁位、对称加强筋、四角螺丝柱、薄壁抽壳、12 类拓扑选边圆角/斜倒角等 **26 种三维叠加特征**；
   - **漏写尺寸与几何越界「人话精准报错 + 免重写直接补数」**：说得内容不够时（如只说 *“打个孔”*、*“钻直径10的盲孔”*、*“倒45度斜角”*、*“画块长100宽60的板”*），直接点名缺少哪一项尺寸并在下方弹出补数小框一键补齐执行；当输入尺寸与当前零件真实毫米包络冲突（如薄板水平边圆角超板厚、盲孔深度打穿底面、抽壳壁厚×2 超总厚、未打轴孔先开内孔键槽）时，直接对照当前零件毫米尺寸给出具体冲突原因与建议范围。
2. **🔎 SolidWorks「那个功能在哪？」大白话秒找词典 & 螺丝/3D打印公差速查表**
   - 输入口语词（如 `掏空`、`挖洞`、`草图歪了`、`两个零件合体`、`左边特征树不见了`、`居中配合`、`穿模`、`刻字`）秒查菜单路径、快捷键与实战避坑技巧；
   - 内置 **`M2`–`M8` 国标螺丝 CNC 通孔 / FDM 3D打印补偿孔 / 内六角沉头孔 / 热熔铜螺母底孔 / 嵌螺母六角槽** 速查表，以及 **4 级 3D 打印装配单边间隙** 与 **`608ZZ` / `688ZZ` / `625ZZ` 常用轴承座孔径表**。
3. **🌳 特征树「一键大扫除 & 规范中文重命名」**
   - 自动扫描零件特征树中满屏默认的 `凸台-拉伸1`、`切除-拉伸2`、`圆角1` 以及忘记删掉的**无子特征引用闲置废草图**；
   - 一键按建模工序生成 `01_主基体凸台`、`02_主轮廓孔槽切除`、`03_外缘过渡圆角` 规范命名并安全清理废草图，批量同步回 SolidWorks 特征树。
4. **🖼️ 答辩 PPT / 实验报告「1920×1200 工程规格海报卡」一键合成**
   - 自动将**四视角无杂线投影图**（直连 SW 渲染图或离线矢量工程蓝图）与**机械物理铭牌**（图号、材质密度、外包络尺寸、体积质量、3D 打印耗材成本、建模健康印章）合成为一张高颜值 **1920×1200 PNG 规格海报**，可直接拖入答辩 PPT 或课程实验报告。
5. **🩺 建模扣分点体检 +「人话修复教程」+ 一键在 SW 中高亮定位**
   - 自动抓出 **草图未完全定义 `(-)`**、**草图过定义 `(+)`**、**误用英制单位 `IPS`（支持一键秒切回毫米 `MMGS`）**、**特征树红叉/黄叹号**、**漏赋材质与图号**，点击「🎯 在 SW 中定位」直接在 SolidWorks 中高亮对应特征。
6. **🎒 交作业防丢件打包（防只交 `.SLDASM` 空壳丢零件）**
   - 自动收齐总装配体引用的全部 `.SLDPRT` 子零件与 `.SLDDRW` 工程图集中归档并核查断链。
7. **🛟 机房低版本打不开 —— 跨版本无损急救包**
   - 自动评估模型保存年份与各版本机房兼容性（2018–2025），一键附带导出同内核无损实体 **Parasolid (`.x_t`) + `.STEP`**。
8. **📸 纯净无杂线独立四视图导出**：临时隐藏基准面、坐标轴和原点杂线，自动居中输出 **等轴测 + 主/俯/左** 4 张高清 PNG 并无感恢复原视图开关。
9. **🎨 大白话常用材料卡片一键赋予 & 3D 打印热床/花费测算**：一键赋材质密度重算真实重量，自动检测主流桌面 3D 打印机热床适配性与 PLA 耗材克数/花费。

### 二、单文件离线 3D 交互展厅、装配体干涉急救与 16GB 防蓝屏批处理三件套
1. **🌐 单文件离线 3D 交互展厅 + 📱 手机微信/QQ 免 VPN 扫码直开 3D 链接 & 运动算例/爆炸视图联播**
   - **电脑断网单文件版**：一键将当前零件或整机装配体导出为 **1 个独立 `.html` 文件**（无需安装 SolidWorks、无需联网，双击浏览器即可流畅 360° 旋转、播放原生 SolidWorks 运动算例动画、拖动 `0%→100%` 爆炸拆解滑块、X/Y/Z 实时剖切及点击拾取/隐藏零件）；
   - **📱 手机微信/QQ 免 VPN 一键分享码（`cloud_share.py`）**：针对微信/QQ 手机端对本地 `.html` 附件默认启用静态文本阅读器（拦截 WebGL/JS）以及 GitHub Pages 国内免 VPN 无法访问的痛点，内置 **`20×` 二进制 `.rb3d` 几何+运动姿态量化压缩器**（44 零件 5.9 万三角面机械臂含双运动算例仅 `~209 KB`）+ **国内免 VPN 毫秒级直连 HTTPS 云展厅与高清扫码海报卡生成**（永久免费 `$0`、观众零登录零装软件、手机微信/QQ 点开链接或长按扫码即可单指 360° 旋转、双指缩放、一键播放运动算例与逐级爆炸视图）；
   - **⚡ 零闪退 C 级 `PyIDispatch` 极速提取内核**：采用 `app.CommandInProgress` 批处理防崩锁、零子窗口切换（`0` 次 `ActivateDoc3` / `0` 次临时 `.stl` 落盘）、绕过 `GetTypeInfo` 跨进程类型库开销的底层 `DISPID` 直调、轻量化组件零内存膨胀直取网格与 NumPy 向量化热力计算，44 零件双运动算例首次全量提取约 `25s`、二次导出/生成分享码仅需 **`~1.5s`**；
   - **内置 4 大制造与装配几何透视模式**：`>45°` 3D 打印悬空支撑热力图、空间体素加速反向射线薄壁脆断热力图（`<0.85 mm` 标红预警）、CNC 铣刀难清内 90° 直角凹谷死角透视（含毛坯去除率测算）、以及装配穿模干涉零件标红 X-Ray 透视；
   - **🖨️ 一键自动摆平最大平稳底面导出 STL**：自动遍历主平面与大面积几何法向，搜索最低悬空率 + 最大贴床面积姿态并刚体旋转平移至切片机 `Z = 0` 贴底输出二进制 `.stl`。
2. **🧩 装配体防穿模干涉扫描 & 配合报错急救医生**
   - 调用 SolidWorks 原生几何碰撞引擎精确测算每对穿模组件的重叠体积（`mm³`），支持在 SW 视口一键高亮放大碰撞对，或一键联动 3D 展厅标红透视；
   - 遍历 `MateGroup` 揪出红叉过定义/断链配合、黄标警告配合及未锁死欠定义 `(-)` 浮动组件，支持 **「一键临时压缩冲突配合测试恢复 / 解压还原」**，并自动归并整机标准紧固件与轴承采购备品表（含 +15% 余量）。
3. **🛡️ 16GB 笔记本防蓝屏内存守护、去重增量快照时间机 & 无崩批量转换工厂**
   - **零子进程毫秒级内存监测**：大屏侧边栏与 SW 右侧任务窗格常驻显示 `SLDWORKS.exe` 物理驻留内存与整机内存占比，支持一键安全关闭非当前活动后台残留文档释放内存；
   - **防崩溃增量快照时间机**：采用旁路 `SaveAs Copy` 静默留存带时间戳副本（不篡改当前活动路径，内容未变自动 SHA-256 去重，单模型循环保留最近 15 份），闪退或改废后可一键回滚恢复；
   - **文件夹级防爆内存批量转换工厂**：递归扫描本地文件夹内的 `.SLDPRT / .SLDASM`，严格串行执行 **「静默只读打开 → 导出 STEP / 自动摆平 STL / Parasolid `.x_t` / 单文件 3D 展厅 `.html` → 立即连带子件 `QuitDoc/CloseDoc` 回收内存」**，遇到损坏文件自动跳过并记录原因，整机内存触及红线自动暂停保护。

### 三、面向课设、竞赛与外协加工的「工程发厂三件套」
1. **整机结构化 BOM 自动汇总**：递归遍历装配体，自动合并同名零件统计总数量、单重、小计重与各加工工艺占比。
2. **Excel (`.xlsx`) 属性批量编辑与双向安全回写**：
   - 一键导出带冻结表头、工艺下拉框与公式汇总的 `.xlsx` 清单；
   - 在 Excel 中批量填完「图号 / 名称 / 工艺 / 表面处理 / 备注」后传回页面，**先预览修改前后 Diff 对比表**，确认无误后一键批量写回全部 `.SLDPRT`（自动同步国标工程图标题栏 `图号/代号`）。
3. **自定义命名模板批量转格式 + 按工艺分目录打发厂 ZIP**：
   - 支持 `{PartNo}_{Name}_{Material}_{Process}_x{Qty}` 变量自由组合与实时归档路径预览；
   - 一键批量导出 `STEP`、`STL`、`Parasolid (.x_t)`、同名 2D 工程图 `PDF / DWG`、钣金展开 `DXF` 与预览图 `PNG`，按 `01_CNC机加`、`02_钣金与激光切割`、`03_3D打印` 分目录归档并附总 BOM 表打包成洁净 ZIP。

---

## 系统架构

```mermaid
flowchart LR
    UI["Rockbell Studio 大屏工作台<br/>(双输入框建模 + 3D展厅 + 装配与守护 UI)"] <--> SRV["本地离线 HTTP 服务<br/>(rockbell/server.py)"]
    TP["SW 右侧原生任务窗格插件<br/>(addin/RockbellTaskpaneAddin.cs)"] <--> SRV
    SRV --> COACH["口语多工序解析 & 缺参/超纲诊断引擎<br/>(rockbell/beginner_coach.py)"]
    SRV --> V3D["零外链 WebGL 3D 展厅 & 网格 DFM 热力引擎<br/>(rockbell/viewer3d.py · mesh_dfm.py)"]
    SRV --> ASM["装配体穿模干涉 & 配合急救医生<br/>(rockbell/assembly_doctor.py)"]
    SRV --> GUARD["Win32 内存守护 · 快照时间机 · 批量转换工厂<br/>(rockbell/guard_and_batch.py)"]
    SRV --> POSTER["1920x1200 工程规格海报渲染器<br/>(rockbell/poster.py)"]
    SRV --> AUD["建模体检 & 3D打印估算引擎<br/>(rockbell/auditor.py)"]
    SRV --> XLS["Excel BOM 导出 & Diff 回写<br/>(rockbell/excel_sync.py)"]
    SRV --> EXP["模板批量导出 & 作业急救打包<br/>(rockbell/exporter.py)"]
    SRV <--> DEMO["内置 8 零件巡检车离线三维工作区<br/>(rockbell/mock_data.py)"]
    SRV <--> COM["多版本持久 STA COM 桥接层<br/>(rockbell/sw_bridge.py)"]
    COM <--> SW["本机 SOLIDWORKS 2018–2026+<br/>(SldWorks.Application.26 ~ .34+)"]
    MAC["SW 顶部工具栏一键宏<br/>(macros/Launch_Rockbell.bas)"] --> SRV
```

---

## 快速开始（30 秒跑通）

### 1. 安装轻量依赖
```bash
git clone https://github.com/Marcus-miao/Rockbell.git
cd Rockbell
pip install -r requirements.txt
```
> 仅依赖宽松开源协议库：`openpyxl`（MIT，Excel BOM 双向读写）、`Pillow`（MIT-CMU，合成 1920×1200 工程规格海报）与 Windows 下的 `pywin32`（PSF，直连本机 SolidWorks COM）。

### 2. 先选功能（可选）与两种使用形态（均 100% 支持断网纯离线运行）

> 💡 **按需精简安装**：首次使用可直接双击 **`setup_rockbell.bat`**，勾选你需要的套餐或单功能（不运行也会在首次打开工作台时弹出可视化选择框，或在 SolidWorks 右侧边栏顶部点击 **`⚙ 模块`** 随时增删）。

#### 方式 A：直接内嵌进 SolidWorks 右侧「任务窗格」（推荐！）
无需安装 Visual Studio，仓库不含任何闭源 DLL，直接利用 Windows 自带的 `.NET` 编译器在本地 1 秒离线生成并嵌入 SolidWorks 右侧边栏（就像官方「设计库」一样长在 SW 内部，边看建模步骤/孔径表边画图，不遮挡 3D 视口，断网/飞行模式下 100% 正常使用）：
- **开机随 SolidWorks 自动加载（个人电脑推荐）**：双击根目录下的 **`install_sw_addin.bat`**（点一次管理员确认即可；以后每次直接打开 SolidWorks，右侧边栏底部都会自动出现 Rockbell 橙色图标，后台引擎随 SW 自动启停）。如需卸载，双击 **`uninstall_sw_addin.bat`** 一键彻底清理。
- **免管理员权限 · 即时热挂载（学校机房 / 临时使用）**：双击 **`open_sw_with_rockbell.bat`**，或在工作台网页左侧点击 **「📌 嵌入 SW 右侧内部边栏」**，无需管理员权限、无需重启 SW 即可把面板直接挂进正在运行的 SolidWorks 右侧边栏！

#### 方式 B：独立大屏桌面工作台（适合批量改 Excel BOM Diff / 复杂导出模板）
- **Windows 一键启动**：直接双击根目录下的 `start_rockbell.bat`（自动以无地址栏独立桌面应用窗打开）；
- **命令行启动**：
  ```bash
  # 自动检测运行中的 SolidWorks（未打开 SW 时自动进入离线仿真工作区）
  python app.py --app-window

  # 强制以离线仿真模式启动（无需安装 SolidWorks，Windows / macOS / Linux 全平台可跑）
  python app.py --demo --port 8788
  ```
启动后访问 **[http://127.0.0.1:8788/](http://127.0.0.1:8788/)**（在 SW 右侧内嵌面板顶部点「🗗 大屏工作台」也可随时呼出）。

### 3. 可选：固定到 SolidWorks 顶部工具栏宏按钮
按 [macros/MACRO_SETUP.md](macros/MACRO_SETUP.md) 的 3 步说明导入 [macros/Launch_Rockbell.bas](macros/Launch_Rockbell.bas)，即可在 SolidWorks 顶部工具栏添加一键呼出按钮。

---

## 多版本兼容支持表

| SolidWorks 版本 | COM ProgID | 状态 |
| :--- | :--- | :--- |
| SolidWorks 2018 – 2019 | `SldWorks.Application.26` / `.27` | 自动降级兼容（`CustomInfo2` / `SaveAs` / `FeatureCut3`） |
| SolidWorks 2020 – 2022 | `SldWorks.Application.28` – `.30` | 原生兼容 |
| SolidWorks 2023 | `SldWorks.Application.31` | **实机全链路验证通过（Rev 31.5）** |
| SolidWorks 2024 – 2026+ | `SldWorks.Application.32` – `.34+` | 原生兼容 |
| 未安装 SolidWorks（Win/Mac/Linux） | 内置 `DemoWorkspace` | 离线仿真工作区完整可用 |

技术实现细节见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

---

## 目录结构

```text
Rockbell/
├── app.py                      # 命令行启动入口（支持 --preset / --modules 按需装载）
├── setup_rockbell.bat          # Windows 图形化功能组件自选安装向导（推荐首次运行）
├── start_rockbell.bat          # Windows 双击启动独立大屏工作台
├── install_sw_addin.bat        # 一键离线编译并永久注册 SW 右侧内嵌任务窗格插件
├── uninstall_sw_addin.bat      # 一键彻底卸载 SW 右侧任务窗格插件并清理注册表
├── open_sw_with_rockbell.bat   # 免管理员权限：直接拉起 SW 并热挂载右侧内嵌任务窗格
├── requirements.txt            # 轻量开源依赖 (openpyxl + Pillow + pywin32)
├── addin/
│   ├── RockbellTaskpaneAddin.cs # 纯 C# 晚绑定多版本 SW 右侧任务窗格原生插件源码 (支持动态模块精简)
│   ├── installer_gui.ps1       # WinForms 图形化组件自选安装器与 CLI 配置脚本
│   └── manage_addin.ps1        # 离线 csc.exe 构建、热挂载与注册表管理脚本
├── macros/
│   ├── Launch_Rockbell.bas     # SolidWorks 工具栏一键呼出 VBA 宏源码
│   └── MACRO_SETUP.md          # 工具栏按钮绑定指南
├── docs/
│   └── ARCHITECTURE.md         # 多版本 COM 晚绑定与 API 降级架构说明
├── tests/
│   └── test_rockbell_suite.py  # 离线对抗测试集（口语/防乱画/网格DFM/3D展厅/装配医生/模块懒加载隔离）
└── rockbell/
    ├── module_registry.py      # 10 项独立功能注册表、4 套场景预设与用户自选持久化存储
    ├── constants.py            # 纯整数枚举常量、常用材料库、打印机尺寸与人话修复指南
    ├── beginner_coach.py       # 自然语言特征转建模步骤向导、单位/错别字归一化与超纲诚实拦截
    ├── mesh_dfm.py             # NumPy 向量化加速三维网格解析、悬空/射线薄壁/CNC内直角检测与自动摆平引擎
    ├── viewer3d.py             # 零外链 WebGL 3D 交互展厅（原生运动算例联播/爆炸/剖切/热力图/竖屏自适应）
    ├── cloud_share.py          # 手机微信/QQ免VPN云端 3D 分享引擎（20x .rb3d 压缩 + 纯 Python 二维码海报卡）
    ├── assembly_doctor.py      # 装配体穿模干涉分级、配合报错诊断与紧固件备品采购汇总
    ├── guard_and_batch.py      # 原生 Win32 内存监测、去重增量快照时间机与低内存串行批处理工厂
    ├── poster.py               # 1920×1200 工程规格海报卡矢量与四视图合成引擎
    ├── mock_data.py            # 100% 原创内置巡检小车离线工作区与特征树仿真
    ├── sw_bridge.py            # 多版本线程安全持久 STA COM 桥接、干涉配合诊断与自动建模器
    ├── auditor.py              # 建模扣分点体检、跨版本兼容矩阵与 3D 打印估算器
    ├── excel_sync.py           # 带下拉框的 Excel BOM 生成与修改 Diff 解析器
    ├── exporter.py             # 模板化批量多格式导出与发厂/交作业 ZIP 打包器
    ├── server.py               # 纯标准库本地 HTTP 服务
    └── static/index.html       # 瑞士工业浅色白橙风格单页工作室界面
```

### 运行离线回归与对抗测试集
```bash
python tests/test_rockbell_suite.py
```

---

## 许可协议与独立开源声明（License & Disclaimer）

- 本项目基于 [MIT License](LICENSE) 开源，仓库内所有代码、几何矢量徽标与内置示例数据均为 100% 原创，**不包含任何专有第三方 `.dll` 二进制文件或受版权保护的外部图纸/图像素材**。
- **商标声明**：`SOLIDWORKS®` 是达索系统（Dassault Systèmes SolidWorks Corporation）的注册商标。**Rockbell** 是独立的第三方开源工具，与达索系统不存在任何隶属、官方授权或背书关系；使用实机直连功能需用户本机自行具备合法授权安装的 SolidWorks 软件。
