// 探针4 预备：找一个「优先级已有值」的用例行，记下它的 case id 与当前值，
// 然后用合成点击把它的下拉打开（这样 --click 就能专心地真实点击「清空选择」）。
// ⚠️ 本探针会真的改数据，跑完必须用返回的 rowKey 把值还原。
;(async () => {
  const ths = [...document.querySelectorAll('.ant-table-thead th')]
  const idx = ths.findIndex((th) => (th.textContent || '').trim() === '优先级')
  const rows = [...document.querySelectorAll('tr.ant-table-row')].filter((tr) =>
    tr.querySelector('.row-level-tag.level-case'),
  )
  const withValue = rows.filter((tr) => tr.children[idx]?.querySelector('.select-chip'))
  if (!withValue.length) return { found: false }
  const row = withValue[0]
  const cell = row.children[idx]
  const display = cell.querySelector('.select-cell')
  const before = (display?.textContent || '').trim()
  const rowKey = row.getAttribute('data-row-key') || ''
  if (display) display.click()
  await new Promise((r) => setTimeout(r, 1200))
  return {
    found: true,
    rowKey,
    caseId: Number(String(rowKey).replace(/^c-/, '')),
    thIdx: idx,
    before,
    clearBtnPresent: !!document.querySelector('.select-clear-row button'),
    clearBtnText: (document.querySelector('.select-clear-row button')?.textContent || '').trim(),
  }
})()
