import json, urllib.request, subprocess, sys, re
from pathlib import Path

BASE='http://127.0.0.1:8000'

def get(path):
    with urllib.request.urlopen(BASE+path, timeout=10) as resp:
        raw=resp.read().decode(); return json.loads(raw) if raw else None

print('health', get('/health'))
paths=json.load(urllib.request.urlopen(BASE+'/openapi.json'))['paths']
for p in sorted(paths):
    if 'duplicate' in p or 'createdAt' in str(paths[p]) or p.endswith('/requirements/{id}'):
        print(p, list(paths[p]))
print('proj_dup', '/projects/{id}/duplicate' in paths)
print('req_dup', '/requirements/{id}/duplicate' in paths)

p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest', p.returncode, [ln for ln in (p.stdout or '').splitlines() if 'passed' in ln or 'failed' in ln][-1:])
t=Path(r'F:\test_projects\backend\tests\test_core.py').read_text(encoding='utf-8')
print('tests', re.findall(r'def (test_[\w]+)', t))

# sample case fields
projects=get('/projects'); proj=projects[0]
reqs=get(f"/projects/{proj['id']}/requirements"); r=reqs[0]
cases=get(f"/requirements/{r['id']}/cases?page=1&pageSize=1")
items=cases.get('items') or []
if items:
    print('case_keys', sorted(items[0].keys()))
    print('createdAt', items[0].get('createdAt'), 'updatedAt', items[0].get('updatedAt'))

src=Path(r'F:\test_projects\frontend\src')
text='\n'.join(p.read_text(encoding='utf-8') for p in list(src.rglob('*.tsx'))+list(src.rglob('*.ts')))
print('FE duplicateProject', 'duplicateProject' in text or 'projects' in text and 'duplicate' in text)
print('FE createdAt', 'createdAt' in text)
print('FE 创建时间', '创建时间' in text)
print('FE 更新时间', '更新时间' in text)
