import subprocess, sys, re
from pathlib import Path

src=Path(r'F:\test_projects\frontend\src')
files=list(src.rglob('*.tsx'))+list(src.rglob('*.ts'))
text='\n'.join(p.read_text(encoding='utf-8') for p in files)

checks={
  '创建时间': '创建时间' in text,
  '更新时间': '更新时间' in text,
  'createdAt': 'createdAt' in text,
  'updatedAt': 'updatedAt' in text,
  'duplicateProject/Requirement': ('duplicateProject' in text) or ('duplicateRequirement' in text) or ('/duplicate' in text),
  'Plus 新建': ('PlusOutlined' in text) or ('加号' in text),
}
for k,v in checks.items():
    print(k, 'PASS' if v else 'FAIL')

# locate key UI strings with file:line
needles=['创建时间','更新时间','复制项目','复制需求','重命名','duplicateProject','duplicateRequirement','新建项目','新建需求']
for needle in needles:
    hits=[]
    for p in files:
        t=p.read_text(encoding='utf-8')
        if needle in t:
            for i,line in enumerate(t.splitlines(),1):
                if needle in line:
                    hits.append(f'{p.name}:{i}:{line.strip()[:140]}')
    print(needle, '->', hits[:5] if hits else 'NONE')

p=subprocess.run([sys.executable,'-m','pytest','tests','-q','--tb=line'], cwd=r'F:\test_projects\backend', capture_output=True, text=True)
print('pytest', p.returncode, [ln for ln in (p.stdout or '').splitlines() if 'passed' in ln][-1:])
