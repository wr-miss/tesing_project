import json, urllib.request, urllib.error, subprocess, sys, re, time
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

print('===PYTEST===')
p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print((p.stdout or '')[-600:])
print('exit', p.returncode)

print('===CODES===')
_, projects=req('GET','/projects')
proj=projects[0]
_, reqs=req('GET', f"/projects/{proj['id']}/requirements")
r=reqs[0]
_, cases=req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=100")
items=cases.get('items') or []
codes=[it.get('code') for it in items]
print('codes', codes)
bad=[c for c in codes if not c or c=='--']
print('bad', bad)
# sequential by list order
nums=[]
for c in codes:
    m=re.fullmatch(r'case-(\d+)', c or '')
    nums.append(int(m.group(1)) if m else None)
print('nums', nums)
seq = nums==list(range(1, len(nums)+1)) if nums and all(n is not None for n in nums) else False
print('sequential', seq)

print('===BATCH_DELETE_API===')
suffix=str(int(time.time())%100000)
st, scene=req('POST', f"/requirements/{r['id']}/scenes", {'name': f'P0场景{suffix}'})
print('scene', st, scene.get('id') if isinstance(scene,dict) else scene)
st, cp=req('POST', f"/scenes/{scene['id']}/checkpoints", {'name': f'P0点{suffix}'})
st, c1=req('POST', f"/checkpoints/{cp['id']}/cases", {'name': f'P0用例A{suffix}'})
st, c2=req('POST', f"/checkpoints/{cp['id']}/cases", {'name': f'P0用例B{suffix}'})
print('created', c1.get('code'), c2.get('code'))
st, bd=req('POST', '/cases/batch-delete', {'caseIds':[c1['id'], c2['id']]})
print('batch_delete', st, bd)
_, cases2=req('GET', f"/requirements/{r['id']}/cases?page=1&pageSize=100")
codes2=[it.get('code') for it in (cases2.get('items') or [])]
print('codes_after', codes2)
nums2=[int(re.fullmatch(r'case-(\d+)', c).group(1)) for c in codes2]
print('renumber_ok', nums2==list(range(1,len(nums2)+1)))

print('===FE_P0===')
src=Path(r'F:\test_projects\frontend\src')
text='\n'.join(p.read_text(encoding='utf-8') for p in list(src.rglob('*.tsx'))+list(src.rglob('*.ts')))
checks={
  'no 新建场景 toolbar literal': '新建场景' not in text or text.count('新建场景')<=1,  # empty CTA may remain
  'MoreOutlined/三点': 'MoreOutlined' in text or 'Dropdown' in text,
  'batch-delete': 'batch-delete' in text or 'batchDelete' in text,
  'no code || --': "code || '--'" not in text and 'code || "--"' not in text and "|| '--'" not in text,
  'onBlur/click edit': 'onBlur' in text or 'contentEditable' in text or 'Input' in text,
  'draggable/onDrag': 'onDragStart' in text or 'draggable' in text,
  '折叠单按钮': ('全部折叠' in text and '全部展开' in text) or '折叠' in text,
}
# tighter checks
print("has MoreOutlined", 'MoreOutlined' in text)
print("has batchDelete", 'batchDelete' in text or 'batch-delete' in text)
print("literal -- fallback", bool(re.search(r"\|\|\s*['\"]--['\"]", text)))
print("新建场景 count", text.count('新建场景'))
print("Segmented all-fold", 'Segmented' in text)
# find name edit patterns in CaseTable
ct=Path(r'F:\test_projects\frontend\src\components\CaseTable.tsx').read_text(encoding='utf-8')
for needle in ['MoreOutlined','batchDelete','batch-delete','editing','onDoubleClick','onClick','新建场景','--','draggable','collapseAll','全部']:
    if needle in ct:
        print('CaseTable has', needle)
for i,line in enumerate(ct.splitlines(),1):
    if any(x in line for x in ['MoreOutlined','batch','editingKey','新建场景',"'--'",'collapse','拖']):
        if len(line.strip())<200:
            print(f'{i}:{line.strip()}')
