# Expand Depth (三档折叠) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the top-bar boolean collapse toggle with a three-level expand-depth dropdown: 全部折叠 / 展开到验证点 / 全部展开.

**Architecture:** Introduce `expandDepth: 'none' | 'checkpoint' | 'all'` in `App.tsx`, pass into `CaseTable`, and rebuild the `collapsed` map from the tree whenever depth or tree changes. Pure helper keeps the mapping testable without a React harness.

**Tech Stack:** React, Ant Design Dropdown, existing CaseTable row folding.

**Spec:** `docs/superpowers/specs/2026-09-13-expand-depth-design.md`

## Global Constraints

- Three depths only: `none` | `checkpoint` | `all`.
- Selecting a depth **force-applies** to the whole tree (overwrites manual row folds).
- Default depth: `all`.
- Keep current depth across requirement/tree reload; re-apply to new tree.
- Product copy uses **验证点** (not 测试点).
- No backend / API / DB changes.
- No git commit unless the user explicitly asks.
- Sync docs after behavior lands (使用说明 / 设计说明 / 验收记录 / 需求-v0.8 已拍板可选一句).

## File map

| File | Responsibility |
|------|----------------|
| `frontend/src/utils/expandDepth.ts` | Type + label map + `buildCollapsedMap` |
| `frontend/src/App.tsx` | State + Dropdown UI; pass prop |
| `frontend/src/components/CaseTable.tsx` | Consume `expandDepth`; rewrite `collapsed` |
| `docs/使用说明.md` etc. | User-facing sync |

---

### Task 1: Pure helper `buildCollapsedMap`

**Files:**
- Create: `frontend/src/utils/expandDepth.ts`
- Test: run Node assert one-liner (no Jest in repo)

**Interfaces:**
- Produces: `ExpandDepth`, `EXPAND_DEPTH_LABEL`, `buildCollapsedMap(tree, depth) => Record<string, boolean>`

- [ ] **Step 1: Add helper file**

```typescript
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
```

- [ ] **Step 2: Smoke-assert with Node**

```bash
cd F:/test_projects/frontend
npx --yes tsx -e "import { buildCollapsedMap } from './src/utils/expandDepth.ts'; const t={requirement:{id:1,name:'r'},scenes:[{id:1,code:'SC-001',name:'S',checkpoints:[{id:2,name:'C',cases:[{id:3,code:'TC-001',name:'K'}]}]}]}; const a=buildCollapsedMap(t as any,'none'); const b=buildCollapsedMap(t as any,'checkpoint'); const c=buildCollapsedMap(t as any,'all'); if(a['s-1']!==true||a['cp-2']!==true) throw new Error('none'); if(b['s-1']!==false||b['cp-2']!==true) throw new Error('cp'); if(c['s-1']!==false||c['cp-2']!==false) throw new Error('all'); console.log('ok')"
```

Expected: prints `ok`.

If `tsx` unavailable, use equivalent check after wiring, or:

```bash
node --input-type=module -e "/* inline minimal copy of logic */"
```

---

### Task 2: Wire App + CaseTable

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/CaseTable.tsx`

**Interfaces:**
- Consumes: `ExpandDepth`, `EXPAND_DEPTH_LABEL`, `buildCollapsedMap` from Task 1
- Produces: top-bar Dropdown; CaseTable prop `expandDepth`

- [ ] **Step 1: App state + Dropdown**

Replace:

```typescript
const [collapseAll, setCollapseAll] = useState(false)
```

with:

```typescript
import { EXPAND_DEPTH_LABEL, type ExpandDepth } from './utils/expandDepth'

const [expandDepth, setExpandDepth] = useState<ExpandDepth>('all')
```

Replace the top-bar button that toggles collapse with:

```tsx
<Dropdown
  disabled={!selection.requirementId}
  menu={{
    selectable: true,
    selectedKeys: [expandDepth],
    items: (['none', 'checkpoint', 'all'] as ExpandDepth[]).map((k) => ({
      key: k,
      label: EXPAND_DEPTH_LABEL[k],
      onClick: () => setExpandDepth(k),
    })),
  }}
>
  <Button size="small" disabled={!selection.requirementId}>
    {EXPAND_DEPTH_LABEL[expandDepth]}
  </Button>
</Dropdown>
```

Pass `expandDepth={expandDepth}` to `CaseTable` (remove `collapseAll`).

Ensure `Dropdown` is already imported from `antd` in `App.tsx` (it is).

- [ ] **Step 2: CaseTable prop + collapsed rebuild**

In `Props`, replace `collapseAll: boolean` with `expandDepth: ExpandDepth`.

In component destructuring, take `expandDepth` instead of `collapseAll`.

Replace the `useEffect` that depends on `[collapseAll, tree]` with:

```typescript
import { buildCollapsedMap, type ExpandDepth } from '../utils/expandDepth'

useEffect(() => {
  setCollapsed(buildCollapsedMap(tree, expandDepth))
}, [expandDepth, tree])
```

Remove any remaining references to `collapseAll`.

- [ ] **Step 3: Typecheck**

```bash
cd F:/test_projects/frontend
npx tsc --noEmit
```

Expected: exit 0.

- [ ] **Step 4: Manual browser smoke**

With backend+frontend running:

1. Open a requirement with scenes / checkpoints / cases.
2. 全部折叠 → only scene rows.
3. 展开到验证点 → scenes + checkpoints, no case rows.
4. 全部展开 → all three levels.
5. Manually fold one row, then pick a depth again → whole table matches that depth.
6. Switch requirement → button still shows same depth and tree matches it.

---

### Task 3: Docs sync

**Files:**
- Modify: `docs/使用说明.md`, `docs/设计说明.md`, `docs/验收与迭代记录.md`
- Modify: `docs/需求-v0.8-产品描述.md`（已拍板补一条）
- Update: `docs/superpowers/specs/2026-09-13-expand-depth-design.md` status → 已确认（已实现，待手测验收）

- [x] **Step 1: 使用说明** — replace「全部折叠」单开关说明为三档下拉文案与含义。
- [x] **Step 2: 设计说明** — 顶栏交互表增加展开深度三档。
- [x] **Step 3: 验收记录** — 增验收项；需求已拍板补一句。
- [x] **Step 4: Spec status** — 标为已实现。

---

## Spec coverage check

| Spec item | Task |
|-----------|------|
| Three depths + copy | Task 1–2 |
| Dropdown + force apply | Task 2 |
| Default `all` | Task 2 |
| Keep depth on tree reload | Task 2 (`expandDepth` state + effect on `tree`) |
| Row triangles still work | Task 2 (local `setCollapsed` untouched) |
| Docs | Task 3 |

## Placeholder scan

None intentional; commit steps omitted per user rule.
