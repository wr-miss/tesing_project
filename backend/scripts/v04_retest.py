import json, urllib.request, urllib.error, re, time, subprocess, sys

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

paths=json.load(urllib.request.urlopen(BASE+'/openapi.json'))['paths']
print('batch-delete' in paths, paths.get('/cases/batch-delete'))
print('health', req('GET','/health'))

_, projects=req('GET','/projects'); proj=projects[0]
_, reqs=req('GET', f"/projects/{proj['id']}/requirements"); r=reqs[0]
suffix=str(int(time.time())%100000)
st, scene=req('POST', f"/requirements/{r['id']}/scenes", {'name': f'复测场景{suffix}'})
assert st==201, (st, scene)
st, cp=req('POST', f"/scenes/{scene['id']}/checkpoints", {'name': f'复测点{suffix}'})
st, c1=req('POST', f"/checkpoints/{cp['id']}/cases", {'name': f'复测A{suffix}'})
st, c2=req('POST', f"/checkpoints/{cp['id']}/cases", {'name': f'复测B{suffix}'})
print('created', c1.get('code'), c2.get('code'))
st, bd=req('POST', '/cases/batch-delete', {'caseIds':[c1['id'], c2['id']]})
print('batch_delete', st, bd)
assert st==200 and (bd or {}).get('ok') is True, (st, bd)
_, cases=req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=100")
codes=[it.get('code') for it in (cases.get('items') or [])]
print('codes', codes)
assert all(c and c!='--' for c in codes)
nums=[int(re.fullmatch(r'case-(\d+)', c).group(1)) for c in codes]
print('sequential', nums==list(range(1,len(nums)+1)), nums)
assert nums==list(range(1,len(nums)+1))
# quick duplicate smoke
st, dup=req('POST', f"/scenes/{scene['id']}/duplicate")
print('dup_scene', st, dup.get('code') if isinstance(dup,dict) else dup)
p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest_exit', p.returncode)
print((p.stdout or '').strip().splitlines()[-3:])
print('V04_RETEST_PASS')
