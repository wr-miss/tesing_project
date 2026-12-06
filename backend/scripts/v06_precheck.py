import json, urllib.request, subprocess, sys
from pathlib import Path

BASE='http://127.0.0.1:8000'

def get(path):
    with urllib.request.urlopen(BASE+path, timeout=10) as resp:
        raw=resp.read().decode(); return json.loads(raw) if raw else None

print('health', get('/health'))
paths=json.load(urllib.request.urlopen(BASE+'/openapi.json'))['paths']
print('batch-recycle', '/tree/batch-recycle' in paths, list(paths.get('/tree/batch-recycle', {})))
print('recycle_related', [p for p in sorted(paths) if 'recycle' in p or 'batch' in p])

p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest', p.returncode, [ln for ln in (p.stdout or '').splitlines() if 'passed' in ln or 'failed' in ln][-1:])
# show test names related to delete/renumber
for ln in (p.stdout or '').splitlines():
    if 'test_' in ln and ('FAIL' in ln or 'PASSED' in ln or 'ERROR' in ln):
        print(ln)
# list test functions
from pathlib import Path as P
t=P(r'F:\test_projects\backend\tests\test_core.py').read_text(encoding='utf-8')
import re
print('tests', re.findall(r'def (test_[\w]+)', t))

# FE markers
src=Path(r'F:\test_projects\frontend\src')
text='\n'.join(p.read_text(encoding='utf-8') for p in list(src.rglob('*.tsx'))+list(src.rglob('*.css')))
print('FE 更多', text.count('更多'))
print('FE 新建场景', text.count('新建场景'))
print('FE batch-recycle', 'batch-recycle' in text or 'batchRecycle' in text)
print('FE whiteSpace/nowrap', 'nowrap' in text or 'white-space: nowrap' in text)
