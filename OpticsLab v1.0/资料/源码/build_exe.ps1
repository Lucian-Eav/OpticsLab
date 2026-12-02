$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $buildPython = if (Test-Path -LiteralPath '.venv\Scripts\python.exe') { '.\.venv\Scripts\python.exe' } else { 'python' }
    & $buildPython -m PyInstaller --windowed --onedir --noupx --icon 'src/assets/opticslab.ico' --add-data 'src/assets/formulas.zip;src/assets' --name 'OpticsLab v1.0' OpticsLab.py
    if ($LASTEXITCODE -ne 0) { throw 'Build failed. Install PyInstaller in the Python environment used for the build.' }
} finally {
    Pop-Location
}
