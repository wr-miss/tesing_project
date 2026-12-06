import json, urllib.request, urllib.error
from pathlib import Path

BASE='http://127.0.0.1:8000'

def req(method, path, body=None):
    data=None if body is None else json.dumps(body).encode()
    r=urllib.request.Request(BASE+path, data=data, method=method)
    if body is not None: r.add_header('Content-Type','application/json')
    try:
        with urllib.request.urlopen(r, timeout=8) as resp:
            raw=resp.read().decode(); return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw=e.read().decode()
        try: payload=json.loads(raw) if raw else None
        except Exception: payload=raw
        return e.code, payload

print('health', req('GET','/health')[0])
_, projects=req('GET','/projects')
nulls=[]
all_codes=[]
for p in projects or []:
    _, reqs=req('GET', f"/projects/{p['id']}/requirements")
    for r in reqs or []:
        _, cases=req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=100")
        items=(cases or {}).get('items') or []
        for it in items:
            code=it.get('code')
            all_codes.append((r['id'], it.get('id'), code, it.get('name')))
            if code is None or code=='' or code=='--':
                nulls.append(it)
print('total_cases', len(all_codes))
print('null_or_dash', len(nulls))
for x in all_codes:
    print(x)
# frontend display of --
src=Path(r'F:\test_projects\frontend\src')
for p in src.rglob('*.tsx'):
    t=p.read_text(encoding='utf-8')
    if "'--'" in t or '"--"' in t or 'code ||' in t or '??' in t and 'code' in t:
        for i,line in enumerate(t.splitlines(),1):
            if '--' in line or ('code' in line and ('||' in line or '??' in line)):
                if 'code' in line or '--' in line:
                    print(f'{p.name}:{i}:{line.strip()[:160]}')
