import re, subprocess, sys
from pathlib import Path

src=Path(r'F:\test_projects\frontend\src')
files=list(src.rglob('*.tsx'))+list(src.rglob('*.css'))
text='\n'.join(p.read_text(encoding='utf-8') for p in files)

# 更多 as toolbar - find occurrences with context
print('===更多===')
for p in files:
    t=p.read_text(encoding='utf-8')
    if '更多' in t:
        for i,line in enumerate(t.splitlines(),1):
            if '更多' in line:
                print(f'{p.name}:{i}:{line.strip()[:160]}')
print('===新建场景===')
for p in files:
    t=p.read_text(encoding='utf-8')
    if '新建场景' in t:
        for i,line in enumerate(t.splitlines(),1):
            if '新建场景' in line:
                print(f'{p.name}:{i}:{line.strip()[:160]}')
print('===batch-recycle===')
print('batchRecycle', 'batchRecycle' in text, 'batch-recycle', 'batch-recycle' in text)
for p in files:
    t=p.read_text(encoding='utf-8')
    if 'batchRecycle' in t or 'batch-recycle' in t:
        for i,line in enumerate(t.splitlines(),1):
            if 'batchRecycle' in line or 'batch-recycle' in line:
                print(f'{p.name}:{i}:{line.strip()[:180]}')
print('===recycle nowrap===')
for p in files:
    if 'Recycle' in p.name or 'recycle' in p.name.lower():
        t=p.read_text(encoding='utf-8')
        print('FILE', p.name)
        for i,line in enumerate(t.splitlines(),1):
            if any(x in line for x in ['nowrap','ellipsis','writingMode','vertical','name','标题','名称']):
                print(f'{i}:{line.strip()[:180]}')

# parent not auto-selected markers
print('===select parent===')
ct=(src/'components'/'CaseTable.tsx').read_text(encoding='utf-8')
for needle in ['batchRecycle','batch-recycle','indeterminate','父','parent','selected','checkbox']:
    if needle in ct:
        print('CaseTable has', needle)

p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest', p.returncode, [ln for ln in (p.stdout or '').splitlines() if 'passed' in ln][-1:])
