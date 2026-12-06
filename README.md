# 测试用例管理平台

根目录：`D:\test_projects-main`  
当前版本：**v0.8.0**（已实现，待验收）

## 目录

| 路径 | 说明 |
|------|------|
| `backend/` | 后端（FastAPI + SQLite，端口 8000） |
| `frontend/` | 前端（React + Vite + Ant Design） |
| `start-dev.ps1` | **一键启动脚本**：起前后端、自动 seed、就绪后打印地址 |
| `docs/产品介绍.md` | 产品定位与路线图 |
| `docs/需求-v0.8-产品描述.md` | 最新已确认需求 |
| `docs/使用说明.md` | 测试同学操作手册 |
| `docs/技术文档.md` | 启动、接口与页面结构 |
| `docs/设计说明.md` | 信息架构与交互约定 |
| `docs/验收与迭代记录.md` | 验收结论与迭代记录 |

> 变更：**全局资产（接口 / 库表）能力已下线**（2026-09-17）——侧栏不再有资产面板，用例不再关联接口/库表；遗留数据表启动时自动清理。

## 数据域（v0.8）

项目 → 需求 →（场景 → 验证点 → 用例）；侧栏**全部用例（N）** + **需求分组/未分组**；**全平台全局固定 14 列**；**用例可填统一字段**，场景/验证点仅名称可编；壳层固定视口；多选左冻、操作右冻；表头设置在操作列旁；回收站在左侧栏底部（**回收站同名不挡新建**）；编辑记录可按范围清空；编号 `SC-`/`TC-`；新建/复制场景置顶；**按场景分页**（默认 10；底栏本页场景/用例 + 共场景/共用例）；顶栏搜索 + 表头排序/筛选；名称列 **「场景 → 验证点 → 用例」**；文本列保留换行；**Excel**：可写字段模板、列名别名、多 sheet 按表名建需求、导出含节点时间；删场景后重排。

## 环境要求

| 组件 | 版本要求 | 说明 |
|------|----------|------|
| Python | 3.10 及以上（实测 3.13.14） | 后端 |
| Node.js | **`^20.19.0 \|\| >=22.12.0`** | 前端；由 `vite@8` / `rolldown` 的 `engines` 决定 |

> ⚠️ 用 Node 16 / 18 启动前端会失败：`SyntaxError: The requested module 'node:util' does not provide an export named 'styleText'`。
> `util.styleText` 是 Node **20.12** 引入的 API，旧版本上不存在。
> 升级方式：`winget install OpenJS.NodeJS.LTS`，装完**重开终端**让 PATH 生效。

## 快速启动

**一键启动（推荐）**：

```powershell
cd D:\test_projects-main
powershell -ExecutionPolicy Bypass -File .\start-dev.ps1
```

脚本会自行检查虚拟环境与 `node_modules`、在缺库时执行 seed，然后拉起前后端并打印访问地址。

**手动启动**：

```bash
# 后端（首次需装依赖 + seed；若从 v0.7 升级，请删除 backend/data/app.db 后重启）
cd D:\test_projects-main\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\seed.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 前端
cd D:\test_projects-main\frontend
npm install
npm run dev
```

> 后端统一用 `python -m uvicorn` 而非 `.venv\Scripts\uvicorn.exe`：两者等价，但模块形式在交互式终端与非交互式（脚本 / CI）环境下都稳定。
> 首次全新部署需先建虚拟环境：在 `backend/` 下执行 `python -m venv .venv`（详见 `backend/README.md`）。

前端默认 `5173`，占用则顺延；以终端 Local 为准。  
接口文档：http://127.0.0.1:8000/docs  
健康检查：http://127.0.0.1:8000/health
