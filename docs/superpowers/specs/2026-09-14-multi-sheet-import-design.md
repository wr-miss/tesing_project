# 多 Sheet Excel 导入 · 设计规格

> 日期：2026-09-14 · 状态：已确认并已实现（待手测）  
> 范围：**仅多 sheet 导入**；左侧列表/分组勾选导出 **本轮不做**（已明确推迟）。

---

## 1. 目标

用户上传的 `.xlsx` 若含多个工作表，可勾选要导入的 sheet；每个 sheet 在当前项目下新建一个需求（需求名 = sheet 名），并写入该 sheet 内用例树。单 sheet 文件保持现有「写入已选/已建目标需求」流程。

---

## 2. 已拍板

| # | 议题 | 结论 |
|---|------|------|
| 1 | 多 sheet 落点 | 提醒存在多个 sheet → **勾选要导入的 sheet** → **选已有分组 / 新建分组 / 未分组** |
| 2 | 需求名 | = sheet 名；与**未删除**同名冲突则 **一律新建** 并加后缀（如「登录 (2)」），不往已有同名需求增量；回收站同名不挡 |
| 3 | 单 sheet | **维持现状**：选/建目标需求后导入（不按 sheet 名建需求） |
| 4 | 实现路径 | **方案 1**：先上传探测 sheet，再按数量分支 |
| 5 | 左侧导出 | **本轮不做** |

---

## 3. 交互流程

**入口**：顶栏「导入 / 导出 → 导入用例」（具体需求 / 全部用例均可）。

1. 用户选文件上传，后端/前端先 **inspect** sheet 列表。  
2. **仅 1 个 sheet**  
   - 具体需求内：直接进入现有预览（写入当前需求）。  
   - 全部用例：仍先选/建目标需求，再预览（现状）。  
3. **≥ 2 个 sheet**  
   - 提示：「文件包含 N 个工作表」。  
   - 列出全部 sheet 名，**默认全选**，可勾选（至少 1 个）。  
   - 选择落点：已有分组 / 新建分组 / **未分组**（当前项目）。  
   - 进入汇总预览：按 sheet 展示将创建的需求最终名（含后缀）、行级 create/error 汇总。  
   - 确认后一次 commit 写入。  
4. 空表或无有效表头的 sheet：预览标错误；用户可取消勾选；commit 时跳过错误 sheet，其余照常导入。

行级解析、字段映射、层级留空延续等规则 **复用** 现有单需求导入（模板字段集、忽略多余列等）。

---

## 4. API

均挂在**项目**维度（多 sheet 才用）；单需求导入仍用现有：

- `GET /requirements/{id}/imports/template`
- `POST /requirements/{id}/imports/preview`
- `POST /requirements/{id}/imports/commit`

### 4.1 `POST /projects/{id}/imports/inspect`

- Body：multipart `file`  
- 返回：`{ sheets: [{ name: string, ok: boolean, error?: string, dataRowCount?: number }] }`  
- `ok=false`：无表头或缺必要列等，仍出现在列表中供用户看到原因。

### 4.2 `POST /projects/{id}/imports/preview`

- Body：multipart `file` +  
  - `sheetNames`: JSON 字符串数组（勾选的 sheet）  
  - `groupId`: 可选；省略或空表示未分组  
  - `newGroupName`: 可选；与 `groupId` 互斥，预览阶段可只校验重名、不落库  
- 返回：  
  - `sheets`: `[{ sheetName, requirementName, summary, rows }]`  
    - `requirementName`：去重后的最终需求名预览  
    - `summary` / `rows`：与现单需求 preview 同形（create / error 等；新建需求下通常无 conflict）  
  - 顶层 `summary`：各 sheet 汇总计数  

### 4.3 `POST /projects/{id}/imports/commit`

- Body：同 preview 的文件与 `sheetNames` / `groupId` / `newGroupName`  
- 可选：`overwriteMode` / `overwriteCaseIds`（兼容现有；新建空需求时基本无覆盖）  
- 行为：  
  1. 若 `newGroupName`：创建分组（项目内分组名唯一，冲突 → 400）。  
  2. 确定 `group_id`（未分组则为 `null`）。  
  3. 按勾选顺序逐 sheet：解析 → 生成不冲突需求名 → 创建需求（挂到该分组）→ 写入场景/验证点/用例 → `renumber_requirement`。  
  4. 某 sheet 整表不可解析：跳过并记入结果；不中断其他 sheet。  
- 返回：`{ groupId, createdRequirements: [{ sheetName, requirementId, requirementName, ...counts }], skipped: [...] }`

### 4.4 同名后缀算法

在**当前项目未删除需求**名称集合上：若 `name` 空闲则用 `name`；否则依次试 `name (2)`、`name (3)`… 直至空闲。预览与 commit 使用同一规则；commit 时再次计算以防并发占用。

---

## 5. 前端要点

- `ImportPreviewModal`（或并列向导）：上传后先 `inspect`；单 sheet 走原路径；多 sheet 进入勾选 + 分组选择再 `preview` / `commit`。  
- 分组选择控件复用 `ImportTargetModal` 中分组相关能力（已有分组 / 新建 / 未分组），**不**再要求选具体需求。  
- 多 sheet 预览 UI：按 sheet 折叠或 Tab 展示行表 + 汇总；确认文案标明将新建 N 个需求。  
- 成功后刷新侧栏 nav；可选跳转到第一个新建需求。

---

## 6. 非目标（本轮）

- 左侧列表三点导出、批量勾选分组/需求导出。  
- 多需求导出为多 sheet、或与多 sheet 导入的往返对称。  
- 按 sheet 名合并进已有同名需求。  
- 修改导入字段集为「可写统一字段 + 列名别名」（见 enhancements 修订）。

---

## 7. 验收要点

1. 单 sheet 文件：行为与改前一致（写入选定需求）。  
2. 多 sheet：提示 N 个表；可取消部分勾选；须选分组或未分组或新建分组。  
3. 每个勾选且可解析的 sheet 对应一个**新**需求；同名加 `(2)` 等后缀。  
4. 需求挂在所选分组（或未分组）；用例树与字段规则与单需求导入一致。  
5. 坏 sheet 可跳过；好 sheet 仍成功。  
6. 文档（使用说明 / 技术文档 / 验收记录）同步更新。

---

## 8. 测试建议

- 双 sheet 均合法 → 2 个新需求。  
- sheet 名与项目已有需求同名 → 后缀。  
- 三 sheet 取消勾选一个 → 只建 2 个。  
- 一合法一缺表头 → 跳过坏表，好表写入。  
- 新建分组名冲突 → commit 400。  
- 单 sheet 回归：仍进 `/requirements/{id}/imports/*`。
