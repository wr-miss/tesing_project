# 测试用例管理平台

当前版本：**v0.9.0**（含登录与项目权限）

在项目根目录操作即可，不依赖固定盘符。下面按 **Windows** 与 **macOS** 分开写前后端的安装和启动，任意一台电脑按对应小节做完即可打开页面。

## 目录

| 路径 | 说明 |
|------|------|
| `backend/` | 后端（FastAPI + SQLite，端口 8000） |
| `frontend/` | 前端（React + Vite + Ant Design，开发端口 5174） |
| `start-dev.ps1` | Windows 一键启动（需先完成下方「首次安装」） |
| `docs/产品介绍.md` | 产品定位与路线图 |
| `docs/需求-v0.8-产品描述.md` | 最新已确认需求 |
| `docs/使用说明.md` | 测试同学操作手册 |
| `docs/技术文档.md` | 接口与页面结构 |
| `docs/设计说明.md` | 信息架构与交互约定 |
| `docs/验收与迭代记录.md` | 验收结论与迭代记录 |

> 变更：**全局资产（接口 / 库表）能力已下线**（2026-09-17）——侧栏不再有资产面板，用例不再关联接口/库表；遗留数据表启动时自动清理。

## 数据域（v0.8）

项目 → 需求 →（场景 → 验证点 → 用例）；侧栏**全部用例（N）** + **需求分组/未分组**；**全平台全局固定 14 列**；**用例可填统一字段**，场景/验证点仅名称可编；壳层固定视口；多选左冻、操作右冻；表头设置在操作列旁；回收站在左侧栏底部（**回收站同名不挡新建**）；编辑记录可按范围清空；编号 `SC-`/`TC-`；新建/复制场景置顶；**按场景分页**（默认 10；底栏本页场景/用例 + 共场景/共用例）；顶栏搜索 + 表头排序/筛选；名称列 **「场景 → 验证点 → 用例」**；文本列保留换行；**Excel**：可写字段模板、列名别名、多 sheet 按表名建需求、导出含节点时间；删场景后重排。

## 环境要求

| 组件 | 版本要求 | 用途 |
|------|----------|------|
| Python | 3.10 及以上 | 后端 |
| Node.js | **`^20.19.0 \|\| >=22.12.0`** | 前端（`vite@8` / `rolldown` 的 `engines`） |

Node 16 / 18 启动前端会失败：`SyntaxError: The requested module 'node:util' does not provide an export named 'styleText'`（`util.styleText` 从 Node 20.12 起才有）。Node 21 也不在上述范围内。

安装运行环境：

| | Windows | macOS |
|--|---------|--------|
| Python | [python.org](https://www.python.org/downloads/) 安装 3.10+，勾选 **Add python.exe to PATH**。装完重开终端，执行 `python --version`。若提示找不到命令，改用 `py -3`。 | 终端执行 `python3 --version`。没有则安装 [python.org](https://www.python.org/downloads/) 的 macOS 安装包，或 `brew install python@3.12`。下文命令里的 `python3` 换成你本机可用的 `python` 亦可。 |
| Node.js | `winget install OpenJS.NodeJS.LTS`，或从 [nodejs.org](https://nodejs.org/) 安装 22 LTS。装完**重开终端**，执行 `node --version`。 | 从 [nodejs.org](https://nodejs.org/) 安装 22 LTS，或 `brew install node@22`。装完新开终端，执行 `node --version`。 |

日常使用开两个终端：一个跑后端，一个跑前端，窗口保持打开。先起后端，再起前端。库是本地 SQLite（`backend/data/app.db`），不用 Docker。

从 v0.7 升级到本版：删除 `backend/data/app.db` 后按「首次安装」重新 seed。已是 v0.8 的库直接启动即可。

---

## Windows

路径用反斜杠 `\`。命令在 **PowerShell** 或 **cmd** 里执行。把下面的 `cd` 换成你克隆下来的项目根目录。

### 后端 · 首次安装

```powershell
cd 项目根目录\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\seed.py
```

`python` 不可用时，把上面三处 `python` 换成 `py -3`（创建虚拟环境那一行是 `py -3 -m venv .venv`）。

### 后端 · 启动

```powershell
cd 项目根目录\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

用 `python -m uvicorn`，不要直接跑 `.venv\Scripts\uvicorn.exe`：两者等价，模块形式在交互式终端和脚本里都稳定。

看到 `Uvicorn running on http://127.0.0.1:8000` 后保持这个窗口。健康检查：http://127.0.0.1:8000/health ；接口文档：http://127.0.0.1:8000/docs 。

### 前端 · 首次安装

另开一个终端：

```powershell
cd 项目根目录\frontend
npm install
```

### 前端 · 启动

```powershell
cd 项目根目录\frontend
npm run dev
```

终端会打印 `Local:` 地址，默认 http://127.0.0.1:5174/ 。浏览器打开该地址即可使用（勿用 Cursor 内置浏览器占用的 `localhost:5173`）。

### 一键启动（可选）

首次安装（后端虚拟环境、`pip install`、前端 `npm install`）完成之后，可在项目根目录用脚本同时拉起前后端。缺 `backend/data/app.db` 时脚本会自动 seed。

```powershell
cd 项目根目录
powershell -ExecutionPolicy Bypass -File .\start-dev.ps1
```

只在本机访问可加 `-Bind 127.0.0.1`。默认绑定 `0.0.0.0`，局域网其它机器也能打开（接口需登录；生产环境请配置 `backend/.env`，见 `backend/.env.example`）。

---

## macOS

路径用正斜杠 `/`。在 **zsh**（系统自带终端）里执行。不要粘贴 Windows 的 `.\.venv\Scripts\python.exe`：zsh 会把 `\` 当成转义，命令会被拼成找不到的文件名。

### 后端 · 首次安装

```bash
cd 项目根目录/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed.py
```

虚拟环境创建在 `backend/.venv`。`source .venv/bin/activate` 之后，这个终端里的 `python` / `pip` 就是该环境。

### 后端 · 启动

同一终端若已 `activate`，直接：

```bash
cd 项目根目录/backend
source .venv/bin/activate
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

也可以不激活，直接用环境里的解释器：

```bash
cd 项目根目录/backend
.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

看到 `Uvicorn running on http://127.0.0.1:8000` 后保持这个窗口。健康检查：http://127.0.0.1:8000/health ；接口文档：http://127.0.0.1:8000/docs 。

### 前端 · 首次安装

另开一个终端（前端不使用 Python 虚拟环境）：

```bash
cd 项目根目录/frontend
npm install
```

### 前端 · 启动

```bash
cd 项目根目录/frontend
npm run dev
```

终端会打印 `Local:` 地址，默认 http://127.0.0.1:5174/ 。浏览器打开该地址即可使用（勿用 Cursor 内置浏览器占用的 `localhost:5173`）。

macOS 没有 `start-dev.ps1` 的对应脚本，按上面两个终端分别启动即可。

---

## 启动之后

| 用途 | 地址 |
|------|------|
| 打开产品 | 前端终端里的 Local 地址（默认 http://127.0.0.1:5174/ ） |
| 接口文档 | http://127.0.0.1:8000/docs |
| 健康检查 | http://127.0.0.1:8000/health |

前端把 `/api` 代理到本机 8000，所以页面和接口都在同一台电脑上时不用改配置。停服务：在对应终端按 `Ctrl+C`。

下次使用不必重装依赖：Windows 再跑「后端 · 启动」和「前端 · 启动」（或一键脚本）；macOS 同样只跑两段启动命令。只有删过 `.venv` 或 `frontend/node_modules` 时才需要重做首次安装。
