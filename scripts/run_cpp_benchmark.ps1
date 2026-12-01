#!/usr/bin/env pwsh
# Optional C++ DBSCAN benchmark. Python remains the production pipeline.

param(
    [int]$EpsMeters = 300,
    [int]$MinSamples = 25
)

$scriptDir = Split-Path -Parent $PSCommandPath
$rootDir = Split-Path -Parent $scriptDir
$source = Join-Path $rootDir "cpp\dbscan_benchmark.cpp"
$buildDir = Join-Path $rootDir "build"
$binary = Join-Path $buildDir "dbscan_benchmark.exe"
$input = Join-Path $rootDir "data\processed\dbscan_labeled.csv"

Push-Location $rootDir
try {
    $compiler = Get-Command g++ -ErrorAction SilentlyContinue
    if (-not $compiler) {
        $compiler = Get-Command clang++ -ErrorAction SilentlyContinue
    }
    if (-not $compiler) {
        $devCppCompiler = "C:\Program Files (x86)\Dev-Cpp\MinGW64\bin\g++.exe"
        if (Test-Path $devCppCompiler) {
            $compiler = Get-Item $devCppCompiler
        }
    }
    if (-not $compiler) {
        Write-Error "No C++ compiler found. Install MinGW g++ or LLVM clang++ first."
        exit 1
    }
    if (-not (Test-Path $input)) {
        Write-Error "Missing input: $input. Run the Python analysis first."
        exit 1
    }

    New-Item -ItemType Directory -Force -Path $buildDir | Out-Null
    $compilerPath = $compiler.Source
    if (-not $compilerPath) { $compilerPath = $compiler.FullName }
    & $compilerPath -std=c++11 -O2 $source -o $binary
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $binary $input $EpsMeters $MinSamples
}
finally {
    Pop-Location
}