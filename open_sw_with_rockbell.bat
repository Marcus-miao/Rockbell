@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [Rockbell] 免管理员权限：正在启动 SolidWorks 并直接挂载右侧内嵌任务窗格（100%% 离线运行）...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0addin\manage_addin.ps1" -Action MountNow
