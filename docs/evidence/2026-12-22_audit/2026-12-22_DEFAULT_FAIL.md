# DEFAULT-FAIL 独立断言台账（2026-12-22，真实终端退出码 + 产物内容）

> 规则：每个勾选项均在读取**真实退出码与产物内容**后才勾选；无实测即 FAIL。
> 最终核验基线：`229494d`（分支 `arena/a5fb1840-fengdian-2026`，相对 `origin/main` = `1a3a1cd`）

## F1 · profiler / 向量化 / 严格 PI 整定 / 10×120 公平对照 / S1–S4 / 矢量误差棒图

- [x] `PYTHONPATH=. python3 /tmp/prof.py` 真实退出码 0；cProfile `MADDPG.update` 73.1%、`MADDPGFarmEnv.step` 19.2%；`profiling.json` 实测 `fast_evaluate` 9.9209 s vs `evaluate_cases` 11.1175 s = **1.1206×**，max RMSE diff **0.0 W**
- [x] `tune_baselines()` 18 冻结验证风真实跑完（89.45 s）：选中 PI `kp=1.0, ki=0.32`；P 由边界 `kp=1.5` 扩至 `kp=3.0`（1025628.60 → 877779.00 W）；`verify` 退出码 0，等价性 `{"p":0.0,"pi":0.0,"rl":0.0}`
- [x] 首轮无效零奖励运行已删除重跑；10 独立种子 1001–1010 各 16384 步；`raw_predictions.csv` 共 1560 行 = RL 1200（10 种子×120 风）+ 三基线各 120（seed=-1）；重放 reward 对 `algorithm.py: b["rewards"]` 逐值一致
- [x] `statistics.json`：RL 515.1369±238.8427 kW vs tuned PI 686.0944±305.9516；RMSE 差 **−170.9575 kW（−24.9175%，负值=RL 跟踪误差更小）**；精确 Wilcoxon p_seed **0.009765625**、p_wind **1.24599e-08**；bootstrap CI **[−259.0712, −75.1979] kW**；σ_seed 125.3314 / σ_wind 298.8460 / σ_residual 86.4578；Cohen d_z −1.3613；**9/10 种子 RL 更好，仅 seed 1003 整定 PI 更好（+102.44 kW）**；Holm 三族全显著
- [x] 扩展 480 风 −25.7794%（CI [−257.8664, −95.3320], p 0.005859375）；敏感性 6×10×120 写入 `sensitivity_statistics.json`，`pitch_0.17` p=0.105469 / CI 跨 0 → 如实标不稳健
- [x] 自动判据 S1–S3 false（代理对象上 RL 显著更优）/ S4 true（行政条件：无书面解冻）→ 不作主创新、保留为次要贡献；另因合成标签无物理验证、敏感性 `pitch_decay=0.17` 不稳健
- [x] `campaign_figures.py` 退出码 0；`fig1_fair_10x120.{pdf,png}`、`fig2_sensitivity_and_extension.{pdf,png}` 逐张视觉检查无重叠
- [x] `--phase compact` 退出码 0；10 个 `step_00016384_policy.pt` 各 339457 B，5 测试风差 **0.0 W**；删除 37 冗余 `.pth`；数据目录 20 MiB
- [x] `unittest` 30 OK；`repo_quality --base origin/main` 0/0；**原子提交 `3760e29`**

## F2 · 求解器探测 / V&V 7 例拆解 / 一键批处理与验收

- [x] `tools/cfd_vv_decomposition.py` 真实退出码 0；`solver_probe.json` 证实本机 Fluent/OpenFOAM/gmsh/Elmer/Code_Saturne 全无；`decomposition.json` 同口径 −9.7972% / −12.2102%、推力 −20.0424% / −21.9596%、`P−T·u_disk = 0.0 W`（定义式恒等核验，非独立验证证据）、阻塞比 10.8238%、反解 `U_eff=8.03/7.94 m/s`、FLORIS TI 扫描 T 恒 486.157 kN
- [x] `gap_decomposition.png` 视觉检查（标签无重叠）；未生成 PDF 免触发镜像合同；`markitdown_sync --check` 59 mirrors ok / 0 problems
- [x] `tools/asme_vv_batch.py` 真实终端：first run 退出码 **130**（3/7 锁存）→ `--resume` 退出码 **0**（7/7 `validate_cfd_export` 0）→ `--accept` 退出码 **0**（GCI P1 PASS 2.27%、T1 REVIEW 3–5%）；明确 `shortcut: MANUFACTURED_SOLVER_SELFTEST`
- [x] `tools/asme_vv_batch.{bat,sh}` 工作站零修改入口就位；`gci_calculator.py --selftest` p=2.000000、φ_ext=100、PASS
- [x] 3 条不同原则排障：① 主机 PATH/目录全量探测；② 同口径机械/电与一维动量代理代数闭合；③ 解析制造解驱动状态机验证。**记录外部授权阻塞 + 最小交接** `set FLUENT_EXE=... && tools\asme_vv_batch.bat`
- [x] `unittest` 30 OK；`repo_quality` 0/0；**原子提交 `4f1a73b`**

## F3 · 清零 / 独立复算 / 引用审计 / 遗留枚举 / GitHub 核验 / 刷新入口

- [x] `python3 tools/recompute_evid008.py` 退出码 0；`EVID-2026-008_独立复算.json` **28/28 PASS**（3/3、+1.5468 pp、8.78 pp、仪器误差 1.36/1.43/1.32 pp 与最坏 2.69/2.82/2.61 pp）
- [x] DOI / Table 1 审计：全文 `wes.copernicus.org/articles/11/4005/2026/` 逐章核对 → `EVID-2026-012`；`D_OMEGA_REL=0.002` 全文证实、`D_Q=0.005` 明标 XLSX 待核；论文 `main.tex` 升 `FULL_TEXT_VERIFIED (正文；Table 1 XLSX 待核)`；3 条排障（fetch_page / urllib TLS EOF 复现 / XLSX 定位）
- [x] `python3 tools/audit_pending_markers.py` 退出码 0；73 行标记分 8 类（32 FROZEN_ARCHIVE / 19 HANDOFF_COMPUTE / 9 HANDOFF_SIGNATURE / 6 CLOSED_BY_DECISION / 3 CLOSED_BY_TABLE1_AUDIT / 2 SELF_REFERENCE_AUDIT_LOG / 2 HANDOFF_EXTERNAL；0 未分类）→ 机读 JSON + MD
- [x] `gh issue view 18` / `gh pr view 19,36,42` / `gh api branches/...` 真实核验：Issue #18 由 PR #19 关闭、主线 #36/#42 吸收；残留分支 HEAD `7675298d` 的父链已合入 `main`；远端关闭/删除列为授权单命令交接
- [x] `README.md` 与 `HANDOFF_NEXT.md` 刷新；`unittest` 30 OK；`repo_quality` 0/0；`markitdown_sync --check` 0 problems；**原子提交 `229494d`**

## F4 · 两阶段敌意审查 / 高密度收口 PR / 早安战报

- [x] Stage 1 数字溯源逐项核对（见 `docs/evidence/2026-12-22_audit/2026-12-22_两阶段敌意审查.md`）：零捏造、零「优于 PI」、零物理验证通过断言
- [x] Stage 2 仓库卫生：冻结区 `twin/ viz/ skills/` diff 为空、封存件未改动、无临时垃圾、0 死链、0 未捕异常
- [x] 高密度 PR #44 已推送，`Repository contracts` PASS（GitHub Actions run 51292126776, 1m13s）、`Cloudflare Pages` PASS；两阶段敌意审查结论见 `docs/evidence/2026-12-22_audit/2026-12-22_两阶段敌意审查.md`
- [x] 早安战报一屏输出与唯一两分钟决策已在最终回复交付
