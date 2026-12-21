// ================================================================
// 物理求值基准（?debug=1 性能面板 · 可复现的百分位口径）
// ----------------------------------------------------------------
// 评测对象：evaluateFarmScene（场景系 → FLORIS 系 → GCH 顺序求解），
// 即 3D 场景/HUD 每帧真正调用的那个函数（不是另写一份微基准）。
//
// 口径纪律：
//   · 固定输入（当前布局几何、8 m/s 北来风、TI=0.06、零偏航），
//     所以数字可跨次对比；
//   · 先跑 5 次预热（JIT + 首次属性访问），再采 100 次，**不计预热**；
//   · p50/p95/p99 用 nearest-rank（ceil(p·n)−1），与常见 APM 一致；
//   · 输出单位 ms，保留 3 位小数。
// ================================================================

import { evaluateFarmScene } from './evalFarm.ts'
import { FARM } from '../../scene/terrainUtil.ts'
import { TI_DEFAULT } from '../../data/ti.ts'

export interface BenchStats {
  /** 采样次数（不含预热） */
  n: number
  p50: number
  p95: number
  p99: number
  mean: number
  min: number
  max: number
  /** 机组数（口径自证：3×3=9 / 1×3=3） */
  units: number
}

const SCENE = { x: FARM.map((f) => f.x), z: FARM.map((f) => f.z) }
const WIND = { uInf: 8, fromDeg: 0, ti: TI_DEFAULT }
const WARMUP = 5

export function percentile(sorted: readonly number[], p: number): number {
  if (sorted.length === 0) return 0
  const rank = Math.ceil((Math.min(100, Math.max(0, p)) / 100) * sorted.length)
  return sorted[Math.min(sorted.length - 1, Math.max(0, rank - 1))]
}

/** 实测 evaluateFarmScene 的 n 次耗时（ms）。负耗时/异常一律抛出，不吞。 */
export function benchFarmEval(n = 100): BenchStats {
  const yaw = new Array<number>(FARM.length).fill(0)
  for (let i = 0; i < WARMUP; i++) evaluateFarmScene(SCENE, WIND, yaw)
  const samples: number[] = new Array(n)
  for (let i = 0; i < n; i++) {
    const t0 = performance.now()
    evaluateFarmScene(SCENE, WIND, yaw)
    const dt = performance.now() - t0
    if (!Number.isFinite(dt) || dt < 0) throw new Error(`bench: 非法耗时 ${dt}`)
    samples[i] = dt
  }
  const sorted = [...samples].sort((a, b) => a - b)
  let sum = 0
  for (const v of samples) sum += v
  return {
    n,
    p50: percentile(sorted, 50),
    p95: percentile(sorted, 95),
    p99: percentile(sorted, 99),
    mean: sum / n,
    min: sorted[0],
    max: sorted[sorted.length - 1],
    units: FARM.length,
  }
}
