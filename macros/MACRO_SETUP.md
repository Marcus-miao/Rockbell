# 将 Rockbell 绑定到 SolidWorks 顶部工具栏按钮（全版本通用）

Rockbell 支持 **SolidWorks 2018 – 2026+**。除了直接双击 `start_rockbell.bat` 运行外，你也可以花 1 分钟把它固定成 SolidWorks 顶部菜单栏里的一键按钮：

1. 打开任意版本 SolidWorks，点击顶部菜单 **`工具 (Tools)` → `宏 (Macro)` → `新建 (New)...`**，命名为 `Launch_Rockbell.swp` 并保存。
2. 在自动弹出的 VBA 编辑器中，用记事本打开本目录下的 `Launch_Rockbell.bas`，将代码粘贴进去，把顶部的 `ROCKBELL_DIR` 改为你本地存放 `Rockbell` 的实际路径（例如 `D:\Rockbell`），按 `Ctrl + S` 保存并关闭 VBA 编辑器。
3. 在 SolidWorks 顶部工具栏空白处右键 → **`自定义 (Customize)...` → `命令 (Commands)` 标签页 → 左侧选 `宏 (Macro)`**。
4. 把「新建宏按钮」拖到你顺手的工具栏上，选择刚才保存的 `Launch_Rockbell.swp`，设置文字提示为 `Rockbell 体检与发图` 即可。

以后画完零件或装配体，直接在 SolidWorks 里点一下按钮，即可自动呼出或跳转到 Rockbell 面板！
