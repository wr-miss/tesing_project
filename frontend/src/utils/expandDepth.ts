import type { RequirementTree } from '../types'

export type ExpandDepth = 'none' | 'checkpoint' | 'all'

export const EXPAND_DEPTH_LABEL: Record<ExpandDepth, string> = {
  none: '全部折叠',
  checkpoint: '展开到验证点',
  all: '全部展开',
}

/** collapsed[key] === true means folded (children hidden). */
export function buildCollapsedMap(
  tree: RequirementTree | null | undefined,
  depth: ExpandDepth,
): Record<string, boolean> {
  const next: Record<string, boolean> = {}
  if (!tree) return next
  const foldScene = depth === 'none'
  const foldCp = depth === 'none' || depth === 'checkpoint'
  for (const s of tree.scenes) {
    next[`s-${s.id}`] = foldScene
    for (const cp of s.checkpoints) {
      next[`cp-${cp.id}`] = foldCp
    }
  }
  return next
}
