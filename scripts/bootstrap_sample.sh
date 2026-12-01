#!/usr/bin/env bash
# 将 tests/fixtures 中的样本 POI 复制到 data/processed/，便于无完整数据时试跑分析流程。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FIXTURE="$ROOT/tests/fixtures/beijing_poi_sample.csv"
OUT="$ROOT/data/processed/beijing_poi.csv.gz"

if [[ ! -f "$FIXTURE" ]]; then
  echo "[ERROR] 样本文件不存在: $FIXTURE" >&2
  exit 1
fi

mkdir -p "$ROOT/data/processed"
uv run python -c "
import gzip, shutil
from pathlib import Path
root = Path('$ROOT')
src = root / 'tests/fixtures/beijing_poi_sample.csv'
dst = root / 'data/processed/beijing_poi.csv.gz'
with open(src, 'rb') as f_in, gzip.open(dst, 'wb') as f_out:
    shutil.copyfileobj(f_in, f_out)
print(f'[OK] {src.name} -> {dst}')
"
echo "[OK] 样本数据已就绪: $OUT"
echo "运行分析: uv run python -m poi_business.analysis"
