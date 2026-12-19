# T-YFD-01 · GCH 同开关对照 + py_wake TI 消费核查报告（2026-12-19）

执行：袁夫达任务代执行｜环境：`.venv`（floris==4.6.6、py_wake==2.6.20）｜状态：**✅ 完成（CHECKS PASS）**

## 1. 同开关对照（R-3 缺口：“切模型时关闭二级偏转/横向速度/偏航附加恢复”）

- 代码：`docs/research/scripts/mf_campaign.py sameswitch`（新增子命令；`make(vel, sameswitch=…)` 开关参数）
- 产物：`docs/research/oracle/model_form_doe_sameswitch.csv`（108 工况 × 3 配置 + 逐机功率）、
  `sameswitch_summary.json`；**钉死的 `model_form_doe.csv`/`yaw_policies.csv` 未触碰**（SHA256 复核一致）

| 配置 | 说明 |
|---|---|
| `gch_default` | GCH，二级偏转/横流/偏航附加恢复 **开**（论文口径） |
| `gch_sameswitch` | GCH，三开关 **关**（与 TurbOPark 可用开关集一致） |
| `tp` | TurbOPark（三开关关，solver 限制） |

**108 工况配对效应（场功率相对差）：**

| 效应 | 均值 | 最大绝对 |
|---|---:|---:|
| 开关效应（GCH默认 vs GCH同开关） | **+0.557%** | **5.876%** |
| 模型效应（TP vs GCH默认） | +1.687% | 37.781% |
| 模型效应（TP vs GCH同开关） | +2.280% | 37.985% |

**9 m/s 锚点（0 yaw / yaw₁=15°）：**

| 模型 | 0 yaw (kW) | yaw₁=15° (kW) |
|---|---:|---:|
| GCH 默认 | 3565.0 | 3660.3 |
| GCH 同开关 | 3561.8 | 3581.3 |
| TurbOPark | 4157.4 | 4099.3 |
| py_wake BP2014+Jimenez | 3232.7 | 3277.2 |

**结论**：三开关在锚点处只差 0.09%，但在带偏航 DOE 工况上最大可差 **5.9%**——原“TP vs GCH”对比
混入了开关差异，**R-3 的开关混杂确认成立**；同开关对照后 TP−GCH 差从 +1.69% 变为 +2.28%（均值），
说明原报告的模型效应是“开关+模型”复合量。今后所有跨模型对比必须附本表开关口径。
TurbOPark 偏转未充分验证警告（FLORIS 4.6.6 `solver.py#L1058-L1064`）依旧有效 → 只作风险提示。

## 2. py_wake `UniformSite` TI 消费核查（`verify_switches_and_ti.py`）

| 检查 | 结果 |
|---|---|
| site `ti=0.04/0.10/0.20` 三档场功率 | **完全相同**（3232705.346680183 W 三位不变）→ `ti_consumed=false` |
| 逐例 `ti=[0.05,0.10,0.15]` 数组 | **REJECTED**（`ValueError: input operand has more dimensions…`） |
| 根因 | `pywake_wf()` 以 `k=0.04` **常数**调用 BP2014——TI 没有进入模型的通路（k 本应随 TI/CT 变化）；`ws=[9.0]`、`ti=0.1` 亦固定，DOE 逐例 TI∈[0.03,0.20]、ws∈[5,13] **均未传入** |
| 判定 | **原 `model_form_doe.csv` 的 `pf_pywake` 列存在 TI/风速未逐例消费的口径限制**（如实记录，不改钉死文件） |
| 修正路径 | ① `k` 改为 `k(CT, ti)` 函数式（Bastankhah & Porté-Agel 2014 文献关系，用前核对原文）；② 逐例传 `ti`/`ws`（数组传参当前被拒，需改用逐例调用或升级 py_wake）；③ 修好前 py_wake 列**只作量级交叉，不作偏航精度判据**（与 EVID-007 §5.5 一致） |

## 3. 正负偏航 / 风向坐标 / 单机 yaw-power 曲线

| 检查 | 结果 | 判定 |
|---|---|---|
| 正负偏航（GCH 默认，WT₁ ±15°，9 m/s） | +15°：P₁ 2352.3 / P₂ 699.9 / P₃ 608.1 kW，场 3660.3；−15°：P₁ 2352.3 / P₂ 696.5 / P₃ 579.2 kW，场 3628.1；0°：场 3565.0 | ✅ 符号生效：偏航降 P₁、增下游；**±15° 场功率差 0.9%**（完美串列镜像本应相等）——记为**数值/偏转方向不对称观察项**，后续用 wd 旋转 180° 复核，不作结论 |
| 风向坐标（0 yaw，±6°） | wd 264/270/276° → 4439.0 / 3565.0 / 4465.3 kW（+24.5% / +25.3%） | ✅ 物理自洽：270°=三机完美串列（最大尾流损失），±6° 脱离串列即大幅回收；两侧近对称（差 0.7 pct）说明风向坐标无符号错位 |
| 单机 yaw-power 曲线（0→30°，5° 步） | 2496.4 → 1918.5 kW，**单调不增** ✅，P30/P0 = **−23.1%** | ✅ cosine 损失方向正确，无正号约定错误 |

## 4. 遗留与后续

| # | 项 | 方案 |
|---|---|---|
| 1 | py_wake 逐例 TI/k 修正 | 袁夫达：核对 BP2014 原文 k(TI,CT) 式后改 `pywake_wf()`，重跑 cross 列（新文件，不动钉死 CSV） |
| 2 | ±15° 0.9% 不对称 | 用 wd=90° 旋转复核 + 提高 FLORIS 网格分辨率复跑；结论前不引用对称性 |
| 3 | 论文/报告引用 | 一切跨模型差必须注明开关口径，引用本表 |

**复现**：
```bash
.venv/bin/python docs/research/scripts/mf_campaign.py sameswitch
.venv/bin/python docs/research/scripts/verify_switches_and_ti.py   # → CHECKS PASS
```
