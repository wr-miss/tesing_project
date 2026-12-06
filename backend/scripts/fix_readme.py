from pathlib import Path

content = """# 测试用例管理平台

根目录：`F:\\test_projects`  
当前版本：**v0.5.0**（已验收通过）

## 目录

| 路径 | 说明 |
|------|------|
| `backend/` | 后端（FastAPI + SQLite，端口 8000） |
| `frontend/` | 前端（React + Vite + Ant Design） |
| `docs/产品介绍.md` | 产品定位与路线图 |
| `docs/需求-v0.5-产品描述.md` | 最新已确认需求 |
| `docs/使用说明.md` | 测试同学操作手册 |
| `docs/技术文档.md` | 启动、接口与页面结构 |
| `docs/设计说明.md` | 信息架构与交互约定 |
| `docs/验收与迭代记录.md` | 验收结论与迭代记录 |

## 数据域（v0.5）

项目 → 需求 →（场景 → 验证点 → 用例）；场景号 `S-001`、用例号 `case-001` 自动连续；全局接口/库表资产；全局审计；回收站（场景/验证点/用例/项目）。  
无「版本」「测试环境」入口。

## 快速启动

```bash
# 后端
cd F:\\test_projects\\backend
.\\.venv\\Scripts\\uvicorn.exe app.main:app --reload --port 8000

# 前端
cd F:\\test_projects\\frontend
npm install
npm run dev
```

前端默认 `5173`，占用则顺延；**以终端 Local 地址为准**。  
接口文档：http://127.0.0.1:8000/docs
"""

# Use forward slashes in prose paths already; for Windows cd keep single backslashes via raw-like replace
content = content.replace('F:\\\\test_projects\\\\backend', r'F:\test_projects\backend')
content = content.replace('F:\\\\test_projects\\\\frontend', r'F:\test_projects\frontend')
content = content.replace('F:\\\\test_projects', r'F:\test_projects')
content = content.replace('.\\\\.venv\\\\Scripts\\\\uvicorn.exe', r'.\.venv\Scripts\uvicorn.exe')

path = Path(r'F:\test_projects\README.md')
path.write_text(content, encoding='utf-8', newline='\n')
b = path.read_bytes()
ctr = [hex(x) for x in b if x < 32 and x not in (9, 10, 13)]
print('controls', ctr)
print(path.read_text(encoding='utf-8')[:500])
print('OK')
