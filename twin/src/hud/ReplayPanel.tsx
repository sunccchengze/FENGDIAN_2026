// ================================================================
// ?replay=1 脱敏离线回放（审查 09）
// ----------------------------------------------------------------
// · 文件只在浏览器内解析（FileReader），不上传、不发请求；
// · 只读：不写 store、不改控制量、不据观测反推控制；
// · 每行展示 时间 / 机组 / 观测 kW / 仿真 kW / 偏差 / 质量码；
// · 缺测（quality=missing 或 null）一律留空，不补零、不插值；
// · 仿真列 = 当前内核在行时刻的稳态计算值（基线控制量），不是"预测观测"。
// ================================================================

import { useMemo, useRef, useState } from 'react'
import { FARM_RATED_MW, N_UNITS, farmFrame } from '../data/farmSim.ts'
import { FARM } from '../scene/terrainUtil.ts'
import { useSim } from '../state/simStore.ts'
import { REPLAY_CSV_TEMPLATE, parseReplayFile } from '../data/replay.ts'
import { CHANNEL_ZH, NO_REAL_CONTROL, TELEMETRY_DICTIONARY } from '../data/telemetryDictionary.ts'
import { sanitizeObservationFrame, type ObservationFrame } from '../data/telemetryContract.ts'

const MAX_ROWS = 240

function hourOf(time: string): number | null {
  const m = /^(\d{2}):(\d{2})/.exec(time)
  if (!m) return null
  const h = Number(m[1]) + Number(m[2]) / 60
  return Number.isFinite(h) ? h : null
}

export default function ReplayPanel() {
  const [frame, setFrame] = useState<ObservationFrame | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [fileName, setFileName] = useState('')
  const inputRef = useRef<HTMLInputElement | null>(null)
  const actYaw = useSim((s) => s.actYaw)
  const ti = useSim((s) => s.ti)
  const faults = useSim((s) => s.faults)

  const sim = useMemo(() => {
    if (!frame) return []
    const cache = new Map<number, number[]>()
    return frame.rows.map((r) => {
      const h = hourOf(r.time)
      const i = FARM.findIndex((f) => f.id === r.unitId)
      if (h === null || i < 0) return null
      let powers = cache.get(h)
      if (!powers) {
        const fr = farmFrame(h, actYaw, FARM_RATED_MW, null, { ti, faults })
        powers = fr.units.map((u) => u.powerKw)
        cache.set(h, powers)
      }
      return powers[i] ?? null
    })
  }, [frame, actYaw, ti, faults])

  const stats = useMemo(() => {
    if (!frame) return null
    let good = 0, suspect = 0, missing = 0, absSum = 0, refSum = 0
    frame.rows.forEach((r, k) => {
      if (r.quality === 'missing' || r.powerKw === null) { missing++; return }
      if (r.quality === 'suspect') suspect++; else good++
      const s = sim[k]
      if (s !== null) { absSum += Math.abs(s - r.powerKw); refSum += Math.abs(r.powerKw) }
    })
    return { good, suspect, missing, nmaePct: refSum > 0 ? (absSum / refSum) * 100 : null }
  }, [frame, sim])

  const onFile = (file: File | null | undefined): void => {
    if (!file) return
    setFileName(file.name)
    setError(null)
    const reader = new FileReader()
    reader.onload = () => {
      const parsed = parseReplayFile(String(reader.result ?? ''), file.name)
      if (!parsed.frame) {
        setFrame(null)
        setError(parsed.reason ?? '文件不合法')
        return
      }
      const strict = sanitizeObservationFrame(parsed.frame, FARM.map((f) => f.id))
      if (!strict.frame) {
        setFrame(null)
        setError(strict.reason ?? '文件不合法')
        return
      }
      setFrame(strict.frame)
    }
    reader.onerror = () => { setFrame(null); setError('读取失败') }
    reader.readAsText(file, 'utf-8')
  }

  const close = (): void => {
    const u = new URL(location.href)
    u.searchParams.delete('replay')
    location.href = u.toString()
  }

  return (
    <div className="replaypanel" role="dialog" aria-label="脱敏离线回放">
      <div className="rhead">
        <b>离线回放 · 只读</b>
        <button onClick={close} aria-label="关闭回放面板">×</button>
      </div>
      <p className="rnote">
        只接受<b>已脱敏</b>的离线文件（JSON 或 CSV，含每行时间/机组/功率/风速/方位/质量码）。
        文件不离开浏览器；本面板<b>不写回任何控制量</b>。{NO_REAL_CONTROL}
      </p>
      <div className="rrow">
        <input ref={inputRef} type="file" accept=".json,.csv,text/csv,application/json" onChange={(e) => onFile(e.target.files?.[0])} />
        <button className="rbtn" onClick={() => {
          const blob = new Blob([REPLAY_CSV_TEMPLATE], { type: 'text/csv' })
          const a = document.createElement('a')
          a.href = URL.createObjectURL(blob)
          a.download = 'replay_template.csv'
          a.click()
          setTimeout(() => URL.revokeObjectURL(a.href), 2000)
        }}>下载 CSV 模板</button>
      </div>
      {fileName && <div className="rfile">文件：{fileName} · 数据源：{frame?.sourceId ?? '—'}</div>}
      {error && <div className="rerror">拒收：{error}</div>}
      {frame && stats && (
        <>
          <div className="rstats">
            <span>{frame.rows.length} 行</span>
            <span>good {stats.good}</span>
            <span>suspect {stats.suspect}</span>
            <span>missing {stats.missing}</span>
            <span>NMAE {stats.nmaePct == null ? '—' : `${stats.nmaePct.toFixed(2)}%`}</span>
            <span>仿真基线：{N_UNITS} 机 · TI {ti.toFixed(2)}</span>
          </div>
          <div className="rtablewrap">
            <table className="rtable">
              <thead><tr><th>时间</th><th>机组</th><th>观测 kW</th><th>仿真 kW</th><th>偏差 kW</th><th>质量码</th></tr></thead>
              <tbody>
                {frame.rows.slice(0, MAX_ROWS).map((r, k) => {
                  const s = sim[k]
                  const obs = r.powerKw
                  const blank = r.quality === 'missing' || obs === null
                  const d = !blank && s !== null && obs !== null ? s - obs : null
                  return (
                    <tr key={`${r.time}-${r.unitId}-${k}`} className={blank ? 'miss' : r.quality === 'suspect' ? 'susp' : ''}>
                      <td>{r.time}</td>
                      <td>{r.unitId}</td>
                      <td>{obs === null ? '—' : obs.toFixed(1)}</td>
                      <td>{s === null ? '—' : s.toFixed(1)}</td>
                      <td>{d === null ? '—' : `${d >= 0 ? '+' : ''}${d.toFixed(1)}`}</td>
                      <td>{r.quality}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {frame.rows.length > MAX_ROWS && <div className="rnote">仅显示前 {MAX_ROWS} 行；文件其余行仍参与统计。</div>}
        </>
      )}
      <details className="rdict">
        <summary>数据字典（{Object.values(CHANNEL_ZH).join(' / ')}）</summary>
        <table className="rtable">
          <thead><tr><th>类</th><th>字段</th><th>单位</th><th>量程</th><th>来源</th><th>本演示</th></tr></thead>
          <tbody>
            {TELEMETRY_DICTIONARY.map((d) => (
              <tr key={d.field}>
                <td>{CHANNEL_ZH[d.channel]}</td>
                <td>{d.field}</td>
                <td>{d.unit}</td>
                <td>{d.range}</td>
                <td>{d.origin}</td>
                <td>{d.available ? '有' : '无（留空）'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
