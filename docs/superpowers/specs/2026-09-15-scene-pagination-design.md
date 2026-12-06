# 按场景分页 · 设计规格

> 日期：2026-09-15 · 状态：已确认并已实现（待验收）  
> 相对：原「按用例分页」

## 已拍板

| # | 结论 |
|---|------|
| 1 | 分页单位 = **场景**；默认 `pageSize=10` |
| 2 | 底栏：本页场景数 · 本页用例数；共 X 个场景 · 共 Y 条用例 |
| 3 | 筛/搜/排仍按场景分页：先命中用例 → 父场景去重保序 → 再切片 |

## 行为

- 无查询：场景树序分页；页内含该批场景下全部验证点/用例（含空场景）。
- 有筛/搜：仅含命中用例所属场景；页内只展示命中用例 + 父级。
- 有排序：按用例排序结果中场景首次出现序，再按场景分页。
- 查询态：`共 {totalScenes} 个场景符合 · {totalCases} 条用例符合` + 清除筛选。

## API

`GET /requirements/{id}/cases` 与 `GET /projects/{id}/cases`：

- `page` / `pageSize`：按**场景**切片。
- 返回增加：`totalScenes`、`totalCases`、`pageSceneCount`、`pageCaseCount`、`pageSceneIds`（可选）；保留 `items`（本页用例）与兼容字段 `total`（= `totalScenes`，供分页器）。
- `pageCaseIds`：本页应展示的用例 id（筛排后）。

## 非目标

- 不改编号规则、不改展开深度。
