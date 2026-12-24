# Rockbell 多版本 SolidWorks COM 兼容架构说明（SW 2018 – 2026+）

## 1. 为什么采用 Python 晚绑定 COM（Late-Bound IDispatch）？

传统的 C# / VB.NET SolidWorks 插件通常采用**早绑定（Early Binding）**，在编译期静态引用某一特定年份的官方 `SolidWorks.Interop.sldworks.dll`。这带来两个问题：
1. **跨版本兼容性脆弱**：用高版本 Interop 编译出的 `.dll` 在低版本（如机房的 SW 2018/2020）上常因缺少新版接口方法或程序集签名差异而加载失败；
2. **开源分发合规风险**：将达索系统的专有 `Interop.dll` 上传至公共代码仓库存在版权合规隐患。

**Rockbell** 完全基于 Windows 标准 `IDispatch` **晚绑定 COM 机制**（`win32com.client.dynamic.Dispatch`）加上自研的**多版本自适应降级层**（`rockbell/sw_bridge.py`）：
- **零官方二进制依赖**：仓库不包含任何官方 `.dll`，仅使用纯整数枚举常量与运行时动态方法派发；
- **全版本通吃**：支持从 **SolidWorks 2018（Revision 26）至 SolidWorks 2026+（Revision 34+）**，并支持多版本并存机器按 ProgID 指定连接。

---

## 2. 版本号映射与自动发现

SolidWorks 的内部主版本号（`ISldWorks::RevisionNumber` 首段整数）与发行年份满足固定偏移关系：

$$\text{Release Year} = 1992 + \text{Major Revision}$$

| 发行版本 | COM ProgID | `RevisionNumber()` 前缀 |
| :--- | :--- | :--- |
| SolidWorks 2018 | `SldWorks.Application.26` | `26.x` |
| SolidWorks 2019 | `SldWorks.Application.27` | `27.x` |
| SolidWorks 2020 | `SldWorks.Application.28` | `28.x` |
| SolidWorks 2021 | `SldWorks.Application.29` | `29.x` |
| SolidWorks 2022 | `SldWorks.Application.30` | `30.x` |
| SolidWorks 2023 | `SldWorks.Application.31` | `31.x` |
| SolidWorks 2024 | `SldWorks.Application.32` | `32.x` |
| SolidWorks 2025 | `SldWorks.Application.33` | `33.x` |
| SolidWorks 2026 | `SldWorks.Application.34` | `34.x` |

Rockbell 启动时会扫描注册表 `HKLM\SOFTWARE\Classes\SldWorks.Application.*` 列出本机所有已安装年份，同时检测进程表 `SLDWORKS.exe` 判断是否已有正在运行的实例（避免在用户未打开软件时无故后台冷启动卡顿）。

---

## 3. 核心跨版本 API 降级策略

| 功能模块 | 优先调用接口（新版） | 自动回退接口（旧版兼容） |
| :--- | :--- | :--- |
| **自定义属性读写** | `ICustomPropertyManager::Get6` / `Add3` / `Set2` | `IModelDoc2::CustomInfo2` / `AddCustomInfo3`（全版本通用，免 `VT_BYREF` 指针封装） |
| **三维与图纸导出** | `IModelDocExtension::SaveAs3` | `IModelDoc2::SaveAs`（自动兼容 STEP / STL / Parasolid `.x_t` / PDF / DWG / DXF / PNG） |
| **质量与体积计算** | `IModelDocExtension::CreateMassProperty2` | `IModelDocExtension::CreateMassProperty` |
| **钣金展开图导出** | `IPartDoc::ExportToDWG2` | `IPartDoc::ExportToDWG` |
| **线程安全调度** | 独立 STA `pythoncom.CoInitialize()` 互斥锁上下文 | 彻底消除多线程 Web 请求引发的 `CO_E_NOTINITIALIZED` 与 `RPC_E_SERVERCALL_RETRYLATER` |
