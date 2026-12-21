// ================================================================
// 30 秒导演时间轴（?demo=1）—— 纯函数层
// ----------------------------------------------------------------
// 为什么纯函数：演示必须"确定性可复现"。所有镜头/偏航/章节都是 t 的函数，
// 页面用 ?demo=1&t=23 就能钉死任意一帧（截图/答辩回放/回归），不依赖挂钟。
//
// 节奏（30 s，总览）：
//   0.0–3.0   钩子：镜头扎进 T01 尾流里，尾流吞没下游机组（强对比开场）
//   3.0–7.0   代价：拉高，看三机串列 5.02D 的尾流亏损
//   7.0–12.0  基准：对风 0°，亮出"不改"的功率底数
//   12.0–22.2 执行：偏航指令逐机爬升（编舞时基 ×6，真实执行器 0.3°/s）
//   22.2–23.0 静止反差：镜头/数值全部锁定 0.8 s（高潮前留白）
//   23.0      高潮：寻优终值到位，复核读数揭晓
//   23.0–24.6 高潮余震：微推镜，Δ 数字二次确认
//   24.6–27.0 收尾：双轨对比（对风基准 vs 偏航寻优）
//   27.0–30.0 落款：结论 + 四类溯源 + 重播
//
// 诚实标注（界面同步显示）：
//   · 偏航"编舞 ×6"是演示加速（shortcut），真实执行器 0.3°/s 有 ~70 s 滞后；
//   · TI 固定 0.06（GCH 对标工况），不冒充场站实测；
//   · 所有功率数字来自浏览器端 GCH 代理内核，physical_validation = false。
// ================================================================

export const DIRECTOR_DURATION = 30
/** 演示锁定的仿真时刻（小时）= 应用默认首屏；此时 1×3 尾流损失最大、叙事最强 */
export const DIRECTOR_HOUR = 6
/** 演示固定 TI（GCH 对标工况，不随用户滑块漂移） */
export const DIRECTOR_TI = 0.06
/** 编舞加速倍数（真实偏航执行器 0.3°/s → 演示按 6× 压缩时长） */
export const DIRECTOR_YAW_TIME_SCALE = 6
export const DIRECTOR_YAW_RAMP: readonly [number, number] = [12, 22.2]
export const DIRECTOR_HOLD_START = 22.2
export const DIRECTOR_HOLD_END = 23.0
export const DIRECTOR_CLIMAX_T = 23.0
/** 高潮前锁定的偏航比例：先到 82%，留一档给高潮"到位" */
export const DIRECTOR_PRE_CLIMAX_FRAC = 0.82

export type ChapterId = 'hook' | 'cost' | 'baseline' | 'steer' | 'hold' | 'climax' | 'compare' | 'end'

export interface Chapter {
  id: ChapterId
  t0: number
  t1: number
  /** 章节号（HUD 显示 01/07） */
  no: number
  zh: string
  en: string
  /** 数据驱动的补充说明占位（由组件填数值） */
  tagline: string
}

export const CHAPTERS: readonly Chapter[] = [
  { id: 'hook', t0: 0, t1: 3, no: 1, zh: '尾流吞没', en: 'WAKE ENGULFMENT', tagline: '镜头在第一台机组的尾流里：下游机组吃到的是被抽空的风' },
  { id: 'cost', t0: 3, t1: 7, no: 2, zh: '代价', en: 'THE COST', tagline: '三机串列、间距 5.02D：尾流沿流向叠加，后两排功率被压低' },
  { id: 'baseline', t0: 7, t1: 12, no: 3, zh: '对风基准', en: 'BASELINE', tagline: '不改任何偏航角：这是"什么都不做"的底数' },
  { id: 'steer', t0: 12, t1: 22.2, no: 4, zh: '下发偏航', en: 'YAW COMMAND', tagline: '逐机偏航把尾流拨离下游转子，代价是上游的余弦损失' },
  { id: 'hold', t0: 22.2, t1: 23, no: 5, zh: '锁定 · 0.8 s', en: 'HOLD', tagline: '复核前静止：镜头与读数同时冻住，让高潮的差自己有声音' },
  { id: 'climax', t0: 23, t1: 24.6, no: 6, zh: '高潮', en: 'CLIMAX', tagline: '寻优终值到位：整场功率与尾流损失同时揭晓' },
  { id: 'compare', t0: 24.6, t1: 27, no: 7, zh: '双轨对比', en: 'DUAL TRACK', tagline: '对风基准与偏航寻优并轨：同一时刻、同一内核、唯一差异是偏航' },
  { id: 'end', t0: 27, t1: DIRECTOR_DURATION, no: 8, zh: '落款', en: 'END CARD', tagline: '浏览器端 GCH 代理 · 非物理验证；数字可回放、口径可追溯' },
] as const

/** t → 章节（含 t=30 的落款收束） */
export function chapterAt(t: number): Chapter {
  const tt = Math.min(DIRECTOR_DURATION, Math.max(0, t))
  for (const c of CHAPTERS) if (tt >= c.t0 && tt < c.t1) return c
  return CHAPTERS[CHAPTERS.length - 1]
}

/** 高潮前的静止窗（0.8 s）：镜头与数值必须逐位不变 */
export function isHold(t: number): boolean {
  return t >= DIRECTOR_HOLD_START && t <= DIRECTOR_HOLD_END
}

export function progressAt(t: number): number {
  return Math.min(1, Math.max(0, t / DIRECTOR_DURATION))
}

const clamp01 = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v)
const smooth = (v: number) => {
  const x = clamp01(v)
  return x * x * (3 - 2 * x)
}
const roundHalf = (v: number) => Math.round(v * 2) / 2

export interface ChainUnit {
  id: string
  x: number
  z: number
}

/** 布局 → 串列链（按 z 由北到南 = 上游到下游）；3×3 下取所有机组，镜头围绕首/末排 */
export function directorChain(farm: readonly ChainUnit[]): ChainUnit[] {
  return [...farm].sort((a, b) => a.z - b.z || a.x - b.x)
}

/**
 * t → 各机偏航指令（R41 派生长度；终点 = optimizeYaw 的输出）。
 * 12 s 前为 0；12→22.2 s 平滑爬升到 82%；22.2→23 s 锁定；23 s 起为终值。
 * `shortcut:` 编舞按 ×6 时基压缩执行器行程（真实 0.3°/s），界面显式标注。
 */
export function yawAt(t: number, optYaw: readonly number[], chainLen: number): number[] {
  const n = chainLen
  const full = Array.from({ length: n }, (_, i) => roundHalf(optYaw[i] ?? 0))
  if (t < DIRECTOR_YAW_RAMP[0]) return new Array<number>(n).fill(0)
  const pre = full.map((v) => roundHalf(v * DIRECTOR_PRE_CLIMAX_FRAC))
  if (t < DIRECTOR_HOLD_START) {
    const s = smooth((t - DIRECTOR_YAW_RAMP[0]) / (DIRECTOR_HOLD_START - DIRECTOR_YAW_RAMP[0]))
    return pre.map((v) => roundHalf(v * s))
  }
  if (t < DIRECTOR_CLIMAX_T) return pre
  return full
}

export interface CamPose {
  pos: [number, number, number]
  target: [number, number, number]
  fov: number
}

interface CamKey {
  t: number
  pos: [number, number, number]
  target: [number, number, number]
  fov: number
}

/**
 * t → 相机位姿（纯函数）。keyframes 由布局链派生，3×3 / 1×3 都能用；
 * 22.2→23.0 两个关键帧逐位相同 = 静止窗内相机绝对不动。
 */
export function cameraAt(t: number, chain: readonly ChainUnit[]): CamPose {
  const a = chain[0]
  const b = chain[chain.length - 1]
  const midZ = (a.z + b.z) / 2
  const x = a.x
  const keys: CamKey[] = [
    // ① 钩子：扎进 T01 下游尾流，低机位、贴水面、仰看轮毂
    { t: 0, pos: [x + 26, 52, a.z + 250], target: [x, 66, a.z + 520], fov: 56 },
    { t: 3.2, pos: [x + 170, 118, a.z + 120], target: [x, 62, a.z + 700], fov: 52 },
    // ② 代价：拉高到串列侧上方
    { t: 7, pos: [x + 560, 210, midZ], target: [x, 78, midZ], fov: 47 },
    // ③ 基准：下游低视角，看尾流推着下游转子
    { t: 12, pos: [x - 320, 130, b.z + 430], target: [x, 78, b.z + 60], fov: 46 },
    // ④ 执行：3/4 高位看着机舱转向
    { t: 18, pos: [x + 300, 260, b.z + 480], target: [x, 70, b.z + 60], fov: 45 },
    // ⑤ 高潮前锁定位（与 t=23 完全相同 → 0.8 s 静止）
    { t: DIRECTOR_HOLD_START, pos: [x + 360, 300, b.z + 540], target: [x, 68, b.z + 40], fov: 44 },
    { t: DIRECTOR_CLIMAX_T, pos: [x + 360, 300, b.z + 540], target: [x, 68, b.z + 40], fov: 44 },
    // ⑥ 高潮余震：微推镜（差速很小，只给"还活着"的呼吸）
    { t: 24.6, pos: [x + 320, 268, b.z + 500], target: [x, 68, b.z + 40], fov: 44 },
    // ⑦ 双轨对比：拉远成全景
    { t: 27, pos: [x + 760, 430, b.z + 720], target: [x, 60, midZ], fov: 46 },
    // ⑧ 落款：继续退，留白给结论卡
    { t: DIRECTOR_DURATION, pos: [x + 900, 520, b.z + 860], target: [x, 55, midZ], fov: 47 },
  ]
  if (isHold(t)) return { pos: [...keys[5].pos], target: [...keys[5].target], fov: keys[5].fov }
  const tt = Math.min(DIRECTOR_DURATION, Math.max(0, t))
  let i = 0
  while (i < keys.length - 2 && tt >= keys[i + 1].t) i++
  const k0 = keys[i]
  const k1 = keys[i + 1]
  const u = k1.t === k0.t ? 0 : smooth((tt - k0.t) / (k1.t - k0.t))
  const lerp3 = (p: [number, number, number], q: [number, number, number]): [number, number, number] => [
    p[0] + (q[0] - p[0]) * u,
    p[1] + (q[1] - p[1]) * u,
    p[2] + (q[2] - p[2]) * u,
  ]
  return {
    pos: lerp3(k0.pos, k1.pos),
    target: lerp3(k0.target, k1.target),
    fov: k0.fov + (k1.fov - k0.fov) * u,
  }
}
