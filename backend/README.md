# 低代码测试平台 · 后端

SQLite 单文件库，默认 `data/app.db`。

## 首次准备（仅需一次）

```powershell
cd D:\test_projects-main\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\seed.py
```

## 启动

```powershell
cd D:\test_projects-main\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

打开 http://127.0.0.1:8000/docs

> 也可直接激活虚拟环境后运行 `python -m uvicorn ...`。
> 这里用 `python -m uvicorn` 而非 `.venv\Scripts\uvicorn.exe`：两者等价，但模块形式在交互式终端与非交互式（脚本 / CI）环境下都稳定。
> `--host 0.0.0.0` 便于局域网内其他机器访问；本机自用可改 `127.0.0.1`。

## 测试

```powershell
cd D:\test_projects-main\backend
.\.venv\Scripts\python.exe -m pytest -q
```

## 约定

- 模板绑在需求上；版本默认继承，`POST /versions/{id}/template/override` 后该版本独立
- 字段删除是软删，旧值保留，`POST /templates/{id}/fields/{fieldId}/restore` 恢复
- 环境只记执行结果，不写进用例正文
- Excel 预览 `/exports/preview` 与导出 `/exports/excel` 同一套行列
- 写操作带 `X-Actor` 进审计，时间线 `GET /audits?entityType=&entityId=`
