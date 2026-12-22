# 孙承泽 · 可视化与数字孪生模块 · 个人材料与工作资产

> 📌 **你的待办不在本目录**。9.19 方案派给可视化负责人的四条工作流、过期天数与倒排节点，唯一来源是 [`../../docs/project/WORKLIST.md`](../../docs/project/WORKLIST.md) §2；本目录只放你的材料成品与源文件。

> 本目录只放**孙承泽本人**制作、负责解释或专属使用的文件。运行中的两套平台代码不在这里：
> 科研可视化平台在 [`viz/`](../../viz/README.md)（封板 v1.3-final），数字孪生在 [`twin/`](../../twin/README.md)。
>
> 2026-09-21 整理：下列 75 个文件中，除 `孙承泽——9月工作阶段总结.docx` 外，全部自 `viz/` 根目录迁入（`git mv`，历史可追溯）；
> 原路径见每张表的「原路径」列。三个生成脚本的路径已改为按仓库根定位，**均可直接运行**。
>
> 📄 **Markdown 镜像**：本目录每份 docx / pptx 旁边都有同名 `.md`，由 `tools/markitdown_sync.py`（microsoft/markitdown）自动转换，首行带 `markitdown-mirror` 标记；它是**只读副本，以原文件为准**，原文件更新后重跑脚本即可刷新。`自学白皮书/pdf/` 的 8 册 PDF 不做镜像——它们本身就是由同目录 Markdown 生成的。

## 目录一览

| 子目录 | 内容 | 文件数 |
|---|---|---|
| `孙承泽——9月工作阶段总结.docx` | 2026-09-19 阶段总结（立项至今成果汇报，含 §6.3 下一步计划表） | 1 |
| [`2026-08-09_首版PPT与王牌PPT/`](2026-08-09_首版PPT与王牌PPT/) | 8 月 9 日首版汇报 PPT 两个版本、单页「王牌 PPT」及其生成脚本、风机旋转背景视频源 | 7 |
| [`2026-08-23_组会汇报/`](2026-08-23_组会汇报/) | 8.23 暑期进展组会：正式 PPTX、生成脚本、逐页讲稿、通识手册、金句手卡、彩蛋台本、5 分钟口播稿 | 8 |
| [`PS科研制图/`](PS科研制图/) | 300 DPI 分层 PSD、生成脚本、PS 学习手册 Day 1 | 3 |
| [`自学白皮书/`](自学白皮书/) | 《风电场偏航优化与智能可视化自学白皮书》正文、练习册、8 个分章源片段、19 张教学图、8 册 PDF | 37 |
| [`袖珍轨道站/`](袖珍轨道站/) | 2026-09-15 Agent 送给承泽个人的 `pocket-orbit/` 交互页与说明信 | 7 |
| [`Agent专家团评审报告/`](Agent专家团评审报告/) | 三份「专家团」式评审/对练报告（主页审阅、叶片平台偷师、跨 Agent 15 问） | 3 |
| [`学习计划与Agent准则/`](学习计划与Agent准则/) | 14 天修炼计划 + 原技能库保留的 7 份 Agent 工作准则 + 17 件技能源归档 | 9 |

## 逐文件台账

### 2026-08-09_首版PPT与王牌PPT/

| 文件 | 性质 | 原路径 | 说明 |
|---|---|---|---|
| `风电场偏航优化可视化260809.pptx` | 生成/编辑文件 | `viz/` | 8 月 9 日汇报 PPT（586 KB） |
| ~~`用户原版_风电场偏航优化可视化260809.pptx`~~ | 提交快照 | `viz/` | **已删除**（2026-09-21，用户指示）：与下一行逐字节相同（434,596 B，sha256 `8633246dc70c…`），保留有明确署名的「孙承泽原版微调」；原件可从提交 `66abeb5` 的 `viz/用户原版_风电场偏航优化可视化260809.pptx` 取回 |
| `孙承泽原版微调_风电场偏航优化可视化.pptx` | 提交快照 | `viz/` | 8 月 9 日 PPT 的用户原版 / 微调版（两者曾是同一文件的两份拷贝，现只保留本件，sha256 `8633246dc70c…`） |
| `王牌PPT.pptx` | 生成文件 | `viz/` | 单页瑞士网格「王牌」页，由下方脚本生成 |
| `generate_ace_deck.py` | 源文件 | `viz/` | 生成 `王牌PPT.pptx` 与两张中间图；数据取 `viz/fields_array/*.npz`（原写死的 `/home/user/wind_farm_viz` 已改为按仓库根定位） |
| `scientific_cfd_fig.png` / `scientific_bar_fig.png` | 生成中间件 | `viz/` | `generate_ace_deck.py` 输出的 300 DPI 流场图与逐排能量柱状图，仅供该 PPT 使用 |
| `jimeng-2026-08-09-…mp4` | 素材源 | `viz/` | 即梦生成的风机旋转视频；`viz/site/assets/media/bg.mp4` 是它的同哈希部署副本，网页不受影响 |

### 2026-08-23_组会汇报/

| 文件 | 性质 | 原路径 | 说明 |
|---|---|---|---|
| `8.23组会汇报_可视化暑期进展_孙承泽.pptx` | 生成文件 | `viz/` | 12 页 16:9 正式汇报 PPT |
| `generate_823_pptx.py` | 源文件 | `viz/` | 生成上面的 PPTX；配图取 `viz/site/assets/img/{opt,pod}/`（路径已按仓库根改写） |
| `8.23组会_暑期可视化进展汇报_PPT结构提纲与逐页讲稿.md` | 源文件 | `viz/` | 12 页结构提纲 + 逐页口播讲稿 |
| `8.23组会汇报_暑期可视化进展与大白话通识手册.md` | 源文件 | `viz/` | 成果总览 + 物理通识自学手册 |
| `8.23组会_口袋金句与避坑手卡_闪电记忆版.md` | 源文件 | `viz/` | 会前 3 分钟四问速记 |
| `8.23组会_彩蛋展示动线与实战口播台本.md` | 源文件 | `viz/` | `site/3d_farm.html` 追加演示台本 |
| `8.23组会_能动两机与风电同门思维碰撞_红蓝融合总报告.md` | 源文件 | `viz/` | 与叶片平台 Agent 的红蓝对练总结 |
| `暑期总结汇报_5分钟逐字口播稿_最终版.md` | 源文件 | `viz/` | 8 月 23 日 5 分钟逐字稿 |

网页版同款 Deck `viz/site/slides_823.html` 属封板站点的一部分，**留在 `viz/site/`** 未动。

### PS科研制图/

| 文件 | 性质 | 原路径 | 说明 |
|---|---|---|---|
| `Figure1_Wake_Steering_Mechanism.psd` | 生成文件 | `viz/` | 66 MB 分层 PSD（仓库最大文件，`ci/repo_quality.py` 对 >50 MiB 给 WARN，属已知历史资产） |
| `generate_figure_psd.py` | 源文件 | `viz/` | 生成上面的 PSD（输出路径已改为脚本同目录） |
| `PS_STUDY_DAY1_FOUNDATIONS.md` | 学习笔记 | `viz/` | PS 科研制图 Day 1 手册 |

### 自学白皮书/

| 文件 / 目录 | 性质 | 原路径 | 说明 |
|---|---|---|---|
| `风电场偏航优化与智能可视化自学白皮书.md` | 源文件 | `viz/` | 全书正文（138 KB），图片用 `./images/` 相对引用，**同目录结构原样保留，引用不断** |
| `风电场偏航优化与智能可视化练习册_DeepTutor版.md` | 源文件 | `viz/` | 配套练习册 |
| `whitepaper_src/`（8 个 md） | 源片段 | `viz/whitepaper_src/` | 分章源片段，按文件名顺序拼接得正文；2026-09-21 起片段内图片路径改为 `../images/`（就地可读），装配时由 `build.py` 改回 `./images/` |
| `whitepaper_src/build.py` | 装配脚本（2026-09-21 新增） | — | `python3 build.py` 重新装配整册，`--check` 只比对（已并入 `ci/repo_quality.py`）；改讲稿只改片段 |
| `images/`（19 张 png） | 生成图 | `viz/images/` | 中文教学图 |
| `pdf/`（8 册 + README） | 生成文件 | `viz/pdf/` | 分章打印版；`pdf/README.md` 里「仓库根」指本子目录 |

### 袖珍轨道站/

| 文件 / 目录 | 性质 | 原路径 | 说明 |
|---|---|---|---|
| `给承泽·请先打开这个.md` | 说明信 | `viz/` | 命令 `--directory pocket-orbit` 在本目录下原样可用 |
| `pocket-orbit/`（6 个文件） | 个人交互页 | `viz/pocket-orbit/` | 纯静态，`python3 -m http.server 8000 --directory pocket-orbit` |

### Agent专家团评审报告/

| 文件 | 原路径 | 说明 |
|---|---|---|
| `世界级前端设计智囊团_对主页site_index.html的深度审阅与升维建议报告.md` | `viz/` | 主页评审 |
| `从同事叶片平台偷师学艺_五位大师深挖报告与技能移植总纲.md` | `viz/` | 对 `turbine-blade-ai-platform` 的解剖与移植 |
| `跨系统Agent思维碰撞_15大深度技术问题与我方预构解答大纲.md` | `viz/` | 15 问大纲 |

### 学习计划与Agent准则/

| 文件 / 目录 | 原路径 | 说明 |
|---|---|---|
| `14_DAYS_MASTER_PLAN.md` | `viz/` | 四大战役 14 天计划（`viz/HANDOFF.md` §三所指的即此文件） |
| `skills-notes/`（7 个 md） | `viz/skills-notes/` | 原仓 `技能库&准则/` 中保留的项目相关 md：技能装载纪要、SKILL 运用指南、多 Agent 编排、Humanizer、Stop-slop、内阁决策、宪法级文件 |
| `my-17-skills-complete.zip` | 仓库根目录 | 17 件技能的源归档，sha256 `50d7c7513a51…`；12 件已装进 `skills/`，另外 5 件（选题、歌词、朋友圈、金句、X 长文）**只存在于此包**，不得删除 |

## 仍留在 `viz/`、但属于本人工作的东西（不搬，属平台本体）

`viz/site/`（15 页静态站）、`viz/app.py` + `pages/`（Streamlit 留档）、`generate_*.py` 数据管道、`cases*.csv` / `fields*/` / `pod_results/` / `optimizer_result.json` / `array_independent_result.json`（据 `viz/_archive/019fd504-static-site-line/docs/communication_log.md` 中本人 2026-08-08 的答复 Q4/Q12/Q13，这些均为本人用 FLORIS 生成的演示数据）、`figures_nature/` + `scripts/nature/` + `notebooks/`（出版图管线）、`learn_*.py`、`FREEZE.md` / `HANDOFF*.md` / `.learnings/`（平台治理与审计台账）、`_archive/`（两条旧分支快照）。这些是平台运行/复现所需，搬走会破坏封板门禁，故保持原位。
