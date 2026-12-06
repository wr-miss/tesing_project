# v0.2 后端接口变更（给前端）

- 树：`GET /requirements/{id}/tree` ；建场景：`POST /requirements/{id}/scenes`（自动 `code=SC-001`，PATCH 不能改编号）
- 列表：`GET /requirements/{id}/cases?q=&page=1&pageSize=10|20` → `{items,total,page,pageSize}`
- 导出：`{ requirementId, templateId }`（不再用 versionId）
- 全局资产：`GET/POST /apis` 、`GET/POST /db-objects` ；用例仍 `POST /cases/{id}/apis`
- 全局审计：`GET /audits?entityType=&page=&pageSize=` → `{items,total,...}`
- 重名返回 409
- 版本/环境接口本轮不用
