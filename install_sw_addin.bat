@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [Rockbell] 正在本地离线编译并安装 SolidWorks 右侧内嵌任务窗格插件...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0addin\manage_addin.ps1" -Action Install
