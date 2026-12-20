// ================================================================
// 数据溯源标签（四类）—— 根 README「真实 / 代理 / 演示 / 示意」的界面落点
// ----------------------------------------------------------------
// 口径（根 README「数据口径」表，2026-12-17 强制标注规则）：
//   真实：有明确离线计算、来源或实验记录（可引用，但要带条件）
//   代理：简化模型或浏览器端推算（FLORIS / GCH / PINN 输出都属此类）
//   演示：界面展示用的确定性数据（不能当场站值）
//   示意：几何、构图、概念表达（不能当测量）
//
// 纪律：本模块只做"标签 + 解释"的单一真值源；HUD 每个指标面板都必须挂一个
// 四类标签之一，图例常驻页脚 —— 观众不需要读文档就知道每个数字的出身。
// ================================================================

export type SourceTag = '真实' | '代理' | '演示' | '示意'

/** 四类标签的固定顺序（图例与自检共用） */
export const SOURCE_TAGS: readonly SourceTag[] = ['真实', '代理', '演示', '示意'] as const

export interface ProvenanceItem {
  tag: SourceTag
  /** HUD 图例里的短名 */
  scope: string
  /** 一句话出身说明（可见于 title 提示） */
  note: string
}

/** HUD 常驻图例（顺序 = 可信度从高到低） */
export const PROVENANCE: readonly ProvenanceItem[] = [
  {
    tag: '真实',
    scope: 'NREL 5MW 几何 / 功率表',
    note: 'NREL/TP-500-38060 与 FLORIS turbine_library/nrel_5MW.yaml（离线引用件，非浏览器实算）',
  },
  {
    tag: '代理',
    scope: 'GCH 尾流 / 逐机功率',
    note: 'FLORIS 4.6.6 默认 GCH 配置的浏览器端 TypeScript 移植（代理模型，非物理验证）',
  },
  {
    tag: '演示',
    scope: '日剖面 / 告警 / 电量',
    note: '确定性演示数据皮肤：同一时刻同一偏航永远同一读数，但非 SCADA 实测',
  },
  {
    tag: '示意',
    scope: '地形 / 构图 / 场位',
    note: '程序噪声地形与构图几何，非 DEM、非微观选址结果',
  },
] as const

/** 标签 → CSS 类后缀（d/p/s/r，与 theme.css 的 .evb-* 一一对应） */
export function tagClass(tag: SourceTag): string {
  switch (tag) {
    case '真实': return 'r'
    case '代理': return 'p'
    case '演示': return 'd'
    default: return 's'
  }
}
