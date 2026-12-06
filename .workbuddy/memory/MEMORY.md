# 项目长期记忆（测试用例管理平台）

## 技术栈与启动
- 前端：React 19 + antd 6.6 + Vite 8（rolldown）。后端：FastAPI + SQLAlchemy 2.x + SQLite。
- 后端：`cd backend && ./.venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- 前端：`cd frontend && node node_modules/vite/bin/vite.js --host 0.0.0.0 --port 5173`
- 也可用项目自带 `start-dev.ps1`（含 Node 版本闸门与就绪轮询），比会话内长驻进程可靠。
- Vite 代理 `/api` → `127.0.0.1:8000`；**后端本体路由没有 `/api` 前缀**（直连要用 `/projects`）。
- `uvicorn --reload` 对**新增模块**不一定会重载（曾导致新路由 404）→ 改完新增文件就重启，别用 --reload。

## 字段模型
- `backend/app/services/columns.py` 的 `FIXED_FIELD_SPECS` 是唯一真源，启动时自动补齐，当前 **14 列**。
- `ensure_global_columns` 插入新字段时会把 `sort >= 锚点` 的字段整体 +1 腾位 —— 因为 `sort` 是用户在「表头设置」里可自定义的顺序，不能整体覆写。
- 单/多选字段：`priority` / `platforms` / `versions` / `result` / `module` / `updater` / `creator`。

## 用例/场景编号 `code` = **永久编号**（已改造完成，别再按旧理解写代码）
- **旧语义（已废弃）**：`code` 曾是「位置」，`renumber_*` 会在新建/删除/拖拽/导入/恢复后把整棵树的编号重写为 `TC-001…`。该行为是引用漂移的根因，**已彻底移除**。
- **现语义（v0.9）**：`code` 是**身份**，只增、不复用、不重排；`sort` 才是位置。
  - 作用域 = **项目**（用户选 A）：`TC-0001…` 项目内唯一，跨需求不撞号。
  - 分配器：`projects.case_seq` / `scene_seq` **只增计数器**（`unique.py::_take_seq`）。
    ⚠️ **绝不能从存活行取 max** —— 删掉号最大的那条后下一个会复用该号 = 张冠李戴，比"编号会变"更严重。
  - 数据库级保证：`uq_case_code_scope` / `uq_scene_code_scope` 唯一索引；配 `before_flush` 监听器回填 `project_id`（NULL 会让唯一约束在 SQLite 里**静默失效**）。
  - 跳号（如 TC-0292 空号）是稳定性的**价格**，不是缺陷。
- 复制/导入会拿**新号**（两行共用一个号比"编号变了"更糟）；回收站恢复保留**原号**。
- `POST /requirements/{id}/cases/renumber` 已降级为「只归一化 sort」，返回 `{codesChanged: false}`。

## ⚠️ 孤儿行（SQLite 复用 rowid 的静默数据损坏）——已修
- SQLAlchemy 对 `node_field_values` / `attachments` **没有 cascade**（有意解耦）。硬删用例后残留的孤儿行，会被 SQLite 复用 rowid 的新实体撞上 → `UNIQUE constraint failed` 500，或**静默读到错值**。
- 修法：`recycle.py::purge_*` 用 `_drop_node_data` 显式清；`services/schema.py::sweep_orphan_node_rows` 在启动时兜底全表扫。
- **教训**：这个 bug 是 `verify_codes.py` 的「复制用例」断言逼出来的，用户没报过。**硬删除路径必须显式清子表**。

## 执行层（v0.9 已实现：批次 / 台账）
- `TestRun`（批次）+ 扩展的 `ExecutionResult`（台账行）；路由 `routers/runs.py`。
- **快照解耦**：建批次时对每条用例存 `snapshot`(code/name/revision/fields) + `case_revision`。之后用例被改**不影响已记录的结论**，只在台账标 `stale` 并给 `changedFields`；`/runs/{id}/diff/{case_id}` 并排给「当时 vs 现在」。
- **结构 > 纪律**：台账端点 `RunItemIn` **只有 result/remark/executor，没有正文参数** → 执行页面上「改用例正文」在结构上不可能。
- 结论允许修正（点错要能改），但每次都写 AuditLog。`result` 合法值：`通过/失败/阻塞/跳过/未测`。
- **轮次**：同「需求×版本×环境」下 `round` 递增；换环境自成一条序列（重测 vs 换个环境，是两件事）。
- **通过率只对「已测」求比**（0–100，一位小数）。把未测算进分母会让进度看起来像质量崩了。
- 批次**不进回收站**（它是「一次执行活动」，删错重开一轮即可）—— 不制造第二个垃圾桶。
- 环境是**软删除**（配置可改、历史台账必须活）；版本/环境「给名字即现场建档」。
- 前端一级切换「用例库 / 执行」，见 `components/ExecutionView.tsx`。

## ⚠️ 写含中文的源文件：双重编码事故（UTF-8→被当 GBK 解）
- 事故表现：中文被写成 `鍚屼竴闇€姹…` 这种怪字。**文件仍是合法 UTF-8，读起来不报错**，只有用户看到天书 —— 编译器/lint 都抓不到。
- 曾是「静默」的：`cases.py` 里 8 处（场景/验证点/用例重名提示、跨需求拖拽提示）长期是乱码，无人发现。
- 工具：`.workbuddy/tools/scan_moji.py`（扫描+还原，含 `€`=0x80 的混合字节还原）、`fix_moji.py`（**字节进出**，避免 `read_text/write_text` 顺手改写 CRLF/把整文件变成假差异）。
- **判可读性不能用「是否 CJK」**：乱码字本身也在 `4E00–9FFF`。要拿已知乱码字做黑名单，或直接精确比对期望文案。
- 教训：改完中文源文件要**按字节 diff** 确认只动了预期的那几行（本项目统一 **LF**，`write_text` 会写成 CRLF）。

## ⚠️ 选项池（options）的铁律
- 写选项池**只能并集，不能覆盖**。`routers/columns.py::_clear_removed_options` 会把「被删选项」上的单元格值一起清空 —— 少传一个旧选项 = 误删用户数据。
- `node_field_values` 在值被清空时**保留一行 value=NULL**，这是正常状态，不是垃圾数据。

## 附件（备注 / 测试数据）
- 文件落 `backend/data/uploads/`（随机 uuid 名），库里 `attachments` 只存元数据；取删都只取 `basename`。
- `GET /attachments/{id}/file` **绝不能传 `filename=`** —— 会带上 `Content-Disposition: attachment`，`<img>` 直接变下载。
- 连接层开了 `PRAGMA foreign_keys=ON`：清理陈旧字段前必须先删其 `Attachment` 元数据。

## Excel 导入
- `backend/app/services/excel.py` 的 `HEADER_ALIASES`：`测试标题 / 测试名称 / 已测试名称 / 测试用例 / 用例标题` 都归一到用例名列。

## 前端易错点
- **antd 6 的 DOM 与 5.x 不同**：Select 搜索框是 `.ant-select-input`；`.ant-select-selector`、`.ant-select-selection-search-input` **已不存在**。写探针/选择器注意。
- 表格加隔行底色要用 `nth-child(even of .ant-table-row)` —— antd 有滚动时会插一行隐藏的测量行，裸用 nth-child 会把奇偶整体翻转。
- 性能：**别让滚动触发 setState**（曾 0.4fps）。scroll 进度用 `requestAnimationFrame` 直接写 DOM；列表用 `useCallback`/`useMemo` 稳定引用，否则 `React.memo` 全失效。
- antd 6 里 `dropdownRender` 已废弃，用 `popupRender`。
- 单元格编辑相关的两个坑：`Select` 的 `autoFocus` **只聚焦不展开**下拉；受控 `open` + `onBlur` 会把编辑器卡在「打不开的下拉」上（要用 `onDropdownVisibleChange` 判断）。
- **列宽预算**：给每列都写死 `width` 而超宽时，antd 会把**没写 width 的列压到几十像素**（正是最该看清的「用例名/备注」）。实测执行台账面板仅 ~780px，7 列死宽 720px 就把正文挤没了。做法：**把次要信息降级成单元格里的第二行**（场景/验证点并入「用例」、执行时间并入「执行人」），只留 5 列；再给 `scroll={{ x }}` 兜底。验证列宽要量 `getBoundingClientRect().width`，别凭截图感觉。

## 工具与产物
- 浏览器探针：`.workbuddy/tools/browser-probe.mjs`（Edge + CDP，无依赖），技能 `edge-cdp-ui-probe` 有铁律清单。
- 探针产物统一放 `.workbuddy/probe-results/`，仓库根目录保持干净。
- 验证脚本（都是**否定性**断言，且**不碰真实数据**，自建探针用例后按 id 差集清理）：
  - `.workbuddy/tools/verify_codes.py` —— 编号不漂移/不复用/不撞号/跨需求仍为项目流水号 + 孤儿清理（21/21）。
  - `.workbuddy/tools/verify_runs.py` —— 执行层：批次/台账/快照解耦/收尾重开/不进回收站（56/56）。
- `verify_codes`/`verify_runs` 都必须**连真实后端跑**（用 venv python，路径要给 `D:/…` 盘符形式，`/d/…` 会被解释成 `D:\d\…`）。
- 中文源文件体检：`.workbuddy/tools/scan_moji.py`（只读扫描）、`fix_moji.py`（`--apply` 才写盘）。
  - 已沉淀为**用户级技能** `mojibake-source-fix`（`~/.workbuddy/skills/`），含脚本 + 自测铁律；跨项目可复用。
  - 自测**别用人造样本**：`errors='replace'` 会产生 `�`(U+FFFD) 使数据不可逆，工具拒绝还原是正确行为；且 GBK 不覆盖所有 UTF-8 字节序列。要拿**修复前备份的真实事故数据**回归（实测 8/8 检出还原，与人工修复逐行零差异）。
  - 扫脚本自身目录会把 `MOJI_CHARS` 黑名单定义行报成嫌疑（自指误报），忽略即可。
- 备份统一放 `.workbuddy/backups/`（不要往 `app/` 里丢 `.bak`）。
- 本轮探针产物归档在 `.workbuddy/probe-results/exec-view/`（截图/报告/探针 js）；`tools/` 只留**可复用脚本**。

## 产品路线图状态（P0 已落地，P1/P2 待做）
- 当前后端版本 **v0.9.0**。`models.py` 里预留的 `Version` / `Environment` / `ExecutionResult` 三张表**已接上界面**（「接骨架」已完成）。
- **已完成（P0 + 执行层）**：
  1. 永久编号（项目作用域计数器 + 唯一索引 + 迁移/审计，见上文）。
  2. 批次（`TestRun`）+ 台账 + 快照解耦 + 差异对比。
  3. 环境管理（软删除、类型、baseUrl）+ 版本（给名即建）。
  4. 前端一级切换「用例库 / 执行」：批次列表（需求/环境/状态筛选）、台账（内联填结论+备注、stale 标记、变更抽屉）、执行概览（版本×环境汇总）、环境管理弹窗、新建批次弹窗。
  5. 修掉孤儿 `node_field_values` 导致的「复制用例 500」（启动兜底全表扫）。
  6. 修掉 `cases.py` 8 处中文乱码提示。
- **未做（方案文档 `docs/解决方案-测试执行闭环.md` 的 P1/P2）**：
  - P1：缺陷（`Defect`）实体与「问题归集」；截图挂到**执行结果**上（当前附件只挂 scene|checkpoint|case）。
  - P2：环境**配置中心**（含账号密码，需加密与审计）；报告生成。
- 未决风险仍在：账号密码加密与审计、快照膨胀、**当前无登录体系**（执行人只能手填）。
- ~~另有小尾巴：TC-001 上有早前探针写入的测试值待清；`产品介绍.md` 里若干「13 列」字样应改为「14 列」。~~ **两项均已于 2026-09-23 晚销项**：
  - TC-001「探针残留」经核为**误判** —— 其 `field4` 是**优先级**（非测试数据），`P0` 合理；全表 679 行字段值均为合法 JSON。
  - 「13 列」→「14 列」已在 5 份 live 文档订正（见下「文档分两类」）。

## 文档分两类：改事实只改 live，别动时间快照
- **live（描述当前状态，事实变了就改）**：`README.md`、`docs/产品介绍.md`、`docs/使用说明.md`、`docs/设计说明.md`、`docs/技术文档.md`。
- **历史快照（记录某时点的既定事实，**永不回改**）**：`docs/需求-v0.x-产品描述.md`（含 v0.8，其「13 项字段清单」自洽且是当时事实）、`docs/superpowers/{plans,specs}/2026-09-13-*`、`docs/验收与迭代记录.md`、`cursor_product_description_updates.md`。
- 典型陷阱：「13 列」在今天是对的错、在 v0.8 需求文档里却是对的 —— **按文档类别判断，别全局 sed**。

## `node_field_values.value` 存的是 **JSON 字符串**（存储约定）
- 原始形态是 `"\u5df2\u6253\u5f00..."`（带外层引号+转义），不是裸文本；读的时候要 `json.loads`。
- 别把这种形态当成「数据被双重编码/污染」去"修" —— 679 行全这样，是设计如此。判断异常要按**能否 json 解析**，不是看有没有反斜杠。

## 时间列的口径：库里 naive UTC，出口一律 aware（**靠类型兜底，别靠人记住**）
- 所有时间列用 `models.UTCDateTime`（自定义 `TypeDecorator`）：写入时 naive→UTC 归一化，**读取时补回 UTC 标记**。
  于是 ORM 里流通的**永远是 aware UTC**，任何出口（FastAPI 直接序列化 ORM、`isoformat()`、Excel 导出）都不可能漏标记。
- 为什么不能靠「在每个出口手动补」：出口有十几处，漏一处就只有那个接口早 8 小时，症状极难定位。
  历史上就是 `iso_dt` 只做裸 `isoformat()` → 前端「replace T / slice 19」→ 把 UTC 当本地时间 → **全站时间早 8 小时**。
- 前端显示的**单一出口**是 `src/utils/datetime.ts::formatLocalDateTime()`：
  无时区标记的串一律按 UTC 解释（兼容老数据），再转浏览器本地时区。**禁止**再写 `.replace('T',' ').slice(0,19)`。
- Excel 导出走 `excel.py::_format_cell`，同样要 `to_utc(...).astimezone()` 后再 `strftime`。
- 加了新的时间字段 / 新接口时，**不要**再手写 `isoformat()`：用 `utc_iso()` 或直接返回 ORM 对象。

## 「更新时间」只在**内容真的变了**时前进（与 revision 同一判据）
- 空操作（同名保存、同值回写、空 body、批量里的等值项）**都不刷** —— 刷了就是噪声，没人会再看这一列。
- 反之真变更**必须**刷：场景 / 验证点改名、用例改名、字段值变更。历史上 `patch_scene` / `patch_checkpoint` 压根没刷，是漏的。
- **判据只允许有一份**。`PUT /cases/{id}/values` 是旧路径，已改为委托 `nodes.put_node_values`；
  新增入口时别再复制这段逻辑（复制就意味着会分家）。
- 前端若要「改完立刻看到时间动」：`CaseTable` 用本地 `updatedAtMap` 补一格，判据 `sameFieldValue` 与后端对齐；
  **不要**为此整树重取（会连带刷侧边栏/翻页/列表，多选每勾一下就闪）。

## 探针写操作的隔离手法（避免污染正式库）
- 再起一个 Vite（临时 `vite.probe.config.ts`），只把 `/api` 代理指向**副本后端**
  （另一个 uvicorn + `DATABASE_URL=sqlite:///<副本 db>`），UI 端到端里的写操作就完全不碰正式数据。
- 验完必须清干净：关端口、删配置、删副本 db。本次是 5188 → 8011 → `data/_probe_tmp.db`。
- 改完**后端**代码要**重启 live 8000**（它是**不带 `--reload`** 启动的）；前端有 HMR，不用管。

## 工具使用铁律：改同一个文件**串行**编辑
- 同一轮里对同一文件发多个 `Edit`，可能**静默只落地一个**（都报成功）。改完务必 grep 复核关键行。
