#!/usr/bin/env pwsh
# Windows PowerShell 启动 Streamlit 仪表板

$scriptDir = Split-Path -Parent $PSCommandPath
$rootDir = Split-Path -Parent $scriptDir
Push-Location $rootDir

try {
    uv run streamlit run src/poi_business/dashboard.py
}
finally {
    Pop-Location
}