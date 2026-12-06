# 多 Sheet Excel 导入 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 多 sheet 的 xlsx 可勾选导入，每个 sheet 在当前项目新建需求（名=sheet 名，冲突加后缀）；单 sheet 保持写入已选需求。

**Architecture:** 扩展 `excel.parse` 支持按 sheet 解析；项目级 `inspect/preview/commit` 编排建分组+多需求；前端导入弹窗先 inspect 再分支。

**Tech Stack:** FastAPI + openpyxl + SQLAlchemy；React + Ant Design；pytest。

## Global Constraints

- 左侧列表导出本轮不做
- 单 sheet 不按 sheet 名建需求
- 多 sheet 一律新建需求，同名加 `(2)` 后缀
- 导入字段集仍为模板列（至测试结果）
- 不主动 git commit（除非用户要求）

---

### Task 1: Excel 多 sheet 解析

**Files:**
- Modify: `backend/app/services/excel.py`
- Test: `backend/tests/test_core.py`

**Interfaces:**
- Produces: `inspect_xlsx_sheets(db, data) -> list[dict]`；`parse_xlsx_bytes(db, data, sheet_name=None)`；`parse_worksheet(...)` 内部复用

- [ ] **Step 1:** 将现有 `parse_xlsx_bytes` 拆成对单个 worksheet 的解析；`sheet_name` 缺省 = `wb.active`；缺表头时对 inspect 返回 `ok=False` 而非一律 400（`parse` 仍可抛 400）。
- [ ] **Step 2:** 实现 `inspect_xlsx_sheets`：遍历 `wb.worksheets`，尝试解析表头/行数。
- [ ] **Step 3:** 测试：双 sheet 文件 inspect 返回 2 项；坏 sheet `ok=False`。

### Task 2: 项目级多 sheet 导入服务 + API

**Files:**
- Modify: `backend/app/services/import_cases.py`
- Modify: `backend/app/routers/imports.py`
- Test: `backend/tests/test_core.py`

**Interfaces:**
- Produces: `unique_requirement_name(db, project_id, base)`；`inspect_project_import`；`analyze_project_multi_import`；`commit_project_multi_import`
- Routes: `POST /projects/{id}/imports/inspect|preview|commit`

- [ ] **Step 1:** 后缀算法 + preview/commit（建组、建需求、复用 `analyze_import`/`commit_import` 逻辑对空需求写入）。
- [ ] **Step 2:** 挂路由（Form: sheetNames JSON、groupId、newGroupName）。
- [ ] **Step 3:** 测试双 sheet 成功、同名后缀、跳过坏表、单 sheet 旧 API 回归。

### Task 3: 前端导入向导

**Files:**
- Modify: `frontend/src/api/index.ts`、`types/index.ts`
- Modify: `frontend/src/components/ImportPreviewModal.tsx`
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1:** API + 类型。
- [ ] **Step 2:** 弹窗接收 `projectId` + 可选 `requirementId`；inspect 后分支；多 sheet 勾选+分组+汇总预览+commit。
- [ ] **Step 3:** 全部用例入口改为直接打开导入弹窗（单 sheet 时弹内选需求）；具体需求入口带 `requirementId`。

### Task 4: 文档同步

**Files:** `docs/使用说明.md`、`docs/技术文档.md`、`docs/验收与迭代记录.md`、`docs/设计说明.md`、spec 状态改为已确认

- [ ] **Step 1:** 按 docs-sync 清单更新多 sheet 导入说明与验收项。
