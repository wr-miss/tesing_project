import json, urllib.request, urllib.error
from pathlib import Path

BASE = 'http://127.0.0.1:8000'

def req(method, path, body=None):
    data = None if body is None else json.dumps(body).encode('utf-8')
    r = urllib.request.Request(BASE + path, data=data, method=method)
    if body is not None:
        r.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            raw = resp.read().decode('utf-8')
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8')
        try:
            payload = json.loads(raw) if raw else None
        except Exception:
            payload = raw
        return e.code, payload

print('===APP_STRINGS===')
src = Path(r'F:\test_projects\frontend\src')
keys = ['测试用例管理平台', '版本', '测试环境', 'template/override', '/versions/']
for p in list(src.rglob('*.tsx')) + list(src.rglob('*.ts')):
    text = p.read_text(encoding='utf-8')
    for k in keys:
        if k in text:
            for i, line in enumerate(text.splitlines(), 1):
                if k in line:
                    print(f'{p.name}:{i}:{k}:{line.strip()[:120]}')

print('===API_SMOKE===')
print('health', req('GET', '/health'))
st, projects = req('GET', '/projects')
if not projects:
    st, p = req('POST', '/projects', {'name': '验收项目A'})
else:
    p = projects[0]
print('project', p.get('id'), p.get('name'))
st, code = req('POST', '/projects', {'name': p['name']})
print('dup_project', st)
st, reqs = req('GET', f"/projects/{p['id']}/requirements")
if not reqs:
    st, r = req('POST', f"/projects/{p['id']}/requirements", {'name': '验收需求A'})
else:
    r = reqs[0]
print('requirement', r.get('id'))
st, scene = req('POST', f"/requirements/{r['id']}/scenes", {'name': '登录场景验收X'})
print('scene', st, scene)
if isinstance(scene, dict) and scene.get('id'):
    st2, patched = req('PATCH', f"/scenes/{scene['id']}", {'code': 'HACK-001'})
    print('patch_code', st2, patched if not isinstance(patched, dict) else {k: patched.get(k) for k in ('code','name','detail','message') if k in patched or True})
    # safer print
    print('patch_code_body', patched)
st, cases = req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=10")
print('cases', st, cases if not isinstance(cases, dict) else {k: cases.get(k) for k in ('total','page','pageSize')} | {'items': len(cases.get('items') or [])})
st, aud = req('GET', '/audits?page=1&pageSize=10')
print('audits', st, aud if not isinstance(aud, dict) else {'total': aud.get('total'), 'items': len(aud.get('items') or [])})
if isinstance(aud, dict) and aud.get('items'):
    et = aud['items'][0].get('entityType') or aud['items'][0].get('entity_type')
    st, aud2 = req('GET', f'/audits?entityType={et}&page=1&pageSize=10')
    print('audits_filter', et, st, len((aud2 or {}).get('items') or []))
st, tree = req('GET', f"/requirements/{r['id']}/tree")
print('tree', st, list(tree.keys()) if isinstance(tree, dict) else tree)

print('===FE_FEATURES===')
text_all = '\n'.join(p.read_text(encoding='utf-8') for p in list(src.rglob('*.tsx')) + list(src.rglob('*.ts')))
for pat in ['测试用例管理平台','pageSize','全部折叠','全部展开','sticky','entityType','打开标头管理','requirementId']:
    print(f'{pat}:{text_all.count(pat)}')
