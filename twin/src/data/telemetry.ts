// ================================================================
// 遥测接入适配层（Telemetry Adapter）
// ----------------------------------------------------------------
// 对应申请书"数据传输协议适配"承诺与 docs/02 §5 数据流设计：
//   TelemetrySource 是数据源接口；默认 DemoSource = 本地确定性仿真
//   （farmSim 直接驱动，无需网络）；WsSource = DTAP(JSON) over
//   WebSocket 的实现骨架，仅当显式传入 ?ws=<url> 时启用。
// 诚实口径：当前站点出厂态 = DemoSource；未连接任何真实 SCADA/OPC。
// v3（2027 阶段五）联调时按此契约实现真实源，HUD/3D 零改动。
//
// v2 修复（两处真实缺陷）：
//   ① 边界钳制：外部帧的 yaw/targetMW 原先**直接写 store**（只靠 store 内部
//      顺手夹一下，且 unitYaw 数组长度只查了长度），999° 这类值依赖下游兜底。
//      现在入口先走 telemetryContract.sanitizePatch：长度/类型/量程全部在
//      协议层解决，被钳/被丢的字段记录到控制台。
//   ② 断线重连：原先 onclose 之后**永不重连**（只打印一行"回退演示数据"）。
//      现在进入 RECONNECTING 状态并按 0.5→1→2→4→8→16 s 指数退避重连，
//      重连成功清零；stop() 才终结。
// ================================================================

import { useSim } from '../state/simStore'
import { debugEnabled } from './debug'
import { FARM_RATED_MW, N_UNITS } from './farmSim.ts'
import {
  backoffMs,
  nextWsState,
  sanitizeControlFrame,
  TELEMETRY_PROTOCOL_VERSION,
  type LinkPhase,
  type ControlFrame,
  type ObservationFrame,
  type WsLinkState,
} from './telemetryContract.ts'
export { linkPhaseNow, LINK_STALE_MS, type LinkPhase } from './telemetryContract.ts'

export type { TelemetryPatch } from './telemetryContract.ts'

export interface TelemetrySource {
  readonly kind: 'demo' | 'ws'
  start(): void
  stop(): void
  /** 链路状态（HUD/QA 可读）：demo 恒为 'open'（本地数据可用） */
  state(): WsLinkState
}

/** 演示源：本地时钟（startSimClock）已驱动状态，这里是无副作用占位 */
export const demoSource: TelemetrySource = {
  kind: 'demo',
  start() {},
  stop() {},
  state: () => 'open',
}

// ----------------------------------------------------------------
// 链路状态（审查 09/10）：演示 / 在线 / 过期 / 断开，带"最后有效时间"
// ----------------------------------------------------------------
export interface LinkStatus {
  phase: LinkPhase
  /** 最后一次通过整帧校验的时间戳（epoch ms）；从未收到 = null */
  lastGoodAt: number | null
  /** 最近一次拒帧/断线原因（界面一句话） */
  reason: string | null
  /** 数据源标识（demo / ws host） */
  source: string
}
// 注意：useSyncExternalStore 要求 getSnapshot 返回**稳定引用**（未变化时同一对象），
// 因此这里用不可变快照：变化时换新对象并通知，读取时原样返回。
let LINK: LinkStatus = { phase: 'demo', lastGoodAt: null, reason: null, source: 'demo' }
const linkListeners = new Set<(s: LinkStatus) => void>()
function setLink(next: Partial<LinkStatus>): void {
  LINK = { ...LINK, ...next }
  for (const cb of linkListeners) cb(LINK)
}
export function telemetryLink(): LinkStatus {
  return LINK
}
export function subscribeLink(cb: (s: LinkStatus) => void): () => void {
  linkListeners.add(cb)
  return () => { linkListeners.delete(cb) }
}
export interface ApplyResult {
  ok: boolean
  rejected: string[]
  reason: string | null
  frame: ControlFrame | null
}

/**
 * 应用一帧外部遥测：整帧校验 → 一次 set 提交（审查 10）。
 * 坏帧（版本/时间戳/长度/数值）整帧丢弃，绝不半更新；越界值按契约钳制并记录。
 */
export function applyFrame(raw: unknown, now = Date.now()): ApplyResult {
  const r = sanitizeControlFrame(raw, { unitCount: N_UNITS, ratedMW: FARM_RATED_MW }, now)
  if (!r.frame) {
    setLink({ phase: LINK.phase === 'demo' ? 'demo' : 'live', reason: r.reason })
    return { ok: false, rejected: r.rejected, reason: r.reason, frame: null }
  }
  useSim.getState().applyTelemetry(r.frame)
  setLink({ phase: 'live', lastGoodAt: now, reason: null })
  return { ok: true, rejected: r.rejected, reason: null, frame: r.frame }
}

/** 兼容旧调用：返回被钳制/丢弃的字段名（WS onmessage 用）。 */
export function applyPatch(p: unknown): string[] {
  const r = applyFrame(p)
  return r.reason ? [...r.rejected, r.reason] : r.rejected
}

/**
 * 观测帧（脱敏离线回放）：**只读**，永不写回 store、永不控制机组。
 * 返回整帧；UI 负责与仿真并排展示，缺测留空。
 */
export function acceptObservation(frame: ObservationFrame): ObservationFrame {
  return frame
}

/** 出站控制帧工厂：文档/调试用；本演示从不向任何真实机组发送。 */
export function makeControlFrame(p: { tHours: number; unitYaw: number[]; targetMW: number; playing?: boolean }, now = Date.now()): ControlFrame {
  return {
    v: TELEMETRY_PROTOCOL_VERSION,
    sentAt: now,
    tHours: p.tHours,
    unitYaw: [...p.unitYaw],
    targetMW: p.targetMW,
    ...(p.playing === undefined ? {} : { playing: p.playing }),
  }
}

/**
 * DTAP over WebSocket 骨架：JSON 行 {tHours?, unitYaw?, targetMW?, playing?}。
 * 断线 → RECONNECTING（指数退避重连）；校验失败 → 丢弃该字段并告警。
 * 零后端红线：默认从不启用；只有 ?ws= + debug 才装配。
 */
export function createWsSource(url: string, onError?: (m: string) => void): TelemetrySource {
  let ws: WebSocket | null = null
  let state: WsLinkState = 'idle'
  let attempts = 0
  let timer: ReturnType<typeof setTimeout> | null = null
  let stopped = false

  const set = (ev: 'start' | 'open' | 'close' | 'error' | 'retry' | 'stop') => {
    state = nextWsState(state, ev)
  }

  const clearTimer = () => {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
  }

  const scheduleReconnect = () => {
    if (stopped) return
    set('close')
    attempts += 1
    const delay = backoffMs(attempts)
    onError?.(`遥测断线 · RECONNECTING（第 ${attempts} 次重连，${Math.round(delay)} ms 后）`)
    clearTimer()
    timer = setTimeout(() => {
      timer = null
      if (stopped) return
      set('retry')
      open()
    }, delay)
  }

  const open = () => {
    if (stopped) return
    try {
      ws = new WebSocket(url)
      ws.onopen = () => {
        attempts = 0
        set('open')
        setLink({ phase: 'live', source: url, reason: null })
      }
      ws.onmessage = (ev) => {
        let parsed: unknown
        try {
          parsed = JSON.parse(String(ev.data))
        } catch {
          onError?.('DTAP 帧格式不合法，已忽略')
          return
        }
        const r = applyFrame(parsed)
        if (r.reason) onError?.(`DTAP 整帧拒收：${r.reason}`)
        else if (r.rejected.length) onError?.(`DTAP 字段越界已钳制：${r.rejected.join(', ')}`)
      }
      // onerror 之后浏览器必定再派发 close；重连只在 close 里排一次，避免双倍计时器
      ws.onerror = () => { onError?.('遥测不可达，进入重连') }
      ws.onclose = () => {
        ws = null
        setLink({ phase: 'down', reason: '链路断开，指数退避重连中' })
        scheduleReconnect()
      }
    } catch {
      onError?.('遥测初始化失败，进入重连')
      scheduleReconnect()
    }
  }

  return {
    kind: 'ws',
    start() {
      if (stopped) return
      set('start')
      setLink({ phase: 'live', source: url, reason: null })
      open()
    },
    stop() {
      stopped = true
      clearTimer()
      set('stop')
      setLink({ phase: 'down', reason: '已停止（不再重连）' })
      const sock = ws
      ws = null
      sock?.close()
    },
    state: () => state,
  }
}

/** 站点装配入口：默认 demo；?ws= 显式开启实时源。
 *  安全闸（AUD-10）：?ws= 仅在调试模式（DEV 或 ?debug=1）下生效，且地址必须能
 *  解析为 ws:/wss:——否则任何人发一条带 ?ws= 的链接即可遥控打开者的界面。
 *  将来接入真实遥测时应改为部署期配置的同源 wss 地址，而非 URL 参数。 */
export function pickSourceFromQuery(): TelemetrySource {
  if (typeof location !== 'undefined') {
    const u = new URLSearchParams(location.search).get('ws')
    if (u && debugEnabled()) {
      let protoOk = false
      try {
        const p = new URL(u).protocol
        protoOk = p === 'ws:' || p === 'wss:'
      } catch {
        protoOk = false
      }
      if (protoOk) {
        console.info('[AEOLUS] 遥测源 = WebSocket', u, '（v3 DTAP 骨架；控制帧见 telemetryContract.ControlFrame）')
        return createWsSource(u, (m) => console.warn('[AEOLUS telemetry]', m))
      }
      console.warn('[AEOLUS telemetry] ?ws= 地址不是合法的 ws:/wss: URL，已忽略，回退演示数据')
    } else if (u) {
      console.warn('[AEOLUS telemetry] ?ws= 仅在 ?debug=1（或 DEV 构建）下生效，已回退演示数据')
    }
  }
  return demoSource
}
