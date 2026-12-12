#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root 'backend'
$release = Join-Path $root 'dist-release\OpticsLab-win64'
$work = Join-Path $root 'build\portable'
$python = $env:OPTICSLAB_PYTHON
if (!$python) { $python = @("$root\.venv\Scripts\python.exe", "$root\backend\.venv\Scripts\python.exe", (Join-Path (Split-Path $root) '.venvs\opticslab\Scripts\python.exe')) | Where-Object { Test-Path $_ } | Select-Object -First 1 }
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"

function Invoke-BuildStep([string]$Directory, [string]$Program, [string[]]$Arguments) {
    Push-Location -LiteralPath $Directory
    try {
        & $Program @Arguments
        if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
    } finally { Pop-Location }
}

Invoke-BuildStep "$root\web" npm.cmd @('run','typecheck')
Invoke-BuildStep "$root\web" npx.cmd @('vite','build')
Invoke-BuildStep "$root\src-tauri" cargo @('build','--release','--features','custom-protocol')
New-Item -ItemType Directory -Force -Path $work,$release | Out-Null
$options = @('-m','PyInstaller','--onedir','--noconfirm','--name','opticslab-backend',
    '--paths',$source,'--specpath',$work,'--workpath',"$work\cache",'--distpath',"$work\dist",
    '--add-data',"$source\src\assets;src/assets")
if (Test-Path -LiteralPath "$source\src\views\assets") {
    $options += @('--add-data',"$source\src\views\assets;src/views/assets")
}
foreach ($module in 'tkinter','matplotlib','PyQt5.QtWebEngine','PyQt5.QtWebEngineWidgets','tests','IPython','notebook','pytest') {
    $options += @('--exclude-module',$module)
}
$options += "$source\src\backend\entry.py"
Invoke-BuildStep $source $python $options
$sidecar = Join-Path $release 'sidecar'
if (Test-Path -LiteralPath $sidecar) {
    $resolved = (Resolve-Path -LiteralPath $sidecar).ProviderPath
    if ($resolved -ne $sidecar -or ((Get-Item -LiteralPath $resolved).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected sidecar path: $resolved"
    }
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
Move-Item -LiteralPath "$work\dist\opticslab-backend" -Destination $sidecar
Copy-Item -LiteralPath "$root\src-tauri\target\release\opticslab.exe" -Destination "$release\OpticsLab.exe" -Force
@'
OpticsLab | Windows x64
请完整解压后双击 OpticsLab.exe。保留同目录下的 sidecar 文件夹，无需安装 Python。
需要 Microsoft Edge WebView2 运行时。请勿从压缩包内启动。
可在 PowerShell 中运行 .\创建桌面快捷方式.ps1。移动目录后请重新创建快捷方式。
'@ | Set-Content -LiteralPath "$release\README.txt" -Encoding UTF8
@'
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'OpticsLab.lnk'))
$link.TargetPath = Join-Path $PSScriptRoot 'OpticsLab.exe'
$link.WorkingDirectory = $PSScriptRoot
$link.Save()
'@ | Set-Content -LiteralPath "$release\创建桌面快捷方式.ps1" -Encoding UTF8
Write-Host "Portable release: $release"
