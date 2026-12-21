// ================================================================
// 环境湍流强度 TI —— 从"写死的 0.06"变成可调科学输入 + OOD 门
// ----------------------------------------------------------------
// 为什么 0.06 曾经是硬编码：GCH 内核标定/对标只用过一个 TI（FLORIS oracle
// 的 ti=0.06）。把参数暴露成滑块以后，**必须同时暴露它的验证边界**，
// 否则观众会以为任意 TI 都是可信的 —— 这就是 OOD（out-of-distribution）问题。
//
// 验证带 [0.04, 0.12] 的依据：
//   · FLORIS 4.6.6 GCH 默认湍流参数（crespo_hernandez）在 3×3/1×3 对标工况
//     只覆盖 ti = 0.06；
//   · 本仓 GCH 移植的 V&V 集（docs/research/oracle）也只有 0.06；
//   · [0.04, 0.12] 是海上风电场工程常见环境 TI 区间（IEC 61400-1 湍流等级
//     A/B/C 的轮毂高度代表值量级），在此带内尾流恢复的定性趋势仍成立，
//     但**没有逐点实测对标** → 带内也只标【代理】，不标【真实】。
// 带外（<0.04 或 >0.12）→ 界面显示 OOD 外推警示帯，禁止拿它当结论。
// ================================================================

export const TI_DEFAULT = 0.06
export const TI_MIN = 0.02
export const TI_MAX = 0.25
export const TI_STEP = 0.005
/** 验证带（含端点）：区间内为代理可信域，区间外为 OOD 外推 */
export const TI_VALID_MIN = 0.04
export const TI_VALID_MAX = 0.12

export function clampTi(v: number): number {
  if (!Number.isFinite(v)) return TI_DEFAULT
  return Math.min(TI_MAX, Math.max(TI_MIN, v))
}

/** 是否落在验证带之外（OOD） */
export function isTiOod(v: number): boolean {
  const t = clampTi(v)
  return t < TI_VALID_MIN - 1e-9 || t > TI_VALID_MAX + 1e-9
}

/** 滑块位置：TI → [0,1] */
export function tiToFrac(v: number): number {
  return (clampTi(v) - TI_MIN) / (TI_MAX - TI_MIN)
}

/** 验证带在滑块轨道上的左右百分比（CSS 绘制警示帯用） */
export function tiValidBandPct(): { left: number; width: number } {
  return {
    left: tiToFrac(TI_VALID_MIN) * 100,
    width: (tiToFrac(TI_VALID_MAX) - tiToFrac(TI_VALID_MIN)) * 100,
  }
}
