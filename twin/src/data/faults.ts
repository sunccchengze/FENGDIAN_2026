// ================================================================
// 故障注入模型（Fault Injection）—— 纯数据、纯函数、无副作用
// ----------------------------------------------------------------
// 用途：压力测试 / 答辩灾难演示。三个开关对应三类真实运行风险：
//   ① windShift    来流风向突变 +25°  —— 对风偏差 → 余弦损失 + 尾流错位
//   ② unitDown     指定机组遥测断连（默认 T02）—— 该机功率置零、链路 RECONNECTING
//   ③ stormCutout  26 m/s 超切出风速 —— 全场功率归零、安全链停机
//
// 边界纪律：
//   · 本模块只描述"外部世界发生了什么"，不碰物理内核常数；
//   · 26 m/s 走的是与 NREL 5MW 切除风速（25 m/s）一致的表外归零路径，
//     不是"为演示硬把功率乘 0"；
//   · FarmFrame 缓存键包含 faultSignature()，故障切换后不会拿到旧帧。
// ================================================================

export type FaultKind = 'windShift' | 'unitDown' | 'stormCutout'

export interface FaultState {
  windShift: boolean
  unitDown: boolean
  stormCutout: boolean
}

export const NO_FAULTS: FaultState = Object.freeze({
  windShift: false,
  unitDown: false,
  stormCutout: false,
})

/** 风向突变幅度（度）—— 答辩口径固定 +25° */
export const WIND_SHIFT_DEG = 25
/** 超切出风速注入值（m/s）。NREL 5MW 切除为 25 m/s，26 为明确的越限值 */
export const STORM_WIND_MS = 26
/** 断连机组的默认 id（1×3 与 3×3 都存在 T02） */
export const FAULT_UNIT_ID = 'T02'

export function hasAnyFault(f: FaultState | null | undefined): boolean {
  return !!f && (f.windShift || f.unitDown || f.stormCutout)
}

/** 缓存键签名：空故障 = ''，保证无故障路径键与旧版兼容 */
export function faultSignature(f: FaultState | null | undefined): string {
  if (!f || !hasAnyFault(f)) return ''
  return `${f.windShift ? 'w' : ''}${f.unitDown ? 'u' : ''}${f.stormCutout ? 's' : ''}`
}

/**
 * 把故障叠加到基础风况上（农场/HUD/3D 烟羽共用同一口径）。
 * · stormCutout：风速强制 26 m/s（仍保留 +25° 偏移，若同时注入）；
 * · windShift：来流方位 +25°（气象口径，风向变化即来流方向旋转）。
 */
export function applyWindFault(
  base: { u: number; fromDeg: number },
  f: FaultState | null | undefined,
): { u: number; fromDeg: number } {
  if (!f) return base
  let u = base.u
  let fromDeg = base.fromDeg
  if (f.stormCutout) u = STORM_WIND_MS
  if (f.windShift) fromDeg += WIND_SHIFT_DEG
  return { u, fromDeg }
}

/** 该机组是否处于断连（遥测中断）状态 */
export function isUnitDown(id: string, f: FaultState | null | undefined): boolean {
  return !!f?.unitDown && id === FAULT_UNIT_ID
}

/** 单开关翻转（UI 按钮语义：按一次开、再按一次关） */
export function toggleFault(f: FaultState, kind: FaultKind): FaultState {
  return { ...f, [kind]: !f[kind] }
}

/** URL `?fault=windshift,t02down,storm` → 故障态（纯函数，selftest 直接断言）。
 *  非法 token 一律忽略；`all` 表示三项全开。 */
export function faultsFromQuery(v: string | null | undefined): FaultState {
  const out: FaultState = { ...NO_FAULTS }
  if (!v) return out
  for (const raw of v.split(',')) {
    const k = raw.trim().toLowerCase()
    if (k === 'windshift' || k === 'wind') out.windShift = true
    else if (k === 't02down' || k === 'down' || k === 'unitdown') out.unitDown = true
    else if (k === 'storm' || k === 'cutout') out.stormCutout = true
    else if (k === 'all') { out.windShift = true; out.unitDown = true; out.stormCutout = true }
  }
  return out
}
