from pathlib import Path
path = Path(r'F:\test_projects\docs\验收与迭代记录.md')
text = path.read_text(encoding='utf-8')
if text.startswith('\ufeff'):
    text = text[1:]
old = '''### 已验证项
| 项 | 结果 | 说明 |
|----|------|------|
| （待后端/前端交付后填） | 待测 |  |'''
# try several possible placeholders
replacements = [
('''| （待后端/前端交付后填） | 待测 |  |''',
'''| 后端 pytest（场景编号/唯一性/分页搜索/审计/导出） | 通过 | 3 passed |
| 标题「测试用例管理平台」且无版本/环境入口 | 通过 | 源码检索 |
| 场景编号自动且 PATCH 不可改 | 通过 | API 冒烟 S-00x |
| 重名 409 | 通过 | 项目重名 |
| 用例挂需求树 /cases 分页 | 通过 | tree + cases API |
| 全局资产 /apis /db-objects | 通过 | seed 可见 |
| 全局审计类型筛选 | 通过 | entityType=scene |
| 分页 10/20、折叠文案、复制悬停、列宽、表头 sticky | 通过 | 前端源码/CSS |
| 标头字段拖拽排序 | **不通过** | 现为上下箭头调序，非拖拽；记偏差给前端 |'''),
]
updated = False
for a,b in replacements:
    if a in text:
        text = text.replace(a, b, 1)
        updated = True
        break
if '进行中' in text and 'v0.2.0' in text:
    text = text.replace('## v0.2.0 · 用例工作台收敛（进行中 · 2026-09-12）', '## v0.2.0 · 用例工作台收敛（验收中 · 2026-09-12）', 1)
path.write_text(text, encoding='utf-8')
print('updated', updated)
# show v0.2 section snippet
idx = text.find('v0.2.0')
print(text[idx:idx+1200] if idx>=0 else 'no section')
