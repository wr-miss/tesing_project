# 筛选反馈 + 可编辑范围 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 查询生效时底栏显示符合条数与常驻「清除筛选」；零命中保留表头；场景/验证点统一字段只读、仅名称可编；用例仍可编；同步全部现行文档。

**Architecture:** 状态仍在 `App`（`q` / filter）；底栏根据查询态渲染文案与清除；`CaseTable` 零命中走 Table emptyText；字段列 `editable` 按 `row.level === 'case'`。

**Tech Stack:** React + Ant Design Table/Button；文档 Markdown。

---

### Task 1: CaseTable 空态 + 只读

**Files:** `frontend/src/components/CaseTable.tsx`

1. 去掉零命中时提前 `return <Empty>`；始终渲染 Table，`locale.emptyText = '没有符合条件的用例'`（仅当树有用例且 rows 空）。
2. 统一字段列：`editable={row.level === 'case'}`；非 case 不 `setEditing`。

### Task 2: App 底栏符合数 + 清除

**Files:** `frontend/src/App.tsx`

1. `queryActive = !!q.trim() || (filterFieldId != null && filterValues.length > 0)`。
2. 底栏：查询生效时「共 {total} 条符合」+ Button「清除筛选」；清除设 `q=''`、`filterFieldId=undefined`、`filterValues=[]`、`page=1`。
3. Search 受控：`value={q}`。

### Task 3: 文档全量同步

更新：`需求-v0.8`、`产品介绍`、`使用说明`、`设计说明`、`技术文档`、`验收与迭代记录`、`README`、本 plan/spec；旧版需求稿不回写。

### Task 4: 验证

`npx tsc --noEmit`；手测筛有/无命中、清除、场景字段只读。
