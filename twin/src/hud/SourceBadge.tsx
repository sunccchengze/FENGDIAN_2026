// 数据溯源角标（四类：真实 / 代理 / 演示 / 示意）—— HUD 与导演层的唯一实现
import { PROVENANCE, tagClass, type SourceTag } from '../data/provenance.ts'

export default function SourceBadge({ k, title }: { k: SourceTag; title?: string }) {
  return (
    <span className={`evb evb-${tagClass(k)}`} title={title ?? PROVENANCE.find((p) => p.tag === k)?.note}>
      {k}
    </span>
  )
}
