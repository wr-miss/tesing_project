from pathlib import Path
src = Path(r'F:\test_projects\frontend\src')
text = '\n'.join(p.read_text(encoding='utf-8') for p in list(src.rglob('*.tsx'))+list(src.rglob('*.ts'))+list(src.rglob('*.css')))
checks = {
  'position:sticky / sticky': ('position: sticky' in text) or ('position:sticky' in text) or ('sticky' in text.lower()),
  'col resize / onMouseDown width': ('onMouseDown' in text and 'width' in text) or ('resize' in text.lower()) or ('colWidth' in text) or ('columnWidth' in text),
  'drag sort fields': ('onDrag' in text) or ('draggable' in text) or ('DragOutlined' in text) or ('sortable' in text.lower()),
  'CopyOutlined hover': 'CopyOutlined' in text,
  'no version routes': '/versions/' not in text and 'template/override' not in text,
  'no 测试环境 label': '测试环境' not in text,
  'title': '测试用例管理平台' in text,
  'pagination 10/20': ('pageSize' in text) and ('10' in text) and ('20' in text),
}
for k,v in checks.items():
    print(f'{k}: {"PASS" if v else "FAIL"}')
# search sticky-like in css
for p in src.rglob('*'):
    if p.suffix in {'.tsx','.ts','.css'}:
        t=p.read_text(encoding='utf-8')
        for needle in ['sticky','tableHeader','scroll','columnWidth','onDragStart','draggable','Resizable']:
            if needle in t:
                print(f'hit {p.name} :: {needle}')
