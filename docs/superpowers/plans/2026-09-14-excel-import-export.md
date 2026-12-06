# Excel 模板导入导出 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 需求内下载模板、预览确认增量导入、导出格式与模板一致（无合并单元格）。

**Architecture:** `excel.py` 统一列定义与 xlsx 读写；`imports` 路由 preview/commit/template；前端下拉 + ImportPreviewModal；导出改走同一列布局。

**Tech Stack:** FastAPI + openpyxl；React Ant Design Modal/Upload/Table。

---

### Task 1: 后端列格式 + 模板 + 导出

**Files:** `backend/app/services/excel.py`, `exports.py`

- 列：测试场景、验证点、用例名称 + 13 字段名；去掉 scene_code/case_code。
- `build_template_sheet()` 示例行；`to_xlsx` 复用。
- `GET` template 或 `POST /imports/template?requirementId=`。

### Task 2: 导入 preview + commit

**Files:** `backend/app/services/import_cases.py`, `backend/app/routers/imports.py`, tests

- 解析、向下填充、按名合并、冲突列表。
- preview / commit API；覆盖写 NodeFieldValue；renumber。

### Task 3: 前端

**Files:** `App.tsx`, `ImportPreviewModal.tsx`, `api/index.ts`

- 「导入/导出」下拉；模板下载；导入上传预览；导出预览保留。

### Task 4: 文档全量同步

需求/产品/使用/设计/技术/验收/README + 本 spec。
