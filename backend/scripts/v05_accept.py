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

print('health', req('GET','/health'))
paths=json.load(urllib.request.urlopen(BASE+'/openapi.json'))['paths']
print('recycle_paths', [p for p in paths if 'recycle' in p])

p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest', [ln for ln in (p.stdout or '').splitlines() if 'passed' in ln or 'failed' in ln][-1:], 'exit', p.returncode)

_, projects=req('GET','/projects'); proj=projects[0]
_, reqs=req('GET', f"/projects/{proj['id']}/requirements"); r=reqs[0]
_, cases=req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=10")
print('pageCount', cases.get('pageCount'), 'total', cases.get('total'), 'items', len(cases.get('items') or []))
assert 'pageCount' in cases and 'total' in cases
assert cases['pageCount']==len(cases.get('items') or [])

_, tree=req('GET', f"/requirements/{r['id']}/tree")
scenes=tree.get('scenes') or []
print('scenes_before', [s.get('code') for s in scenes])
if len(scenes)>=2:
    body=[{'id': scenes[-1]['id'], 'sort': 0}] + [{'id': s['id'], 'sort': i+1} for i,s in enumerate(scenes[:-1])]
    st, tree2=req('PUT', f"/requirements/{r['id']}/scenes/order", body)
    codes=[s.get('code') for s in (tree2.get('scenes') or [])]
    print('scenes_after', codes)
    print('scene_renumber_ok', codes==[f'S-{i:03d}' for i in range(1,len(codes)+1)])

# recycle flow
suffix=str(int(time.time())%100000)
st, scene=req('POST', f"/requirements/{r['id']}/scenes", {'name': f'v05场景{suffix}'})
st, cp=req('POST', f"/scenes/{scene['id']}/checkpoints", {'name': f'v05点{suffix}'})
st, case=req('POST', f"/checkpoints/{cp['id']}/cases", {'name': f'v05用例{suffix}'})
cid, sid, cpid = case['id'], scene['id'], cp['id']
print('created', case.get('code'), scene.get('code'))

st,_=req('DELETE', f'/cases/{cid}'); print('del_case', st)
st, recycle=req('GET','/recycle'); print('recycle_type', type(recycle).__name__)
if isinstance(recycle, dict):
    print('recycle_keys', sorted(recycle.keys()))
    for k,v in recycle.items():
        if isinstance(v,list): print(k, 'count', len(v))
elif isinstance(recycle, list):
    print('recycle_list', len(recycle), recycle[:1])

# restore case
st, resp=req('POST', f'/recycle/case/{cid}/restore'); print('restore_case', st, resp if st>=400 else 'ok')
if st>=400:
    st, resp=req('POST', f'/recycle/cases/{cid}/restore'); print('restore_cases', st, resp if st>=400 else 'ok')

# delete scene to recycle
st,_=req('DELETE', f'/scenes/{sid}'); print('del_scene', st)
st, recycle2=req('GET','/recycle')
# project CRUD presence
print('patch_project', '/projects/{id}' in paths, list(paths.get('/projects/{id}', {})))
print('post_project', list(paths.get('/projects', {})))

# FE P0 layout
src=Path(r'F:\test_projects\frontend\src')
files=list(src.rglob('*.tsx'))+list(src.rglob('*.css'))
text='\n'.join(p.read_text(encoding='utf-8') for p in files)
print('===FE_P0===')
print('本页 x', '本页' in text)
print('pageCount', 'pageCount' in text)
print('indeterminate', 'indeterminate' in text)
print('回收站', '回收站' in text)
print('100vh', '100vh' in text)
print('app-main-footer', 'app-main-footer' in text)
# print layout css
css=Path(r'F:\test_projects\frontend\src\index.css').read_text(encoding='utf-8')
print('CSS_SNIPPET')
print(css)
# App layout classes
app=Path(r'F:\test_projects\frontend\src\App.tsx').read_text(encoding='utf-8')
for i,line in enumerate(app.splitlines(),1):
    if any(x in line for x in ['footer','本页','pageCount','sider','layout','100vh','recycle','回收','height','border']):
        print(f'App:{i}:{line.strip()[:180]}')
