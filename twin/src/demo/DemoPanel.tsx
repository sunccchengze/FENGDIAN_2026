// ================================================================
// R44 演示面板（?demo=1&panel=steps · 9.19 §二 七步流程）
// ----------------------------------------------------------------
// 步骤：1 选择工况 / 2 查看基准 / 3 调整偏航 / 4 求解优化 /
//       5 复核效果 / 6 展示可靠性 / 7 导出材料
//
// 界面纪律（§二 原文 + 2026-12-20 审查报告）：
//   · 区分「模型建议」与「参考模型复核结果」，参考列只许来自离线仿真存档；
//   · 推理 / 优化 / 复核 / 流场分别计时，求解后冻结为不可变快照；
//   · 一次求解只产生一份 RunResult：卡片、流场、功率对比、导出全部读它；
//   · 进入步骤只翻页，绝不自动下发偏航；只有点击「开始求解」才下发；
//   · 求解前场景保持基准（0°）；改变风速/手拨角度即清除旧结果。
//
// 场景联动：偏航指令经 store 走 P2 执行器（0.3°/s、5° 死区、3° 停机滞环）。
// 截图口径：?demo=1&panel=steps&layout=1x3&freeze=1&step=N&cam=…&t=15&intro=0
// ================================================================

import { useEffect, useMemo, useRef, useState } from 'react'
import { useSim } from '../state/simStore.ts'
import { ACTIVE_LAYOUT, LAYOUTS, switchLayoutHref } from '../scene/layouts.ts'
import { FREEZE } from '../scene/freeze.ts'
import { YAW_RATE_DPS, YAW_DEADBAND_DEG } from '../core/control/yawDrive.ts'
import './demo.css'
import {
  DEMO_WIND, VERIFIED_RANGE, TAG_REF, TAG_FAST, MODEL_EXECUTED, PINN_NOTE, DEMO_UNITS, DEMO_SCENE, CC,
  buildCases, buildCaseAudit, findCase, hubField, buildSummary, solveRun, reviewCase,
  matchCase, relPct, gainDirection, CAND,
  type DemoCase, type DemoRun, type DemoTimings, type FieldResult, type ReviewResult,
} from './demoData.ts'
import { evaluateFarmScene } from '../core/physics/evalFarm.ts'
import { FlowFieldChart, PowerBars, RefPredCase, RefPredAll, AccTimeChart } from './charts.tsx'

const STEP_TITLES = ['选择工况', '查看基准', '调整偏航', '求解优化', '复核效果', '展示可靠性', '导出材料']
const LAYOUT1X3 = LAYOUTS['1x3']
const REF_MATCH_TOL_PCT = 0.05

type SolveState = 'idle' | 'solving' | 'done' | 'failed'

function applyDemoYaw(yaw: readonly number[]): void {
  const s = useSim.getState()
  for (let i = 0; i < 3; i++) s.setUnitYaw(i, yaw[i] ?? 0)
  if (FREEZE) {
    const act = [...s.actYaw]
    for (let i = 0; i < 3; i++) act[i] = yaw[i] ?? act[i]
    useSim.setState({ actYaw: act })
  }
}

function downloadText(name: string, text: string, mime: string): void {
  const blob = new Blob([text], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
function downloadSvg(el: SVGSVGElement | null, name: string): void {
  if (!el) return
  const s = new XMLSerializer().serializeToString(el)
  downloadText(name, `<?xml version="1.0" encoding="UTF-8"?>\n${s}`, 'image/svg+xml')
}

const num = (v: number, d = 1) => v.toFixed(d)
const yawStr = (y: number) => (y > 0 ? `+${y}` : `${y}`)
const dirZh = (d: ReturnType<typeof gainDirection>) => (d === 'up' ? '高于基准' : d === 'down' ? '低于基准' : '与基准持平')

export default function DemoPanel() {
  const q = useMemo(() => new URLSearchParams(location.search), [])
  const initialStep = Math.min(7, Math.max(1, parseInt(q.get('step') ?? '1', 10) || 1))

  const [step, setStep] = useState(initialStep)
  const [manualId, setManualId] = useState('none')
  const [customYaw, setCustomYaw] = useState<number[] | null>(null)
  const [run, setRun] = useState<DemoRun | null>(null)
  const [solveState, setSolveState] = useState<SolveState>('idle')
  const [solveErr, setSolveErr] = useState<string | null>(null)
  const [inferMs, setInferMs] = useState(0)
  const [review, setReview] = useState<ReviewResult | null>(null)
  const [cases, setCases] = useState<DemoCase[]>([])
  const [booted, setBooted] = useState(false)
  const reviewRef = useRef<ReviewResult | null>(null)
  const svgRefs = useRef<Record<string, SVGSVGElement | null>>({})
  const actYaw = useSim((s) => s.actYaw)

  // ---- 挂载：41 条快速模型推理（只推理，不下发任何偏航）----
  useEffect(() => {
    if (ACTIVE_LAYOUT !== '1x3') return
    const t0 = performance.now()
    const cs = buildCases()
    setInferMs(performance.now() - t0)
    setCases(cs)
    applyDemoYaw([0, 0, 0])
    setBooted(true)
  }, [])

  const audit = useMemo(() => (cases.length ? buildCaseAudit(cases) : null), [cases])
  const none = booted ? findCase(cases, 'none') : null
  const manual = booted ? findCase(cases, manualId) : null
  const effYaw = customYaw ?? manual?.yaw ?? [0, 0, 0]
  const effKey = effYaw.join(',')
  const inferredManual = useMemo(
    () => (customYaw ? evaluateFarmScene(DEMO_SCENE, { ...DEMO_WIND }, [...customYaw]) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- effKey 编码 customYaw
    [effKey],
  )

  // ---- 步骤 3 稳态场（目标角；与主视图的 actYaw 是两个时间尺度）----
  const step3Field = useMemo<FieldResult | null>(
    () => (booted && step === 3 ? hubField(effYaw) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- effKey 编码 effYaw
    [booted, step, effKey],
  )
  const baselineField = useMemo<FieldResult | null>(
    () => (booted ? hubField([0, 0, 0]) : null),
    [booted],
  )

  // ---- 步骤 6 复核：真实重算 + 与参考值比对（每份运行只测一次）----
  useEffect(() => {
    if (step !== 6 || !booted || !cases.length) return
    const id = run?.matchedCaseId ?? 'none'
    if (reviewRef.current?.caseId === id) return
    const r = reviewCase(findCase(cases, id))
    reviewRef.current = r
    setReview(r)
  }, [step, booted, cases, run])

  if (ACTIVE_LAYOUT !== '1x3') {
    return (
      <div className="demo-panel demo-block">
        <h2>演示需要 1×3 串列布局</h2>
        <p>本演示为三机串列（T01–T03）工况流程，当前是 3×3 阵列。</p>
        <button
          type="button"
          className="demo-goto1x3"
          onClick={() => { window.location.assign(switchLayoutHref(window.location.href, '1x3')) }}
        >
          切到 1×3 串列并继续演示 →
        </button>
        <p className="demo-blockhint">地址：<code>?demo=1&amp;layout=1x3</code></p>
      </div>
    )
  }
  if (!booted || !audit || !none) return null

  // 计时快照：全部来自本次运行 + 本次复核，导出只读
  const timings: DemoTimings = {
    inferMs,
    optimizeMs: run?.optimizeMs ?? null,
    reviewMs: review?.ms ?? null,
    fieldMs: run?.field.ms ?? null,
  }

  // ---- 动作 ----
  const goto = (n: number): void => {
    if (n < 1 || n > 7) return
    // 只翻页 / 切换基准视图：第 4 步之后绝不在此下发偏航
    if (n === 2) applyDemoYaw([0, 0, 0])
    else if (n === 3) applyDemoYaw(effYaw)
    setStep(n)
  }
  const invalidateRun = (): void => {
    if (solveState === 'done') {
      setRun(null)
      setSolveState('idle')
      reviewRef.current = null
      setReview(null)
    }
  }
  const startOptimize = async (): Promise<void> => {
    if (solveState === 'solving') return
    setSolveState('solving')
    setSolveErr(null)
    // 让"求解中"先上屏（求解是同步 CPU 计算，约 20 ms）
    await new Promise((r) => setTimeout(r, 40))
    try {
      const r = solveRun(cases)
      setRun(r)
      const rv = reviewCase(findCase(cases, r.matchedCaseId ?? 'none'))
      reviewRef.current = rv
      setReview(rv)
      applyDemoYaw(r.yaw)
      setSolveState('done')
    } catch (e) {
      setSolveState('failed')
      setSolveErr(e instanceof Error ? e.message : String(e))
    }
  }
  const selectCase = (c: DemoCase): void => {
    setManualId(c.id)
    setCustomYaw(null)
    invalidateRun()
    applyDemoYaw(c.yaw)
    setStep(3)
  }
  const onSlider = (i: number, v: number): void => {
    const yaw = [...effYaw]
    yaw[i] = v
    const hit = matchCase(cases, yaw)
    if (hit) { setManualId(hit.id); setCustomYaw(null) } else setCustomYaw(yaw)
    invalidateRun()
    applyDemoYaw(yaw)
  }

  // ---- 步骤 7 导出：同一运行连续导出 → 计时字段完全相同 ----
  const doExportJson = (): void => {
    if (!run) return
    const s = buildSummary(cases, run, { ...timings }, review)
    downloadText(`tandem3_${run.runId}.json`, JSON.stringify(s, null, 2), 'application/json')
  }

  const attach = (k: string) => (el: SVGSVGElement | null) => { svgRefs.current[k] = el }
  const refCard = (title: string, kw: number | null, p: readonly number[] | null, tag: string, cls: string) => (
    <div className={`demo-dualcard ${cls}`}>
      <div className="demo-dualtitle">{title} {tag}</div>
      <div className="demo-big">{kw == null ? '—' : num(kw)} <span>kW</span></div>
      <div className="demo-sub">
        {p ? `T01 ${num(p[0])} · T02 ${num(p[1])} · T03 ${num(p[2])} kW` : '本次偏航不在存档网格内 → 无参考值（不借用旧值）'}
      </div>
    </div>
  )
  const gate = (need: string) => (
    <div className="demo-card demo-gate">
      <h3>尚未求解</h3>
      <p className="demo-note">{need}。本页只展示求解后的结果，不会在进入步骤时自动运行优化。</p>
      <button className="demo-go" onClick={() => setStep(4)}>到第 4 步点击「开始求解」</button>
    </div>
  )

  const baseGroups = run
    ? (['T01', 'T02', 'T03', '总'] as const).map((n, i) => ({
      label: n,
      bars: [
        { value: i < 3 ? none.predP[i] : none.predTotalKw, color: CC.ref, name: 'base' },
        { value: i < 3 ? run.predP[i] : run.predTotalKw, color: CC.opt, name: 'opt' },
      ],
    }))
    : []

  return (
    <div className="demo-panel">
      <div className="demo-head">
        <div>
          <h2>偏航优化演示 · 七步流程</h2>
          <div className="demo-headsub">
            9.19 §二 演示界面 · 1×3 串列（{LAYOUT1X3.units.map((u) => u.id).join('→')}，北→南）· {DEMO_WIND.uInf} m/s 北风 · TI {num(DEMO_WIND.ti * 100, 0)}%
          </div>
        </div>
        <button className="demo-x" title="关闭演示面板" onClick={() => { const u = new URL(location.href); u.searchParams.delete('demo'); location.href = u.toString() }}>×</button>
      </div>

      <div className="demo-steps">
        {STEP_TITLES.map((t, i) => (
          <button key={t} className={`demo-step ${i + 1 === step ? 'on' : ''} ${i + 1 < step ? 'done' : ''}`} onClick={() => goto(i + 1)}>
            <i>{i + 1}</i>{t}
          </button>
        ))}
      </div>

      <div className="demo-body">
        {/* ================= 1 选择工况 ================= */}
        {step === 1 && (
          <>
            <div className="demo-card">
              <h3>测试集清点（先报口径，再报结论）</h3>
              <div className="demo-gain">
                <span><b>{audit.records}</b> 条记录</span>
                <span><b>{audit.uniqueInputs}</b> 组不同偏航输入</span>
                <span><b>{audit.inflowConditions}</b> 种来流</span>
              </div>
              <p className="demo-note">
                {audit.records} 条记录里有 {audit.zeroIds.length} 条是零偏航（{audit.zeroIds.join(' / ')} 都是 [0,0,0]°），去重后为 {audit.uniqueInputs} 组独立输入。
                表格保留 {audit.records} 条原始记录，统计同时给出两种口径（第 6 步）。
              </p>
            </div>
            <div className="demo-card">
              <h3>来流条件（输入范围明确显示）</h3>
              <div className="demo-windrow">
                <label>风速 (m/s)<input value={String(DEMO_WIND.uInf)} readOnly /></label>
                <label>来向（°，0=北）<input value={String(DEMO_WIND.fromDeg)} readOnly /></label>
                <label>湍流强度<input value={String(DEMO_WIND.ti)} readOnly /></label>
              </div>
              <div className={`demo-range ${JSON.stringify(DEMO_WIND) === JSON.stringify(VERIFIED_RANGE) ? 'ok' : 'warn'}`}>
                {JSON.stringify(DEMO_WIND) === JSON.stringify(VERIFIED_RANGE)
                  ? '✓ 当前工况在参考模型已验证范围内（8 m/s / 0° / TI 6% —— 该 oracle 的唯一验证工况）'
                  : '⚠ 超出参考模型已验证范围：参考值不可用，仅显示快速模型结果'}
              </div>
              <p className="demo-note">范围检查 = 统一坐标系/单位/机组参数 + 参考模型验证范围比对（§二 步骤 1 后台要求）。</p>
            </div>
            <div className="demo-card">
              <h3>坐标系 · 单位 · 机组参数</h3>
              <ul className="demo-list">
                <li>场景系：+x=东，+z=南（three.js Y-up）；FLORIS 系：x=东，y=北（y = −z）</li>
                <li>单位：m / m·s⁻¹ / kW / °；风速为轮毂高度（90 m）参考值</li>
                <li>{DEMO_UNITS.map((u) => `${u.id} (x=${u.x}, z=${u.z})`).join(' · ')}，行距 632 m（5.02D）</li>
                <li>NREL 5MW 参考机组：D = 125.88 m，HH = 90 m，额定 5000 kW</li>
              </ul>
            </div>
            <div className="demo-card">
              <h3>测试集（{audit.records} 条记录 / {audit.uniqueInputs} 组输入）</h3>
              <div className="demo-casegrid">
                {cases.map((c) => (
                  <button key={c.id} className={`demo-case ${c.id === manualId ? 'sel' : ''}`}
                    onClick={() => selectCase(c)}>
                    {c.label}<em>{num(c.refTotalKw, 0)} kW</em>
                  </button>
                ))}
              </div>
            </div>
          </>
        )}

        {/* ================= 2 查看基准 ================= */}
        {step === 2 && baselineField && (
          <>
            <div className="demo-two">
              <div className="demo-chartbox">
                <FlowFieldChart svgId="demo-c1-baseline" u={baselineField.u} title="① 基准流场（零偏航）" tag="快速模型场 · 轮毂高度截面" />
              </div>
              <div className="demo-chartbox">
                <PowerBars svgId="demo-c2-baseline" title="② 三机与总功率（基准）"
                  groups={(['T01', 'T02', 'T03', '总功率'] as const).map((n, i) => ({
                    label: n,
                    bars: [
                      { value: i < 3 ? none.refP[i] : none.refTotalKw, color: CC.ref, name: 'ref' },
                      { value: i < 3 ? none.predP[i] : none.predTotalKw, color: CC.fast, name: 'pred' },
                    ],
                  }))}
                  note="蓝=参考仿真 FLORIS 4.6.6 · 黄=快速计算 TS GCH（同刻度重合，偏差 <0.01 kW）" />
              </div>
            </div>
            <div className="demo-dual">
              {refCard('参考仿真输出', none.refTotalKw, none.refP, TAG_REF, 'ref')}
              {refCard('快速计算输出', none.predTotalKw, none.predP, TAG_FAST, 'fast')}
            </div>
            <p className="demo-note">
              零偏航基准：尾流轴对准 T02/T03，T02 单机仅 {num(none.refP[1], 0)} kW（T01 净风 {num(none.refP[0], 0)} kW）——偏航优化的改进空间来源。
              参考列是离线仿真存档，不是现场实测。
            </p>
          </>
        )}

        {/* ================= 3 调整偏航 ================= */}
        {step === 3 && manual && step3Field && (
          <>
            <div className="demo-card">
              <h3>控制变量（三机偏航目标角，±30° 量程 · 5° 步进）</h3>
              <div className="demo-yawrow">
                {DEMO_UNITS.map((u, i) => (
                  <label key={u.id} className="demo-yaw">
                    {u.id} 目标角
                    <input type="range" min={-30} max={30} step={5} value={effYaw[i] ?? 0}
                      onChange={(e) => onSlider(i, Number(e.target.value))} />
                    <b>{yawStr(effYaw[i] ?? 0)}°</b>
                  </label>
                ))}
              </div>
              <table className="demo-table demo-table-scroll">
                <thead><tr><th>单元</th><th>目标角</th><th>实际角</th><th>误差</th><th>执行状态</th></tr></thead>
                <tbody>
                  {DEMO_UNITS.map((u, i) => {
                    const cmd = effYaw[i] ?? 0
                    const act = actYaw[i] ?? 0
                    const err = cmd - act
                    const inBand = Math.abs(err) < YAW_DEADBAND_DEG
                    return (
                      <tr key={u.id}>
                        <td>{u.id}</td>
                        <td>{yawStr(cmd)}°</td>
                        <td>{num(act, 1)}°</td>
                        <td>{num(err, 1)}°</td>
                        <td title={inBand ? '误差 <5°，偏航电机按设计不启停' : undefined}>{inBand ? '死区保持（<5°）' : `执行中 ${YAW_RATE_DPS}°/s · 约 ${num(Math.abs(err) / YAW_RATE_DPS, 0)} s`}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              <p className="demo-note">
                当前：{customYaw ? `自定义 [${effYaw.map(yawStr).join(', ')}]°` : manual.label}。
                拖动即下发指令：机舱按 0.3°/s 转动；<b>下方流场与功率是「目标角稳态预测」</b>，主视图是「执行过程示意」，
                两者时间尺度不同（偏航 30° 需 100 s，仿真日 24 h = 50 s），不能互相当作实时证据。
              </p>
            </div>
            <div className="demo-two">
              <div className="demo-chartbox">
                <FlowFieldChart svgId="demo-c3-field" u={step3Field.u} title={`③ 流场（目标角 ${customYaw ? '自定义' : manual.label}）`}
                  tag="目标角稳态预测 · 快速模型" />
              </div>
              <div className="demo-dual">
                {inferredManual ? (
                  <div className="demo-dualcard fast">
                    <div className="demo-dualtitle">目标角稳态预测（自定义组合）{TAG_FAST}</div>
                    <div className="demo-big">{num(inferredManual.totalKw)} <span>kW</span></div>
                    <div className="demo-sub">该组合不在参考仿真扫描网格内 → 无参考值（不借用旧值）</div>
                  </div>
                ) : (
                  <>
                    {refCard('目标角稳态预测', manual.predTotalKw, manual.predP, TAG_FAST, 'fast')}
                    {refCard('参考仿真', manual.refTotalKw, manual.refP, TAG_REF, 'ref')}
                  </>
                )}
              </div>
            </div>
            <p className="demo-note">
              死区说明：偏差 &lt; {YAW_DEADBAND_DEG}° 时电机不启停；滑杆步长 5° 与死区同宽，
              因此 0→5° 会起动（|误差| 达到阈值），0→4° 不会——界面不显示"已到位"来掩盖未起动。
            </p>
          </>
        )}

        {/* ================= 4 求解优化 ================= */}
        {step === 4 && (
          <>
            <div className="demo-card">
              <h3>有界优化器（快速模型求解）</h3>
              <div className="demo-optmeta">
                <span>目标：max ΣPᵢ（总功率）</span>
                <span>约束：Δψᵢ ∈ [−30°, +30°] · 稳态 GCH</span>
                <span>搜索：上游→下游逐机贪心 · CAND = −30…+30 步 5°（{CAND.length} 档）</span>
              </div>
              {solveState === 'idle' && (
                <button className="demo-go" onClick={startOptimize}>
                  ▶ 开始求解（{CAND.length * 3} 次候选评估 + 3 次阶段确认 = {CAND.length * 3 + 3} 次调用）
                </button>
              )}
              {solveState === 'solving' && <div className="demo-state running">求解中… 正在逐阶段评估候选偏航</div>}
              {solveState === 'failed' && (
                <div className="demo-state failed">
                  <b>求解失败</b> · {solveErr ?? '未知错误'}
                  <button className="demo-go" onClick={startOptimize}>重试</button>
                </div>
              )}
              {solveState === 'done' && run && (
                <>
                  <div className="demo-state done">
                    已完成 · 运行编号 <code>{run.runId}</code> · 记录到 {run.optimize.calls} 次调用（
                    {run.optimize.candidateEvals} 候选 + {run.optimize.stageConfirmations} 确认）· {num(run.optimizeMs, 1)} ms
                  </div>
                  <table className="demo-table demo-table-scroll">
                    <thead><tr><th>阶段</th><th>选中偏航 [T01,T02,T03]</th><th>全场总功率（模型）</th><th>本阶段调用</th></tr></thead>
                    <tbody>
                      {run.optimize.stages.map((s) => (
                        <tr key={s.stage}>
                          <td>{s.stageZh}</td>
                          <td>[{s.yaw3.map(yawStr).join(', ')}]°</td>
                          <td>{num(s.totalKw)} kW</td>
                          <td>{s.calls}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <div className="demo-dual">
                    {refCard('模型建议（优化后）', run.predTotalKw, run.predP, TAG_FAST, 'fast')}
                    {refCard('参考仿真', run.matchedRef?.totalKw ?? null, run.matchedRef?.p ?? null, TAG_REF, 'ref')}
                  </div>
                  <p className="demo-note">
                    本次执行模型：{MODEL_EXECUTED}。{PINN_NOTE}。
                    指令已下发，机舱按 0.3°/s 逐步到位；场景尾流随实际偏航（actYaw）变化，
                    卡片/导出里的功率是稳态预测值，不是执行过程中的瞬时功率。
                  </p>
                </>
              )}
            </div>
          </>
        )}

        {/* ================= 5 复核效果 ================= */}
        {step === 5 && (!run || !baselineField) && gate('第 5 步的效果必须绑定一次真实求解结果')}
        {step === 5 && run && baselineField && (
          <>
            <div className="demo-two demo-two-wide">
              <div className="demo-chartbox">
                <FlowFieldChart svgId="demo-c5-base" u={baselineField.u} title="⑤a 优化前（零偏航）" tag="同色标 · 快速模型场" />
              </div>
              <div className="demo-chartbox">
                <FlowFieldChart svgId="demo-c5-opt" u={run.field.u} title={`⑤b 优化后（[${run.yaw.map(yawStr).join(', ')}]°）`} tag="同色标 · 尾流偏离开轴" />
              </div>
            </div>
            <div className="demo-two">
              <div className="demo-chartbox">
                <PowerBars svgId="demo-c5-power" title="⑤c 优化前后（同刻度）" groups={baseGroups}
                  note={`${run.matchedRef ? '参考仿真 FLORIS 4.6.6 复算' : '快速计算 TS GCH（无参考值）'} · 与本次运行 ${run.runId} 绑定`} />
              </div>
              <div className="demo-chartbox">
                {run.matchedCaseId
                  ? <RefPredCase svgId="demo-c5-case" title="⑤d 参考仿真—快速计算（优化工况）" c={findCase(cases, run.matchedCaseId)} />
                  : <div className="demo-gate"><p className="demo-note">本次优化结果不在参考仿真网格内，无 ⑤d 对比图。</p></div>}
              </div>
            </div>
            <div className="demo-card">
              <h3>收益（有符号差值判定，不按偏航角正负判定）</h3>
              <div className="demo-gain">
                <span>快速计算：{num(none.predTotalKw)} → {num(run.predTotalKw)} kW</span>
                <b>{relPct(run.predTotalKw, none.predTotalKw) >= 0 ? '+' : ''}{num(relPct(run.predTotalKw, none.predTotalKw))}%（{dirZh(gainDirection(run.predTotalKw, none.predTotalKw))}）</b>
                {run.matchedRef && (
                  <span>参考仿真：{num(none.refTotalKw)} → {num(run.matchedRef.totalKw)} kW（{relPct(run.matchedRef.totalKw, none.refTotalKw) >= 0 ? '+' : ''}{num(relPct(run.matchedRef.totalKw, none.refTotalKw))}%）</span>
                )}
                <span>主要来源：T01/T02 偏航使尾流横向偏折，T02 {num(none.refP[1], 0)} → {num(run.matchedRef?.p[1] ?? run.predP[1], 0)} kW</span>
              </div>
              <table className="demo-table demo-table-scroll">
                <thead><tr><th>偏航组合</th><th>参考总功率</th><th>相对零偏航</th><th>方向</th></tr></thead>
                <tbody>
                  {(['unified-30', 'unified-15', 'greedy'] as const).map((id) => {
                    const c = findCase(cases, id)
                    const d = relPct(c.refTotalKw, none.refTotalKw)
                    return (
                      <tr key={id}>
                        <td>{c.label}</td>
                        <td>{num(c.refTotalKw, 1)} kW</td>
                        <td>{d >= 0 ? '+' : ''}{num(d)}%</td>
                        <td>{dirZh(gainDirection(c.refTotalKw, none.refTotalKw))}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              <p className="demo-note">
                统一 −30° / −15° 都是<b>负偏航，但功率高于零偏航</b>（约 +9.94% / +10.07%）：负角 ≠ 降功率。
                它们只是不如逐机贪心 {num(findCase(cases, 'greedy').refTotalKw, 0)} kW（+{num(relPct(findCase(cases, 'greedy').refTotalKw, none.refTotalKw))}%）——
                「不是最优」不等于「比基准差」。界面结论只由有符号差值与 {REF_MATCH_TOL_PCT}% 容差决定。
              </p>
            </div>
          </>
        )}

        {/* ================= 6 展示可靠性 ================= */}
        {step === 6 && cases.length > 0 && (
          <>
            <div className="demo-two">
              <div className="demo-chartbox">
                <RefPredAll svgId="demo-c6-refpred" title={`⑥a 参考仿真—快速计算（${audit.records} 条记录）`} cases={cases} />
              </div>
              <div className="demo-chartbox">
                <AccTimeChart svgId="demo-c6-acctime" title="⑥b 精度与耗时对照" cases={cases} />
              </div>
            </div>
            <div className="demo-card">
              <h3>测试集 · 误差定义 · 模型版本（§二 步骤 6 后台要求）</h3>
              <ul className="demo-list">
                <li>固定测试集：tandem3 oracle {audit.records} 条记录 / {audit.uniqueInputs} 组不同偏航输入 / {audit.inflowConditions} 种来流（FLORIS 4.6.6 GCH 离线仿真存档）</li>
                <li>误差定义（两种口径都报）：41 条记录 NMAE = Σ|ΔP| / Σ|P_ref| = {num(audit.nmae41Pct, 4)}%；去重 {audit.uniqueInputs} 组 = {num(audit.nmaeUniquePct, 4)}%</li>
                <li>参考模型版本：FLORIS 4.6.6（FlorisModel defaults：gauss 速度/偏折 + crespo_hernandez 湍流 + sosfs 组合）——<b>仿真，不是实测</b></li>
                <li>本次执行模型：{MODEL_EXECUTED}。{PINN_NOTE}。因此本表是<b>同方程移植一致性检验</b>，不是 PINN 精度</li>
                <li>最大单机偏差：{num(cases.reduce((m, c) => Math.max(m, c.maxUnitErrKw), 0), 12)} kW（浮点噪声级）</li>
                <li>适用边界：已验证 {VERIFIED_RANGE.uInf} m/s / {VERIFIED_RANGE.fromDeg}° / TI {num(VERIFIED_RANGE.ti * 100, 0)}%；其余工况无参考值可核</li>
              </ul>
            </div>
            <div className="demo-card">
              <h3>复核（本次真实重算，不是整理表格）</h3>
              {review ? (
                <>
                  <div className="demo-exportmeta">
                    <span>复核工况：{findCase(cases, review.caseId).label}</span>
                    <span>重算：{num(review.predKw, 6)} kW</span>
                    <span>参考：{num(review.refKw, 6)} kW</span>
                    <span>偏差：{review.errKw.toExponential(2)} kW</span>
                    <span>耗时：{num(review.ms, 2)} ms</span>
                  </div>
                  <p className="demo-note">
                    复核 = 用快速模型对同一偏航组合重算一次，并与参考值逐机比对；耗时与运行编号一起冻结，重复导出不重测。
                  </p>
                </>
              ) : <p className="demo-note">——</p>}
            </div>
          </>
        )}

        {/* ================= 7 导出材料 ================= */}
        {step === 7 && !run && gate('导出必须绑定第 4 步的求解结果，避免把旧结果或写死值写进材料')}
        {step === 7 && run && baselineField && (
          <>
            <div className="demo-card">
              <h3>工况记录（§二 步骤 7：编号/数据来源/配置/结果可追踪）</h3>
              <div className="demo-exportmeta">
                <span>运行编号：{run.runId}</span>
                <span>开始时间：{run.startedAt}</span>
                <span>执行模型：{MODEL_EXECUTED}</span>
                <span>参考来源：FLORIS 4.6.6 GCH 离线仿真存档（{run.matchedCaseId ? `匹配工况 ${run.matchedCaseId}` : '无匹配工况'}）</span>
                <span>配置：{DEMO_WIND.uInf} m/s / {DEMO_WIND.fromDeg}° / TI {num(DEMO_WIND.ti * 100, 0)}% · 1×3 · 基准 [0,0,0]° → 优化 [{run.yaw.map(yawStr).join(', ')}]°</span>
              </div>
              <div className="demo-dual">
                {refCard('基准（快速计算）', none.predTotalKw, none.predP, TAG_FAST, 'fast')}
                {refCard('优化后（快速计算）', run.predTotalKw, run.predP, TAG_FAST, 'fast')}
                {refCard('基准（参考仿真）', none.refTotalKw, none.refP, TAG_REF, 'ref')}
                {refCard('优化后（参考仿真）', run.matchedRef?.totalKw ?? null, run.matchedRef?.p ?? null, TAG_REF, 'ref')}
              </div>
              <p className="demo-note">
                计时快照（不可变，重复导出完全一致）：推理 {num(timings.inferMs, 1)} ms · 优化 {timings.optimizeMs == null ? '—' : `${num(timings.optimizeMs, 1)} ms`} ·
                复核 {timings.reviewMs == null ? '—' : `${num(timings.reviewMs, 2)} ms`} · 流场 {timings.fieldMs == null ? '—' : `${num(timings.fieldMs, 2)} ms`}。
                导出 JSON 内只含本次运行（{run.runId}），不借用任何未匹配的参考值。
              </p>
              <button className="demo-go" onClick={doExportJson}>⬇ 导出工况 JSON（run_id + 模型 + 审计 + 本次结果 + 四类耗时）</button>
            </div>
            <div className="demo-card">
              <h3>对比图导出（SVG 整图，可直接入报告/PPT）</h3>
              <div className="demo-two demo-two-wide">
                <div className="demo-chartbox">
                  <FlowFieldChart svgId="demo-c7-f1" u={baselineField.u} title="基准流场（零偏航）" tag="快速模型场" svgRefCb={attach('f1')} />
                  <button className="demo-dl" onClick={() => downloadSvg(svgRefs.current.f1, 'c1_基准流场.svg')}>⬇ 基准流场 SVG</button>
                </div>
                <div className="demo-chartbox">
                  <FlowFieldChart svgId="demo-c7-f2" u={run.field.u} title={`优化后流场（[${run.yaw.map(yawStr).join(', ')}]°）`} tag="快速模型场" svgRefCb={attach('f2')} />
                  <button className="demo-dl" onClick={() => downloadSvg(svgRefs.current.f2, 'c1_优化流场.svg')}>⬇ 优化流场 SVG</button>
                </div>
              </div>
              <div className="demo-two">
                <div className="demo-chartbox">
                  <PowerBars svgId="demo-c7-power" title="三机与总功率对比" groups={baseGroups} svgRefCb={attach('f3')} />
                  <button className="demo-dl" onClick={() => downloadSvg(svgRefs.current.f3, 'c2_功率对比.svg')}>⬇ 功率对比 SVG</button>
                </div>
                <div className="demo-chartbox">
                  <RefPredAll svgId="demo-c7-all" title={`参考仿真—快速计算（${audit.records} 条记录）`} cases={cases} svgRefCb={attach('f4')} />
                  <button className="demo-dl" onClick={() => downloadSvg(svgRefs.current.f4, 'c3_参考vs预测.svg')}>⬇ 参考—预测 SVG</button>
                </div>
              </div>
              <div className="demo-chartbox">
                <AccTimeChart svgId="demo-c7-time" title="精度与耗时对照" cases={cases} svgRefCb={attach('f5')} />
                <button className="demo-dl" onClick={() => downloadSvg(svgRefs.current.f5, 'c4_精度耗时.svg')}>⬇ 精度与耗时 SVG</button>
              </div>
            </div>
          </>
        )}

        {/* 计时面板（界面纪律：四类耗时分别记录；求解前显示 —） */}
        <div className="demo-timings">
          <span>推理 {num(timings.inferMs, 1)} ms（{audit.records} 条）</span>
          <span>优化 {timings.optimizeMs == null ? '—' : `${num(timings.optimizeMs, 1)} ms`}</span>
          <span>复核 {timings.reviewMs == null ? '—' : `${num(timings.reviewMs, 2)} ms`}</span>
          <span>流场 {timings.fieldMs == null ? '—' : `${num(timings.fieldMs, 2)} ms`}</span>
          <span className="demo-timings-note">performance.now · 求解后冻结 · 随机器浮动</span>
        </div>

        <div className="demo-nav">
          <button className="demo-go" disabled={step <= 1} onClick={() => goto(step - 1)}>← 上一步</button>
          <span className="demo-stepnum">{step} / 7 · {STEP_TITLES[step - 1]}</span>
          <button className="demo-go" disabled={step >= 7} onClick={() => goto(step + 1)}>下一步 →</button>
        </div>
      </div>
    </div>
  )
}
