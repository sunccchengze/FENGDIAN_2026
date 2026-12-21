// ================================================================
// 七步演示数据层（?demo=1&panel=steps · 9.19 §二 流程）
// ----------------------------------------------------------------
// 两路数据，界面上永不混写（§二 界面纪律）：
//   参考模型 = FLORIS 4.6.6 GCH tandem3 oracle（**离线仿真存档**，不是现场实测）
//              → 【参考仿真 · FLORIS 4.6.6】
//   快速模型 = 本仓 TS GCH 内核（与 FLORIS GCH 同方程的 TS 移植，不是神经网络）
//              → 【快速计算 · TS GCH】
// PINN 换入点 = inferCase()：李锦飞 PINN 就绪后仅替换本函数内部；
//   **当前版本没有加载任何权重**，任何界面/导出都不得把它叫做 PINN 推理。
//
// v2 · 审查报告（2026-12-20）修复：
//   02 「实测」标签 → 「参考仿真」（FLORIS 是仿真，不是传感器观测）
//   03 41 条记录 = 38 组不同偏航输入（4 条零角度记录），两套口径都报
//   04 快速模型明确标注为 GCH 方程移植，PINN 未接入
//   05 一次求解只产生一份 RunResult：卡片/流场/导出全部读它，禁止 [30,25,0] 写死
//   13 复核计时改为"重算 + 与参考值比对"，流场耗时随 RunResult 快照保存（导出不清零）
//   14 调用数改为 39 次候选评估 + 3 次阶段确认 = 42（读取实测 calls）
// ================================================================

import { ORACLE } from '../data/oracle/florisGchOracle.ts'
import { evaluateFarmScene } from '../core/physics/evalFarm.ts'
import { sampleHubPlane } from '../core/physics/gch.ts'
import { LAYOUTS } from '../scene/layouts.ts'

// ---- 工况（9.19 §二：输入范围明确显示；超出已验证范围时提示）----
export const DEMO_WIND = { uInf: 8.0, fromDeg: 0.0, ti: 0.06 } as const
/** FLORIS tandem3 oracle 的已验证范围（唯一工况，R42 生成） */
export const VERIFIED_RANGE = { uInf: 8.0, fromDeg: 0.0, ti: 0.06 } as const
/** 参考列（离线仿真存档） */
export const TAG_REF = '【参考仿真 · FLORIS 4.6.6】'
/** 快速列（浏览器端同方程移植） */
export const TAG_FAST = '【快速计算 · TS GCH】'
/** 本次运行实际执行的模型（导出/界面逐字使用） */
export const MODEL_EXECUTED = 'TS GCH（evaluateFarmScene；FLORIS 4.6.6 同方程移植）'
/** PINN 状态（界面逐字使用：不允许出现"PINN 代理"这种表述） */
export const PINN_NOTE = '未接入：本次运行未加载任何神经网络权重，误差表是 GCH 移植一致性检验'
/** 验证集只有一种来流条件（8 m/s / 北风 / TI 6%），扩展必须先补参考值 */
export const INFLOW_CONDITIONS = 1

// ---- 场景几何（1×3 串列 = 3×3 中列，T01 北/上游 → T03 南）----
export const DEMO_UNITS = LAYOUTS['1x3'].units
export const SCENE_X = DEMO_UNITS.map((u) => u.x)
export const SCENE_Z = DEMO_UNITS.map((u) => u.z)
const FLORIS_X = SCENE_X.slice()
const FLORIS_Y = SCENE_Z.map((z) => -z) // 场景 +z=南 → FLORIS y=北
export const DEMO_SCENE = { x: FLORIS_X.slice(), z: SCENE_Z.slice() }

// ---- 图表配色常量（界面纪律：参考=蓝 / 快速模型=琥珀，永不混色）----
export const CC = {
  axis: 'rgba(110,215,255,0.45)',
  grid: 'rgba(110,215,255,0.14)',
  text: '#8fb8cf',
  textHi: '#d7f6ff',
  ref: '#38bdf8',
  fast: '#fbbf24',
  none: '#38bdf8',
  opt: '#fbbf24',
  err: '#f87171',
}

// ---- 固定色标（§二 红线：不得通过自动改变色标夸大变化）----
export const SCALES = {
  u: [0, 8] as const,
  p: [0, 3600] as const,
  uEff: [4, 9] as const,
  errKwLog: [1e-14, 1e-9] as const,
  msLog: [0.05, 20] as const,
}

// ---- 流场网格（FLORIS 系；北在上 = +y 朝上）----
export const FIELD_N = 33
export const FIELD_XS: number[] = []
export const FIELD_YS: number[] = []
for (let i = 0; i < FIELD_N; i++) FIELD_XS.push(-450 + (700 * i) / (FIELD_N - 1))
for (let j = 0; j < FIELD_N; j++) FIELD_YS.push(-500 + (2000 * j) / (FIELD_N - 1))

// ---- 快速模型推理（PINN 换入点 · 推理计时钩子）----
export interface InferResult {
  totalKw: number
  p: number[]
  uAvg: number[]
  ms: number
}
export function inferCase(yaw: readonly number[]): InferResult {
  const t0 = performance.now()
  const r = evaluateFarmScene(DEMO_SCENE, { ...DEMO_WIND }, yaw.slice())
  const ms = performance.now() - t0
  return {
    totalKw: r.totalKw,
    p: r.turbines.map((t) => t.powerKw),
    uAvg: r.turbines.map((t) => t.uAvg),
    ms,
  }
}

// ---- 工况表（§七 验收：≥20 个独立测试工况）----
// 快速模型为闭式内核（无训练过程、未对本工况组拟合）→ 41 条记录全部可视为
// 未参与训练的独立测试；但按偏航三元组去重后只有 38 组（4 条零角度记录同输入）。
export interface DemoCase {
  id: string
  label: string
  yaw: readonly number[]
  refTotalKw: number
  refP: readonly number[]
  refUEff: readonly number[]
  refVel: readonly number[]
  refSec: number
  predTotalKw: number
  predP: number[]
  predUAvg: number[]
  predMs: number
  errKw: number
  errPct: number
  maxUnitErrKw: number
  maxUnitErrUEff: number
}

const fmtYaw = (v: number) => (v > 0 ? `+${v}` : `${v}`)

export function buildCases(): DemoCase[] {
  const t3 = ORACLE.tandem3
  const out: DemoCase[] = []
  const add = (
    id: string, label: string, yaw: readonly number[],
    ref: { totalKw: number; p: readonly number[]; uEff: readonly number[]; vel: readonly number[]; sec: number },
  ): void => {
    const pred = inferCase(yaw)
    let maxP = 0, maxU = 0
    for (let i = 0; i < 3; i++) {
      maxP = Math.max(maxP, Math.abs(pred.p[i] - ref.p[i]))
      maxU = Math.max(maxU, Math.abs(pred.uAvg[i] - ref.uEff[i]))
    }
    const errKw = pred.totalKw - ref.totalKw
    out.push({
      id, label, yaw: [...yaw],
      refTotalKw: ref.totalKw, refP: ref.p, refUEff: ref.uEff, refVel: ref.vel, refSec: ref.sec,
      predTotalKw: pred.totalKw, predP: pred.p, predUAvg: pred.uAvg, predMs: pred.ms,
      errKw, errPct: (errKw / ref.totalKw) * 100,
      maxUnitErrKw: maxP, maxUnitErrUEff: maxU,
    })
  }
  const refOf = (o: { totalKw: number; pKw: readonly number[]; uEff: readonly number[]; vel: readonly number[]; sec: number }) =>
    ({ totalKw: o.totalKw, p: o.pKw, uEff: o.uEff, vel: o.vel, sec: o.sec })
  add('none', '基准 · 零偏航', [0, 0, 0], refOf(t3.none))
  for (const c of t3.unified) add(`unified${fmtYaw(c.yaw)}`, `统一偏航 ${fmtYaw(c.yaw)}°（三机同角）`, [c.yaw, c.yaw, c.yaw], refOf(c))
  for (const c of t3.upstreamScan) add(`up${fmtYaw(c.yaw)}`, `上游偏航 ${fmtYaw(c.yaw)}°（仅 T01）`, [c.yaw, 0, 0], refOf(c))
  for (const c of t3.midstreamScan) add(`mid${fmtYaw(c.yaw)}`, `中游偏航 ${fmtYaw(c.yaw)}°（仅 T02）`, [0, c.yaw, 0], refOf(c))
  add('greedy', '逐机贪心 [30,25,0]', t3.greedy.yaw, refOf(t3.greedy))
  return out
}

export const findCase = (cases: DemoCase[], id: string): DemoCase => {
  const c = cases.find((x) => x.id === id)
  if (!c) throw new Error(`demo case not found: ${id}`)
  return c
}

// ---- 去重审计（审查 03）：41 条记录 / 38 组不同输入 ----
export interface CaseAudit {
  records: number
  uniqueInputs: number
  zeroIds: string[]
  inflowConditions: number
  /** 归一化绝对误差：Σ|ΔP| / Σ|P_ref|（%），41 条与 38 组两种口径 */
  nmae41Pct: number
  nmaeUniquePct: number
}
const yawKey = (y: readonly number[]) => y.join(',')
export function buildCaseAudit(cases: DemoCase[]): CaseAudit {
  const pct = (arr: DemoCase[]): number => {
    let sa = 0, sr = 0
    for (const c of arr) { sa += Math.abs(c.errKw); sr += c.refTotalKw }
    return sr > 0 ? (sa / sr) * 100 : 0
  }
  const unique: DemoCase[] = []
  const seen = new Set<string>()
  for (const c of cases) {
    const k = yawKey(c.yaw)
    if (seen.has(k)) continue
    seen.add(k)
    unique.push(c)
  }
  return {
    records: cases.length,
    uniqueInputs: unique.length,
    zeroIds: cases.filter((c) => c.yaw.every((v) => v === 0)).map((c) => c.id),
    inflowConditions: INFLOW_CONDITIONS,
    nmae41Pct: pct(cases),
    nmaeUniquePct: pct(unique),
  }
}

// ---- 增减方向（审查 01）：负偏航 ≠ 降功率，方向只由相对基准的差值决定 ----
export type GainDirection = 'up' | 'down' | 'flat'
export function relPct(kw: number, baseKw: number): number {
  return baseKw > 0 ? (kw / baseKw - 1) * 100 : 0
}
/** 容差 0.05%（避免浮点噪声被讲成"提升/下降"） */
export function gainDirection(kw: number, baseKw: number, tolPct = 0.05): GainDirection {
  const d = relPct(kw, baseKw)
  return d > tolPct ? 'up' : d < -tolPct ? 'down' : 'flat'
}

// ---- 快速模型逐机贪心（与 oracle greedy 同定义：上游→下游，CAND 5° 网格）----
export interface OptStage {
  stage: 'upstream' | 'midstream' | 'downstream'
  stageZh: string
  candBest: number
  yaw3: number[]
  totalKw: number
  /** 该阶段耗时（ms）：13 次候选 + 1 次确认 */
  ms: number
  /** 该阶段调用次数（恒为 CAND.length + 1） */
  calls: number
}
export interface OptimizeRun {
  stages: OptStage[]
  yaw: number[]
  totalKw: number
  ms: number
  calls: number
  /** 候选评估数（3 × 13）与阶段确认数（3）—— 界面按实测值显示，不写"3×13=42" */
  candidateEvals: number
  stageConfirmations: number
}
export const CAND = [-30, -25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25, 30] as const

export function runGreedy(): OptimizeRun {
  const t0 = performance.now()
  const stages: OptStage[] = []
  let calls = 0
  const best: number[] = [CAND[0], CAND[0], CAND[0]]
  const bestVal: number[] = [-Infinity, -Infinity, -Infinity]
  const stageMeta = [
    { stage: 'upstream' as const, zh: '上游 T01', idx: 0 },
    { stage: 'midstream' as const, zh: '中游 T02', idx: 1 },
    { stage: 'downstream' as const, zh: '下游 T03', idx: 2 },
  ]
  const prefix = (k: number) => Array.from({ length: 3 }, (_, i) => (i <= k ? best[i] : 0))
  for (let k = 0; k < 3; k++) {
    const st0 = performance.now()
    let stageCalls = 0
    for (const a of CAND) {
      const y = prefix(k)
      y[k] = a
      const r = inferCase(y)
      calls++; stageCalls++
      if (r.totalKw > bestVal[k]) { bestVal[k] = r.totalKw; best[k] = a }
    }
    const confirm = inferCase(prefix(k))
    calls++; stageCalls++
    stages.push({
      stage: stageMeta[k].stage, stageZh: stageMeta[k].zh,
      candBest: best[k], yaw3: prefix(k), totalKw: confirm.totalKw,
      ms: performance.now() - st0, calls: stageCalls,
    })
  }
  const ms = performance.now() - t0
  const finalYaw = [...best]
  return {
    stages, yaw: finalYaw, totalKw: stages[2].totalKw, ms, calls,
    candidateEvals: CAND.length * 3, stageConfirmations: 3,
  }
}

// ---- 流场（轮毂高度水平截面 · 展示口径）----
// 审查 13：耗时随返回值快照，不再用"读取即清零"的全局累加器
export interface FieldResult {
  u: Float64Array
  ms: number
}
export function hubField(yaw: readonly number[]): FieldResult {
  const t0 = performance.now()
  const u = sampleHubPlane(FLORIS_X, FLORIS_Y, { ...DEMO_WIND }, yaw.slice(), FIELD_XS, FIELD_YS)
  return { u, ms: performance.now() - t0 }
}

// ---- 复核（审查 13）：真实重算 + 与参考值比对，而不是"整理表格" ----
export interface ReviewResult {
  caseId: string
  yaw: number[]
  refKw: number
  predKw: number
  errKw: number
  maxUnitErrKw: number
  ms: number
}
export function reviewCase(c: DemoCase): ReviewResult {
  const t0 = performance.now()
  const r = evaluateFarmScene(DEMO_SCENE, { ...DEMO_WIND }, [...c.yaw])
  let maxE = 0
  for (let i = 0; i < 3; i++) maxE = Math.max(maxE, Math.abs(r.turbines[i].powerKw - c.refP[i]))
  const ms = performance.now() - t0
  return {
    caseId: c.id,
    yaw: [...c.yaw],
    refKw: c.refTotalKw,
    predKw: r.totalKw,
    errKw: r.totalKw - c.refTotalKw,
    maxUnitErrKw: maxE,
    ms,
  }
}

// ---- 单次求解（审查 05）：一份 RunResult 绑定指令、预测、流场、参考与耗时 ----
export interface DemoRun {
  runId: string
  startedAt: string
  yaw: number[]
  predTotalKw: number
  predP: number[]
  predUAvg: number[]
  field: FieldResult
  optimize: OptimizeRun
  /** 仅当该偏航组合恰好落在存档网格内时附参考；否则 null（不借用旧值） */
  matchedCaseId: string | null
  matchedRef: { totalKw: number; p: readonly number[] } | null
  /** 求解阶段测得的优化耗时（ms） */
  optimizeMs: number
}
export function matchCase(cases: DemoCase[], yaw: readonly number[]): DemoCase | null {
  const k = yawKey(yaw)
  return cases.find((c) => yawKey(c.yaw) === k) ?? null
}
export function solveRun(cases: DemoCase[]): DemoRun {
  const opt = runGreedy()
  const yaw = [...opt.yaw]
  const ev = evaluateFarmScene(DEMO_SCENE, { ...DEMO_WIND }, yaw)
  const field = hubField(yaw)
  const matched = matchCase(cases, yaw)
  const stamp = new Date().toISOString()
  return {
    runId: `tandem3-run-${stamp.replace(/[-:.TZ]/g, '').slice(0, 14)}`,
    startedAt: stamp,
    yaw,
    predTotalKw: ev.totalKw,
    predP: ev.turbines.map((t) => t.powerKw),
    predUAvg: ev.turbines.map((t) => t.uAvg),
    field,
    optimize: opt,
    matchedCaseId: matched?.id ?? null,
    matchedRef: matched ? { totalKw: matched.refTotalKw, p: matched.refP } : null,
    optimizeMs: opt.ms,
  }
}

// ---- 计时快照（审查 13）：求解完成后不可变；导出只读，不清零 ----
export interface DemoTimings {
  /** 41 条快速模型推理总耗时（ms） */
  inferMs: number
  /** 本次求解读数：优化搜索 */
  optimizeMs: number | null
  /** 本次求解读数：复核重算（重算 + 比对参考） */
  reviewMs: number | null
  /** 本次求解读数：流场采样（随 RunResult） */
  fieldMs: number | null
}

// ---- 汇总（步骤 7 导出用）----
export interface DemoSummary {
  caseId: string
  runId: string
  timestamp: string
  model: { executed: string; pinnLoaded: false; pinnNote: string }
  dataSource: Record<string, string>
  config: {
    wind: { uInf: number; fromDeg: number; ti: number }
    layout: string
    baselineYaw: number[]
    optimizedYaw: number[]
  }
  audit: CaseAudit
  results: {
    baseline: { refKw: number; refP: readonly number[]; predKw: number; predP: number[] }
    optimized: {
      refKw: number | null
      refP: readonly number[] | null
      predKw: number
      predP: number[]
      gainPctPred: number
      gainPctRef: number | null
      matchedCaseId: string | null
    }
    maxUnitErrKw: number
    nmaeTotalKwPct: number
    nmaeUniqueKwPct: number
    review: ReviewResult | null
    cases: Array<{ id: string; label: string; yaw: number[]; refKw: number; predKw: number; errKw: number; refSec: number; predMs: number }>
  }
  timings: DemoTimings
  notes: string[]
}

export function buildSummary(
  cases: DemoCase[],
  run: DemoRun,
  timings: DemoTimings,
  review: ReviewResult | null,
): DemoSummary {
  const none = findCase(cases, 'none')
  const audit = buildCaseAudit(cases)
  let maxUnit = 0
  for (const c of cases) maxUnit = Math.max(maxUnit, c.maxUnitErrKw)
  return {
    caseId: 'tandem3-demo-2026-10-05',
    runId: run.runId,
    timestamp: run.startedAt,
    model: { executed: MODEL_EXECUTED, pinnLoaded: false, pinnNote: PINN_NOTE },
    dataSource: {
      [TAG_REF]: 'FLORIS 4.6.6 GCH 离线仿真存档（tandem3 oracle；docs/research/oracle/floris_gch_oracle_v1.json；生成脚本 generate_floris_gch_oracle.py）——不是现场实测',
      [TAG_FAST]: '本仓 TS GCH 内核（与 FLORIS GCH 同方程移植，41 条记录偏差 ≲1e-12 kW）；当前未加载 PINN 权重',
      场景: '1×3 串列（T01–T03，间距 632 m；NREL 5MW 参考机组 D=125.88 m，HH=90 m；场景系 +x=东 +z=南）',
    },
    config: {
      wind: { ...DEMO_WIND },
      layout: '1x3',
      baselineYaw: [0, 0, 0],
      optimizedYaw: [...run.yaw],
    },
    audit,
    results: {
      baseline: { refKw: none.refTotalKw, refP: none.refP, predKw: none.predTotalKw, predP: none.predP },
      optimized: {
        refKw: run.matchedRef?.totalKw ?? null,
        refP: run.matchedRef?.p ?? null,
        predKw: run.predTotalKw,
        predP: run.predP,
        gainPctPred: relPct(run.predTotalKw, none.predTotalKw),
        gainPctRef: run.matchedRef ? relPct(run.matchedRef.totalKw, none.refTotalKw) : null,
        matchedCaseId: run.matchedCaseId,
      },
      maxUnitErrKw: maxUnit,
      nmaeTotalKwPct: audit.nmae41Pct,
      nmaeUniqueKwPct: audit.nmaeUniquePct,
      review,
      cases: cases.map((c) => ({
        id: c.id, label: c.label, yaw: [...c.yaw],
        refKw: c.refTotalKw, predKw: c.predTotalKw, errKw: c.errKw,
        refSec: c.refSec, predMs: c.predMs,
      })),
    },
    timings: { ...timings },
    notes: [
      '轮毂高度截面是展示范围，不能自动解释为二维物理问题（9.19 §二 红线）。',
      '第一版不宣称真实风场在线控制或电网跟踪能力（9.19 §二 红线）。',
      `本次执行模型：${MODEL_EXECUTED}。${PINN_NOTE}；误差表 = 同方程移植一致性检验，不是神经网络精度。`,
      `验证集共 ${audit.records} 条记录、${audit.uniqueInputs} 组不同偏航输入、${audit.inflowConditions} 种来流（8 m/s / 北风 / TI 6%）。`,
      'refSec 为 FLORIS fm.run() 在 oracle 生成机上的墙钟（随 oracle 存档）；predMs 为当前浏览器端内核实测。两者跨机器，仅作量级对比，不作同机加速比结论。',
      '计时字段为本次求解的不可变快照：重复导出不重新计时、不清零。',
    ],
  }
}

export { ORACLE }
