# AEOLUS TWIN — 风电场偏航优化 · 数字孪生演示平台

> 用户原图「未来能源数字孪生系统」的高保真演示平台（1920×1080 等比舞台，深空蓝 · 纯白全息线稿）。
> 定位（docs/03 裁决）：大创结题法定交付物"多机协同智能功率控制与数字孪生演示平台"的**浏览器端演示形态**；零后端、完全离线。

## 冻结状态（先看这个）
`FROZEN.md` 的冻结仍有效。v2 只做「2026-12-20 审查 16 条收口」，按 **ADR-2026-008** 一次性豁免；
GCH 默认常数、`physical_validation: false`、零后端红线均未动。改动量与回退点见 `FROZEN.md` 文末。

## 技术栈
Vite 8 + React 19 + TS 6 + three 0.185 + R3F 9 + drei + @react-three/postprocessing + zustand。
字体全部 @fontsource 自托管（Noto Sans SC / Orbitron / Rajdhani / Share Tech Mono），无外部网络请求；历史 Barlow Condensed 两件已删除（AUD-23 收口）。

## 运行 / 自检
```bash
npm install
npm run dev        # http://localhost:5173/
npm run build      # tsc -b && vite build → dist/（0 错误）
npm run lint       # oxlint（0 警告 0 错误；R3F 每帧 ref/uniform 惯用法为带注释的文件级豁免）
npm run selftest   # 数据契约/渲染口径断言（当前 277 通过/0 失败；TWIN_LAYOUT=1x3 为 274/0；数字以当场运行为准，Node 22 原生类型剥离）
node scripts/shot.mjs <url> <out.png> [settleMs] [w] [h]  # 无头自拍（沙箱需 /tmp/nsslibs，真机无需）
node scripts/perfstats.mjs <url含debug>  # DrawCall/三角面/几何/错误（读 __aeolus_stats；含后处理 pass）
node scripts/probe.mjs <url含debug>       # 转子叶尖世界坐标探针（9 机，取证/穿模用）
npm run perftier   # 三档画质单帧计数 + 帧时长（high/medium/low，同参同机位）
npm run verify     # ★ 四条闸门一次跑完：lint → selftest → tsc + build（CI 同口径）
node scripts/qa2.mjs <baseUrl含debug> <curtail.png> <optimize.png>  # 联动/闭环证据注入器
```

## 数据口径（四类角标，界面逐面板挂标）
| 角标 | 含义 | 本仓实例 |
|---|---|---|
| 真实 | **有明确离线计算/来源，可引用但必须带条件**；不是现场实测 | NREL 5MW 几何与功率/推力表；FLORIS 4.6.6 离线仿真（只作参考列，界面标【参考仿真】） |
| 代理 | 浏览器端简化模型/推算，非物理验证 | Jensen 尾流（k=0.021）+ NREL 曲线、GCH 内核、逐机功率、年化电量、偏航寻优 |
| 演示 | 确定性演示数据皮肤，非 SCADA | 日剖面、告警流水、故障注入、30 s 导演 |
| 示意 | 几何/构图/概念，非工程数据 | 程序噪声地形（非 DEM）、场位布局、升压站构造 |

**观测列永远是空的**：本仓没有任何机组实测数据（无 SCADA）。离线仿真/引用件可以标「真实」，
但真实**观测**要进界面必须同时具备机组唯一编号、时间戳、单位、质量码（见 §遥测契约）；否则只能留在离线回放并标 `missing`。

> **几何口径注（R42 · 2026-10-05）**：钦定表数字（+24.04% / 8095.15 kW 等）属 **3×3 几何**。
> 1×3 串列数字来自 FLORIS 三机串列 oracle（tandem3：none 2702.22 kW、贪心 [30°,25°,0°] +22.11%），
> 见 `../docs/research/round42` §3.3——两套几何的数字**不得混写**。

页脚固定声明：**浏览器端演示数据 · 非 SCADA/FLORIS 实时值**。遥测按 `src/data/telemetry.ts`
契约（默认 DemoSource；`?ws=<url>` 仅在 `?debug=1` 下启用 DTAP 骨架，断线进入过期/断开状态）。

## 模型与参数（两处偏航参数不是同一个数）
| 场景 | 模型 | 关键参数 | 数据来源 | 布局 | 单位 |
|---|---|---|---|---|---|
| 主场景/HUD | Jensen 尾流 + 偏折 + NREL 5MW 功率表 | `WAKE_K = 0.021`（Jensen 扩张率，经 FLORIS 标定；`__setWakeTuning()` 可覆盖并自动失效缓存） | 浏览器端代理（【代理】） | 3×3 / 1×3（N 由 `scene/layouts.ts` 派生） | kW / MW / m·s⁻¹ / ° |
| 七步演示·快速列 | TS GCH（FLORIS 4.6.6 GCH 同方程移植） | `TI = 0.06`（唯一对标工况）；`CAND` 5° 网格；不读 `WAKE_K` | 浏览器端（【快速计算·TS GCH】） | 1×3 串列 | kW / m·s⁻¹ / ° |
| 七步演示·参考列 | FLORIS 4.6.6 GCH（离线） | GCH 默认常数 + Crespo–Hernandez 湍流 | 离线仿真存档（【参考仿真】） | 1×3 串列 | kW / m·s⁻¹ / ° |

`k` 与 `TI` 不是一回事：`k` 是 Jensen 尾流扩张率（几何），`TI` 是来流湍流强度（气象输入），
二者没有换算关系；GCH 内核的尾流恢复由后者驱动，主场景的 Jensen 模型由前者控制。
两套模型**不共享参数**，界面也不混写。

## 运行语义（数据契约，docs/08 §一）
- 坐标：+x=东，+z=南；风从北来 = windFrom 0°；**偏航 0°=对北来风**（绝对机舱方位，无 +8° 魔法偏移）。
- 唯一真值源：`farmFrame(tHours, unitYaw[N], targetMW) → FarmFrame`（纯函数、确定性、双层 memo；N=`FARM.length`，3×3=9 / 1×3=3，R42 起全部派生自 `scene/layouts.ts`）。
  HUD / 3D（frameBus 推送）/ 告警 / 图表 / 雷达读同一对象——联动即同一帧。
- 闭环（研究内容③）：需求功率 4–45MW（45=3×3 额定，1×3 自动 15）→ derateFrac/curtail 反馈；一键寻优 → N 机偏航角输出。
- 时间：真实 50s = 模拟 24h；拖轴 = **情景浏览**（只改日内风况，偏航指令/目标功率保持当前值），**不是历史回放**。

## 调试/QA 键（生产构建需先 `?debug=1` 解锁；dev 常开）
`?cam=方位角,仰角,距离[,tx,ty,tz]` 机位锁定（自动跳过开场）· `?t=10.2` 锁定时刻并暂停（A/B 截图可复现）
· `?debug=1` 调试面板（p50/p95/p99 + draw calls + **WebGL 渲染器名**；SwiftShader 只作链路验证）·
`?noveil=1` 关闭风纱层 · `?q=low|medium|high` 画质锁定 · `?intro0=1` 跳过开场 ·
`?layout=1x3|3x3` 布局切换（R42，默认 3×3；1×3=3×3 中列串列，T01–T03 北→南）·
`?freeze=1` 渲染相位冻结（R42，取证用：同参数两次渲染逐像素可比；演示默认关）·
`?demo=1` **30 s 导演演示**（确定性时间轴，`?t=23` 钉帧；编舞 ×6 压缩偏航执行，界面明示）·
`?demo=1&panel=steps` 九一九 §2 **七步面板**（1×3；参考列 = FLORIS 离线仿真存档【参考仿真】，快速列 = TS GCH【快速计算】，**未加载 PINN 权重**）·
`?replay=1` 脱敏离线回放（只读，文件不出浏览器，缺测留空）·
`?debug=1` 性能面板（p50/p95/p99 + draw calls/triangles）·
`window.__aeolus`（useSim/farmFrameNow）与 `window.__aeolus_stats()`（手动单帧渲染计数；
2026-10-05 重测 `?q=high` **3×3 267 calls / 586,756 tris**、**1×3 267 / 549,556**，medium 264/567,064 与 264/529,864，
low 231/440,060 两布局同；旧 2026-09-17 的 642,556 作废，见 `../docs/research/round42` §6.3）。

## 布局切换（2026-10-25 解冻新增）

顶栏「布局 `[3×3] [1×3]`」按钮组，当前布局高亮。点击 = 只改 URL 的 `layout` 一个参数后整页导航，
其余参数（`demo` / `step` / `q` / `debug` / hash）原样保留，所以开着七步演示面板切换不会丢演示。

| 方式 | 用法 |
|---|---|
| 界面按钮 | 顶栏「布局 3×3 / 1×3」（默认 3×3） |
| 七步演示入口 | 顶栏「看板 七步 · 开/关」——打开时自动带上 `demo=1&layout=1x3`，关闭只删 `demo`（布局不还原） |
| 出片模式 | `?hud=clean`：只隐**内部控件**（声场/布局/七步/画质），保留标题、挂钟、数据面板与三类角标 |

> ⚠ 舞台是固定 1920×1080 再整体缩放，**内部元素的可见性不许用 viewport 媒体查询控制**——
> 2026-10-25 就是因为 `@media (max-width:1280px){display:none}` 在预览窗里把两个芯片整块删掉（详见 ADR-2026-005 §8）。
| URL | `?layout=1x3`（1×3 = 3×3 中列的严格子集，T01–T03 北→南，间距 632 m ≈ 5.02D） |
| 构建期（仅自检/出图） | `TWIN_LAYOUT=1x3 npm run build` |
| 当前是哪个 | 左列「机组状态矩阵」标题 `Matrix 阵列 3×3` / `Matrix 串列 1×3`，与顶栏高亮同源 |

**为什么是整页重载而不是热切换**：`ACTIVE_LAYOUT / LAYOUT / FARM / CAM_HOTKEYS / N_UNITS` 都是模块加载时
定死的几何真值，89 处引用、多数在模块顶层求值；热切换要把它们全改成响应式并重建整棵场景图，
代价与回归风险不成比例。取舍与重开条件见 [`../docs/decisions/ADR-2026-005`](../docs/decisions/ADR-2026-005-twin解冻与布局切换按钮.md)。
重载的已知代价：重放开场动画、镜头与滑杆状态回到默认（按 `Esc`/空格/`Y` 可跳过开场）。

> 口径不变：3×3（九机，+24.04% 那套）与 1×3（三机串列，2702.22 kW / +22.11% 那套）的**数字不得混用**，
> 见 `../docs/13` 与 `../docs/research/round42` §3.3。切换按钮只换几何，不换数据口径。

## 遥测契约（09/10）
- **本演示不控制任何真实机组**：没有 SCADA/OPC-UA/Modbus 连接，所有指令只写入浏览器状态。
- 字段分三类（`src/data/telemetryDictionary.ts`）：**指令**（tHours/unitYaw/targetMW/playing/sentAt）、
  **观测**（powerKw/windMs/yawDeg/quality，当前一律"无"）、**推算**（totalMW/wakeLossPct/actYaw）。
- 控制帧 `{v, sentAt, tHours, unitYaw[], targetMW, playing?}` **整帧校验后一次提交**；
  版本/长度/时间戳（>30 s 过期、超前 5 s 拒收）/数值不合法 → 整帧丢弃，绝不半更新。越界值（如 999°）钳到 ±30° 并记录。
- 链路四态：**演示 / 在线 / 过期（>10 s 无帧）/ 断开**，界面显示最后有效帧时间。
- 离线回放只接受**已脱敏**文件（`deidentified: true`），CSV 列固定
  `time,unit,power_kw,wind_ms,yaw_deg,quality`；缺测必须 `quality=missing` + 空值，界面留空。
- 回放与仿真并排展示，**只读**，不反推控制、不校准模型。

## 复现（2026-12-20 审查口径 · 提交 `96ade25`）
```bash
node -v                      # v22.22.3
npm run selftest             # 3×3：277 通过 / 0 失败
TWIN_LAYOUT=1x3 npm run selftest   # 1×3：274 通过 / 0 失败
npx tsc -b && npx vite build # 0 错误
node scripts/shot.mjs 'http://127.0.0.1:5173/?demo=1&panel=steps&layout=1x3&debug=1&freeze=1&t=6&step=3&intro=0' /tmp/step3_1920.png 6000 1920 1080
```
> 截图与 perf 数字只在本机复核；沙箱 SwiftShader 的帧率不作结论。

### 验收证据（`docs/evidence_v2/`）
| 文件 | 地址（`?` 之后） | 看什么 |
|---|---|---|
| `step3_1920.png` | `demo=1&panel=steps&layout=1x3&debug=1&freeze=1&t=6&step=3&intro=0` | 七步第 3 步 1920：三列参数表、目标/实际/误差、四类角标、DEBUG 面板 |
| `step3_1366.png` | 同上，1366×768 | 三列不换行、面板不压场景 |
| `step3_390.png` | 同上，390×844 | 上方场景 + 下方抽屉，表格不截断 |
| `topdown_3x3.png` | `freeze=1&t=6&intro=0&cam=0,86,2850,0,40,-640` | 3×3 俯视：九台 + 尾流缆线全入画 |
| `close_1x3.png` | `layout=1x3&freeze=1&t=6&intro=0&cam=140,16,1350,-100,60,-640` | 1×3 近景：三台串列 + 海岸/升压站 |
| `fault_stop.png` | `layout=1x3&freeze=1&t=6&intro=0&fault=storm` | 26 m/s 切出：0.0 MW、0/3 台、矩阵全红、告警可读 |
| `ood.png` | `layout=1x3&freeze=1&t=6&intro=0&ti=0.18` | TI 越界：OOD 带与说明不溢出 |
| `director_23.png` | `demo=1&layout=1x3&freeze=1&t=23&intro=0` | 高潮帧：章节卡、结论卡（6.32→7.14 MW）、数据源、"再看一遍" |

> 证据对应提交 id 见根 `README.md`「审查提交」；改 UI 后必须重拍。

## 结构
```
src/
  data/       rng · turbinePhysics(NREL5MW+Jensen) · farmSim(真值源+寻优+告警引擎) · paths(等弧长LUT) · debug · telemetry(接入契约) · selftest 断言对象
  state/      simStore(zustand 控制态 + 时钟 + useFarmFrame)
  scene/      layouts(布局真值源 R42: 3×3/1×3 几何+舵机+锚点语义) · terrainUtil(世界真值, 派生自 layouts) · freeze(渲染相位冻结 R42) · turbine/geometry(NREL 5MW 参数化几何) · HoloTurbine/TurbineField
              CableNetwork · WindVeil · Substation · WorldTerrain · SkyAurora · SparkleGround
              TreeField(远岸森林, R36) · grassField(瓦片草地+剔除, R40 挂载) · audio/(WebAudio 声场, R40) · Callouts(防重叠/避让HUD) ·
              CameraRig(13节点+书签+跳过) · Effects(三档) · PerfGovernor · EnvSetup · frameBus
  hud/        Hud.tsx(1920×1080 等比舞台：KPI/矩阵/雷达/图表/控制台/告警/信息卡/时间轴)
scripts/      shot.mjs · shot2.mjs · shotlocal.mjs · probe.mjs · qa2.mjs · qa_audio.mjs · qa_audio_far.mjs ·
              qasmoke.mjs · perftier.mjs · perfstats.mjs · sunprobe.mjs · moontrack.py · framestats.py ·
              horizoncheck.py · abdiff.py · selftest.mts · calibrateWake.mts · introStats.mts ·
              bootstrap.sh（沙箱一键恢复依赖，现行 NSS 伪库方案）· rebuild-nss.sh（整源码编译 NSS 的重型备选，保留备查、勿作默认）· nss_stub.c / nss_version.map（伪库源）
```

## 已知边界（v3 阶段工作，非缺陷隐瞒）
- 浏览器内不集成 FLORIS（包体/依赖越"零后端"红线）；代理模型与 FLORIS 的系统偏差未实测（E7 口径见 docs/08 §四）。
- 多用户/权限/审计、真实 DEM 与测风塔接入、在线自整定控制：见 docs/02 路线图与 docs/08 §五。
- 构建 chunk>500kB 提示来自 three 单包（1,278 kB / gzip 384 kB）；业务代码 150 kB、floris3d 数据 130 kB 已各自分包。
- R29–R37 场景层进度与遗留：见 `../docs/research/round36_海岸真实化与远岸森林.md`（含 R36b/R36c/R37）
  与 `../docs/research/round38_残项收口与裁决.md`（**R40 校正 2026-09-17**：草地 `grassField` 已挂载并配齐剔除、
  声场 T9 真实现、偏航执行器补验证，见 `../docs/research/round40_声场真实化_草地挂载_偏航执行器.md`；岛上无树/软渲染口径等残项以该文件为准）。
- 帧率类数字**一律不要引用沙箱值**：SwiftShader 软件渲染（本沙箱 2 核）与真机 GPU 差一个量级，
  `npm run perftier` 只用于档间相对比较与计数回归。
