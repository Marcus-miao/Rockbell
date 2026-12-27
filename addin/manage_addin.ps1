param(
    [ValidateSet("Build", "MountNow", "Install", "Uninstall")]
    [string]$Action = "Install",
    [switch]$NoPause
)

$ErrorActionPreference = "Stop"
$AddinDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $AddinDir
$BinDir   = Join-Path $AddinDir "bin"
$CsFile   = Join-Path $AddinDir "RockbellTaskpaneAddin.cs"
$CurDllTxt = Join-Path $BinDir "current_dll.txt"
$PyCfg    = Join-Path $BinDir "python_path.txt"

$CscExe    = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$RegAsmExe = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\RegAsm.exe"
$AddinGuid = "{FC94E7B2-5C41-4A9E-B832-7F16C2026077}"
$LegacyGuids = @("{EB94E7B2-5C41-4A9E-B832-7F16C2026F66}", "{DA94E7B2-5C41-4A9E-B832-7F16C2026E55}", "{CF94E7B2-5C41-4A9E-B832-7F16C2026D44}", "{BF94E7B2-5C41-4A9E-B832-7F16C2026C33}", "{AE94E7B2-5C41-4A9E-B832-7F16C2026B22}", "{9D84E7B2-5C41-4A9E-B832-7F16C2026A11}")

function Test-IsAdmin {
    $current = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($current)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Invoke-BuildAddin {
    if (-not (Test-Path $CscExe)) {
        throw "未找到 Windows 内置 .NET 64 位编译器: $CscExe"
    }
    if (-not (Test-Path $BinDir)) {
        New-Item -ItemType Directory -Path $BinDir -Force | Out-Null
    }

    # Content-hash DLL naming avoids CS0016 file locks when SolidWorks already holds a previous DLL loaded
    $sha = [System.BitConverter]::ToString(
        [System.Security.Cryptography.SHA1]::Create().ComputeHash([System.IO.File]::ReadAllBytes($CsFile))
    ).Replace("-", "").Substring(0, 8).ToLowerInvariant()

    $DllFile = Join-Path $BinDir "RockbellTaskpane_$sha.dll"

    if (-not (Test-Path $DllFile)) {
        Write-Host "[Rockbell] 正在使用系统自带 .NET 编译器离线构建 SolidWorks 任务窗格插件 ($sha)..." -ForegroundColor Cyan
        & $CscExe /nologo /target:library /platform:x64 /optimize+ `
            /out:$DllFile `
            /r:System.dll `
            /r:System.Core.dll `
            /r:System.Drawing.dll `
            /r:System.Windows.Forms.dll `
            /r:System.Web.Extensions.dll `
            $CsFile

        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $DllFile)) {
            throw "插件离线编译失败 (exit code: $LASTEXITCODE)"
        }
    }

    [System.IO.File]::WriteAllText($CurDllTxt, $DllFile, (New-Object System.Text.UTF8Encoding($false)))

    # Detect local Python interpreter for offline background engine
    $pyCandidates = @(
        (Join-Path $RepoRoot ".venv\Scripts\python.exe"),
        (Join-Path (Split-Path -Parent $RepoRoot) ".venv\Scripts\python.exe")
    )
    $resolvedPy = ""
    foreach ($cand in $pyCandidates) {
        if (Test-Path $cand) {
            $resolvedPy = (Resolve-Path $cand).Path
            break
        }
    }
    if (-not $resolvedPy) {
        $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($cmd) { $resolvedPy = $cmd.Source }
    }
    if ($resolvedPy) {
        [System.IO.File]::WriteAllText($PyCfg, $resolvedPy, (New-Object System.Text.UTF8Encoding($false)))
    }
    return $DllFile
}

if ($Action -eq "Build") {
    $built = Invoke-BuildAddin
    Write-Host "[Rockbell] 离线构建就绪 -> $built" -ForegroundColor Green
    exit 0
}

if ($Action -eq "MountNow") {
    $built = Invoke-BuildAddin
    $pyExe = "python.exe"
    if (Test-Path $PyCfg) {
        $savedPy = (Get-Content $PyCfg -Raw).Trim()
        if ($savedPy -and (Test-Path $savedPy)) { $pyExe = $savedPy }
    }
    Write-Host "[Rockbell] 正在免管理员权限将 Rockbell 热挂载进 SolidWorks 右侧任务窗格..." -ForegroundColor Cyan
    & $pyExe -c "import sys; sys.path.insert(0, r'$RepoRoot'); from rockbell.sw_bridge import SolidWorksBridge; r = SolidWorksBridge().mount_internal_taskpane(r'$RepoRoot', allow_launch=True); print('[Rockbell] 已成功挂载进 SolidWorks 右侧边栏 (code=' + str(r['code']) + ')')"
    if (-not $NoPause) {
        Write-Host ""
        Read-Host "按回车键关闭窗口"
    }
    exit 0
}

# Install and Uninstall write to HKLM\SOFTWARE\SolidWorks\AddIns -> auto-elevate if needed
if (-not (Test-IsAdmin)) {
    Write-Host "[Rockbell] 正在请求 Windows 管理员权限以向 SolidWorks 永久注册开机插件..." -ForegroundColor Yellow
    $argList = "-NoProfile -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`" -Action $Action"
    if ($NoPause) { $argList += " -NoPause" }
    Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Verb RunAs -ArgumentList $argList -Wait
    exit 0
}

if ($Action -eq "Install") {
    $DllFile = Invoke-BuildAddin

    # Clear legacy HKLM add-in GUIDs and stale per-user HKCU COM overrides so HKLM registration takes clean effect
    $regExe = "$env:SystemRoot\System32\reg.exe"
    foreach ($g in $LegacyGuids) {
        & $regExe delete "HKLM\SOFTWARE\SolidWorks\AddIns\$g" /f /reg:64 2>$null | Out-Null
        $oldS = "HKCU:\Software\SolidWorks\AddInsStartup\$g"
        if (Test-Path $oldS) { Remove-Item -Path $oldS -Recurse -Force -ErrorAction SilentlyContinue }
    }
    foreach ($staleSub in @(
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin2",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin3",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin4",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin5",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin6",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin7",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI2",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI3",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI4",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI5",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI6",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI7",
        "HKCU:\Software\Classes\CLSID\$AddinGuid",
        "HKCU:\Software\Classes\CLSID\{EB94E7B2-5C41-4A9E-B832-7F16C2026F66}",
        "HKCU:\Software\Classes\CLSID\{DA94E7B2-5C41-4A9E-B832-7F16C2026E55}",
        "HKCU:\Software\Classes\CLSID\{3CF7F312-91F0-4E77-8C13-53F290C11088}",
        "HKCU:\Software\Classes\CLSID\{2BF6F312-91F0-4E77-8C13-53F290C11F77}",
        "HKCU:\Software\Classes\CLSID\{1AE5F312-91F0-4E77-8C13-53F290C11E66}"
    )) {
        if (Test-Path $staleSub) { Remove-Item -Path $staleSub -Recurse -Force -ErrorAction SilentlyContinue }
    }

    Write-Host "[Rockbell] 正在注册 64 位 COM 组件 (RegAsm /codebase)..." -ForegroundColor Cyan
    & $RegAsmExe $DllFile /codebase /nologo
    if ($LASTEXITCODE -ne 0) {
        throw "RegAsm 注册失败 (exit code: $LASTEXITCODE)"
    }

    $hklmRaw = "HKLM\SOFTWARE\SolidWorks\AddIns\$AddinGuid"
    & $regExe add $hklmRaw /ve /t REG_DWORD /d 1 /f /reg:64 | Out-Null
    & $regExe add $hklmRaw /v "Title" /t REG_SZ /d "Rockbell Studio 离线建模助手与发厂台" /f /reg:64 | Out-Null
    & $regExe add $hklmRaw /v "Description" /t REG_SZ /d "多版本 SolidWorks (2018-2026+) 建模步骤向导、大白话功能秒找、特征树重命名清理、体检与发厂打包右侧任务窗格插件 (100% 离线运行)" /f /reg:64 | Out-Null

    $hkcuKey = "HKCU:\Software\SolidWorks\AddInsStartup\$AddinGuid"
    if (-not (Test-Path $hkcuKey)) {
        New-Item -Path $hkcuKey -Force | Out-Null
    }
    Set-ItemProperty -Path $hkcuKey -Name "(default)" -Value 1 -Type DWord

    Write-Host ""
    Write-Host "==================================================================" -ForegroundColor Green
    Write-Host "  ✅ Rockbell SolidWorks 内嵌右侧任务窗格插件安装完成！" -ForegroundColor Green
    Write-Host "  • 打开 SolidWorks 后，右侧边栏会自动出现并展开 Rockbell 面板" -ForegroundColor White
    Write-Host "  • 全程 100% 本地离线运行，断网/飞行模式下完全正常使用" -ForegroundColor White
    Write-Host "==================================================================" -ForegroundColor Green
}
elseif ($Action -eq "Uninstall") {
    Write-Host "[Rockbell] 正在从 SolidWorks 卸载内嵌任务窗格插件..." -ForegroundColor Cyan
    if (Test-Path $BinDir) {
        Get-ChildItem -Path $BinDir -Filter "RockbellTaskpane*.dll" -ErrorAction SilentlyContinue | ForEach-Object {
            & $RegAsmExe $_.FullName /unregister /nologo | Out-Null
        }
    }
    $regExe = "$env:SystemRoot\System32\reg.exe"
    foreach ($g in (@($AddinGuid) + $LegacyGuids)) {
        & $regExe delete "HKLM\SOFTWARE\SolidWorks\AddIns\$g" /f /reg:64 2>$null | Out-Null
        $hkcuS = "HKCU:\Software\SolidWorks\AddInsStartup\$g"
        if (Test-Path $hkcuS) { Remove-Item -Path $hkcuS -Recurse -Force -ErrorAction SilentlyContinue }
    }
    foreach ($sub in @(
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin2",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin3",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin4",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin5",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin6",
        "HKCU:\Software\Classes\Rockbell.SwTaskpaneAddin7",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI2",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI3",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI4",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI5",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI6",
        "HKCU:\Software\Classes\Rockbell.TaskpaneUI7",
        "HKCU:\Software\Classes\CLSID\$AddinGuid",
        "HKCU:\Software\Classes\CLSID\{EB94E7B2-5C41-4A9E-B832-7F16C2026F66}",
        "HKCU:\Software\Classes\CLSID\{DA94E7B2-5C41-4A9E-B832-7F16C2026E55}",
        "HKCU:\Software\Classes\CLSID\{CF94E7B2-5C41-4A9E-B832-7F16C2026D44}",
        "HKCU:\Software\Classes\CLSID\{BF94E7B2-5C41-4A9E-B832-7F16C2026C33}",
        "HKCU:\Software\Classes\CLSID\{AE94E7B2-5C41-4A9E-B832-7F16C2026B22}",
        "HKCU:\Software\Classes\CLSID\{9D84E7B2-5C41-4A9E-B832-7F16C2026A11}",
        "HKCU:\Software\Classes\CLSID\{3CF7F312-91F0-4E77-8C13-53F290C11088}",
        "HKCU:\Software\Classes\CLSID\{2BF6F312-91F0-4E77-8C13-53F290C11F77}",
        "HKCU:\Software\Classes\CLSID\{1AE5F312-91F0-4E77-8C13-53F290C11E66}",
        "HKCU:\Software\Classes\CLSID\{09D4F312-91F0-4E77-8C13-53F290C11D55}",
        "HKCU:\Software\Classes\CLSID\{F8C4F312-91F0-4E77-8C13-53F290C11C44}",
        "HKCU:\Software\Classes\CLSID\{E7B4F312-91F0-4E77-8C13-53F290C11B33}",
        "HKCU:\Software\Classes\CLSID\{D6A4E312-91F0-4E77-8C13-53F290C11B22}"
    )) {
        if (Test-Path $sub) { Remove-Item -Path $sub -Recurse -Force -ErrorAction SilentlyContinue }
    }
    if (Test-Path $BinDir)  { Remove-Item -Path $BinDir -Recurse -Force -ErrorAction SilentlyContinue }
    Write-Host "✅ 已彻底卸载并清理全部注册表项与本地构建文件。" -ForegroundColor Green
}

if (-not $NoPause) {
    Write-Host ""
    Read-Host "按回车键关闭窗口"
}
