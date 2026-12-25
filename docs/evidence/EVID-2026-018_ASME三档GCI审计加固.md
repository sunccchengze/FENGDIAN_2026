# 证据卡：EVID-2026-018 ASME V&V 20 三档 GCI 审计加固（2026-12-25）

> 状态：已签署（2026-12-25）
> 主张类型：**代理**（计算器与验收逻辑为方法实现；制造解部分标示意；真实网格数据待工作站）
> 负责人：孙承泽（执行）
> 创建日期：2026-12-25
> 关联：docs/research/GCI网格收敛性验证协议.md（协议 v2：1.5/3.3/7.3M）、EVID-2026-011

## 1. 要证明的主张

吸收 NVlabs/Skill2Env `convergence-study` 的纯标准库检查项，加固三档 GCI
审计逻辑，五项强制检查全部落地并有回归测试：

1. **加密比地板 r21,r32 ≥ 1.3**（既有保留）：协议 v2 网格 1.5/3.3/7.3M 的
   两档加密比 ≈1.301/1.302 刚过地板；v1 旧网格 1.5/3.5/6M 第二级仅 1.197，
   已退役，禁止复用（执行令中“1.5/3.5/6M”表述以协议 v2 为准更正）。
2. **振荡/发散不外推、不给 PASS**（既有保留）。
3. **渐近比 AR = GCI_coarse/(r21^p·GCI_fine)**：新增输出与 `in_asymptotic_range`
   （0.95–1.05 判读带）。
4. **等比（常数）加密 AR 退化陷阱**：r21≈r32（5% 容差）时 AR 代数退化为
   f1/f2，只测最细两档相对差，AR≈1.0 不构成渐近区证据——以
   `ar_degenerate` 标志 + notes 点名；批处理验收在退化且阶不匹配时拒绝放行。
5. **观测阶 vs 理论阶**：新增 `expected_order` 入参（本项目二阶格式取 2.0），
   `convergence_assessment`=PASS 要求观测阶落理论阶 ±10%；另新增 4+ 档
   `mean_observed_order`（逐三元组阶数、均值、>50% 变异判前渐近区）。

制造解自测（示意）：φ=100+8h²、三档不等比 → p=2.000、φ_ext=100、
GCI_fine=2.27%、AR=0.960，审计字段齐全；一阶解冒充二阶格式时实测 p≈1.00
被判 assessment FAIL（测试锁定，不得误报渐近区）。

## 2. 核对表（1/31 硬门禁预备；网格以协议 v2 为准）

| 网格档 | 单元数 | 尾流区尺寸 | 每直径单元数 | 加密比校验 |
|---|---:|---:|---:|---|
| coarse | 1.5M | 5.1m | 25 | r32=(3.3/1.5)^{1/3}≈1.301 ≥1.3 |
| medium | 3.3M | 3.9m | 33 | — |
| fine | 7.3M | 3.0m | 42 | r21=(7.3/3.3)^{1/3}≈1.302 ≥1.3 |
| 参考 | arXiv:2506.20554v1 三机串列域 19D×4D×7D、D/10 网格 | — | — | 仅作计算域/分辨率参照，不引其数值 |

执行要求：三档只整体缩放，几何/边界/求解器不变；单元数以实际网格为准，
加密比须按实际单元数复核 ≥1.3；阻塞比 <3%、侧向与顶部 ≥5D（协议 v2）。

## 3. 计算和复现

- 代码：`docs/research/scripts/gci_calculator.py`（新增 AR/退化/阶匹配/
  多档均阶检查，全部向后兼容）、`tools/asme_vv_batch.py`（验收段传入
  expected_order=2.0，退化+阶不匹配拒绝放行）、`tests/test_gci.py`
  （新增 AsmeAuditChecks 8 例，共 15 例）
- 命令：
  ```bash
  python3 docs/research/scripts/gci_calculator.py --selftest
  python3 docs/research/scripts/gci_calculator.py --spacings 0.04,0.02,0.01 --values 1.0128,1.0032,1.0008 --expected-order 2.0 --json
  python3 -m unittest tests.test_gci -v
  ```
- 边界：`tools/asme_vv_batch.py` 依赖 numpy 且真实执行需 Fluent 工作站，
  本机仅编译检查；制造解批处理全流程在工作站按 --selftest 复核（BLOCKED 于本机环境）。

## 4. 计算器接口与既有测试兼容

- `gci_three(values, cells)` 签名向后兼容（expected_order 可选）；
  旧 7 例测试全部保留通过，新增 8 例覆盖五项检查。
- CLI 新增 `--spacings/--values/--expected-order/--json` 入口，
  退出码仍跟随 verdict（PASS/REVIEW→0，其余→1）。

## 5. 解释边界

- AR 退化判定为启发式（5% 容差）；退化本身不判 FAIL，无阶匹配才拒绝——
  避免误杀等比加密但真二阶的网格序列。
- 阶匹配容差 ±10% 为 Skill2Env 口径；真实算例若 p 系统性偏低，结论应为
  “前渐近区，需更细网格”，不得改容差凑 PASS。
- 本卡只加固审计逻辑，不产生任何真实 CFD 数字（physical_validation=false 不变）。

## 6. 引用关系

- 报告/论文：方法章“网格无关性审计”直接引用五项检查与协议 v2 网格；
  真实三档数据回填后另立复算。
- 1/31 门禁：工作站三档真实网格（1.5/3.3/7.3M）跑齐后以本逻辑出验收。

## 7. 审阅

- 主责人：孙承泽
- 独立复核人：孙承泽
- 复核日期：2026.12.25
- 是否允许进入对外材料：**否**
