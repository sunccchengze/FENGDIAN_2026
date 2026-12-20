// ================================================================
// 脱敏离线回放解析（审查 09）—— 只读、零网络、零写入
// ----------------------------------------------------------------
// 接受两种文件：
//   ① JSON：{ v:1, sourceId, deidentified:true, rows:[{time,unitId,powerKw,
//      windMs,yawDeg,quality}] }
//   ② CSV：首行 time,unit,power_kw,wind_ms,yaw_deg,quality
//      （可选注释行 `# sourceId=...`）
// 任何一行不合法 → 整份文件拒收并给出原因（不允许"能读几行算几行"）。
// 缺测 = null + quality=missing；界面留空，不补零、不插值。
// ================================================================

import {
  sanitizeObservationFrame,
  TELEMETRY_PROTOCOL_VERSION,
  type ObservationFrame,
  type ObsRow,
  type QualityCode,
} from './telemetryContract.ts'

export interface ReplayResult {
  frame: ObservationFrame | null
  rejected: string[]
  reason: string | null
}

const QUALITY: readonly QualityCode[] = ['good', 'suspect', 'missing']

function toNumberOrNull(v: string | undefined): number | null | 'invalid' {
  if (v === undefined || v === '' || v.toUpperCase() === 'NA' || v === '-') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : 'invalid'
}

/** CSV → 观测帧；单位表头固定，不猜列序。 */
export function parseReplayCsv(text: string, fallbackSource = 'offline-csv'): ReplayResult {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean)
  let sourceId = fallbackSource
  const body: string[] = []
  for (const l of lines) {
    if (l.startsWith('#')) {
      const m = /sourceId\s*=\s*([^\s#]+)/.exec(l)
      if (m) sourceId = m[1]
      continue
    }
    body.push(l)
  }
  if (body.length < 2) return { frame: null, rejected: ['csv'], reason: 'CSV 至少需要表头 + 1 行数据' }
  const header = body[0].split(',').map((h) => h.trim())
  const need = ['time', 'unit', 'power_kw', 'wind_ms', 'yaw_deg', 'quality']
  for (const k of need) {
    if (!header.includes(k)) return { frame: null, rejected: [`header:${k}`], reason: `CSV 缺少列 ${k}` }
  }
  const idx = Object.fromEntries(need.map((k) => [k, header.indexOf(k)])) as Record<typeof need[number], number>
  const rows: ObsRow[] = []
  for (let i = 1; i < body.length; i++) {
    const c = body[i].split(',').map((v) => v.trim())
    if (c.length < header.length) return { frame: null, rejected: [`row${i}`], reason: `第 ${i} 行列数不足` }
    const qRaw = c[idx.quality].toLowerCase()
    if (!QUALITY.includes(qRaw as QualityCode)) {
      return { frame: null, rejected: [`row${i}.quality`], reason: `第 ${i} 行质量码非法：${c[idx.quality]}` }
    }
    const powerKw = toNumberOrNull(c[idx.power_kw])
    const windMs = toNumberOrNull(c[idx.wind_ms])
    const yawDeg = toNumberOrNull(c[idx.yaw_deg])
    if (powerKw === 'invalid' || windMs === 'invalid' || yawDeg === 'invalid') {
      return { frame: null, rejected: [`row${i}`], reason: `第 ${i} 行有非数值字段` }
    }
    rows.push({
      time: c[idx.time], unitId: c[idx.unit],
      powerKw, windMs, yawDeg, quality: qRaw as QualityCode,
    })
  }
  const raw = { v: TELEMETRY_PROTOCOL_VERSION, sourceId, deidentified: true, rows }
  return sanitizeObservationFrame(raw)
}

export function parseReplayFile(text: string, name = 'offline'): ReplayResult {
  const trimmed = text.trim()
  if (!trimmed) return { frame: null, rejected: ['empty'], reason: '文件为空' }
  if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
    let raw: unknown
    try {
      raw = JSON.parse(trimmed)
    } catch (e) {
      return { frame: null, rejected: ['json'], reason: `JSON 解析失败：${e instanceof Error ? e.message : String(e)}` }
    }
    return sanitizeObservationFrame(raw)
  }
  return parseReplayCsv(text, name.replace(/\.[^.]+$/, ''))
}

export const REPLAY_CSV_TEMPLATE = `# sourceId=demo-anonymized-2026-10
time,unit,power_kw,wind_ms,yaw_deg,quality
06:00,T01,1753.95,8.00,0,good
06:00,T02,439.01,4.21,0,good
06:00,T03,509.25,4.42,0,missing
`
