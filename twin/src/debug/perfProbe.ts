// 渲染探针（Canvas 内每帧写，Canvas 外调试面板读）—— 零 React 渲染
export interface RenderSample {
  calls: number
  triangles: number
  fps: number
}
export const renderSample: RenderSample = { calls: 0, triangles: 0, fps: 0 }

/** 渲染器自述（GPU 型号 / SwiftShader 软渲染）——直接取自 WebGL，不靠猜。 */
export const renderInfo = { name: 'unknown' }
export function setRenderInfo(name: string): void {
  renderInfo.name = name || 'unknown'
}
let last = 0
export function pushRenderSample(calls: number, triangles: number, nowMs: number): void {
  renderSample.calls = calls
  renderSample.triangles = triangles
  if (last > 0 && nowMs > last) {
    const inst = 1000 / (nowMs - last)
    // 指数平滑，避免软渲染抖动把读数打成噪声
    renderSample.fps = renderSample.fps > 0 ? renderSample.fps * 0.9 + inst * 0.1 : inst
  }
  last = nowMs
}
