// 渲染探针（Canvas 内每帧写，Canvas 外调试面板读）—— 零 React 渲染
export interface RenderSample {
  calls: number
  triangles: number
  fps: number
}
export const renderSample: RenderSample = { calls: 0, triangles: 0, fps: 0 }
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
