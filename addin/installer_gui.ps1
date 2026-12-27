param(
    [ValidateSet("", "starter", "factory", "guardian", "full")]
    [string]$Preset = "",
    [string]$Modules = "",
    [switch]$NoGui,
    [switch]$InstallSwAddin
)

$ErrorActionPreference = "Stop"
$AddinDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $AddinDir
$CfgPath  = Join-Path $RepoRoot "user_modules.json"
$ManagePs1 = Join-Path $AddinDir "manage_addin.ps1"

$AllIds = @("recipe", "finder", "tree", "poster", "audit", "bom", "export", "viewer3d", "asmdoctor", "guard")
$PresetsMap = @{
    "starter"  = @("recipe", "finder", "tree", "audit")
    "factory"  = @("poster", "audit", "bom", "export", "viewer3d")
    "guardian" = @("audit", "viewer3d", "asmdoctor", "guard")
    "full"     = $AllIds
}

function Normalize-ModuleList([string[]]$raw) {
    $set = @{}
    foreach ($x in $raw) {
        if ($x) { $set[$x.Trim().ToLowerInvariant()] = $true }
    }
    $out = @()
    foreach ($id in $AllIds) {
        if ($set.ContainsKey($id)) { $out += $id }
    }
    return $out
}

function Detect-PresetName([string[]]$norm) {
    $joined = ($norm -join ",")
    foreach ($k in @("starter", "factory", "guardian", "full")) {
        $pk = ((Normalize-ModuleList $PresetsMap[$k]) -join ",")
        if ($pk -eq $joined) { return $k }
    }
    return "custom"
}

function Save-ModuleConfig([string[]]$selectedIds) {
    $norm = Normalize-ModuleList $selectedIds
    if ($norm.Count -eq 0) {
        throw "请至少勾选 1 个需要安装的功能模块。"
    }
    $pName = Detect-PresetName $norm
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $modsJson = ($norm | ForEach-Object { "`"$_`"" }) -join ", "
    $json = @"
{
  "configured": true,
  "active_preset": "$pName",
  "enabled_modules": [$modsJson],
  "updated_at": "$ts"
}
"@
    [System.IO.File]::WriteAllText($CfgPath, $json, (New-Object System.Text.UTF8Encoding($false)))
    return @{ Preset = $pName; Modules = $norm }
}

# Headless CLI mode for scripting or automated installation
if ($NoGui -or $Preset -or $Modules) {
    $targetMods = @()
    if ($Preset) {
        $targetMods = $PresetsMap[$Preset]
    } elseif ($Modules) {
        $targetMods = $Modules -split ","
    } elseif (Test-Path $CfgPath) {
        $existing = Get-Content $CfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $targetMods = @($existing.enabled_modules)
    } else {
        $targetMods = $PresetsMap["starter"]
    }
    $saved = Save-ModuleConfig $targetMods
    Write-Host "[Rockbell] 已保存自选组件配置 ($($saved.Preset)): $($saved.Modules -join ', ')" -ForegroundColor Green
    if ($InstallSwAddin -and (Test-Path $ManagePs1)) {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $ManagePs1 -Action Install -NoPause
    }
    exit 0
}

# Interactive WinForms Graphical Component Installer
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$InitialSet = @{}
if (Test-Path $CfgPath) {
    try {
        $obj = Get-Content $CfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($m in $obj.enabled_modules) { $InitialSet[[string]$m] = $true }
    } catch {}
}
if ($InitialSet.Count -eq 0) {
    foreach ($m in $PresetsMap["starter"]) { $InitialSet[$m] = $true }
}

$Catalog = @(
    @{ Id="recipe";    Grp="01 · 新手建模与急救"; Title="口语化建模步骤向导 (~2MB)"; Desc="大白话新建零件基体 + 连续叠加打孔/圆角/抽壳/阵列，附菜单教学与自动画出" },
    @{ Id="finder";    Grp="01 · 新手建模与急救"; Title="功能秒找 & 孔径公差表 (~1MB)"; Desc="新手大白话反查 SolidWorks 菜单路径 + M2-M12 螺丝孔/轴承/3D 打印公差表" },
    @{ Id="tree";      Grp="01 · 新手建模与急救"; Title="特征树大扫除 (~1MB)"; Desc="自动将拉伸1/切除2重命名为规范工序名，一键安全清理未引用废草图" },
    @{ Id="poster";    Grp="01 · 新手建模与急救"; Title="规格海报 & 纯净四视图 (按需~4MB)"; Desc="直出 1920x1200 工程蓝图海报、无杂线实验报告四视图、材质秒赋与打印估价" },
    @{ Id="audit";     Grp="02 · 体检、BOM 与发厂"; Title="扣分体检 & 交作业急救包 (~2MB)"; Desc="自动排查欠定义草图/英制单位/漏材质/红叉，打包防丢件与低版本 .x_t 急救包" },
    @{ Id="bom";       Grp="02 · 体检、BOM 与发厂"; Title="BOM 与 Excel 双向同步 (按需~2MB)"; Desc="导出结构化 .xlsx BOM 总表，在 Excel 批量改属性后差异对比写回 SW" },
    @{ Id="export";    Grp="02 · 体检、BOM 与发厂"; Title="模板命名 & 发厂加工包 (按需~2MB)"; Desc="按 {代号}_{名称}_{材质}_x{数量} 重命名并按 CNC/钣金/3D打印分文件夹打包" },
    @{ Id="viewer3d";  Grp="03 · 3D 展厅、装配与守护"; Title="3D 展厅 & 制造几何热力图 (按需~6MB)"; Desc="导出断网双击即开的 WebGL 3D 展厅（悬空/射线薄壁/CNC内直角热力）与自动摆平 STL" },
    @{ Id="asmdoctor"; Grp="03 · 3D 展厅、装配与守护"; Title="装配干涉雷达 & 配合急救 (按需~3MB)"; Desc="毫米级穿模体积扫描、红叉配合一键临时压缩试错、漏约束浮动件与紧固件汇总" },
    @{ Id="guard";     Grp="03 · 3D 展厅、装配与守护"; Title="防蓝屏内存哨兵 & 批量转图厂 (常驻~2MB)"; Desc="16G 电脑 SW 内存监测一键释压、去重防崩快照时光机与防爆内存逐件批量转图" }
)

$Form = New-Object System.Windows.Forms.Form
$Form.Text = "Rockbell Studio v1.3 — 功能组件自选安装器"
$Form.Size = New-Object System.Drawing.Size(780, 690)
$Form.StartPosition = "CenterScreen"
$Form.BackColor = [System.Drawing.Color]::FromArgb(243, 244, 246)
$Form.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 9)
$Form.FormBorderStyle = "FixedDialog"
$Form.MaximizeBox = $false

$Hdr = New-Object System.Windows.Forms.Panel
$Hdr.Dock = "Top"
$Hdr.Height = 76
$Hdr.BackColor = [System.Drawing.Color]::FromArgb(17, 24, 39)
$Form.Controls.Add($Hdr)

$LblH1 = New-Object System.Windows.Forms.Label
$LblH1.Text = "ROCKBELL STUDIO · 按需选择要安装的功能模块"
$LblH1.ForeColor = [System.Drawing.Color]::FromArgb(249, 115, 22)
$LblH1.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 12, [System.Drawing.FontStyle]::Bold)
$LblH1.Location = New-Object System.Drawing.Point(20, 13)
$LblH1.AutoSize = $true
$Hdr.Controls.Add($LblH1)

$LblH2 = New-Object System.Windows.Forms.Label
$LblH2.Text = "未勾选模块不加载进内存，网页工作台与 SolidWorks 右侧小栏同步精简（后续随时可增删）"
$LblH2.ForeColor = [System.Drawing.Color]::FromArgb(203, 213, 225)
$LblH2.Location = New-Object System.Drawing.Point(20, 44)
$LblH2.AutoSize = $true
$Hdr.Controls.Add($LblH2)

$PresetBar = New-Object System.Windows.Forms.Panel
$PresetBar.Location = New-Object System.Drawing.Point(18, 86)
$PresetBar.Size = New-Object System.Drawing.Size(728, 42)
$Form.Controls.Add($PresetBar)

$CheckBoxes = @{}
$LblSummary = New-Object System.Windows.Forms.Label

function Update-SummaryText {
    $sel = @()
    foreach ($id in $AllIds) {
        if ($CheckBoxes[$id].Checked) { $sel += $id }
    }
    $p = Detect-PresetName $sel
    $pCn = switch ($p) {
        "starter"  { "新手学习轻量版" }
        "factory"  { "出图与发厂交付版" }
        "guardian" { "防蓝屏守护与装配版" }
        "full"     { "全功能旗舰版" }
        default    { "自定义自由拼装" }
    }
    $LblSummary.Text = "当前已勾选 $($sel.Count) / 10 项功能（模式：$pCn）"
}

function Apply-PresetChecks([string]$pKey) {
    $list = $PresetsMap[$pKey]
    foreach ($id in $AllIds) {
        $CheckBoxes[$id].Checked = ($list -contains $id)
    }
    Update-SummaryText
}

$PresetBtns = @(
    @{ Key="starter";  Txt="新手学习版 (4项)" },
    @{ Key="factory";  Txt="出图发厂版 (5项)" },
    @{ Key="guardian"; Txt="防蓝屏装配版 (4项)" },
    @{ Key="full";     Txt="全功能旗舰版 (10项)" }
)
for ($i = 0; $i -lt $PresetBtns.Count; $i++) {
    $pb = $PresetBtns[$i]
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $pb.Txt
    $b.Size = New-Object System.Drawing.Size(174, 34)
    $b.Location = New-Object System.Drawing.Point(($i * 184), 4)
    $b.BackColor = [System.Drawing.Color]::White
    $b.FlatStyle = "Flat"
    $b.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 8.8, [System.Drawing.FontStyle]::Bold)
    $kCopy = $pb.Key
    $b.Add_Click({ Apply-PresetChecks $kCopy }.GetNewClosure())
    $PresetBar.Controls.Add($b)
}

$ScrollBox = New-Object System.Windows.Forms.Panel
$ScrollBox.Location = New-Object System.Drawing.Point(18, 134)
$ScrollBox.Size = New-Object System.Drawing.Size(728, 422)
$ScrollBox.BackColor = [System.Drawing.Color]::White
$ScrollBox.AutoScroll = $true
$ScrollBox.BorderStyle = "FixedSingle"
$Form.Controls.Add($ScrollBox)

$y = 10
$lastGrp = ""
foreach ($item in $Catalog) {
    if ($item.Grp -ne $lastGrp) {
        $lastGrp = $item.Grp
        $gl = New-Object System.Windows.Forms.Label
        $gl.Text = $lastGrp
        $gl.ForeColor = [System.Drawing.Color]::FromArgb(234, 88, 12)
        $gl.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 8.8, [System.Drawing.FontStyle]::Bold)
        $gl.Location = New-Object System.Drawing.Point(14, $y)
        $gl.AutoSize = $true
        $ScrollBox.Controls.Add($gl)
        $y += 22
    }
    $cb = New-Object System.Windows.Forms.CheckBox
    $cb.Text = "$($item.Title) — $($item.Desc)"
    $cb.Location = New-Object System.Drawing.Point(18, $y)
    $cb.Size = New-Object System.Drawing.Size(680, 28)
    $cb.Checked = $InitialSet.ContainsKey($item.Id)
    $cb.Add_CheckedChanged({ Update-SummaryText })
    $ScrollBox.Controls.Add($cb)
    $CheckBoxes[$item.Id] = $cb
    $y += 32
}

$ChkSwReg = New-Object System.Windows.Forms.CheckBox
$ChkSwReg.Text = "同时编译并注册到 SolidWorks 右侧开机边栏（会请求一次管理员权限）"
$ChkSwReg.Location = New-Object System.Drawing.Point(20, 566)
$ChkSwReg.Size = New-Object System.Drawing.Size(470, 24)
$ChkSwReg.Checked = $false
$Form.Controls.Add($ChkSwReg)

$ChkLaunch = New-Object System.Windows.Forms.CheckBox
$ChkLaunch.Text = "安装完成后立即打开 Rockbell 工作台"
$ChkLaunch.Location = New-Object System.Drawing.Point(20, 592)
$ChkLaunch.Size = New-Object System.Drawing.Size(340, 24)
$ChkLaunch.Checked = $true
$Form.Controls.Add($ChkLaunch)

$LblSummary.Location = New-Object System.Drawing.Point(20, 622)
$LblSummary.Size = New-Object System.Drawing.Size(430, 22)
$LblSummary.ForeColor = [System.Drawing.Color]::FromArgb(5, 150, 105)
$LblSummary.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 9, [System.Drawing.FontStyle]::Bold)
$Form.Controls.Add($LblSummary)
Update-SummaryText

$BtnCancel = New-Object System.Windows.Forms.Button
$BtnCancel.Text = "取消"
$BtnCancel.Size = New-Object System.Drawing.Size(96, 38)
$BtnCancel.Location = New-Object System.Drawing.Point(480, 588)
$BtnCancel.BackColor = [System.Drawing.Color]::White
$BtnCancel.FlatStyle = "Flat"
$BtnCancel.Add_Click({ $Form.Close() })
$Form.Controls.Add($BtnCancel)

$BtnOk = New-Object System.Windows.Forms.Button
$BtnOk.Text = "确认安装所选功能"
$BtnOk.Size = New-Object System.Drawing.Size(160, 38)
$BtnOk.Location = New-Object System.Drawing.Point(586, 588)
$BtnOk.BackColor = [System.Drawing.Color]::FromArgb(234, 88, 12)
$BtnOk.ForeColor = [System.Drawing.Color]::White
$BtnOk.FlatStyle = "Flat"
$BtnOk.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 9.2, [System.Drawing.FontStyle]::Bold)
$BtnOk.Add_Click({
    $chosen = @()
    foreach ($id in $AllIds) {
        if ($CheckBoxes[$id].Checked) { $chosen += $id }
    }
    if ($chosen.Count -eq 0) {
        [System.Windows.Forms.MessageBox]::Show("请至少勾选 1 个需要安装的功能模块！", "Rockbell 安装提示", "OK", "Warning") | Out-Null
        return
    }
    $saved = Save-ModuleConfig $chosen
    if ($ChkSwReg.Checked -and (Test-Path $ManagePs1)) {
        Start-Process -FilePath "powershell.exe" -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$ManagePs1`" -Action Install" -Wait
    }
    if ($ChkLaunch.Checked) {
        $startBat = Join-Path $RepoRoot "start_rockbell.bat"
        if (Test-Path $startBat) {
            Start-Process -FilePath $startBat
        }
    }
    [System.Windows.Forms.MessageBox]::Show("已成功配置并装载 $($saved.Modules.Count) 项功能模块！`n未选模块已彻底隐藏并免除内存加载。", "Rockbell 安装完成", "OK", "Information") | Out-Null
    $Form.Close()
})
$Form.Controls.Add($BtnOk)

[void]$Form.ShowDialog()
