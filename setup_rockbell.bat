@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [Rockbell] 正在打开组件自选安装向导（可一键套用套餐或自由勾选所需功能）...
powershell -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0addin\installer_gui.ps1" %*
