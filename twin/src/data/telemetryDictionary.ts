// ================================================================
// 遥测数据字典（审查 09）—— 指令 / 观测 / 推算，三类永不混写
// ----------------------------------------------------------------
// 事实：本演示**没有任何真实机组在环**。浏览器从不向真实风机、
// SCADA、OPC-UA 或电网发送控制指令；`?ws=` 也只是零后端骨架。
// 因此界面/文档里出现的每个字段必须能回答三件事：
//   ① 它是谁给的（指令 / 观测 / 推算）？
//   ② 单位与量程是什么？
//   ③ 它的时间戳与质量码从哪来？
// ================================================================

export type Channel = 'command' | 'observation' | 'derived'

export interface DictEntry {
  channel: Channel
  field: string
  unit: string
  range: string
  /** 谁产生它（界面可读） */
  origin: string
  /** 本演示是否真的有这个数据 */
  available: boolean
}

export const CHANNEL_ZH: Record<Channel, string> = {
  command: '指令',
  observation: '观测',
  derived: '推算',
}

export const TELEMETRY_DICTIONARY: readonly DictEntry[] = [
  { channel: 'command', field: 'tHours', unit: 'h', range: '0–24', origin: '界面时间轴（仿真时钟）', available: true },
  { channel: 'command', field: 'unitYaw[]', unit: '°', range: '−30–30（每机）', origin: '滑杆 / 寻优 / 导演编舞', available: true },
  { channel: 'command', field: 'targetMW', unit: 'MW', range: '4–额定', origin: '需求功率滑杆', available: true },
  { channel: 'command', field: 'playing', unit: 'bool', range: '—', origin: '播放/暂停按钮', available: true },
  { channel: 'command', field: 'sentAt', unit: 'epoch ms', range: '≤30 s 龄期', origin: '控制帧信封（DTAP）', available: false },
  { channel: 'observation', field: 'powerKw', unit: 'kW', range: '0–20000', origin: '脱敏离线回放文件（本演示无在线观测）', available: false },
  { channel: 'observation', field: 'windMs', unit: 'm/s', range: '0–60', origin: '同上', available: false },
  { channel: 'observation', field: 'yawDeg', unit: '°', range: '−180–180', origin: '同上', available: false },
  { channel: 'observation', field: 'quality', unit: 'code', range: 'good / suspect / missing', origin: '数据提供方；缺测必须显式标 missing', available: false },
  { channel: 'derived', field: 'totalMW', unit: 'MW', range: '0–额定', origin: 'GCH 代理内核逐机功率求和', available: true },
  { channel: 'derived', field: 'wakeLossPct', unit: '%', range: '0–100', origin: '同内核：自由流与有效风速比', available: true },
  { channel: 'derived', field: 'actYaw[]', unit: '°', range: '−30–30', origin: '0.3°/s + 5°/3° 死区执行器模型（非实测）', available: true },
] as const

export const NO_REAL_CONTROL = '本演示不控制任何真实机组：所有指令只写入浏览器内状态，无 SCADA/OPC 连接。'
