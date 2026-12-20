// ================================================================
// 遥测契约的纯函数层（无 store / 无 DOM / 无 WebSocket）
// ----------------------------------------------------------------
// 为什么单独拆出来：
//   ① telemetry.ts 直接 import zustand store 与 WebSocket，Node 里没法单测；
//   ② 边界钳制与指数退避是**协议契约**，不是 UI 细节 —— 必须能被 selftest
//      逐条断言，否则"外部遥测能写进任何值"这类事故会复发。
//
// 契约（与 docs/02 §5 数据流一致）：
//   · unitYaw 长度必须 = 场内机组数，逐项夹到 ±30°（与滑杆/执行器同一量程）；
//   · targetMW 夹到 [4, 额定]（额定由布局派生：3×3=45 / 1×3=15）；
//   · 任何非有限数（NaN/Infinity/字符串）一律丢弃，不做隐式转换；
//   · 断线 → RECONNECTING，指数退避 0.5→1→2→4→8→16 s（封顶），
//     重连成功 attempts 清零；stop() 后不再重连。
// ================================================================

export const TELEMETRY_YAW_LIMIT_DEG = 30
export const TELEMETRY_TARGET_MIN_MW = 4

/** 指数退避：基 500 ms、上限 16 s、无抖动（可复现；抖动会让取证计时不可比） */
export const RECONNECT_BASE_MS = 500
export const RECONNECT_MAX_MS = 16000

export type WsLinkState = 'idle' | 'connecting' | 'open' | 'reconnecting' | 'closed'
export type WsEvent = 'start' | 'open' | 'close' | 'error' | 'retry' | 'stop'

export interface TelemetryPatch {
  /** 仿真时刻（小时）；提供则 seek */
  tHours?: number
  unitYaw?: number[]
  targetMW?: number
  playing?: boolean
}

export interface SanitizeOpts {
  /** 场内机组数（N_UNITS） */
  unitCount: number
  /** 布局额定（FARM_RATED_MW，MW） */
  ratedMW: number
}

export interface SanitizeResult {
  patch: TelemetryPatch
  /** 被钳制/丢弃的字段（用于控制台一行告警，不阻塞数据流） */
  rejected: string[]
}

export function clampTelemetryYaw(v: number): number {
  if (!Number.isFinite(v)) return 0
  return Math.min(TELEMETRY_YAW_LIMIT_DEG, Math.max(-TELEMETRY_YAW_LIMIT_DEG, v))
}

export function clampTelemetryTarget(v: number, ratedMW: number): number {
  if (!Number.isFinite(v)) return ratedMW
  const hi = Math.max(TELEMETRY_TARGET_MIN_MW, ratedMW)
  return Math.min(hi, Math.max(TELEMETRY_TARGET_MIN_MW, v))
}

/**
 * 外部帧的守门员：只放行契约内的字段，越过边界一律钳到边界并记录。
 * 返回新对象（不修改入参），便于断言「同输入同输出」。
 */
export function sanitizePatch(p: unknown, o: SanitizeOpts): SanitizeResult {
  const rejected: string[] = []
  const out: TelemetryPatch = {}
  if (!p || typeof p !== 'object') return { patch: out, rejected: ['frame'] }
  const src = p as Record<string, unknown>

  if (src.tHours !== undefined) {
    if (typeof src.tHours === 'number' && Number.isFinite(src.tHours)) out.tHours = src.tHours
    else rejected.push('tHours')
  }
  if (src.targetMW !== undefined) {
    if (typeof src.targetMW === 'number' && Number.isFinite(src.targetMW)) {
      const c = clampTelemetryTarget(src.targetMW, o.ratedMW)
      if (c !== src.targetMW) rejected.push('targetMW:clamped')
      out.targetMW = c
    } else rejected.push('targetMW')
  }
  if (src.unitYaw !== undefined) {
    const arr = src.unitYaw
    if (Array.isArray(arr) && arr.length === o.unitCount && arr.every((v) => typeof v === 'number' && Number.isFinite(v))) {
      const yaws = arr.map((v) => clampTelemetryYaw(v as number))
      if (yaws.some((v, i) => v !== arr[i])) rejected.push('unitYaw:clamped')
      out.unitYaw = yaws
    } else rejected.push('unitYaw')
  }
  if (src.playing !== undefined) {
    if (typeof src.playing === 'boolean') out.playing = src.playing
    else rejected.push('playing')
  }
  return { patch: out, rejected }
}

/**
 * 链路状态机（显式表，而不是散落在回调里的布尔值）。
 * 任何 close/error 都进入 RECONNECTING（而不是直接 CLOSED），只有 stop() 才终结。
 */
export function nextWsState(state: WsLinkState, ev: WsEvent): WsLinkState {
  if (ev === 'stop') return 'closed'
  if (state === 'closed') return 'closed'
  switch (ev) {
    case 'start': return 'connecting'
    case 'open': return 'open'
    case 'retry': return state === 'reconnecting' || state === 'connecting' ? 'connecting' : state
    case 'close':
    case 'error': return state === 'idle' ? 'idle' : 'reconnecting'
    default: return state
  }
}

/** 第 attempt 次重连（1-based）的等待毫秒：500·2^(n−1)，封顶 16 s */
export function backoffMs(attempt: number): number {
  const n = Math.max(1, Math.floor(attempt))
  return Math.min(RECONNECT_MAX_MS, RECONNECT_BASE_MS * 2 ** (n - 1))
}

// ================================================================
// v2（审查 09/10）：整帧原子提交 + 观测帧（只读回放）
// ----------------------------------------------------------------
// 旧契约只有"控制设定值"，没有时间戳、没有质量码、没有实测功率，
// 且 applyPatch 逐字段写 store —— 一帧坏数据可以只更新一半。
// 现在：
//   · 控制帧 = {v, sentAt, tHours, unitYaw[], targetMW, playing?}，
//     先整帧校验（版本/时间戳/长度/数值/范围），再一次性提交；
//   · 观测帧 = 脱敏离线文件的行 {time, unitId, powerKw, windMs, yawDeg, quality}，
//     只用于与仿真并排展示，**永不写回 store / 永不控制机组**；
//   · 任何缺测保持 null（界面留空），不补零、不插值。
// ================================================================

export const TELEMETRY_PROTOCOL_VERSION = 1 as const
/** 控制帧的可接受时间窗（ms）：过早 = 过期，过晚 = 时钟不一致 */
export const FRAME_MAX_AGE_MS = 30_000
export const FRAME_MAX_FUTURE_MS = 5_000

export interface ControlFrame {
  v: typeof TELEMETRY_PROTOCOL_VERSION
  sentAt: number
  tHours: number
  unitYaw: number[]
  targetMW: number
  playing?: boolean
}

export interface ControlFrameResult {
  frame: ControlFrame | null
  rejected: string[]
  reason: string | null
}

/**
 * 控制帧整帧校验：任何一项不合法 → frame=null（整帧丢弃），绝不半更新。
 * 范围越界仍按契约钳制（999° → 30°），但整帧只在全部字段解析完成后才返回。
 */
export function sanitizeControlFrame(
  raw: unknown,
  o: SanitizeOpts,
  now = Date.now(),
): ControlFrameResult {
  if (!raw || typeof raw !== 'object') return { frame: null, rejected: ['frame'], reason: '不是对象' }
  const src = raw as Record<string, unknown>
  const rejected: string[] = []
  if (src.v !== TELEMETRY_PROTOCOL_VERSION) return { frame: null, rejected: ['v'], reason: `协议版本必须为 ${TELEMETRY_PROTOCOL_VERSION}` }
  if (typeof src.sentAt !== 'number' || !Number.isFinite(src.sentAt)) {
    return { frame: null, rejected: ['sentAt'], reason: '缺少有效时间戳' }
  }
  const age = now - src.sentAt
  if (age > FRAME_MAX_AGE_MS) return { frame: null, rejected: ['sentAt:stale'], reason: `帧已过期 ${Math.round(age / 1000)} s` }
  if (age < -FRAME_MAX_FUTURE_MS) return { frame: null, rejected: ['sentAt:future'], reason: '时间戳超前（时钟不一致）' }
  if (typeof src.tHours !== 'number' || !Number.isFinite(src.tHours) || src.tHours < 0 || src.tHours > 24) {
    return { frame: null, rejected: ['tHours'], reason: 'tHours 必须是 0–24 的有限数' }
  }
  if (!Array.isArray(src.unitYaw) || src.unitYaw.length !== o.unitCount
    || !src.unitYaw.every((v) => typeof v === 'number' && Number.isFinite(v))) {
    return { frame: null, rejected: ['unitYaw'], reason: `unitYaw 必须是 ${o.unitCount} 个有限数` }
  }
  if (typeof src.targetMW !== 'number' || !Number.isFinite(src.targetMW)) {
    return { frame: null, rejected: ['targetMW'], reason: 'targetMW 必须是有限数' }
  }
  if (src.playing !== undefined && typeof src.playing !== 'boolean') {
    return { frame: null, rejected: ['playing'], reason: 'playing 必须是布尔值' }
  }
  const yaws = (src.unitYaw as number[]).map((v) => {
    const c = clampTelemetryYaw(v)
    if (c !== v) rejected.push(`unitYaw:${v}→${c}`)
    return c
  })
  const targetMW = clampTelemetryTarget(src.targetMW, o.ratedMW)
  if (targetMW !== src.targetMW) rejected.push(`targetMW:${src.targetMW}→${targetMW}`)
  return {
    frame: {
      v: TELEMETRY_PROTOCOL_VERSION,
      sentAt: src.sentAt,
      tHours: src.tHours,
      unitYaw: yaws,
      targetMW,
      ...(src.playing === undefined ? {} : { playing: src.playing }),
    },
    rejected,
    reason: null,
  }
}

export type QualityCode = 'good' | 'suspect' | 'missing'

/** 观测帧的一行（脱敏：无坐标、无业主、无机组序列号；unitId 为场内编号） */
export interface ObsRow {
  /** ISO-8601 或 `HH:MM`（同一文件内必须一致） */
  time: string
  unitId: string
  /** kW；缺测 = null（界面留空，不补零） */
  powerKw: number | null
  windMs: number | null
  yawDeg: number | null
  quality: QualityCode
}

export interface ObservationFrame {
  v: typeof TELEMETRY_PROTOCOL_VERSION
  sourceId: string
  deidentified: true
  rows: ObsRow[]
}

export interface ObservationResult {
  frame: ObservationFrame | null
  rejected: string[]
  reason: string | null
}

const QUALITY: readonly QualityCode[] = ['good', 'suspect', 'missing']

/** 观测帧整帧校验：时间/机组号/数值/质量码；缺测必须显式标 missing。 */
export function sanitizeObservationFrame(raw: unknown, unitIds?: readonly string[]): ObservationResult {
  if (!raw || typeof raw !== 'object') return { frame: null, rejected: ['frame'], reason: '不是对象' }
  const src = raw as Record<string, unknown>
  if (src.v !== TELEMETRY_PROTOCOL_VERSION) return { frame: null, rejected: ['v'], reason: `协议版本必须为 ${TELEMETRY_PROTOCOL_VERSION}` }
  if (typeof src.sourceId !== 'string' || !src.sourceId.trim()) {
    return { frame: null, rejected: ['sourceId'], reason: '缺少脱敏来源标识 sourceId' }
  }
  if (src.deidentified !== true) {
    return { frame: null, rejected: ['deidentified'], reason: '必须显式声明 deidentified: true（只接受已脱敏文件）' }
  }
  if (!Array.isArray(src.rows) || src.rows.length === 0) {
    return { frame: null, rejected: ['rows'], reason: 'rows 必须是非空数组' }
  }
  const rejected: string[] = []
  const rows: ObsRow[] = []
  for (let i = 0; i < src.rows.length; i++) {
    const r = src.rows[i] as Record<string, unknown> | null
    if (!r || typeof r !== 'object') return { frame: null, rejected: [`row${i}`], reason: `第 ${i + 1} 行不是对象` }
    if (typeof r.time !== 'string' || !/^\d{2}:\d{2}(:\d{2})?$|^\d{4}-\d{2}-\d{2}T/.test(r.time)) {
      return { frame: null, rejected: [`row${i}.time`], reason: `第 ${i + 1} 行时间格式非法` }
    }
    if (typeof r.unitId !== 'string' || !r.unitId) {
      return { frame: null, rejected: [`row${i}.unitId`], reason: `第 ${i + 1} 行缺少机组编号` }
    }
    if (unitIds && !unitIds.includes(r.unitId)) {
      return { frame: null, rejected: [`row${i}.unitId`], reason: `第 ${i + 1} 行机组 ${r.unitId} 不在当前布局` }
    }
    if (typeof r.quality !== 'string' || !QUALITY.includes(r.quality as QualityCode)) {
      return { frame: null, rejected: [`row${i}.quality`], reason: `第 ${i + 1} 行缺少有效质量码（good/suspect/missing）` }
    }
    const quality = r.quality as QualityCode
    const numOrNull = (v: unknown, lo: number, hi: number, name: string): number | null => {
      if (v === null || v === undefined) return null
      if (typeof v !== 'number' || !Number.isFinite(v) || v < lo || v > hi) {
        throw new Error(`第 ${i + 1} 行 ${name} 越界或非数值`)
      }
      return v
    }
    let powerKw: number | null, windMs: number | null, yawDeg: number | null
    try {
      powerKw = numOrNull(r.powerKw, 0, 20_000, 'powerKw')
      windMs = numOrNull(r.windMs, 0, 60, 'windMs')
      yawDeg = numOrNull(r.yawDeg, -180, 180, 'yawDeg')
    } catch (e) {
      return { frame: null, rejected: [`row${i}`], reason: e instanceof Error ? e.message : String(e) }
    }
    if (quality === 'missing' && (powerKw !== null || windMs !== null || yawDeg !== null)) {
      rejected.push(`row${i}:missing-with-values`)
    }
    if (quality !== 'missing' && powerKw === null) {
      return { frame: null, rejected: [`row${i}.powerKw`], reason: `第 ${i + 1} 行有质量码但缺功率（缺测请标 missing）` }
    }
    rows.push({ time: r.time, unitId: r.unitId, powerKw, windMs, yawDeg, quality })
  }
  return {
    frame: { v: TELEMETRY_PROTOCOL_VERSION, sourceId: src.sourceId, deidentified: true, rows },
    rejected,
    reason: null,
  }
}

// 链路状态（纯函数部分）：演示 / 在线 / 过期 / 断开
export type LinkPhase = 'demo' | 'live' | 'stale' | 'down'
/** 超过该时长没有新帧 → 过期（界面不能继续显示"在线"） */
export const LINK_STALE_MS = 10_000
export function linkPhaseNow(
  now = Date.now(),
  lastGoodAt: number | null = null,
  base: LinkPhase = 'demo',
): LinkPhase {
  if (base === 'demo' || base === 'down') return base
  if (lastGoodAt === null) return base === 'live' ? 'stale' : base
  return now - lastGoodAt > LINK_STALE_MS ? 'stale' : 'live'
}
