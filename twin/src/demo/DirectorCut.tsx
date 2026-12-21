/* oxlint-disable react/immutability -- 每帧写 camera/controls 是 R3F 标准模式（与 CameraRig 同口径） */
// ================================================================
// 30 秒导演演示（?demo=1）—— 一条确定性叙事弧
// ----------------------------------------------------------------
// · 时间基 = directorClock（?t=23 钉帧；FREEZE 下也可钉帧截图）；
// · 镜头/偏航全部由纯函数 directorTimeline 生成，不读挂钟；
// · 偏航按 ×6 编舞压缩（真实执行器 0.3°/s，界面显式标注）；
// · 数字全部来自浏览器端 GCH 代理内核（physical_validation = false）；
// · 画面里不出现"实时控制/实测"字样，结论卡带来源与口径。
//
// 结构：<DirectorCut/> = DOM 覆盖层（章节/进度/结论/重播）
//       <DirectorCamera/> = Canvas 内相机 + 偏航指令驱动
// ================================================================

import { useEffect, useMemo, useRef, useState } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import { FARM } from '../scene/terrainUtil.ts'
import { bankActual, snapYawBank } from '../core/control/yawDrive.ts'
import { useSim } from '../state/simStore.ts'
import { FREEZE } from '../scene/freeze.ts'
import { optimizeYaw } from '../data/farmSim.ts'
import Badge from '../hud/SourceBadge.tsx'
import {
  CHAPTERS, DIRECTOR_DURATION, DIRECTOR_HOUR, DIRECTOR_TI, DIRECTOR_YAW_TIME_SCALE, DIRECTOR_CLIMAX_T,
  cameraAt, chapterAt, directorChain, progressAt, yawAt,
} from './directorTimeline.ts'
import { directorRunning, directorT, restartDirector, setDirectorRunning, tickDirector } from './directorClock.ts'
import './director.css'

/** 串列链（北→南）；3×3 下也按 z 排序，镜头围绕首末排 */
const CHAIN = directorChain(FARM.map((f) => ({ id: f.id, x: f.x, z: f.z })))

export function DirectorCamera() {
  const camera = useThree((s) => s.camera)
  const controls = useThree((s) => s.controls) as { enabled: boolean; target: THREE.Vector3; update: () => void } | null
  const lastYawKey = useRef('')
  const appliedT = useRef(-1)
  const optYaw = useMemo(() => {
    const r = optimizeYaw(DIRECTOR_HOUR, new Array<number>(CHAIN.length).fill(0), null, { ti: DIRECTOR_TI })
    return r.unitYaw
  }, [])

  useFrame((_, delta) => {
    const t = tickDirector(delta)
    const pose = cameraAt(t, CHAIN)
    camera.position.set(pose.pos[0], pose.pos[1], pose.pos[2])
    camera.lookAt(pose.target[0], pose.target[1], pose.target[2])
    const pc = camera as THREE.PerspectiveCamera
    if (Math.abs(pc.fov - pose.fov) > 1e-3) {
      pc.fov = pose.fov
      pc.updateProjectionMatrix()
    }
    if (controls) {
      controls.enabled = false
      controls.target.set(pose.target[0], pose.target[1], pose.target[2])
      controls.update()
    }

    // 偏航编舞：指令按 0.5° 量化，仅在变化时写 store（避免每帧 React 重渲染）
    const yaw = yawAt(t, optYaw, CHAIN.length)
    const key = yaw.join(',')
    if (FREEZE) {
      // 取证帧：执行器瞬移到编舞值（与 ?freeze=1 的"相位冻结"同一取证口径）
      if (appliedT.current !== t) {
        appliedT.current = t
        const s = useSim.getState()
        snapYawBank(s.yawBank, yaw)
        useSim.setState({ unitYaw: [...yaw], actYaw: bankActual(s.yawBank) })
      }
      return
    }
    if (key !== lastYawKey.current) {
      lastYawKey.current = key
      const s = useSim.getState()
      for (let i = 0; i < yaw.length; i++) s.setUnitYaw(i, yaw[i])
    }
  })
  return null
}

export default function DirectorCut() {
  const [chapterNo, setChapterNo] = useState(1)
  const [paused, setPaused] = useState(false)
  const [ended, setEnded] = useState(false)
  const barRef = useRef<HTMLElement | null>(null)
  const timeRef = useRef<HTMLSpanElement | null>(null)

  // 演示固定输入：t=6 h、TI=6%、满发目标、无故障（不占用户真实工况）
  const opt = useMemo(() => {
    const r = optimizeYaw(DIRECTOR_HOUR, new Array<number>(CHAIN.length).fill(0), null, { ti: DIRECTOR_TI })
    return r
  }, [])
  const baseMW = useMemo(() => opt.baseMW, [opt])

  useEffect(() => {
    const s = useSim.getState()
    s.seek(DIRECTOR_HOUR)
    s.setTi(DIRECTOR_TI)
    s.clearFaults()
    s.setTargetMW(99)
    if (s.playing) s.togglePlay()
    restartDirector()
    const id = window.setInterval(() => {
      const t = directorT()
      setChapterNo(chapterAt(t).no)
      // 结论卡在高潮（23 s）就出现，而不是等到 30 s 落幕
      setEnded(t >= DIRECTOR_CLIMAX_T)
      if (barRef.current) barRef.current.style.width = `${(progressAt(t) * 100).toFixed(2)}%`
      if (timeRef.current) timeRef.current.textContent = `${t.toFixed(1)}s / ${DIRECTOR_DURATION}s`
    }, 120)
    return () => window.clearInterval(id)
  }, [])

  const ch = CHAPTERS[Math.max(0, Math.min(CHAPTERS.length - 1, chapterNo - 1))]
  const gain = opt.totalMW - baseMW

  const toggle = (): void => {
    const next = !directorRunning()
    setDirectorRunning(next)
    setPaused(!next)
  }
  const replay = (): void => {
    restartDirector()
    setPaused(false)
    setEnded(false)
  }

  return (
    <div className="director" aria-live="polite">
      <div className="dir-chapter">
        <div className="dir-no">
          <b>{String(ch.no).padStart(2, '0')}</b>
          <i>/ {String(CHAPTERS.length).padStart(2, '0')}</i>
        </div>
        <div className="dir-text">
          <h3>{ch.zh} <em>{ch.en}</em></h3>
          <p>{ch.tagline}</p>
        </div>
      </div>

      <div className="dir-rate">{DIRECTOR_YAW_TIME_SCALE}× 偏航演示倍速 · 真实执行器 0.3°/s</div>

      <div className="dir-rail">
        <button className="dir-btn" onClick={toggle} aria-label={paused ? '继续演示' : '暂停演示'}>
          {paused ? '▶' : '❚❚'}
        </button>
        <div className="dir-track"><i ref={barRef} /></div>
        <span className="dir-time" ref={timeRef}>0.0s / {DIRECTOR_DURATION}s</span>
        <button className="dir-btn ghost" onClick={replay}>重播</button>
      </div>

      <div className={`dir-end${ended ? ' on' : ''}`}>
        <div className="dir-kpi">
          <span>对风基准</span><b>{baseMW.toFixed(2)} <i>MW</i></b>
        </div>
        <div className="dir-kpi">
          <span>逐机偏航</span><b>{opt.totalMW.toFixed(2)} <i>MW</i></b>
        </div>
        <div className="dir-kpi acc">
          <span>增量（同一内核）</span><b>+{gain.toFixed(2)} <i>MW</i></b>
          <em>+{((gain / Math.max(baseMW, 1e-9)) * 100).toFixed(2)}%</em>
        </div>
        <div className="dir-meta">
          <span>执行模型：TS GCH（浏览器端代理）<Badge k="代理" /></span>
          <span>偏航编舞 ×{DIRECTOR_YAW_TIME_SCALE}（真实 0.3°/s；仅演示压缩）</span>
          <span>t={DIRECTOR_HOUR}:00 · TI {DIRECTOR_TI.toFixed(2)} · 未接入实测数据<Badge k="演示" /></span>
        </div>
        <button className="dir-cta" onClick={replay}>再看一遍 →</button>
      </div>
    </div>
  )
}
