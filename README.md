# Beijing POI 商业空间结构分析

基于高德 POI 数据的北京市商业空间结构研究。

## 技术栈

Python 3.11 + uv · geopandas · PySAL(esda/splot/pointpats) · PyKrige · scikit-learn · folium/keplergl

## 数据采集

通过高德 Web 服务 API（`/v3/place/polygon`）按"研究区域网格 × POI 大类"全量抓取：

- 研究区域：`city`（中心六区）
- 网格边长：默认 0.05°（约 5.5km），可调小提高覆盖精度
- POI 大类：餐饮/购物/体育休闲/医疗/住宿/金融保险/公司企业

### 限速与断点续传

- 限速：QPS 默认 3.0，串行请求防风控
- 重试：网络错误指数退避（1/2/4/8s）
- 断点：原始响应分页落盘 `data/raw/chunks/`，进度 `progress.json`，
  已完成的 (网格, 类型) 重跑自动跳过；配额用尽后重跑即可续传
- API Key 存于 `.env`

## 使用

```bash
# 1. 配置 Key（.env）
AMAP_KEY=your_amap_key

# 2. 抓取（小范围试跑）
./scripts/run_crawl.sh --types 06 --limit-grids 2

# 3. 全量抓取（默认 city + 全部商业大类）
./scripts/run_crawl.sh

# 4. 合并去重 -> data/processed/beijing_poi.csv.gz
./scripts/run_merge.sh

# 5. 空间统计与地统计学克里金插值分析
uv run python -m poi_business.analysis                          # 全流程分析
uv run python -m poi_business.analysis --step 6                 # Step 6: 地统计学克里金空间插值 (默认网格对数商业密度 & 业态多样性)
uv run python -m poi_business.analysis --step 6 --kriging-col cost  # 按连续商业属性 (如人均消费 cost / 评分 rating) 执行克里金插值
```

## 空间分析与地统计学模块

- **Step 2.5 平均最近邻 (ANN)** (`analysis_modules/ann.py`)：KD-Tree 最近邻距离比与蒙特卡洛置换检验
- **Step 2.7 Ripley's K 多尺度集聚** (`analysis_modules/ripley.py`)：L(t) 变换与多距离段空间集聚峰值识别
- **Step 6 地统计学克里金插值 (Kriging)** (`analysis_modules/kriging.py`)：
  - **区域化变量构建**：支持点位连续商业属性（人均消费 `cost`、评分 `rating`）与网格化商业活力指标（对数密度 `log_density`、Shannon 业态多样性指数 `shannon_diversity`）
  - **理论变差函数自动遴选**：通过 5 折交叉验证（RMSE / MAE / R² / ME / MSDR）自动对比球状（Spherical）、指数（Exponential）、高斯（Gaussian）模型，提取块金值（Nugget $C_0$）、基台值（Sill $C_0+C$）、变程（Range $a$）与块基比（$C_0/(C_0+C)$）
  - **普通克里金 (OK) & 泛克里金 (UK)**：输出空间最优无偏预测场、克里金估计方差/标准误（空间不确定性分布）及交互式专题地图 (`kriging_map.html`)

## 目录结构

```
src/poi_business/
  amap_client.py          # 高德客户端：限速 + 指数退避重试
  roi.py                  # 研究区域网格切分 + POI 大类定义
  crawl.py                # 主抓取：断点续传 + 失败记录
  merge.py                # chunks 合并去重为统一数据集 (含 biz_ext 定量属性提取)
  analysis.py             # 商业空间结构分析 CLI 主入口
  analysis_modules/
    ann.py                # Step 2.5 平均最近邻检验
    ripley.py             # Step 2.7 Ripley's K 多尺度空间集聚
    kriging.py            # Step 6 地统计学变差函数拟合与克里金空间插值
    utils.py              # 数据加载与空间网格化工具
data/raw/                 # 原始响应与进度（不入库）
data/processed/           # 合并后的分析数据集与插值输出（不入库）
scripts/                  # 启停脚本
```
