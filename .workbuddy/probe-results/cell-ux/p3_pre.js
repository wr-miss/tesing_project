// 探针3 预备：把「备注」（可挂截图）的**整个单元格**打上 id，供 --click 真实点击。
// 目的：确认点一下这格之后，选中态可见、且截图条没有被文本编辑态卸载掉。
;(() => {
  const ths = [...document.querySelectorAll('.ant-table-thead th')]
  const idx = ths.findIndex((th) => (th.textContent || '').trim() === '备注')
  const rows = [...document.querySelectorAll('tr.ant-table-row')].filter((tr) =>
    tr.querySelector('.row-level-tag.level-case'),
  )
  const cell = rows.length ? rows[0].children[idx]?.querySelector('.attach-cell') : null
  if (cell) {
    cell.id = 'probe-target'
    cell.setAttribute('data-probe', 'remark')
  }
  return {
    thIdx: idx,
    caseRows: rows.length,
    stamped: !!cell,
    stripBeforeClick: cell ? !!cell.querySelector('.attach-zone') : null,
    targetBeforeClick: document.querySelectorAll('.attach-cell.is-target').length,
  }
})()
