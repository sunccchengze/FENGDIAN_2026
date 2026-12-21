/* oxlint-disable react/immutability -- renderer.info 的读写探针只在帧循环内执行 */
import { useEffect } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { pushRenderSample, setRenderInfo } from './perfProbe.ts'

/**
 * Canvas 内探针：每帧把 draw calls / triangles / fps 推到只读总线。
 *
 * 注意（审查 v2 自查发现）：后处理 composer 每帧会多次调用 renderer.render()，
 * 且 renderer.info 默认 autoReset → 帧末读到的是"最后一个全屏 quad"（1 call / 1 tri）。
 * 因此关闭自动清零：本帧读取**上一帧全部 pass 的累计值**，随后清零。
 * 口径写明"含后处理 pass"，不冒充纯场景 draw calls。
 */
export default function DebugProbe() {
  const gl = useThree((s) => s.gl)
  useEffect(() => {
    const ctx = gl.getContext() as WebGLRenderingContext
    const dbg = ctx.getExtension('WEBGL_debug_renderer_info')
    const raw = dbg ? ctx.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : ctx.getParameter(ctx.RENDERER)
    setRenderInfo(String(raw ?? 'unknown'))
    gl.info.autoReset = false
    return () => { gl.info.autoReset = true }
  }, [gl])
  useFrame(() => {
    const r = gl.info.render
    pushRenderSample(r.calls, r.triangles, performance.now())
    gl.info.reset()
  })
  return null
}
