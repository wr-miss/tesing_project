# 前端 v0.7 变更说明

本目录为用例管理平台前端 v0.7 补丁草稿（在 BOX 上编辑，不提交云端仓库）。

## 环境要求

- **Node.js `^20.19.0 || >=22.12.0`**（由 `vite@8` / `rolldown` 的 `engines` 决定，已写入 `package.json`）。

  用 Node 16 / 18 启动会直接报错：

  ```
  SyntaxError: The requested module 'node:util' does not provide an export named 'styleText'
  ```

  原因：`util.styleText` 是 Node **20.12** 才引入的 API，旧版本上该导出为 `undefined`，rolldown 一 import 就崩。

- 先确认版本：`node -v`。若为旧版，安装 Node 22 LTS：

  ```powershell
  winget install OpenJS.NodeJS.LTS
  ```

  （安装后需**重开终端**让 PATH 生效。）

## 启动

```powershell
cd D:\test_projects-main\frontend
npm install
npm run dev
```

默认 `5173`，被占用自动顺延，以终端 Local 地址为准；`/api` 代理到 `http://127.0.0.1:8000`（见 `vite.config.ts`）。

也可在项目根目录用 `start-dev.ps1` 一键起前后端（该脚本会先校验 Node 版本）。

## 目标

- 侧栏项目/需求操作聚合到三点菜单；去掉顶栏分散的「项目」「需求」新建按钮。
- 新建项目：项目下拉底部加号；新建需求：需求列表底部虚线加号。
- 支持复制需求、复制项目（含树与接口/库表关联；编号由服务端重排）。
- 用例表在操作列前固定只读「创建时间」「更新时间」。
- 回收站类型筛选增加「需求」。

## 涉及文件

| 文件 | 说明 |
|------|------|
| `types-index.ts` | `CaseItem` / `CaseListItem` 增加 `createdAt`、`updatedAt` |
| `api-index.ts` | 新增 `duplicateRequirement`、`duplicateProject` |
| `App.tsx` | 项目 Select 底部「新建项目」；旁侧三点：重命名/复制/删除 |
| `SideNav.tsx` | 去掉顶栏项目/需求按钮；需求行三点；底栏新建需求 |
| `CaseTable.tsx` | 操作列前固定创建时间、更新时间 |
| `RecycleDrawer.tsx` | TYPES 增加 `requirement` / 需求 |
| `tech-sec5-v07.md` | 技术文档第 5 节前端片段 |

## 项目入口（App）

1. 保留顶部 Select 切换项目。
2. 使用 `dropdownRender` 在下拉底部追加「新建项目」（Plus），确认后创建并选中新项目。
3. Select 旁 MoreOutlined 下拉：重命名、复制项目、删除到回收站。
4. 复制项目成功后刷新列表并选中新项目 id。

## 需求列表（SideNav）

1. 已移除顶部 Space 中的「项目」「项目操作」「需求」按钮。
2. 每条需求右侧三点（点击 stopPropagation）：
   - 重命名
   - 复制需求（`api.duplicateRequirement`，成功后选中新需求）
   - 删除到回收站
3. 已去掉行旁 EditOutlined / DeleteOutlined 图标。
4. 有 projectId 时，列表底部始终显示虚线块按钮「新建需求」（空列表时 Empty 在上方，加号仍可见）。
5. 无 projectId 时 Empty：「请先选择或新建项目」。

## 用例表时间列

- 从树节点拷贝 `createdAt` / `updatedAt` 到行数据。
- 在自定义字段列之后、「操作」之前插入两列（宽约 150）：
  - 创建时间
  - 更新时间
- 仅 `level === 'case'` 渲染；格式为本地可读 `YYYY-MM-DD HH:mm`（对 ISO 字符串做 `T` 替换与截取）。
- 不进入 FieldManager / 自定义标头。

## 新增 API 封装

```text
duplicateRequirement: (id) => POST /requirements/{id}/duplicate
duplicateProject: (id) => POST /projects/{id}/duplicate
```

## 联调要点

1. 侧栏无独立顶栏「项目」「需求」新建按钮。
2. 项目下拉底部可新建；当前项目三点可复制。
3. 需求行三点可重命名/复制/删除；列表底可新建需求。
4. 复制需求名称含「副本」；树与关联一并复制，编号连续。
5. 用例操作列前可见只读创建/更新时间。
6. 回收站可按「需求」筛选。

## 版本

前端 v0.7 · 2026-09-12
