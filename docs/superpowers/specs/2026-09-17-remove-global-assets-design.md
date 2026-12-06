# 全局资产（接口 / 库表）功能下线 · 设计规格

> 日期：2026-09-17 · 状态：已实现（待手测复核）
> 覆盖：移除全局资产维护与用例关联

---

## 1. 背景

「全局资产」原指在左侧维护 **接口（ApiEndpoint）** 与 **库表（DbObject）**，并在用例上建立关联（`CaseApiLink` / `CaseDbLink`）。经确认该能力不再需要，整体下线，简化侧栏与用例操作。

## 2. 已拍板

| # | 结论 |
|---|------|
| 1 | 移除左侧「全局资产」面板（接口 / 库表列表与添加表单） |
| 2 | 移除用例行尾「关联接口/库表」入口及关联抽屉 |
| 3 | 移除相关后端路由、模型、schema 与数据表 |
| 4 | 复制需求 / 项目不再复制资产关联 |
| 5 | 启动时清理遗留资产表；测试引导同样先清理再重建 |

## 3. 移除清单

**前端**
- 组件：`AssetPanel`、`AssetDetailDrawer`、`AssocDrawer`
- `App`：侧栏 `<AssetPanel />` 与 `<AssocDrawer />`、`assocCaseId` 状态
- `CaseTable`：`onOpenAssoc` prop 与「关联接口/库表」菜单项
- `api/index.ts` / `types/index.ts`：`ApiEndpoint`、`DbObject`、`LinkedCase` 及 `/apis`、`/db-objects` 相关方法
- `index.css`：`.asset-panel`、`.asset-panel-list`
- `AuditDrawer`：`api` / `db_object` 类型筛选

**后端**
- 路由：`app/routers/associations.py`（并从 `main.py` 取消挂载）
- 模型：`ApiEndpoint`、`DbObject`、`CaseApiLink`、`CaseDbLink` 及 `Project`/`Case` 上的对应关系
- Schema：`ApiIn`、`DbObjectIn`、`ApiPatch`、`DbObjectPatch`、`UnlinkIn`
- `services/clone.py`：需求/项目复制不再处理 `api_map` / `db_map` 与关联
- `scripts/seed.py`：不再种入示例接口/库表
- 测试：移除 `test_asset_delete_requires_unlink`；`test_duplicate_requirement_copies_tree_and_links` → `test_duplicate_requirement_copies_tree`
- 冒烟脚本：`v02_smoke.py`、`v03_smoke.py` 去掉 `/apis`、`/db-objects` 调用

## 4. 迁移

- 新增 `app/services/schema.py::drop_obsolete_asset_tables(engine)`：按 `case_api_links` → `case_db_links` → `api_endpoints` → `db_objects` 顺序 `DROP TABLE IF EXISTS`（关闭外键校验）。
- `main.py` 启动时先调用该迁移，再 `create_all`。
- `tests/conftest.py` 与 `tests/test_core.py` 在 `drop_all` 前先调用，兼容旧 `test.db` 残留表。

## 5. 非目标

- 不改动用例树、统一字段、分页、筛选、Excel 等既有能力。
- 不对历史审计记录做清理（历史 `api`/`db_object` 记录保留在 `audit_logs`，但不再有筛选入口）。

## 6. 验收

1. 侧栏无「全局资产」面板；用例行尾菜单无「关联接口/库表」。
2. `GET /apis`、`GET /db-objects` 返回 404。
3. 后端 `pytest` 通过（35 passed）；前端 `tsc --noEmit` 无错误。
4. 旧库启动后 `api_endpoints`/`db_objects`/`case_api_links`/`case_db_links` 被清理。
5. 现行文档（需求 / 产品 / 使用 / 设计 / 技术 / 验收 / README）与本规格一致。
