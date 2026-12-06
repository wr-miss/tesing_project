# Header Sort / Filter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend requirement case listing with top-bar search (names + module + remark), single-column sort (code / updated_at / created_at), and single-column select-field filter; render sorted pages case-centrically with parent rows.

**Architecture:** Expand `GET /requirements/{id}/cases` query params; keep tree + `pageCaseIds` rendering; when `sortBy` is set, build table rows by walking this page’s cases in API order and inserting scene/checkpoint parents as needed.

**Tech Stack:** FastAPI, SQLAlchemy, SQLite, React, Ant Design Table header filters/sorters.

**Spec:** `docs/superpowers/specs/2026-09-13-header-sort-filter-design.md`

## Global Constraints

- Scope: whole requirement filter/sort then paginate.
- Top `q`: Scene/Checkpoint/Case name (+ codes), plus case field keys `module` and `remark`.
- Sort columns only: `code` | `updated_at` | `created_at`; one column at a time.
- Filter: only single/multi `FieldDef`; one column at a time; OR within selected option values.
- No header filter on「场景 → 验证点 → 用例」or plain text columns.
- Do not rewrite persistent `SC-`/`TC-` codes when sorting.
- No git commit unless the user explicitly asks.
- Sync docs after behavior lands (使用说明 / 设计说明 / 技术文档 / 验收记录 / 需求-v0.8 已拍板).

## File map

| File | Responsibility |
|------|----------------|
| `backend/app/routers/cases.py` | `list_cases` params + filter/sort/`q` logic |
| `backend/tests/test_core.py` | API tests for search/sort/filter |
| `frontend/src/api/index.ts` | `listCases` params typing |
| `frontend/src/App.tsx` | search placeholder; sort/filter state → listCases; reset page |
| `frontend/src/components/CaseTable.tsx` | header UI; case-centric rows when sorted |
| `docs/使用说明.md` etc. | user-facing sync |

---

### Task 1: Backend `list_cases` — q / sort / filter

**Files:**
- Modify: `backend/app/routers/cases.py` (`list_cases`)
- Test: `backend/tests/test_core.py`

**Interfaces:**
- Produces: `GET /requirements/{id}/cases` accepts optional `sortBy`, `sortOrder`, `filterFieldId`, `filterValues` (list); enhanced `q`.

- [ ] **Step 1: Write failing tests**

Add to `backend/tests/test_core.py`:

```python
def test_list_cases_q_searches_module_and_remark():
    p, r, fields = _setup()
    module = fields["module"]
    remark = fields["remark"]
    # ensure module has an option for select UI later; value still stored as string
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    case = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "case-a"}).json()
    client.put(f"/nodes/case/{case['id']}/values", json=[
        {"fieldId": module["id"], "value": "支付"},
        {"fieldId": remark["id"], "value": "回归备注XYZ"},
    ])
    assert client.get(f"/requirements/{r['id']}/cases", params={"q": "支付"}).json()["total"] == 1
    assert client.get(f"/requirements/{r['id']}/cases", params={"q": "回归备注XYZ"}).json()["total"] == 1
    assert client.get(f"/requirements/{r['id']}/cases", params={"q": "nope"}).json()["total"] == 0


def test_list_cases_sort_by_code_desc():
    p, r, fields = _setup()
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    # create at top → later create is TC-001
    a = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "A"}).json()
    b = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "B"}).json()
    listed = client.get(
        f"/requirements/{r['id']}/cases",
        params={"sortBy": "code", "sortOrder": "asc", "pageSize": 20},
    ).json()
    codes = [i["code"] for i in listed["items"]]
    assert codes == sorted(codes)


def test_list_cases_filter_single_or_within_column():
    p, r, fields = _setup()
    priority = fields["priority"]
    scene = client.post(f"/requirements/{r['id']}/scenes", json={"name": "S"}).json()
    cp = client.post(f"/scenes/{scene['id']}/checkpoints", json={"name": "C"}).json()
    c0 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "p0"}).json()
    c1 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "p1"}).json()
    c2 = client.post(f"/checkpoints/{cp['id']}/cases", json={"name": "p2"}).json()
    client.put(f"/nodes/case/{c0['id']}/values", json=[{"fieldId": priority["id"], "value": "P0"}])
    client.put(f"/nodes/case/{c1['id']}/values", json=[{"fieldId": priority["id"], "value": "P1"}])
    client.put(f"/nodes/case/{c2['id']}/values", json=[{"fieldId": priority["id"], "value": "P2"}])
    listed = client.get(
        f"/requirements/{r['id']}/cases",
        params={"filterFieldId": priority["id"], "filterValues": ["P0", "P1"]},
    ).json()
    assert listed["total"] == 2
    names = {i["name"] for i in listed["items"]}
    assert names == {"p0", "p1"}
```

Also assert filter on a text field returns 400:

```python
def test_list_cases_filter_rejects_text_field():
    p, r, fields = _setup()
    remark = fields["remark"]
    res = client.get(
        f"/requirements/{r['id']}/cases",
        params={"filterFieldId": remark["id"], "filterValues": ["x"]},
    )
    assert res.status_code == 400
```

- [ ] **Step 2: Run tests — expect FAIL**

```bash
cd F:/test_projects/backend
./.venv/Scripts/python.exe -m pytest tests/test_core.py::test_list_cases_q_searches_module_and_remark tests/test_core.py::test_list_cases_sort_by_code_desc tests/test_core.py::test_list_cases_filter_single_or_within_column tests/test_core.py::test_list_cases_filter_rejects_text_field -q
```

- [ ] **Step 3: Implement `list_cases`**

In `backend/app/routers/cases.py`, replace `list_cases` signature and body logic with:

```python
@router.get("/requirements/{id}/cases")
def list_cases(
    id: int,
    q: str | None = None,
    page: int = Query(1, ge=1),
    pageSize: int = Query(10, ge=1, le=100),
    sortBy: str | None = Query(None),
    sortOrder: str | None = Query(None),
    filterFieldId: int | None = Query(None),
    filterValues: list[str] | None = Query(None),
    db: Session = Depends(get_db),
):
    _get(db, Requirement, id, "requirement")
    query = (
        db.query(Case, Checkpoint, Scene)
        .join(Checkpoint, Case.checkpoint_id == Checkpoint.id)
        .join(Scene, Checkpoint.scene_id == Scene.id)
        .filter(
            Scene.requirement_id == id,
            Case.deleted_at.is_(None),
            Checkpoint.deleted_at.is_(None),
            Scene.deleted_at.is_(None),
        )
    )
    if q:
        like = f"%{q}%"
        module_remark_ids = (
            db.query(NodeFieldValue.entity_id)
            .join(FieldDef, FieldDef.id == NodeFieldValue.field_id)
            .filter(
                NodeFieldValue.entity_type == "case",
                FieldDef.key.in_(("module", "remark")),
                cast(NodeFieldValue.value, String).like(like),
            )
        )
        query = query.filter(
            or_(
                Case.name.like(like),
                Case.code.like(like),
                Checkpoint.name.like(like),
                Scene.name.like(like),
                Scene.code.like(like),
                Case.id.in_(module_remark_ids),
            )
        )
    if filterFieldId is not None:
        fdef = db.get(FieldDef, filterFieldId)
        if not fdef or fdef.type not in ("single", "multi", "single_select", "multi_select"):
            raise HTTPException(400, "filterFieldId must be a single/multi select field")
        vals = [v for v in (filterValues or []) if v is not None and str(v) != ""]
        if not vals:
            raise HTTPException(400, "filterValues required when filterFieldId is set")
        # Load candidate case ids then filter in Python for JSON multi reliability on SQLite
        candidates = query.all()
        matched = []
        for case, cp, scene in candidates:
            row = (
                db.query(NodeFieldValue)
                .filter(
                    NodeFieldValue.entity_type == "case",
                    NodeFieldValue.entity_id == case.id,
                    NodeFieldValue.field_id == filterFieldId,
                )
                .first()
            )
            raw = row.value if row else None
            ok = False
            if fdef.type in ("multi", "multi_select"):
                arr = raw if isinstance(raw, list) else ([] if raw in (None, "") else [raw])
                ok = any(v in arr for v in vals)
            else:
                ok = raw in vals
            if ok:
                matched.append((case, cp, scene))
        rows = matched
    else:
        rows = query.all()

    def sort_key(triple):
        case, cp, scene = triple
        if sortBy == "code":
            return case.code or ""
        if sortBy == "updated_at":
            return case.updated_at.isoformat() if case.updated_at else ""
        if sortBy == "created_at":
            return case.created_at.isoformat() if case.created_at else ""
        return (scene.sort, scene.id, cp.sort, cp.id, case.sort, case.id)

    if sortBy in ("code", "updated_at", "created_at"):
        reverse = (sortOrder or "asc").lower() == "desc"
        rows = sorted(rows, key=sort_key, reverse=reverse)
    else:
        rows = sorted(rows, key=lambda t: (t[2].sort, t[2].id, t[1].sort, t[1].id, t[0].sort, t[0].id))

    total = len(rows)
    page_rows = rows[(page - 1) * pageSize : (page - 1) * pageSize + pageSize]
    items = []
    for case, cp, scene in page_rows:
        values = [
            {"fieldId": v.field_id, "value": v.value}
            for v in db.query(NodeFieldValue).filter(
                NodeFieldValue.entity_type == "case", NodeFieldValue.entity_id == case.id
            )
        ]
        items.append({
            "id": case.id,
            "code": case.code,
            "name": case.name,
            "sceneId": scene.id,
            "sceneCode": scene.code,
            "sceneName": scene.name,
            "checkpointId": cp.id,
            "checkpointName": cp.name,
            "createdAt": iso_dt(getattr(case, "created_at", None)),
            "updatedAt": iso_dt(getattr(case, "updated_at", None)),
            "values": values,
        })
    return {"items": items, "total": total, "page": page, "pageSize": pageSize, "pageCount": len(items)}
```

Import `FieldDef` in `cases.py` if missing.

- [ ] **Step 4: Run tests — expect PASS**

```bash
./.venv/Scripts/python.exe -m pytest tests/test_core.py -q
```

Expected: all green (including new tests).

---

### Task 2: Frontend API + App state wiring

**Files:**
- Modify: `frontend/src/api/index.ts`
- Modify: `frontend/src/App.tsx`

**Interfaces:**
- Consumes: Task 1 query params
- Produces: `listCases(..., { q, page, pageSize, sortBy?, sortOrder?, filterFieldId?, filterValues? })`

- [ ] **Step 1: Extend API client**

```typescript
listCases: (
  requirementId: number,
  params: {
    q?: string
    page?: number
    pageSize?: number
    sortBy?: 'code' | 'updated_at' | 'created_at'
    sortOrder?: 'asc' | 'desc'
    filterFieldId?: number
    filterValues?: string[]
  },
) =>
  http
    .get<PageResult<CaseListItem>>(`/requirements/${requirementId}/cases`, {
      params,
      paramsSerializer: {
        indexes: null, // filterValues=a&filterValues=b for FastAPI list
      },
    })
    .then((r) => r.data),
```

(If axios version differs, use `paramsSerializer: (p) => qs.stringify(p, { arrayFormat: 'repeat' })` or manual URLSearchParams.)

- [ ] **Step 2: App state**

In `App.tsx`:
- Add `sortBy`, `sortOrder`, `filterFieldId`, `filterValues` state.
- Pass into `reloadWorkbench` → `api.listCases`.
- Search `Input` placeholder: `搜索名称 / 所属模块 / 备注`.
- On `q` / sort / filter change: `setPage(1)`.
- Pass sort/filter + setters into `CaseTable` as props:
  - `sortBy`, `sortOrder`, `onSortChange(sortBy, sortOrder | undefined)`
  - `filterFieldId`, `filterValues`, `onFilterChange(fieldId | undefined, values: string[])`

- [ ] **Step 3: Manual smoke**

Start/reuse backend+frontend; type `q` matching a remark; confirm total shrinks.

---

### Task 3: CaseTable header UI + case-centric rows

**Files:**
- Modify: `frontend/src/components/CaseTable.tsx`

**Interfaces:**
- Consumes: props from Task 2; `pageCaseIds` order = API item order

- [ ] **Step 1: Sortable headers for 编号 / 更新时间 / 创建时间**

Use Ant Design `ColumnType.sorter` as controlled UI **or** custom title button that calls `onSortChange`:
- 编号 → `sortBy: 'code'`
- 更新时间 / 创建时间 fields (`key === 'updated_at' | 'created_at'`) → matching `sortBy`
- Cycle: none → asc → desc → none

- [ ] **Step 2: Filter dropdown on single/multi columns**

For each field column where `f.type` is single/multi:
- Header: name + FilterOutlined
- Dropdown: Checkbox.Group of `f.options`, OK / Reset
- OK → `onFilterChange(f.id, checkedValues)` (replaces any previous filter)
- Reset → `onFilterChange(undefined, [])`
- Active filter: highlight icon when `filterFieldId === f.id`

- [ ] **Step 3: Case-centric row build when `sortBy` set**

When `sortBy` is defined and `tree` + `pageCaseIds` available:

```typescript
// Pseudo: walk pageCaseIds in order; for each case locate scene/cp in tree;
// emit scene row if not yet emitted on this page, then cp row, then case row.
```

When `sortBy` is undefined: keep existing tree-order `rows` builder (with page filter).

- [ ] **Step 4: Verify in browser**

- Sort by 更新时间 desc: row order changes.
- Filter priority P0|P1: only those cases + parents.
- Open another field filter: previous filter cleared.
- Clear sort: back to tree order.

---

### Task 4: Docs sync

**Files:**
- Modify: `docs/使用说明.md`, `docs/设计说明.md`, `docs/技术文档.md`, `docs/验收与迭代记录.md`, `docs/需求-v0.8-产品描述.md`（已拍板补一条）, `docs/产品介绍.md`（可选一句）
- Update: `docs/superpowers/specs/2026-09-13-header-sort-filter-design.md` status → 已确认

- [ ] **Step 1: Write user-facing bullets** (search / sort / filter rules)
- [ ] **Step 2: Document new query params in 技术文档**
- [ ] **Step 3: Add acceptance checklist items**

---

## Spec coverage check

| Spec item | Task |
|-----------|------|
| Enhanced `q` | Task 1–2 |
| sortBy/sortOrder | Task 1–3 |
| filter single column OR | Task 1–3 |
| No name-column filter | Task 3 (no UI) |
| Case-centric when sorted | Task 3 |
| Docs | Task 4 |

## Placeholder scan

None intentional; commit steps omitted per user rule (only commit if asked).
