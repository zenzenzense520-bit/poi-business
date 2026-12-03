# Beijing POI 商业空间结构分析

基于高德 POI 数据的北京市商业空间结构研究（GIS 本科课程项目）。

## 技术栈

Python 3.11 + uv · PySAL (esda/pointpats) · scikit-learn · scipy · matplotlib · pyproj · folium · streamlit · pydeck

## 项目进度

✅ **已完成**：
- 数据采集：104,513 条唯一 POI（7 大类 103,416 条 + `biz_ext` 消费/评分提取）与 397 座北京运营地铁站
- 数据质检 & EDA
- Step 2: 核密度估计 (KDE)、Step 2.5 平均最近邻 (ANN)、Step 2.7 Ripley's K 多尺度集聚
- Step 3: Moran's I 空间自相关分析
- Step 4: DBSCAN 商圈聚类 & 商圈 A-E 级评级
- Step 5: Folium 地图可视化 & **Streamlit 交互式仪表板** & HTML 综合报告
- **地统计学扩展 (`geostats/`)**：多尺度 EPSG:32650 区域化变量、各向异性/全向半变异函数拟合、SK / OK / UK / KED（径向与地铁可达性外生漂移）/ 指示克里金 (IK) 对比 IDW / RBF、LOOCV / 随机 5 折 / 5 km 空间分块 CV、500→2,611 稀疏密度盲区重建、MAUP 尺度诊断与 10 组出版级图表（见 [outputs/geostats/cross_validation.md](outputs/geostats/cross_validation.md) 与 `outputs/geostats/figures/`）
- 论文摘要初稿：见 [docs/abstract.md](docs/abstract.md)

## 快速开始

> **项目根目录**：请在 `poi_business/`（本 README 所在目录）运行命令。若 Cursor 工作区指向空的 `poi/` 子目录，请切换到上一级。

### 0. 无本地数据时使用样本数据（可选）

```bash
# 将 tests/fixtures 中的样本 POI 复制到 data/processed/
./scripts/bootstrap_sample.sh        # Linux/macOS
.\scripts\bootstrap_sample.ps1       # Windows
```

样本约 200 条 POI，可跑通分析流程；正式研究请使用完整采集数据。

### 1. 数据采集 (可选，已包含样本数据)

```bash
# 采集小范围数据试跑
./scripts/run_crawl.sh --types 06 --limit-grids 2

# 全量采集（需要配置 AMAP_KEY）
./scripts/run_crawl.sh
```

### 2. 数据合并 (可选，已包含处理结果)

```bash
./scripts/run_merge.sh  # -> data/processed/beijing_poi.csv.gz
```

### 3. 运行全流程分析 ⭐

```bash
# 方式一：完整分析（所有步骤）
uv run python -m poi_business.analysis

# 方式二：仅运行指定步骤
uv run python -m poi_business.analysis --step 2  # 仅 KDE
uv run python -m poi_business.analysis --step 3  # 仅 Moran
uv run python -m poi_business.analysis --step 4  # 仅 DBSCAN
uv run python -m poi_business.analysis --step 5  # 仅地图

# 方式三：PowerShell 快捷脚本（Windows）
.\scripts\run_analysis.ps1           # 完整分析
.\scripts\run_analysis.ps1 -Step 2   # 指定步骤
```

### 4. 生成综合分析报告

```bash
uv run python -m poi_business.report
# -> data/processed/analysis_report.html
```

### 5. 启动交互式仪表板

```powershell
.\scripts\run_dashboard.ps1
# 浏览器访问 http://localhost:8501
```

### 6. 地统计学克里金建模与出图扩展（`geostats/`）

先复制 `.env.example` 为 `.env` 并填入你的 `AMAP_KEY`（如仅使用已有格网或测试可跳过第 1 步）：

```bash
# 1. 采集北京运营地铁站点（用于 KED-metro 外生交通漂移）
uv run python -m poi_business.geostats.fetch_metro

# 2. 多尺度区域化变量构建 + 变异函数初诊（500m / 1000m / 2000m）
uv run python -m poi_business.geostats.diagnostics

# 3. 完整克里金求解、LOOCV / 5-Fold / 5km Spatial Block CV、500→2,611 盲区重建与 MAUP 对比
uv run python -m poi_business.geostats.pipeline

# 4. 生成 10 组出版级图表（PNG + 矢量 PDF） -> outputs/geostats/figures/
uv run python -m poi_business.geostats.plotting

# 5. 生成标准三线表 + 10 组插图的课程小论文 Word -> docs/北京商业POI空间结构_地统计学课程小论文.docx
uv run python -m poi_business.geostats.build_paper

# 6. 生成 15 页 16:9 答辩汇报 PPTX（含 QA 审计）与 8 分钟逐句演讲稿/Q&A 手册
uv run python -m poi_business.geostats.build_ppt
uv run python -m poi_business.geostats.build_speech
```

关键方法与汇总指标见 [outputs/geostats/cross_validation.md](outputs/geostats/cross_validation.md)、[outputs/geostats/analysis_summary.json](outputs/geostats/analysis_summary.json)、[课程小论文 Word](docs/北京商业POI空间结构_地统计学课程小论文.docx)、[16:9 答辩汇报 PPTX](docs/北京商业POI空间结构_地统计学课程汇报.pptx) 与 [8 分钟卡秒演讲稿](docs/北京商业POI空间结构_PPT逐句演讲稿_8分钟卡秒版.md)。

仪表板支持按 POI 类型、商圈等级和商圈最少 POI 数筛选，提供空间分布地图、类型统计、
商业类型对比、热度排名、商圈排名表和 CSV 下载。筛选条件变化后，指标、图表和排名会实时重算。
启动前需要先完成分析流程，确保 `dbscan_*.csv` 已生成。

热度排名采用当前筛选结果计算：POI 规模占 60%，空间集中度（最高密度格网占比）占 40%。
该指标用于比较不同商业类型的相对热度，不等同于客流量或营业额。

仪表板还支持调整 DBSCAN 半径和最小样本数；在“商圈评级”表中点击一行，可查看该商圈的详细业态构成。
“数据明细”页的导出按钮会生成 ZIP 文件，包含当前筛选 POI、商圈评级、类型对比 CSV，以及可离线打开的热度图 HTML。

## 输出文件说明

### 分析结果

| 文件 | 说明 |
|------|------|
| `analysis_report.html` | 📊 综合分析报告（包含所有统计和图表） |
| `eda_report.txt` | 数据质检报告 |
| `kde_*.csv` | 各大类核密度估计结果 (7 个) |
| `moran_summary.json` | Moran's I 全局统计 |
| `moran_local_grid.csv` | LISA 局部自相关指数 |
| `dbscan_clusters.csv` | DBSCAN 商圈聚类摘要 |
| `dbscan_labeled.csv` | POI 完整标签 (含聚类 ID) |
| `business_district_ratings.csv` | 商圈评分、等级和原始指标 |

### 交互式地图

| 文件 | 说明 |
|------|------|
| `map_heat_05.html` | 餐饮热力图 |
| `map_heat_06.html` | 购物热力图 |
| `map_heat_08.html` | 体育热力图 |
| `map_heat_09.html` | 医疗热力图 |
| `map_heat_10.html` | 住宿热力图 |
| `map_heat_16.html` | 金融热力图 |
| `map_heat_17.html` | 公司热力图 |
| `map_cluster.html` | 商圈聚类分布 |
| `map_lisa.html` | LISA 显著热点 |

## 分析方法

### Step 2: 核密度估计 (KDE)

使用 `scipy.stats.gaussian_kde` 对各大类 POI 进行密度估计，网格大小 0.005°（≈500m）。

**输出**：
- 密度热点排名
- 空间分布模式

### Step 3: Moran's I 空间自相关

全局 Moran's I 检验 POI 分布的空间聚集程度；
局部 LISA 指数识别热点（HH）、冷点（LL）、异常值（HL/LH）。

**输出**：
- 全局显著性检验 (p < 0.05)
- 局部聚集类型分类

### Step 4: DBSCAN 商圈聚类

在 EPSG:32650 投影坐标下使用欧氏距离（基准参数 eps=300m、min_samples=25）对 POI 聚类，识别商业区块。敏感性分析另比较 500m/800m 与不同 min_samples。

**输出**：
- 商圈中心坐标与范围
- 商圈规模排名 (Top N)
- 主导商业类型

### Step 5: 交互式地图

使用 Folium 生成可交互的 HTML 地图，支持放缩、拖动、查询。

**图层类型**：
- 热力图：POI 密度分布
- 聚类图：商圈边界和中心
- LISA 图：空间异常值

### 商圈评级

评级基于 DBSCAN 商圈结果生成，评分保留 0-100 分并按相对分位划分 A-E 级：

- 规模得分：50%，商圈内 POI 数量
- 业态多样性：30%，商圈覆盖的 POI 大类数量
- 紧凑度：20%，商圈半径的倒数

各项指标使用分位排名，降低超大连锁聚类或异常半径对结果的影响。评级用于相对比较，
不能替代商业客流、营业额等经营数据。

## 目录结构

```
.
├── README.md
├── pyproject.toml           # 项目配置
├── cpp/
│   └── dbscan_benchmark.cpp # 可选 C++ DBSCAN 性能试验
├── scripts/
│   ├── run_crawl.sh        # 数据采集脚本
│   ├── run_merge.sh        # 数据合并脚本
│   ├── run_analysis.sh     # 分析启动脚本 (Linux/macOS)
│   ├── run_analysis.ps1    # 分析启动脚本 (Windows PowerShell)
│   ├── bootstrap_sample.sh # 加载样本数据 (Linux/macOS)
│   ├── bootstrap_sample.ps1 # 加载样本数据 (Windows)
│   └── run_cpp_benchmark.ps1 # C++ 性能试验启动脚本
├── src/poi_business/
│   ├── __init__.py         # 包入口
│   ├── analysis.py         # 分析 CLI 主入口
│   ├── report.py           # 综合报告生成
│   ├── dashboard.py        # Streamlit 交互式仪表板
│   ├── rating.py           # 商圈评分和等级
│   ├── amap_client.py      # 高德客户端
│   ├── crawl.py            # 爬虫逻辑
│   ├── merge.py            # 合并逻辑
│   ├── eda.py              # EDA 报告生成
│   ├── roi.py              # 研究区域定义
│   ├── analysis_modules/   # 分析模块包
│   │   ├── __init__.py
│   │   ├── utils.py        # 数据加载和网格化
│   │   ├── kde.py          # Step 2: 核密度估计
│   │   ├── ann.py          # Step 2.5: 平均最近邻检验
│   │   ├── ripley.py       # Step 2.7: Ripley's K 检验
│   │   ├── moran.py        # Step 3: 空间自相关
│   │   ├── dbscan.py       # Step 4: 商圈聚类
│   │   ├── map.py          # Step 5: 地图可视化
│   │   └── kriging.py      # Step 6: PyKrige 交互专题图入口
│   └── geostats/           # 地统计学扩展包（SK/OK/UK/KED/IK + 变异函数 + MAUP + 出图 + 论文 + 汇报）
│       ├── regionalized.py # EPSG:32650 多尺度区域化变量与地铁可达性协变量
│       ├── fetch_metro.py  # 四叉树自适应抓取地铁站点
│       ├── variography.py  # 分块实验半变异函数与各向异性拟合
│       ├── kriging.py      # cKDTree 局部克里金求解器与对数正态反变换
│       ├── methods.py      # IDW / RBF / SK / OK / UK / KED / IK 统一接口
│       ├── validation.py   # LOOCV / 5-Fold / 5km Spatial Block CV
│       ├── diagnostics.py  # 多尺度变程/块金比/MAUP 初诊
│       ├── pipeline.py     # 地统计端到端建模流水线
│       ├── plotting.py     # 10 组 PNG + PDF 高清图表生成
│       ├── build_paper.py  # 自动化课程小论文 Word 生成器
│       ├── build_ppt.py    # 15 页 16:9 答辩 PPTX 与 QA 审计生成器
│       └── build_speech.py # 8 分钟逐句演讲稿与答辩 Q&A 生成器
├── docs/
│   ├── abstract.md
│   ├── 北京商业POI空间结构_地统计学课程小论文.docx
│   ├── 北京商业POI空间结构_地统计学课程汇报.pptx
│   ├── 北京商业POI空间结构_PPT逐句演讲稿_8分钟卡秒版.md
│   └── 北京商业POI空间结构_PPT逐句演讲稿_8分钟卡秒版.docx
├── outputs/
│   └── geostats/           # 脱密后地统计汇总表、QA 报告、诊断 JSON 与 10 组图表
├── data/
│   ├── raw/
│   │   ├── chunks/         # 原始 API 响应分页数据
│   │   └── progress.json   # 采集进度记录
│   └── processed/          # 处理后的数据和输出
│       ├── beijing_poi.csv.gz    # 合并后数据集
│       ├── analysis_report.html  # 综合报告
│       ├── kde_*.csv             # KDE 结果
│       ├── map_*.html            # 地图
│       ├── moran_*.json/csv      # Moran 结果
│       └── dbscan_*.csv          # DBSCAN 结果
└── tests/
    ├── fixtures/            # 样本 POI（可入库，用于试跑）
    └── test_*.py            # 单元测试
```

## 技术细节

### 网格参数

- 网格边长：0.005° ≈ 500m（需要精度更高可调小）
- 研究区域：北京市中心六区 + 外围区县
- 坐标系：WGS84 (EPSG:4326)

### DBSCAN 参数

- 距离度量：EPSG:32650 投影坐标下的欧氏距离（单位：米）
- eps：300m（敏感性分析同时比较 500m、800m）
- min_samples：25（敏感性分析同时比较 10、15）
- 算法：ball_tree

敏感性结果见 `data/processed/dbscan_sensitivity.csv`，包含聚类数、噪声率、最大聚类占比和中位商圈半径。

### C++ 性能试验（可选）

项目额外提供了一个独立的 C++11 DBSCAN 基准程序，用于和 Python 结果比较，不参与默认分析流程：

```powershell
.\scripts\run_cpp_benchmark.ps1
.\scripts\run_cpp_benchmark.ps1 -EpsMeters 500 -MinSamples 15
```

程序读取 `data/processed/dbscan_labeled.csv`，输出点数、聚类数、噪声率、最大聚类占比和耗时。
当前 Windows 环境需要先安装 MinGW `g++` 或 LLVM `clang++`；没有编译器时脚本会明确提示，不影响 Python 流程。

已在 Dev-C++ GCC 4.9.2 上实测：300m/25 处理 103,416 个点耗时约 0.77 秒，得到 564 个聚类；
500m/15 耗时约 0.80 秒，得到 181 个聚类。C++ 试验使用北京局部等距米制近似，结果用于性能对照，
论文和正式分析仍以 Python 的 EPSG:32650 投影结果为准。

### 商圈评级参数

- 评分范围：0-100
- 评级：A（前 10%）、B（10%-25%）、C（25%-50%）、D（50%-75%）、E（后 25%）
- 输出：`data/processed/business_district_ratings.csv`

### 数据采集限制

- 限速：QPS 3.0（防风控）
- 断点续传：支持（progress.json 记录）
- POI 大类：7 种（餐饮/购物/体育/医疗/住宿/金融/公司）

## 依赖管理

```bash
# 查看依赖
cat pyproject.toml

# 添加新依赖
uv add <package_name>

# 同步环境
uv sync
```

## 许可与引用

- 数据源：高德地图 (Amap)
- 课程：GIS 本科课程项目
- 作者：

## 故障排查

### Q: 运行时报 `No module named 'poi_business'`
A: 确保在项目根目录执行，且已运行 `uv sync` 初始化环境

### Q: API 配额用尽
A: 等待或更换 API Key，重新运行采集脚本即可断点续传

### Q: Windows 中文显示乱码
A: 已处理 UTF-8 编码，若仍有问题请确保 Python 版本 >= 3.11
