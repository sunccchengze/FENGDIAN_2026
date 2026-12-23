# DEFAULT-FAIL 断言与交接台账（2026-12-23 修订，真实终端退出码 + 产物内容）

> 规则：每个 `[x]` 勾选项均对应**当前工作分支可直接复现的本地实测命令或已落盘产物**；**外部/人工审阅/未跑项一律保持 `[ ]`（Default-FAIL）**，绝不用“已推送/曾经跑过”替代当前检查。
> 当前工作分支：`arena/a7842f98-fengdian-2026`（基线 `origin/main` = `1a3a1cd`，已合并 PR #44 原先提交并完成治理与统计口径整改）。

## F1 · profiler / 向量化 / 预注册网格整定 / 10×120 简化模拟对照 / S1–S3 / 矢量误差棒图

- [x] `profiling.json` 实测 `fast_evaluate` 9.9209 s vs `evaluate_cases` 11.1175 s = **1.1206×**，max RMSE diff **0.0 W**；cProfile `MADDPG.update` 73.1%、`MADDPGFarmEnv.step` 19.2%
- [x] `tune_baselines()` 18 条验证风真实跑完（89.45 s）：仅对 `kp`/`ki` 执行**预注册网格整定**（选中 PI `kp=1.0, ki=0.32`；P 由边界 `kp=1.5` 扩至 `kp=3.0`）；等价性 `{"p":0.0,"pi":0.0,"rl":0.0}`
- [x] **被控对象已明确限定为仓库内置简化准静态模拟程序 `coupled_integration_mock`（非 PINN、非 CFD、非风洞，`physical_validation: false`）**；10 独立种子 1001–1010 各 16384 步，`raw_predictions.csv` 共 1560 行 = RL 1200（10 种子×120 风）+ 三基线各 120
- [x] `statistics.json`：RL 515.1369±238.8427 kW vs 预注册网格整定 PI 686.0944±305.9516；在该简化模拟对象上跟踪 RMSE 差 **−170.9575 kW（−24.9175%，负值=RL 跟踪误差更小）**；主推断以 10 种子配对精确 Wilcoxon **p_seed = 0.009765625** 与双因素聚类 bootstrap CI **[−259.0712, −75.1979] kW** 为准（严禁把 120 风当作独立样本引用 `p_wind`）；**9/10 种子 RL 更好，仅 seed 1003 PI 更好（+102.44 kW）**
- [x] 扩展 480 风 −25.7794%（p_seed 0.005859375）；敏感性 `sensitivity_statistics.json` 共 6 组（**1 组基准 `nominal` + 4 组有效扰动 + 1 组近空扰动对照 `yaw_1.5`**：`MASK=(0,1,1)` 下偏航指令固定为 0，已标 `near_null_control_yaw_cmd_fixed_zero`），`pitch_0.17` p=0.105469 / CI 跨 0 → 非稳健
- [x] **已移除 S4 硬编码开关**：`statistics.json` 仅保留科学判据 S1–S3（均 `false`，`any_trigger: false`）；同时因 `coupled_integration_mock` 无物理验证、敏感性不稳健，不得宣称“RL 优于传统控制器”，项目主创新维持 `EVID-2026-008`
- [x] `banks/` 996 个绝对路径 symlink 已从 Git 移除，改为相对路径（`../../cases/...`）并列入 `.gitignore`；`campaign_figures.py` 重绘 `fig1_fair_10x120.{pdf,png}`、`fig2_sensitivity_and_extension.{pdf,png}`（已标 `coupled_integration_mock`、`yaw_1.5` 灰标近空对照、修复面板 `(a)` 文字重叠）
- [ ] **人工算法与统计口径复核（洪祖名/厉今飞）及领域签字栏**（当前为空；合并代码不等于领域签字）

## F2 · 求解器探测 / V&V 7 例拆解 / 一键批处理与验收

- [x] `tools/cfd_vv_decomposition.py` 退出码 0；`solver_probe.json` 证实本机 Fluent/OpenFOAM/gmsh/Elmer/Code_Saturne 全无；`decomposition.json` 同口径 −9.7972% / −12.2102%、推力 −20.0424% / −21.9596%（分母 `T_ref = 485.21 kN` 来自 NREL 参考表；另 FLORIS 4.6.6 TI 扫描 `T1 = 486.157 kN` 已分列口径）、盘面速度偏差分开标注（**SST k-ω +12.81% / Realizable k-ε +12.49%**）、`P−T·u_disk = 0.0 W` 标明为定义式恒等核验
- [x] `tools/asme_vv_batch.py` 制造解自检状态机（中断 130 → `--resume` 0 → `--accept` 0，`shortcut: MANUFACTURED_SOLVER_SELFTEST`）；工作站批处理入口 `tools/asme_vv_batch.{bat,sh}` 就位
- [ ] **Fluent 工作站 7 例实际计算与三档网格 GCI 填数**（外部阻塞：需授权 Fluent 核时，由田铭雨在实验室执行 `set FLUENT_EXE=... && tools\asme_vv_batch.bat`）

## F3 · 清零 / 自动复算 / 引用审计 / 遗留枚举 / 门禁与冻结废止

- [x] `python3 tools/recompute_evid008.py` 退出码 0；`EVID-2026-008_独立复算.json` **28/28 PASS**（仅代表对既有脚本输入口径的自动复算，人工未逐张重读 `.nc` 原件）
- [x] DOI / Table 1 审计：`EVID-2026-012` 核对 `wes.copernicus.org/articles/11/4005/2026/` 正文与原表 `wes-11-4005-2026-t01.xlsx`（已归档 `materials/孙承泽/20261219_G1数据保管/raw/`）；`D_OMEGA_REL=0.002`（F8）、`D_Q=0.005 N·m`（F11）与功率合成公式（F12）全部证实，升档 `FULL_TEXT_VERIFIED`
- [x] `ADR-2026-007` 全部冻结令于 2026-12-23 **废止**：`ci/repo_quality.py` 中 `FREEZES = ()`，新增禁止绝对路径/越界/断链 symlink 检查与第一方文本隐藏/双向控制字符检查；`tests/test_repo_gate.py` 覆盖两类新门禁

## F4 · 两阶段自动自查（非人工独立评审）与待办收口

- [x] 本地自动自查记录更新：`docs/evidence/2026-12-22_audit/2026-12-22_两阶段敌意审查.md`（仅反映沙箱内脚本与仓库卫生自查，不冒充外部审稿或人工签字）
- [ ] **全仓领域人工复核签字（EVID-2026-010 / 011 / 封存签字栏）**
- [ ] **当前 PR 在 GitHub Actions 上的远端 `Repository contracts` 实跑通过**（待推送后由 GitHub Actions 触发确认）
