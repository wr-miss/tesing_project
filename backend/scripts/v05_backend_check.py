import json, urllib.request, urllib.error, re, time, subprocess, sys
from pathlib import Path

BASE='http://127.0.0.1:8000'

def req(method, path, body=None):
    data=None if body is None else json.dumps(body).encode()
    r=urllib.request.Request(BASE+path, data=data, method=method)
    if body is not None: r.add_header('Content-Type','application/json')
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            raw=resp.read().decode(); return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw=e.read().decode()
        try: payload=json.loads(raw) if raw else None
        except Exception: payload=raw
        return e.code, payload
    except Exception as e:
        return None, str(e)

print('health', req('GET','/health'))
paths=json.load(urllib.request.urlopen(BASE+'/openapi.json', timeout=5))['paths']
for p in sorted(paths):
    if 'recycle' in p or 'pageCount' in str(paths[p]) or p.endswith('/scenes/order'):
        print('path', p, list(paths[p]))
print('has /recycle', '/recycle' in paths)

p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\\test_projects\\backend', capture_output=True, text=True)
print('pytest', p.returncode, [ln for ln in (p.stdout or '').splitlines() if 'passed' in ln or 'failed' in ln][-1:])

_, projects=req('GET','/projects')
proj=projects[0]
_, reqs=req('GET', f"/projects/{proj['id']}/requirements")
r=reqs[0]
_, cases=req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=10")
print('cases_keys', sorted((cases or {}).keys()) if isinstance(cases,dict) else cases)
print('pageCount', (cases or {}).get('pageCount'), 'total', (cases or {}).get('total'), 'items', len((cases or {}).get('items') or []))

# scene reorder renumber
_, tree=req('GET', f"/requirements/{r['id']}/tree")
scenes=(tree or {}).get('scenes') or []
print('scene_codes_before', [s.get('code') for s in scenes])
if len(scenes)>=2:
    body=[{'id': scenes[-1]['id'], 'sort':0}] + [{'id': s['id'], 'sort': i+1} for i,s in enumerate(scenes[:-1])]
    st, tree2=req('PUT', f"/requirements/{r['id']}/scenes/order", body)
    print('reorder', st)
    codes=[s.get('code') for s in ((tree2 or {}).get('scenes') or [])]
    print('scene_codes_after', codes)
    # check continuous S-00x by order
    ok=True
    for i,c in enumerate(codes,1):
        if c!=f'S-{i:03d}': ok=False
    print('scene_renumber_continuous', ok)

# recycle smoke: create then delete case
suffix=str(int(time.time())%100000)
st, scene=req('POST', f"/requirements/{r['id']}/scenes", {'name': f'回收测场景{suffix}'})
print('create_scene', st, scene.get('id') if isinstance(scene,dict) else scene)
st, cp=req('POST', f"/scenes/{scene['id']}/checkpoints", {'name': f'回收测点{suffix}'})
st, case=req('POST', f"/checkpoints/{cp['id']}/cases", {'name': f'回收测用例{suffix}'})
cid=case['id']
st, _=req('DELETE', f"/cases/{cid}")
print('soft_delete_case', st)
st, recycle=req('GET','/recycle')
print('recycle', st, type(recycle), (recycle if not isinstance(recycle,(dict,list)) else ('keys='+str(sorted(recycle.keys()) if isinstance(recycle,dict) else 'list='+str(len(recycle))))) )
# try find case in recycle
found=None
if isinstance(recycle, dict):
    for k,v in recycle.items():
        if isinstance(v, list):
            for it in v:
                if isinstance(it,dict) and (it.get('id')==cid or it.get('entityId')==cid):
                    found=(k,it); break
elif isinstance(recycle, list):
    for it in recycle:
        if isinstance(it,dict) and (it.get('id')==cid or it.get('entity_id')==cid):
            found=it; break
print('found_in_recycle', found is not None)
# restore
for typ in ['case','cases']:
    st, resp=req('POST', f'/recycle/{typ}/{cid}/restore')
    print('restore_try', typ, st, resp if st>=400 else 'ok')
    if st<400: break
_, cases2=req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=100")
codes=[it.get('code') for it in (cases2.get('items') or [])]
print('codes_after_restore', codes)

# frontend P0 markers
src=Path(r'F:\\test_projects\\frontend\\src')
text='\n'.join(x.read_text(encoding='utf-8') for x in list(src.rglob('*.tsx'))+list(src.rglob('*.css')))
for needle in ['本页', 'pageCount', 'indeterminate', 'recycle', '回收站', 'app-main-footer', '100vh', 'min-height: 100%', 'borderLeft', '竖线']:
    print('FE', needle, text.count(needle))
