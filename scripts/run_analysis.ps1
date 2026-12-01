#!/usr/bin/env pwsh
# run_analysis.ps1 - 快速运行分析工具的脚本 (Windows PowerShell)

param(
    [string]$Step
)

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Beijing POI business analysis" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$scriptDir = Split-Path -Parent $PSCommandPath
$rootDir = Split-Path -Parent $scriptDir

Push-Location $rootDir

try {
    $args_list = @()
    if ($Step) {
        $args_list += @("--step", $Step)
    }

    Write-Host "Starting analysis..." -ForegroundColor Green
    uv run python -m poi_business.analysis @args_list

    Write-Host ""
    Write-Host "[OK] Analysis completed" -ForegroundColor Green
    Write-Host "  Report: data/processed/analysis_report.html" -ForegroundColor Gray
    Write-Host "  Maps:   data/processed/map_*.html" -ForegroundColor Gray
    Write-Host "  CSV:    data/processed/kde_*.csv, dbscan_*.csv, moran_*.csv" -ForegroundColor Gray
    Write-Host ""
}
finally {
    Pop-Location
}
