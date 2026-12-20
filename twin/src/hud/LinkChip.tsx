// 数据链路状态（审查 09/10）：演示 / 在线 / 过期 / 断开 + 最后有效时间
import { useEffect, useState, useSyncExternalStore } from 'react'
import { linkPhaseNow, subscribeLink, telemetryLink, type LinkPhase } from '../data/telemetry.ts'

const ZH: Record<LinkPhase, string> = {
  demo: '演示（无真实 SCADA）',
  live: '在线',
  stale: '过期',
  down: '断开',
}

export default function LinkChip() {
  const st = useSyncExternalStore(subscribeLink, telemetryLink, telemetryLink)
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [])
  const phase = linkPhaseNow(now, st.lastGoodAt, st.phase)
  const hhmmss = st.lastGoodAt
    ? new Date(st.lastGoodAt).toLocaleTimeString('zh-CN', { hour12: false })
    : '—'
  return (
    <span
      className={`linkchip link-${phase}`}
      title={`${ZH[phase]}${st.reason ? ` · ${st.reason}` : ''} · 最后有效帧 ${hhmmss}`}
    >
      <i aria-hidden="true" />链路：{ZH[phase]} · 末帧 {hhmmss}
    </span>
  )
}
