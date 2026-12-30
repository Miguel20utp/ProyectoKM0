$ErrorActionPreference = "Stop"

$projectPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $projectPython) {
    $pythonCommand = $projectPython
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $pythonCommand = "python"
} else {
    throw "No se encontró Python. Activa el entorno virtual del proyecto y vuelve a ejecutar este script."
}

& $pythonCommand -m PyInstaller --clean --noconfirm (Join-Path $PSScriptRoot "KM0.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller terminó con error $LASTEXITCODE."
}

Write-Host "Ejecutable creado en: $(Join-Path $PSScriptRoot 'dist\KM0\KM0.exe')"
