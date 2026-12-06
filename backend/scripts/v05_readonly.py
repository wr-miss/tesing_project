import json, urllib.request, urllib.error, subprocess, sys
from pathlib import Path

BASE='http://127.0.0.1:8000'

def get(path):
    with urllib.request.urlopen(BASE+path, timeout=10) as resp:
        raw=resp.read().decode(); return resp.status, (json.loads(raw) if raw else None)

print('health', get('/health'))
paths=json.load(urllib.request.urlopen(BASE+'/openapi.json'))['paths']
print('recycle_paths', [p for p in sorted(paths) if 'recycle' in p])
print('scenes_order', '/requirements/{id}/scenes/order' in paths)
print('projects_id_methods', list(paths.get('/projects/{id}', {})))

p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest_exit', p.returncode)
print([ln for ln in (p.stdout or '').splitlines() if 'passed' in ln or 'failed' in ln][-1:])

_, projects=get('/projects'); proj=projects[0]
_, reqs=get(f"/projects/{proj['id']}/requirements"); r=reqs[0]
_, cases=get(f"/requirements/{r['id']}/cases?page=1&pageSize=10")
print('pageCount', cases.get('pageCount'), 'total', cases.get('total'), 'items', len(cases.get('items') or []))
print('pageCount_matches_items', cases.get('pageCount')==len(cases.get('items') or []))
codes=[it.get('code') for it in (cases.get('items') or [])]
print('codes', codes)
print('no_dash', all(c and c!='--' for c in codes))

_, tree=get(f"/requirements/{r['id']}/tree")
scodes=[s.get('code') for s in (tree.get('scenes') or [])]
print('scene_codes', scodes)

_, recycle=get('/recycle')
print('recycle_type', type(recycle).__name__)
if isinstance(recycle, dict):
    print({k:(len(v) if isinstance(v,list) else type(v).__name__) for k,v in recycle.items()})
elif isinstance(recycle, list):
    print('recycle_len', len(recycle))

src=Path(r'F:\test_projects\frontend\src')
text='\n'.join(p.read_text(encoding='utf-8') for p in list(src.rglob('*.tsx'))+list(src.rglob('*.css')))
checks={
 'P0_shell_100vh': 'app-shell' in text and 'height: 100vh' in text,
 'P0_sider_line': 'app-sider-footer-line' in text and 'app-sider' in text,
 'P0_footer_stick': 'app-main-footer' in text and 'flex-shrink: 0' in text,
 '本页_共_pageCount': '本页' in text and 'pageCount' in text,
 'indeterminate_half': 'indeterminate' in text,
 '回收站': '回收站' in text,
}
for k,v in checks.items(): print(k, 'PASS' if v else 'FAIL')
# look for cascade select logic
for p in src.rglob('*.tsx'):
    t=p.read_text(encoding='utf-8')
    if 'indeterminate' in t:
        print('indeterminate_file', p.name)
        for i,line in enumerate(t.splitlines(),1):
            if 'indeterminate' in line or 'cascade' in line or 'child' in line.lower() and 'check' in line.lower():
                print(f'  {i}:{line.strip()[:160]}')
print('READ_ONLY_DONE')
