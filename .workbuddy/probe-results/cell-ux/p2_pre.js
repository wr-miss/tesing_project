// 探针2 预备：把「所属模块」（**没有**任何选项）的单元格打上 id。
// 目的：确认这种情况下的空状态是「引导去表头设置」，而不是一个大空白。
;(() => {
  const ths = [...document.querySelectorAll('.ant-table-thead th')]
  const idx = ths.findIndex((th) => (th.textContent || '').includes('所属模块'))
  const rows = [...document.querySelectorAll('tr.ant-table-row')].filter((tr) =>
    tr.querySelector('.row-level-tag.level-case'),
  )
  const cell = rows.length ? rows[0].children[idx] : null
  if (cell) {
    cell.id = 'probe-target'
    cell.setAttribute('data-probe', 'module')
  }
  return {
    thIdx: idx,
    caseRows: rows.length,
    stamped: !!cell,
    cellText: cell ? (cell.textContent || '').trim().slice(0, 40) : null,
  }
})()
