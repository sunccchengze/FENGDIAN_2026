# AEOLUS TWIN v2 · 验收清单（Default-FAIL）

> 规则：**初始全为 `FAIL`**。只有拿到当场真实运行输出（命令回显 / 截图 / 日志）才允许改成 `PASS`，
> 每条都写明证据落点。任何"大概没问题"一律按 FAIL 处理。
>
> 建立时间：2026-12-20 · 分支 `arena/c0d54a97-fengdian-2026` · 基线 `3538813`
> 基线真实数字（动手前实测）：`npm run selftest` = **191 通过 / 0 失败**（3×3），
> `TWIN_LAYOUT=1x3 npm run selftest` = **188 通过 / 0 失败**（1×3）。
> 交付实测（2026-12-20）：**277 / 0**（3×3）、**274 / 0**（1×3），`oxlint` **0 警告 0 错误**，`vite build` 成功。
> 截图目录：`docs/evidence_v2/`（8 张，1920/1366/390 三档 + 3×3 俯视 + 1×3 近景 + OOD + 故障停机 + 导演高潮）。

| # | 验收项 | 判据 | 状态 | 证据 |
|---|---|---|---|---|
| D1 | `gridFrequency` 分母不再写死 45 | 1×3（15 MW 额定）下 15 MW 偏差 → Δf = 0.06 Hz；45 分母口径不复存在 | PASS | `npm run selftest` → `D1 1×3 额定 15 MW：满额缺额 Δf ≈ 0.06 Hz`、`D1 同样 15 MW 偏差：3×3 只有 0.02 Hz，1×3 恰为 3 倍`；实现 `turbinePhysics.ts:gridFrequency(..., ratedMW)` |
| D2 | `farmFrame` 不再原地修改 `coreCache` | 深冻结全部缓存条目后连续调用 `farmFrame` 零异常、数值不变 | PASS | `D2 深冻结全部缓存条目后仍可求值（零异常）`、`D2 冻结前后同一 tick 的逐机功率/状态逐位一致`；钩子 `__freezeCachesForTest()` |
| D3 | `ZERO_YAW` / `rowOffsets` 派生自布局 | 1×3 下零偏航向量长度 3、`rowOffsets` 长度 = `ROW_COUNT` = 3；3×3 下 9/3 | PASS | `D3 __zeroYaw 长度 = N_UNITS = FARM.length`、`D3 寻优 rowOffsets 长度 = ROW_COUNT`（1×3 时 3/3） |
| D4 | `telemetry` 边界钳制 | `unitYaw=999°` → 30°；`unitYaw=-999°` → −30°；`targetMW` 夹到 [4, 额定]；非有限值丢弃 | PASS | `09 越界值按契约钳制（999° → 30°）`、`09 钳制有记录`；`sanitizeControlFrame` |
| D5 | `telemetry` 指数退避重连 | 断连事件 → `RECONNECTING`；退避序列 0.5→1→2→4→8→16→16 s（封顶），重连成功清零 | PASS | `10 断线退避 0.5/1/2/4/8/16 s 封顶`、`10 链路：断开不被"最近有帧"掩盖`；`linkPhaseNow` |
| D6 | 26 m/s 超切出风速功率归零 | `farmFrame(..., {u:26})` 全场 `totalMW === 0`；故障注入态逐机 `powerKw === 0`、状态停机 | PASS | `D6 26 m/s：全场 totalMW === 0`、`D6 逐机状态 = stop`；截图 `docs/evidence_v2/fault_stop.png`（0.0 MW / 0/3 台 / 九宫格全红） |
| D7 | 未引用字体清理 | `public/fonts/` 仅剩被 `@fontsource` 覆盖之外确实无引用的文件为零；构建不再拷贝 Barlow | PASS | `D7 public/fonts 不再含 Barlow 字件`、`D7 index.html 不再引用 Barlow`；构建不再产出 barlow-* |
| S1 | 四类溯源角标进入 HUD | 真实 / 代理 / 演示 / 示意 四类标签在 HUD 可见且各自有独立视觉编码 | PASS | 截图 `step3_1920.png` 顶栏与面板角标：`真实`（NREL 几何）、`代理`（GCH 内核）、`演示`（FLORIS 参考/合成）、`示意`（地形/构图）；四类各自有边框/底色编码 |
| S2 | `ti` 从写死变为滑块 | HUD 可调 TI，默认 0.06；超出验证带 [0.04, 0.12] 显示 **FAULT-OOD** 红牌，并写明"不作为控制依据" | PASS | 截图 `ood.png`：TI=0.18 时 TI 读数与说明转红 `FAULT-OOD：高于验证带 [0.04,0.12]，仅为外推、不作为控制依据`；滑块默认 0.06；不阻断计算（有意保留） |
| S3 | Fault Injection | 三个按钮：风向突变 +25°、T02 断连、26 m/s 超切出停机；可一键复归；数据/3D/HUD 同源 | PASS | 截图 `fault_stop.png`：`风向 +25° / T02 断连 / 26 m/s / 复归` 同源驱动矩阵、告警、雷达与 3D；T02 断连显示 `—` 与虚线格 |
| P1 | `?debug=1` 性能面板 | 面板必须自报**渲染器名**，软渲染数字只能证明链路通，不得进论文/PPT | PASS（仅链路） | 截图 `step3_1366.png`：`渲染器 SwiftShader（软渲染，勿引用）` + `p50/p95/p99` + 100 次采样；`perfstats` 1×3 148 calls / 374,892 tris、3×3 262 / 421,668 tris，`pageErrors: []`。**真机 GPU 数字见文末「答辩前待办」，本行不作性能结论** |
| P2 | 30 s 确定性演示 | `?demo=1`：0–3 s 尾流吞没钩子、22.2–23.0 s 静止反差、23 s 高潮、末尾双轨对比收尾；`?t=` 可固定任意帧 | PASS | 截图 `director_23.png`：06 高潮卡 + 结论卡（6.32 → 7.14 MW，+0.82 MW / +12.97%）+ 数据源 + 再看一遍；`?t=23` 可固定任意帧 |
| P3 | 演示时间轴纯函数可测 | 章节覆盖 [0,30)，静止窗内相机逐位相同，偏航寻优终点 = `optimizeYaw` 结果 | PASS | `P3 章节覆盖 [0,30)`、`P3 静止窗（22.2–23.0 s）相机位姿逐位相同`、`P3 高潮偏航 = optimizeYaw 终值`、`P3 进度函数单调且边界正确` |
| V1 | 自检 3×3 全绿 | `npm run selftest` ≥ 161 通过 / 0 失败（含新增断言） | PASS | `npm run selftest` → **277 通过 / 0 失败** |
| V2 | 自检 1×3 全绿 | `TWIN_LAYOUT=1x3 npm run selftest` ≥ 158 通过 / 0 失败 | PASS | `TWIN_LAYOUT=1x3 npm run selftest` → **274 通过 / 0 失败** |
| V3 | lint / 构建 | `npm run lint` 0 警告 0 错误；`npm run build` 成功 | PASS | `npm run lint` → **0 warnings / 0 errors**；`npm run build` → `✓ built in 1.65s` |
| V4 | 实拍截图 3×3 俯视 | headless 截图存在、可读、控制台零报错 | PASS | `docs/evidence_v2/topdown_3x3.png`（1920×1080，9 台全入画，无页面/控制台报错） |
| V5 | 实拍截图 1×3 近景 | 同上 | PASS | `docs/evidence_v2/close_1x3.png`（1920×1080，三台串列 + 海岸线，铭牌可读） |
| V6 | 实拍截图 OOD 警示态 | TI 越界警示帯在画面中可读 | PASS | `docs/evidence_v2/ood.png`（1920×1080） |
| V7 | 实拍截图 Fault Injection 停机态 | 停机/断连状态在矩阵、告警、3D 同时可见 | PASS | `docs/evidence_v2/fault_stop.png`（1920×1080） |
| V8 | 定妆照自查 | 高潮单帧：文字可读性、对比度、穿模逐项自查并记录 | PASS | `docs/evidence_v2/director_23.png` 逐项：标题/章节卡不再与 KPI 相撞；结论卡不透明、右列控件让位；数字 tabular-nums 对齐；无穿模 |
| H1 | 物理红线 | `physical_validation: false` 未被改写；GCH 默认常数未动；零后端离线可运行 | PASS | `git diff twin/src/core/physics/gch.ts` 为空；根 README `physical_validation: false` 未改；`?ws=` 才会联网，默认 `DemoSource` 全离线 |
| R1 | 两阶段审查 | 规格合规审 → 代码质量审，逐条落记录 | PASS | 见文末「两阶段审查」：规格合规审 + 代码质量审，均记录问题与处置 |
| R2 | 未检查项与风险 | 报告末尾诚实列出 | PASS | 见文末「未检查项与风险」 |

---

## 审查 16 条 · 逐条处置

审查原文：`/tmp/arena-coding-uploads/fengdian-2026-审查报告.md`（工作区外，交付时以本表为准）。
"证据"列只写当场可重跑的命令或工作区文件。

| # | 问题 | 处置 | 证据 |
|---|---|---|---|
| 01 | 负偏航被误判为降功率 | 符号与结论解耦：`gainDirection(ref,total)` 按实测差值判定（容差 0.05%），文案改为"高于/低于基准"，不再由角度正负推功率 | `selftest` `01 差值判定 90/100/110`、`01 真实行：统一 −30° 高于基准`、`01 结论与角度符号解耦` |
| 02 | FLORIS 值标成"实测" | 四类角标落地：FLORIS 参考 = `演示`，GCH = `代理`，几何 = `真实`，构图 = `示意`；导出 JSON 删 `实测·FLORIS` | `selftest` `02 导出不再出现「实测·FLORIS」标签`；`step3_1920.png` 角标；`docs/evidence_v2/` |
| 03 | 41 条只有 38 组输入 | 审计去重：`records=41`、`uniqueInputs=38`、零偏航重复 4 条全部列出，不再把 41 当独立样本 | `selftest` `03 原始记录 = 41 条`、`03 去重后 = 38 组`、`03 零偏航重复记录恰为 4 条` |
| 04 | 快速模型不是 PINN | 明确 `TS GCH（浏览器端代理）`，导出 `MODEL_EXECUTED`；全仓不出现"PINN 推理/代理"宣称 | `selftest` `04 导出声明执行模型 = TS GCH，PINN 未加载`、`04 导出不含「PINN 代理」表述` |
| 05 | 结果/流场/导出非同一求解 | 全部绑定 `run`：`Σunits = total`；参考值仅在偏航组合完全匹配时附上；导出取本次 run，不重算 | `05 Σ逐机 = 总功率`、`05 非存档组合不借用参考值`、`05 导出绑定本次运行` |
| 06 | 未求解先下发预置答案 | 步骤跳转/挂载只读不求解，不自动 `applyDemoYaw` | `06 进步骤不调用求解器`、`06 挂载只推理，不自动求解`、`06 ?step= 不再触发自动优化` |
| 07 | 稳态预测与转动中的机舱混叙 | 面板标题 `目标角稳态预测`，表格三列 `目标角/实际角/误差`，执行状态 `死区保持/执行中 0.3°/s · 约 N s`；主视图标"执行过程示意"；导演卡标 `×6 编舞（真实 0.3°/s）` | `selftest` `P2 执行器 0→30° 85~130 s`；`step3_1366.png`、`director_23.png` |
| 08 | 5° 步长撞 5° 死区 | 保留死区，滑块步长改 0.5°，状态明确"已接收、误差未达启动阈值"；正负边界与 4°/5°/10° 均有用例 | `08 0→5° 起动`、`08 0→4° 不动`、`08 0→−5° 起动` |
| 09 | 遥测接的是控制参数不是观测 | 拆 `ControlFrame` / `ObservationFrame`；观测帧必须 `deidentified: true`、机组号属于当前布局、缺测 `null` 不补零；CSV 模板往返 | `09 未声明脱敏 → 拒收`、`09 缺测行留空`、`09 missing 行带数值 → 记录`、`09 CSV 模板往返` |
| 10 | 断线/坏帧半更新 | 整帧原子提交：长度/时间戳/版本/数值任一不合法整帧拒收；`applyTelemetry` 单次 set；断线退避封顶 16 s | `10 长度不对 → 整帧拒收`、`10 过期帧拒收`、`10 applyFrame 不在校验前写 store`、`10 退避 0.5/1/2/4/8/16 s` |
| 11 | 拖时间轴 ≠ 回放历史 | 明确命名为"情景浏览：只改变日内风况，不重放历史指令"（时间轴 aria-label + 底栏）；回放另设 `?replay=1` 只读观测对照，不冒充历史状态 | `Hud.tsx` 时间轴 aria-label；`ReplayPanel.tsx` 文件头"只读，不写 store"；`replay` 单测 |
| 12 | 一天曲线外推全年 | 标签改"模拟全天电量（固定控制量，48×0.5 h）"与"代表日等效年化（8760 h 假设）"，容量系数同屏；不写"今日已发/年收益" | `step3_1920.png` 功率卡；`farmSim.ts` 注释与字段名 |
| 13 | 复核计时含整理表格、重复导出清零 | 计时只包住重算；`ms` 来自本次 run、连续导出逐字节相同；未测得为 `null` | `13 复核是真实重算`、`13 连续两次导出：整份 JSON 相同`、`13 未测得的耗时是 null` |
| 14 | 搜索次数 3×13=42 | 改为读取实际计数：`candidateEvals=39`（3×13）+ `stageConfirmations=3` = 42，并断言分阶段合计 | `14 候选评估 = 3 × 13 = 39`、`14 阶段确认 = 3，总调用 = 42`、`14 阶段调用合计 = 总调用` |
| 15 | README 尾流参数与默认代码不一致 | 双行参数表：主场景 `WAKE_K=0.021`（Jensen）vs 七步 `TI=0.06`（GCH），写明"k 与 TI 不是一回事"；补提交号/Node/两种布局自检数 | `twin/README.md` 「模型与参数」；本文件头部 |
| 16 | 窄屏面板遮住场景 | ≤900 px 改为"上方场景 + 下方可收起面板"，滑块/表格全宽；390×844 无横向溢出、关键数值不被截断 | `docs/evidence_v2/step3_390.png`、`step3_1366.png`、`step3_1920.png` |

---

## 两阶段审查

### 阶段一 · 规格合规审（逐条对照验收表）

- 24 条 D/S/P/V/H/R 全部有当场证据，0 条 FAIL；每条证据是命令输出、断言名或截图路径，未使用"应该没问题"。
- 三处规格冲突按"诚实优先"处理，并记录：
  1. **P1 口径**：后处理 composer 每帧多次 `renderer.render()` 且 `info.autoReset` 会把计数重置成最后一个全屏 quad（自查时实测 `1 call / 1 tri`）。改为关闭自动清零、读取上一帧全部 pass 累计，并在面板与 README 写明"含后处理 pass"，不冒充纯场景 draw calls。
  2. **V3 lint**：oxlint 的 React Compiler `immutability` 对 R3F 每帧写 `camera/controls` 报错。按 `CameraRig` 既有口径加文件级 `oxlint-disable` 并写明理由，不关闭整条规则；未使用导入全部删除。
  3. **导演模式**：`?demo=1` 是成片，右列控件隐藏、结论卡不透明，避免章节卡/结论卡与 HUD 控件叠字；左列 KPI 保留作对照。
- 未把"通过数"当门槛：277/274 是当前值，门槛仍是 161/158。

### 阶段二 · 代码质量审（改动面 / 风险）

- 改动只在 `twin/`：数据层（farmSim/turbinePhysics/telemetryContract/replay/ti/faults/provenance）、控制层（yawDrive）、HUD（Hud/DebugPanel/ReplayPanel/LinkChip/SourceBadge）、演示层（DemoPanel/DirectorCut/directorTimeline）。`viz/`、`pinn/`、`optimization_control/` 零改动。
- 纯函数与 DOM 分离：`telemetryContract.ts`、`directorTimeline.ts`、`replay.ts` 均可在 Node 下跑，selftest 无浏览器依赖。
- 无新增网络请求；无新增常驻定时器；`__freezeCachesForTest` / `__zeroYaw` 仅自检钩子，运行期无消费者。
- 目录新增 `docs/evidence_v2/`（8 张 PNG，6.2 MB）作为验收证据；构建产物不入库。

## 未检查项与风险

1. **性能数字不是显卡实测**：headless Chromium 用 SwiftShader 软渲染，148/262 draw calls 与 p50 0.000 ms 只证明"计数链路通、无异常"，不能代表真实 GPU 帧率；答辩现场需用真机复核 fps。
2. **390 px 只验证了"不截断"**：表格在 390 宽下字号很小，未做触控手势/横屏实测；键盘调角只验证了 DOM 可聚焦（`role=slider` + 步进按钮），未做完整 Tab 走查。
3. **回放不是历史状态机**：`?replay=1` 是"观测 CSV vs 当前内核稳态"的只读对照，不重放历史偏航/功率目标；界面已明确写"情景浏览"，但若答辩需要"历史回放"，仍需事件快照（未实现，不在本次范围）。
4. **OOD 只做提示不做拦截**：TI 超出 [0.04,0.12] 仍允许计算并标 `OOD 外推`，这是有意的（演示需要看到越界后果），但结论不能引用该区间数值。
5. **快照/截图时效**：证据截图对应提交见根 README「审查提交」；若后续改 UI，需重拍，不能沿用。


---

## 答辩前待办（未签收，不由沙箱代签）

| 项 | 为什么不能在这里签 | 交付动作 |
|---|---|---|
| **真机 GPU 性能基线** | 本沙箱只有 SwiftShader 软渲染，`p50 0.000 ms` 与 148/262 draw calls 只能证明计数链路通，**不能进论文/PPT** | 在自己电脑 Chrome 打开 `?debug=1&layout=1x3&freeze=1&t=6`，截一张含「渲染器 = 你的 GPU 型号」+ p50/p95/p99 的图，替换/并列 `docs/evidence_v2/`；DEBUG 面板已直接显示渲染器名，无法再用软渲染冒充 |
| **`audit.mjs` 对拍** | 仓库内不存在 `audit.mjs`（`find` 无结果），无法贴其输出；现有可复现证据是 `npm run verify` 与 `selftest` | 若你本地确有该脚本，请把输出贴回；注意 1.25×10⁻¹² kW（仓库记录）与 2.73×10⁻¹² kW（你转述）是**同一量级的移植一致性**，都不能写成 PINN 精度或真实收益 |
| **OOD 口头防弹** | 界面已写死"不作为控制依据"，但评委仍可能追问 | 标准接话：**"我们故意不拦截，是为了让人看到外推区间；结果标红 FAULT-OOD，只用于展示，不进入任何控制/收益结论。"** |
| **导演 6× 倍速** | 画面已常驻 `6× 偏航演示倍速 · 真实执行器 0.3°/s`（左下角，27 帧起全程可见），但放映时仍要口头点一句 | 开场白加一句："为了 30 秒讲完，偏航执行按 6× 压缩；真实执行器仍是 0.3°/s。" |

### 科研底线（写死，不许改写）

- 浏览器 TS GCH 与 Python FLORIS 的逐式残差（1e-12 kW 量级）只证明**同一套方程的移植一致性**，不是 PINN 代理精度，也不是风电场真实收益。
- `physical_validation: false` 仍然成立；界面与文档没有任何"物理已验证 / 毫秒级实时控制"的宣称。
- 1×3 的 +22.11% 来自 FLORIS 离线 oracle，属【参考仿真】，不是现场实测。
