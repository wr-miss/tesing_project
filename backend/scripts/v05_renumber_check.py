import json, urllib.request, subprocess, sys, re

BASE='http://127.0.0.1:8000'

def get(path):
    with urllib.request.urlopen(BASE+path, timeout=10) as resp:
        raw=resp.read().decode(); return json.loads(raw) if raw else None

print('health', get('/health'))
p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest', p.returncode, [ln for ln in (p.stdout or '').splitlines() if 'passed' in ln or 'failed' in ln][-1:])

projects=get('/projects'); proj=projects[0]
reqs=get(f"/projects/{proj['id']}/requirements"); r=reqs[0]
tree=get(f"/requirements/{r['id']}/tree")
scenes=tree.get('scenes') or []
scodes=[s.get('code') for s in scenes]
print('scene_codes', scodes)
print('scene_ok', scodes==[f'S-{i:03d}' for i in range(1,len(scodes)+1)])

cases=get(f"/requirements/{r['id']}/cases?page=1&pageSize=100")
codes=[it.get('code') for it in (cases.get('items') or [])]
print('case_codes', codes)
print('pageCount', cases.get('pageCount'), 'total', cases.get('total'), 'items', len(codes))
ok=True
nums=[]
for i,c in enumerate(codes,1):
    m=re.fullmatch(r'case-(\d+)', c or '')
    if not m or int(m.group(1))!=i:
        ok=False
    nums.append(int(m.group(1)) if m else None)
print('case_nums', nums)
print('case_ok', ok)
print('no_dash', all(c and c!='--' for c in codes))
