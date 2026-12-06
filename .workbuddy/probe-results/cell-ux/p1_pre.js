// 探针1 预备：把「优先级」（**有**选项、且当前有值）的单元格打上 id，供 --click 真实点击。
// 目的：确认下拉底部出现「清空选择」，且**不再有**「输入文字即可新增选项」。
;(() => {
  const ths = [...document.querySelectorAll('.ant-table-thead th')]
  const idx = ths.findIndex((th) => (th.textContent || '').includes('优先级'))
  const rows = [...document.querySelectorAll('tr.ant-table-row')].filter((tr) =>
    tr.querySelector('.row-level-tag.level-case'),
  )
  // 找一个「已经有值」的用例行 —— 只有有值时「清空选择」才会出现
  const withValue = rows.filter((tr) => tr.children[idx]?.querySelector('.select-chip'))
  const cell = withValue.length ? withValue[0].children[idx] : null
  if (cell) {
    cell.id = 'probe-target'
    cell.setAttribute('data-probe', 'priority')
  }
  return {
    thIdx: idx,
    caseRows: rows.length,
    rowsWithPriorityValue: withValue.length,
    stamped: !!cell,
    cellText: cell ? (cell.textContent || '').trim().slice(0, 40) : null,
  }
})()
