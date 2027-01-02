$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { $python = (Get-Command python -ErrorAction Stop).Source }
$version = & $python -c "from taller_bicicletas import __version__; print(__version__)"
if ($LASTEXITCODE -ne 0 -or -not $version) { throw "No se pudo leer la versión de KM0." }

$iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if (-not $iscc) {
    $programRoots = @("${env:ProgramFiles(x86)}", "$env:ProgramFiles") | Where-Object { $_ -and (Test-Path -LiteralPath $_) }
    $candidates = foreach ($root in $programRoots) {
        Get-ChildItem -LiteralPath $root -Directory -Filter "Inno Setup*" -ErrorAction SilentlyContinue |
            ForEach-Object { Join-Path $_.FullName "ISCC.exe" }
    }
    $isccPath = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $isccPath) { throw "No se encontró Inno Setup (ISCC.exe). No se generó el instalador." }
} else { $isccPath = $iscc.Source }

$exe = Join-Path $PSScriptRoot "dist\KM0\KM0.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "Primero construye el ejecutable con construir_windows.ps1." }
& $isccPath "/DAppVersion=$version" (Join-Path $PSScriptRoot "instalador\KM0.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup terminó con error $LASTEXITCODE." }
Write-Host "Instalador creado en: $(Join-Path $PSScriptRoot "dist\KM0-Instalador-$version.exe")"
