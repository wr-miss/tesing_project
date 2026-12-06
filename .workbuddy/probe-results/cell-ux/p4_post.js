// 探针4 断言：点过「清空选择」之后，这一格的单选值应当被清掉（回到占位态）。
// before 值由 p4.json 的 probe.before 传入对比，这里只看「还有没有 chip」。
;(() => {
  const out = {}
  const rows = [...document.querySelectorAll('tr.ant-table-row')]
  const row = rows.find((tr) => tr.querySelector('.row-level-tag.level-case') && tr.querySelector('.select-cell'))
  // 找同一行：用已打开过的编辑器所在行不易定位，改为直接统计整页 chip 总数变化更稳。
  const ths = [...document.querySelectorAll('.ant-table-thead th')]
  const idx = ths.findIndex((th) => (th.textContent || '').trim() === '优先级')
  out.priorityChipTotal = rows.filter((tr) => tr.children[idx]?.querySelector('.select-chip')).length
  out.anyPlaceholder = !!document.querySelector('.select-cell-placeholder')
  out.dropdownGone = !document.querySelector('.ant-select-dropdown:not(.ant-select-dropdown-hidden)')
  return out
})()
