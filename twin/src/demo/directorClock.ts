// ================================================================
// 导演时钟（?demo=1）—— 模块级、确定性、可钉帧
// ----------------------------------------------------------------
// · 默认：rAF 推进，单帧钳 ≤0.1 s（标签页切回来不会一次跳 3 章）；
// · `?t=23`：时钟固定在该秒（截图/答辩回放/回归），不再推进；
// · 暂停/重播由控制条调用；3D 相机每帧直接读 directorT()，不经过 React。
//
// 只读 API 是纯的：同样的调用序列必然得到同样的 t。
// ================================================================

import { DIRECTOR_DURATION } from './directorTimeline.ts'

let t = 0
let running = true
let fixed: number | null = null
let inited = false

function init(): void {
  if (inited) return
  inited = true
  if (typeof location === 'undefined') return
  const raw = new URLSearchParams(location.search).get('t')
  if (raw === null || raw === '') return
  const v = Number(raw)
  if (Number.isFinite(v)) {
    fixed = Math.min(DIRECTOR_DURATION, Math.max(0, v))
    t = fixed
    running = false
  }
}

export function directorT(): number {
  init()
  return t
}

export function directorFixed(): boolean {
  init()
  return fixed !== null
}

export function directorRunning(): boolean {
  init()
  return running
}

/** 推进时钟；返回推进后的 t。固定帧模式下恒返回 fixed。 */
export function tickDirector(dt: number): number {
  init()
  if (fixed !== null) {
    t = fixed
    return t
  }
  if (running) {
    const step = Number.isFinite(dt) ? Math.min(0.1, Math.max(0, dt)) : 0
    t = Math.min(DIRECTOR_DURATION, t + step)
    if (t >= DIRECTOR_DURATION) running = false
  }
  return t
}

export function setDirectorRunning(v: boolean): void {
  init()
  if (fixed !== null) return
  if (v && t >= DIRECTOR_DURATION) t = 0
  running = v
}

export function restartDirector(): void {
  init()
  if (fixed !== null) return
  t = 0
  running = true
}
