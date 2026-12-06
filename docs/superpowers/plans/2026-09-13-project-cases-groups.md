# Project Cases + Requirement Groups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add project-level「全部用例（N）」editable workbench and multi folder groups for requirements (single membership + 未分组), with per-requirement case counts in the side nav.

**Architecture:** Persist `RequirementGroup` + nullable `Requirement.group_id`; expose `GET /projects/{id}/nav`, group CRUD, `GET /projects/{id}/cases` (+ merged tree). Frontend SideNav becomes all-cases entry + foldable groups; App gains `view: 'allCases' | 'requirement'` selection and reuses CaseTable.

**Tech Stack:** FastAPI, SQLAlchemy, SQLite, React, Ant Design.

**Spec:** `docs/superpowers/specs/2026-09-13-project-cases-groups-design.md`

## Global Constraints

- One group per requirement; `group_id` null = 未分组.
- Delete group → requirements become ungrouped (do not delete requirements).
- Counts = non-deleted cases only.
- All-cases mode: same list capabilities as requirement cases; hide/disable「新建场景」.
- Do not renumber `TC-`/`SC-` across requirements.
- Move via menu this round (no drag required).
- No git commit unless the user explicitly asks.
- Sync docs after behavior lands.
- Existing SQLite DBs need column/table ensure (create_all alone will not ALTER `requirements`).

## File map

| File | Responsibility |
|------|----------------|
| `backend/app/models.py` | `RequirementGroup`; `Requirement.group_id` |
| `backend/app/services/schema.py` (new) | `ensure_requirement_groups_schema` for SQLite ALTER |
| `backend/app/routers/groups.py` (new) or `tree.py` | nav + group CRUD + patch requirement groupId |
| `backend/app/routers/cases.py` | `GET /projects/{id}/cases` (+ optional project tree helper) |
| `backend/tests/test_core.py` | API tests |
| `frontend/src/types/index.ts` | Nav types; Selection.view; CaseListItem.requirement* |
| `frontend/src/api/index.ts` | Client methods |
| `frontend/src/components/SideNav.tsx` | All-cases + groups + counts |
| `frontend/src/App.tsx` | View mode; project cases/tree load; disable create scene |
| `frontend/src/components/CaseTable.tsx` | Optional requirement label when project mode |
| docs/* | Sync |

---

### Task 1: Models + schema ensure + nav/group APIs

**Files:**
- Modify: `backend/app/models.py`
- Create: `backend/app/services/schema.py`
- Modify: `backend/app/main.py` (call ensure on startup)
- Modify: `backend/app/routers/tree.py` and/or Create: `backend/app/routers/groups.py`
- Modify: `backend/app/schemas.py` (patches)
- Test: `backend/tests/test_core.py`

**Interfaces:**
- Produces: `RequirementGroup` model; `GET /projects/{id}/nav`; group CRUD; `PATCH /requirements/{id}` accepts `groupId`

- [ ] **Step 1: Write failing tests**

Add to `backend/tests/test_core.py`:

```python
def test_project_nav_counts_and_groups():
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K1"})
    client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "K2"})
    nav = client.get(f"/projects/{p['id']}/nav").json()
    assert nav["totalCaseCount"] == 2
    assert any(x["id"] == r["id"] and x["caseCount"] == 2 for x in nav["ungrouped"])
    g = client.post(f"/projects/{p['id']}/groups", json={"name": "迭代1"}).json()
    assert client.patch(f"/requirements/{r['id']}", json={"groupId": g["id"]}).status_code == 200
    nav2 = client.get(f"/projects/{p['id']}/nav").json()
    assert nav2["ungrouped"] == []
    grp = next(x for x in nav2["groups"] if x["id"] == g["id"])
    assert any(x["id"] == r["id"] and x["caseCount"] == 2 for x in grp["requirements"])
    assert client.delete(f"/groups/{g['id']}").status_code == 200
    nav3 = client.get(f"/projects/{p['id']}/nav").json()
    assert any(x["id"] == r["id"] for x in nav3["ungrouped"])


def test_project_list_cases_across_requirements():
    p, r, fields = _setup()
    r2 = client.post(f"/projects/{p['id']}/requirements", json={"name": "R2"}).json()
    for req in (r, r2):
        sc = client.post(f"/requirements/{req['id']}/scenes", json={"name": "S"}).json()
        cp = client.post(f"/scenes/{sc['id']}/checkpoints", json={"name": "C"}).json()
        client.post(f"/checkpoints/{cp['id']}/cases", json={"name": f"c-{req['id']}"})
    listed = client.get(f"/projects/{p['id']}/cases", params={"pageSize": 50}).json()
    assert listed["total"] == 2
    assert {i["requirementId"] for i in listed["items"]} == {r["id"], r2["id"]}
```

- [ ] **Step 2: Run tests — expect FAIL**

```bash
cd F:/test_projects/backend
./.venv/Scripts/python.exe -m pytest tests/test_core.py::test_project_nav_counts_and_groups tests/test_core.py::test_project_list_cases_across_requirements -q
```

- [ ] **Step 3: Add models**

In `models.py`:

```python
class RequirementGroup(Base):
    __tablename__ = "requirement_groups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

# On Requirement add:
group_id: Mapped[int | None] = mapped_column(ForeignKey("requirement_groups.id"), nullable=True)
```

Also `Project.groups = relationship(...)` optional.

- [ ] **Step 4: Schema ensure for existing SQLite**

`backend/app/services/schema.py`:

```python
def ensure_requirement_groups_schema(engine) -> None:
    # create_all for new table; if requirements missing group_id, ALTER TABLE requirements ADD COLUMN group_id INTEGER
```

Call from `startup()` after `create_all`.

- [ ] **Step 5: Implement nav + group CRUD + patch groupId**

`GET /projects/{id}/nav` response shape:

```json
{
  "totalCaseCount": 0,
  "groups": [{ "id": 1, "name": "迭代1", "sort": 0, "requirements": [{ "id": 1, "name": "R", "caseCount": 2, "groupId": 1 }] }],
  "ungrouped": [{ "id": 2, "name": "R2", "caseCount": 0, "groupId": null }]
}
```

Case count helper: join Case→Checkpoint→Scene→Requirement where not deleted.

`POST /projects/{id}/groups` `{name}`  
`PATCH /groups/{id}` `{name?, sort?}`  
`DELETE /groups/{id}` set requirements.group_id null then delete group  

Extend requirement patch body to accept `groupId: int | null` (keep name patch).

- [ ] **Step 6: Implement `GET /projects/{id}/cases`**

Copy filter/sort/q/pagination logic from `list_cases`, but filter `Requirement.project_id == id` and `Requirement.deleted_at.is_(None)`. Include `requirementId` / `requirementName` on each item.

Also add `GET /projects/{id}/tree` returning merged:

```json
{
  "requirement": { "id": <projectId>, "name": "全部用例" },
  "scenes": [ /* all live scenes across requirements, each with requirementId, requirementName */ ]
}
```

Order scenes by requirement id then scene.sort. Extend scene dict with `requirementId` / `requirementName` for UI.

- [ ] **Step 7: Run tests — expect PASS**

```bash
./.venv/Scripts/python.exe -m pytest tests/test_core.py -q
```

Register new router in `main.py` if split file.

---

### Task 2: Frontend API + SideNav + App view mode

**Files:**
- Modify: `frontend/src/types/index.ts`
- Modify: `frontend/src/api/index.ts`
- Modify: `frontend/src/components/SideNav.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/CaseTable.tsx` (requirement badge when present on scene)

**Interfaces:**
- Consumes: Task 1 APIs
- Produces: selectable「全部用例」; groups UI; counts; App loads project cases when `view==='allCases'`

- [ ] **Step 1: Types + API client**

```typescript
export type Selection = {
  projectId?: number
  requirementId?: number
  view?: 'requirement' | 'allCases' // default requirement when requirementId set
}

export type NavRequirement = { id: number; name: string; caseCount: number; groupId: number | null }
export type NavGroup = { id: number; name: string; sort: number; requirements: NavRequirement[] }
export type ProjectNav = { totalCaseCount: number; groups: NavGroup[]; ungrouped: NavRequirement[] }
```

Extend `CaseListItem` with `requirementId?` / `requirementName?`.  
Extend `SceneItem` with `requirementId?` / `requirementName?`.

API:

```typescript
getProjectNav: (projectId: number) => http.get<ProjectNav>(`/projects/${projectId}/nav`).then(r => r.data),
createGroup: (projectId: number, name: string) => ...,
patchGroup: (id: number, body: { name?: string; sort?: number }) => ...,
deleteGroup: (id: number) => ...,
patchRequirement: (id: number, body: { name?: string; groupId?: number | null }) => ...,
listProjectCases: (projectId, params) => ..., // same params as listCases
getProjectTree: (projectId: number) => ...,
```

- [ ] **Step 2: SideNav**

Replace flat list with:

1. Row「全部用例（{totalCaseCount}）」— onClick `onSelect({ projectId, view: 'allCases' })`; highlight when `selection.view==='allCases'`.
2. For each group: collapse header; menu rename/delete; children requirements with `name` + muted `caseCount`.
3. 「未分组」section similarly.
4. Requirement click: `onSelect({ projectId, requirementId, view: 'requirement' })`.
5. 「新建分组」button; 「新建需求」passes optional `groupId` via API if create supports it (or patch after create).
6. Requirement menu: 移入分组 submenu / 移到未分组.

Reload nav when `projectId` changes and expose `reload` via prop/`onChanged` from App after case edits (App calls `sideNavKey` or callback).

- [ ] **Step 3: App workbench branching**

```typescript
const isAllCases = selection.view === 'allCases' && selection.projectId
// reloadWorkbench:
if (isAllCases) {
  tree = await api.getProjectTree(projectId)
  listed = await api.listProjectCases(projectId, { q, page, pageSize, sortBy, ... })
} else if (selection.requirementId) {
  // existing
}
```

- Header title: all-cases → `项目名 / 全部用例`.
- Footer create scene: only if `view!=='allCases' && requirementId`.
- Export: keep requirement-scoped for now (disable when all-cases) **or** export first selected requirement only — **disable export in all-cases** to avoid scope confusion (document this).
- Pass a flag `showRequirementLabel` into CaseTable: when scene has `requirementName`, show it as secondary text on scene row.

- [ ] **Step 4: Typecheck**

```bash
cd F:/test_projects/frontend
npx tsc --noEmit
```

Expected: exit 0.

- [ ] **Step 5: Manual smoke**

1. Open project → see 全部用例（N） and counts on requirements.  
2. Create group, move requirement, delete group → back to 未分组.  
3. Click 全部用例 → edit a cell, paginate, search.  
4. 新建场景 hidden; enter a requirement → 新建场景 works.

---

### Task 3: Docs sync

**Files:**
- `docs/使用说明.md`, `docs/设计说明.md`, `docs/技术文档.md`, `docs/验收与迭代记录.md`, `docs/需求-v0.8-产品描述.md`（已拍板）, `docs/产品介绍.md` / `README.md` 一句
- Spec status → 已确认（已实现，待手测验收）

- [x] **Step 1:** Document side nav (全部用例、分组、未分组、数量).  
- [x] **Step 2:** Document APIs in 技术文档.  
- [x] **Step 3:** Acceptance checklist items.  
- [x] **Step 4:** Update spec status.

---

## Spec coverage check

| Spec item | Task |
|-----------|------|
| Groups CRUD + single membership | Task 1–2 |
| 未分组 | Task 1–2 |
| Counts on all-cases + requirements | Task 1–2 |
| Project cases list + edit | Task 1–2 |
| Hide create scene in all-cases | Task 2 |
| Docs | Task 3 |

## Placeholder scan

None intentional; commit steps omitted per user rule.
