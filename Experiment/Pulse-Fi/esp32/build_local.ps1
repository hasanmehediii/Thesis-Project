param(
    [ValidateSet('transmitter', 'receiver', 'both')][string]$Project = 'both',
    [string]$IdfPath = 'D:\esp\v6.1\esp-idf',
    [string]$ToolsPath = 'D:\Espressif\tools'
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:IDF_PATH = $IdfPath
$env:IDF_TOOLS_PATH = $ToolsPath
$env:IDF_PYTHON_ENV_PATH = Join-Path $ToolsPath 'python\v6.1\venv'
$env:ESP_IDF_VERSION = '6.1'
$env:IDF_VERSION = '6.1'
$env:IDF_CCACHE_ENABLE = '0'
$env:CCACHE_DISABLE = '1'
$env:ESP_ROM_ELF_DIR = Join-Path $ToolsPath 'esp-rom-elfs\20241011'
# Trust only this SDK checkout for child build processes; do not alter global Git settings.
$idfGitCount = if ($env:GIT_CONFIG_COUNT) { [int]$env:GIT_CONFIG_COUNT } else { 0 }
Set-Item -Path "env:GIT_CONFIG_KEY_$idfGitCount" -Value 'safe.directory'
Set-Item -Path "env:GIT_CONFIG_VALUE_$idfGitCount" -Value $IdfPath
$env:GIT_CONFIG_COUNT = [string]($idfGitCount + 1)
$firmwareBins = @(
    (Join-Path $env:IDF_PYTHON_ENV_PATH 'Scripts'),
    (Join-Path $ToolsPath 'cmake\4.0.3\bin'),
    (Join-Path $ToolsPath 'ninja\1.12.1'),
    (Join-Path $ToolsPath 'xtensa-esp-elf\esp-15.2.0_20251204\xtensa-esp-elf\bin'),
    (Join-Path $ToolsPath 'esp32ulp-elf\2.38_20240113\esp32ulp-elf\bin')
)
foreach ($firmwareBin in $firmwareBins) {
    if (-not (Test-Path -LiteralPath $firmwareBin -PathType Container)) { throw "Tool directory missing: $firmwareBin" }
}
$env:PATH = ($firmwareBins -join ';') + ';' + $env:PATH
$firmwarePython = Join-Path $env:IDF_PYTHON_ENV_PATH 'Scripts\python.exe'
$idfEntry = Join-Path $IdfPath 'tools\idf.py'
$firmwareCxx = Join-Path $ToolsPath 'xtensa-esp-elf\esp-15.2.0_20251204\xtensa-esp-elf\bin\xtensa-esp32-elf-g++.exe'
& $firmwareCxx -std=c++17 -I (Join-Path $PSScriptRoot 'common') -fsyntax-only (Join-Path $PSScriptRoot 'tests\test_acquisition.cpp')
if ($LASTEXITCODE -ne 0) { throw 'Acquisition logic static assertions failed.' }
Write-Output 'Acquisition logic: 10 compiler-evaluated assertions passed.'
$firmwareProjects = if ($Project -eq 'both') { @('transmitter', 'receiver') } else { @($Project) }
foreach ($firmwareProject in $firmwareProjects) {
    & $firmwarePython $idfEntry -C (Join-Path $PSScriptRoot $firmwareProject) build
    if ($LASTEXITCODE -ne 0) { throw "$firmwareProject build failed with exit code $LASTEXITCODE" }
}
