# 风电场偏航优化可视化系统

> **📦 迁入说明（2026-09-19）**：本目录是原独立仓库 `sunccchengze/wind_farm_viz` 的**整树迁入**（含全部 182 个提交历史），
> 现属 `Dachuang-SZLS` 仓库的 `viz/` 子目录，与数字孪生 `twin/` 平级；原仓库由用户删除。
> - 下文所有命令的当前目录都是**本目录**（先 `cd viz`）；
> - 下文提到的分支名（如 `arena/01a012f1-wind-farm-viz`）与 8 位 SHA 属原仓库，对照表见 `../docs/12_附件_wind_farm_viz_commit_map.tsv`；
> - 原仓 `技能库&准则/`（-SKILL- 仓库整份拷贝，410 MB）**未迁入**，其中 7 份项目相关 md 曾保留在 `skills-notes/`（2026-09-21 起随个人材料迁至 `../materials/孙承泽/学习计划与Agent准则/skills-notes/`）；精选技能在 `../skills/`；
> - Cloudflare Pages 项目需重新连接到本仓（Root directory `viz`，输出 `site`），见 `../docs/12` §4.2；
> - 封板状态（v1.3-final）、FREEZE 边界与数据口径**原样有效**，除本两段说明与下方「团队成员」一行（2026-09-21 按 `../docs/decisions/ADR-2026-002` 更正分工）外未改动任何原文。
>
> **📤 迁出说明（2026-09-21）**：本目录里**不属于平台本体的个人材料与队友交付件**已按人 `git mv` 到 `../materials/`，`viz/` 从 574 个文件减为 468 个，只剩平台运行 / 复现所需：
> - → `../materials/孙承泽/`：`8.23组会*.md/.pptx`、`generate_823_pptx.py`、`暑期总结汇报_5分钟逐字口播稿_最终版.md`、`风电场偏航优化可视化260809.pptx`、`孙承泽原版微调_*.pptx`（`用户原版_*.pptx` 与之逐字节相同，迁入后按用户指示删除）、`王牌PPT.pptx`、`generate_ace_deck.py`、`scientific_{cfd,bar}_fig.png`、`jimeng-*.mp4`、`Figure1_Wake_Steering_Mechanism.psd`、`generate_figure_psd.py`、`PS_STUDY_DAY1_FOUNDATIONS.md`、`14_DAYS_MASTER_PLAN.md`、自学白皮书 `.md` + 练习册 + `images/` + `pdf/` + `whitepaper_src/`、`pocket-orbit/` + `给承泽·请先打开这个.md`、三份专家团报告 `.md`、`skills-notes/`；
> - → `../materials/洪祖名/`：`20260810洪/`（目录名不变）；
> - → `../materials/袁夫达/`：`建模与数据生成(1).docx`（迁入后去掉下载后缀）；
> - → `../materials/集体/`：`20260329-大创申请书-终版(1).docx`（迁入后去掉下载后缀，现为 `…终版.docx`）；
> - `_archive/*/20260808/` 内的队友交付件与群聊纪要亦已迁出并去重，台账见 `_archive/MANIFEST.md` 末节；
> - **随之改动的代码只有两处一行**：`generate_nature_figures.py` 与 `generate_nature_figures_extended.py` 读取 PPO 轨迹的路径改为 `../materials/洪祖名/20260810洪/extracted/ppo_eval_traces.json`；
> - `site/` 与两道门禁（`check_contract.py` / `verify_all_pages.py`）不依赖上述任何文件，迁出后复跑均通过；`site/assets/media/bg.mp4`、`site/assets/fonts/songti-sc-black.ttf` 是站内自有副本，未受影响；根目录 `songti-sc-black.ttf` 因被 `scripts/nature/setup_style.py` 使用而保留。
> - `HANDOFF.md`、`.learnings/` 等历史文档中出现的旧路径（如 `20260810洪/`、`王牌PPT.pptx`）是当时的记录，不再回改，按上面的对照即可找到。

西安交通大学 · 能源与动力工程学院 · 大学生创新训练项目
可视化与交互系统模块负责人：孙承泽 ｜ 指导教师：李良星 副教授
项目负责人：厉今飞（AI 模块）｜ 团队成员：袁夫达（建模与 FLORIS 数据）· 田铭雨（Fluent CFD 仿真）· 洪祖名（优化控制与 PPO）

> **最终封板**：网页于 2026-08-19 完成 `v1.3-final` 验收。现役 15 页不再继续视觉改版；最终维护边界见 `HANDOFF_NEXT_AGENT.md` 与 `FREEZE.md`。

---

## 两个形态

| 形态 | 状态 | 入口 |
|---|---|---|
| 纯静态演示系统（`site/`，15 页） | **最终封板产品**，Cloudflare Pages 部署 | https://wind-farm-viz.pages.dev/ |
| Streamlit 应用（`app.py` + `pages/`，10 页） | 留档本地工具，离线探索与答辩断网备胎 | 本地 `streamlit run app.py` |

静态站零后端：数据经构建脚本注入 `assets/data*.js`，浏览器内双线性插值（`assets/js/interp.js`），Plotly.js / three.js 出图。

## 静态站页面（15 页）

| 页面 | 文件 | 一句话 |
|---|---|---|
| 主页 | `index.html` | 鼠标耦合 3×3 数字风洞、项目入口与审计 KPI |
| 尾流分析 | `wake.html` | 偏航角滑块联动尾流云图与功率 |
| 优化结果 | `optimization.html` | 0° vs +25° 对比，含速度场与功率分解 |
| 优化求解器 | `solver.html` | 任意风速实时搜索最优偏航角，算法开销对比表（实测） |
| Dashboard | `dashboard.html` | 数据-物理-控制一屏总控 |
| 3D 风电场 | `3d_farm.html` | 九机 three.js 场景，转子旋转与尾流偏转 |
| 3D 尾流曲面 | `3d_surface.html` | 三维速度曲面 |
| 3D 体渲染 | `3d_volume.html` | 尾流低速泡等值面 |
| 热力矩阵 | `heatmap.html` | 偏航角 × 风速增益矩阵 |
| 数据总览 | `overview.html` | 全工况表与分解曲线 |
| POD 降阶 | `pod.html` | 模态能量 76.4% / 21.6%，前 2 阶累计 98.0%（97.97%） |
| 3×3 阵列优化 | `array.html` | 统一 +14.87% / 逐排贪心 +24.04%（**2026-12-17 起 3×3 旧口径封存**，见 `figures_nature/QUARANTINE.md`，禁入 1×3 与论文） |
| 功率需求跟踪 | `power_tracking.html` | 目标功率反求偏航角 |
| 模型精度 | `model.html` | XGBoost 图源级佐证（仓内复现资产待补） |
| 统一数据接口 | `interface.html` | 三组数据契约与接入状态 |

> 风向扫描 CSV、生成脚本与 Nature 风玫瑰图继续作为科研留档保留，但不再进入现役网页导航。

## 快速开始

```bash
# 静态站本地预览（零依赖）
python3 -m http.server 8000 --bind 0.0.0.0 --directory site

# 最终部署门禁（任一失败均禁止部署）
python3 site/check_contract.py
python3 site/verify_all_pages.py

# Streamlit 留档工具
pip install -r requirements.txt
streamlit run app.py
```

## 数据管道

```bash
python generate_data.py             # 两台串列 8 m/s × 13 偏航 → cases.csv + fields/
python generate_multiwind_data.py   # 4 风速 × 13 偏航 → cases_multi.csv
python generate_3d_data.py          # 5 偏航 × 9 高度层 → fields_3d/
python generate_array_data.py       # 3×3 阵列统一偏航 → cases_array.csv
python generate_array_independent.py# 阵列逐排贪心优化 → array_independent_result.json
python generate_windrose_data.py    # 12 风向 × 4 风速 × 13 偏航 → cases_windrose*.csv
python pod_analysis.py              # POD/SVD 分解 → pod_results/
python site/build_data.py           # csv/json → site/assets/data.js(纯标准库)
python site/build_3d_data.py        # npz → site/assets/data_3d.js
python site/check_contract.py       # 契约自检(部署前必跑,退出码非 0 禁部署)
python site/benchmark_solver.py     # solver 页算法对比表复跑口径
```

## 数据契约（三组接口，字段形状不可变更）

### 仿真组：`cases.csv` / `fields/case_XXXX.npz` / `fields_3d/yaw_±XX.npz`

| 变量 | 形状 | 单位 | 说明 |
|---|---|---|---|
| x / y | (128,) / (64,) | m | 顺风 / 横向坐标 |
| u | (64, 128) | m/s | 轮毂高度水平截面风速（绝对风速，不归一化） |
| 3D 版 | x(64,) y(32,) z(9,)，u(9,32,64) | m/s | 20~180 m 九层 |

### 控制组：`optimizer_result.json` 与功率跟踪函数

`find_yaw_for_target(target_power, U_inf) -> (best_yaw, actual_power, error_pct)`，放入 `surrogate_model.py` 覆盖同名函数即可被留档页自动调用；静态站等价契约见下。

### AI 组：`predict_power`

- Python（留档）：`predict_power(yaw_angle, U_inf) -> (p1, p2)` kW
- JS（静态站 `assets/js/interp.js`）：`predict_power(yaw, U) -> {p1, p2, ptot, outOfRange, reasons}`，可信域 6~12 m/s、±30°，越界自动提示

## 当前数据口径（2026-08-19 最终封板复核）

| 项 | 口径 |
|---|---|
| 仿真来源 | FLORIS 4.6.6 默认配置：GCH（gauss 速度/偏转 + 二次转向 + 偏航附加恢复 + 横向速度） |
| 风机 | NREL 5MW（额定 5 MW @ 11.4 m/s，轮毂 90 m，转子标称 126 m） |
| 两台串列 | 间距 5D，8 m/s，TI 6%：最优 +25°，全场 +8.13%（本地复现偏差 < 0.01 kW） |
| 3×3 阵列 | 第一排偏航 +14.87%、前两排接力 +22.73% (9935 kW)、逐排贪心 [30/20/0]° +24.04%（Row 均速 7.97 / 5.10 / 5.31 m/s）——**3×3 旧口径，2026-12-17 封存**（`figures_nature/QUARANTINE.md`），仅存档 |
| POD | 前 2 阶累计 97.97%（模态 0 偶极子 76.4%，模态 1 恢复 21.6%） |
| 风玫瑰（两台串列） | 仅 270° 正对扇区有收益；等权 ΔAEP +0.51%，西风 30% 示例 +1.97% |
| 风玫瑰（3×3 阵列） | 12 风向双通道贪心（7536 次求解）：8 扇区非零——轴向 90°/270° +24.0% 级、列轴 0°/180° +21.6%、晶格对角 60°/120°/240°/300° +10.7~11.3%；等权 ΔAEP +8.86%，西风 30% 示例 +11.37%（8 m/s 口径） |
| PPO 闭环 | 200 独立测试回合实测稳态 MAE = 0.523% (< 1.2%)、平均调节时间 = 0.944 s (~0.8 s)、稳态零抖动（4 维契约权重 55 KB） |
| 模型精度证据边界 | XGBoost 交付图源已纳入网页；原始训练压缩包未纳入仓库，因此不承诺仓内完整重训 |

数据来源、可信域和假设直接写入对应页面的图注与边界说明；全部数字的复算口径见 `.learnings/AUDIT_20260810.md`（审计台账）。

## 依赖

`requirements.txt` 已锁定验证区间：Python 3.11（审计复核环境）与 3.13（开发机），FLORIS 钉死 4.6.6（API 敏感），其余给出已验证上下限。静态站 `site/` 不依赖任何 Python 包。

## 仓库治理

- 当前固定工作分支：`arena/01a012f1-wind-farm-viz`；历史会话分支只作追溯；**永不 merge 到 `main`**。Cloudflare Pages 的生产分支需在控制台单独核对，不以旧文档中的分支名为准。
- 网页已最终冻结；当前交接以 `HANDOFF_NEXT_AGENT.md` 和 `FREEZE.md` 为准，`HANDOFF.md` 与 `.learnings/SESSION_ARCHIVE_20260810.md` 仅作历史索引。
- 后续只允许修复明确运行错误、死链、数据错误、安全问题或文字溢出；任何数字改动必须附复算路径并重跑两道门禁。
