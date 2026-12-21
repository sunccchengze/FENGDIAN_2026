// ================================================================
// ?debug=1 性能面板（v2 要求：p50/p95/p99 + draw calls / triangles）
// ----------------------------------------------------------------
// · 基准对象 = 场景每帧真正调用的 evaluateFarmScene（benchFarmEval）；
// · 预热 5 次不计，采样 100 次，nearest-rank 百分位；
// · draw calls/tris 来自 WebGLRenderer.info（DebugProbe 每帧写入）；
// · 面板只在 ?debug=1 出现，不进入出片画面。
// ================================================================

import { useEffect, useState } from 'react'
import { benchFarmEval, type BenchStats } from '../core/physics/bench.ts'
import { renderInfo, renderSample } from '../debug/perfProbe.ts'
import { ACTIVE_LAYOUT } from '../scene/layouts.ts'
import { useFarmFrame } from '../state/simStore.ts'

export default function DebugPanel() {
  const [bench, setBench] = useState<BenchStats | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [live, setLive] = useState({ calls: 0, tris: 0, fps: 0, gpu: 'unknown' })
  const frame = useFarmFrame()

  useEffect(() => {
    const id = window.setTimeout(() => {
      try {
        setBench(benchFarmEval(100))
      } catch (e) {
        setErr(e instanceof Error ? e.message : String(e))
      }
    }, 600)
    return () => window.clearTimeout(id)
  }, [])

  useEffect(() => {
    const id = window.setInterval(() => {
      setLive({ calls: renderSample.calls, tris: renderSample.triangles, fps: renderSample.fps, gpu: renderInfo.name })
    }, 500)
    return () => window.clearInterval(id)
  }, [])

  const close = (): void => {
    const u = new URL(location.href)
    u.searchParams.delete('debug')
    location.href = u.toString()
  }

  return (
    <div className="dbgpanel" role="status" aria-label="调试与性能面板">
      <div className="dbghead">
        <b>DEBUG · {ACTIVE_LAYOUT}</b>
        <button onClick={close} aria-label="关闭调试面板">×</button>
      </div>
      {err && <div className="dbgerr">{err}</div>}
      {bench ? (
        <dl className="dbggrid">
          <dt>p50 / p95 / p99</dt>
          <dd>{bench.p50.toFixed(3)} / {bench.p95.toFixed(3)} / {bench.p99.toFixed(3)} ms</dd>
          <dt>mean / min / max</dt>
          <dd>{bench.mean.toFixed(3)} / {bench.min.toFixed(3)} / {bench.max.toFixed(3)} ms</dd>
          <dt>采样</dt>
          <dd>{bench.n} 次 · {bench.units} 机 · 预热 5 次不计</dd>
        </dl>
      ) : (
        <div className="dbgnote">基准采样中（100 次 evaluateFarmScene）…</div>
      )}
      <dl className="dbggrid">
        <dt>draw calls</dt><dd>{live.calls}</dd>
        <dt>triangles</dt><dd>{live.tris.toLocaleString('en-US')}</dd>
        <dt>fps（平滑）</dt><dd>{live.fps.toFixed(1)}</dd>
        <dt>渲染器</dt><dd className="dbggpu" title={live.gpu}>{live.gpu.includes('SwiftShader') ? 'SwiftShader（软渲染，勿引用）' : live.gpu}</dd>
        <dt>TI / 故障</dt>
        <dd>{frame.ti.toFixed(3)} · {frame.faults && (frame.faults.windShift || frame.faults.unitDown || frame.faults.stormCutout) ? '注入中' : '无'}</dd>
      </dl>
      <div className="dbgnote">口径：p50/p95/p99 = nearest-rank；draw calls/tris = 上一帧全部 pass（含后处理）。渲染器为 SwiftShader 时只作链路验证，数字不得进 PPT。</div>
    </div>
  )
}
