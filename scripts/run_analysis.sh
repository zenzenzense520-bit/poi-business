#!/bin/bash
# run_analysis.sh - 快速运行分析工具的脚本

set -e

echo "=========================================="
echo "北京商业 POI 空间结构分析工具"
echo "=========================================="

cd "$(dirname "$0")"

# 解析参数
STEP=""
if [ -n "$1" ]; then
    STEP="--step $1"
fi

# 运行分析
echo "开始分析..."
uv run python -m poi_business.analysis $STEP

echo ""
echo "✓ 分析完成！"
echo "  报告: data/processed/analysis_report.html"
echo "  地图: data/processed/map_*.html"
echo "  CSV:  data/processed/kde_*.csv, dbscan_*.csv, moran_*.csv"
echo ""
