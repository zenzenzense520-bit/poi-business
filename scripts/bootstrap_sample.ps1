# 将 tests/fixtures 中的样本 POI 复制到 data/processed/，便于无完整数据时试跑分析流程。
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Fixture = Join-Path $Root "tests\fixtures\beijing_poi_sample.csv"
$OutDir = Join-Path $Root "data\processed"
$OutFile = Join-Path $OutDir "beijing_poi.csv.gz"

if (-not (Test-Path $Fixture)) {
    Write-Error "样本文件不存在: $Fixture"
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
uv run python -c @"
import gzip
from pathlib import Path
import shutil

root = Path(r'$Root')
src = root / 'tests' / 'fixtures' / 'beijing_poi_sample.csv'
dst = root / 'data' / 'processed' / 'beijing_poi.csv.gz'
with open(src, 'rb') as f_in, gzip.open(dst, 'wb') as f_out:
    shutil.copyfileobj(f_in, f_out)
print(f'[OK] {src.name} -> {dst}')
"@

Write-Host "[OK] 样本数据已就绪: $OutFile"
Write-Host "运行分析: uv run python -m poi_business.analysis"
