// 探针5：在一次 evaluate 里完成「打开编辑器 → 点清空选择 → 看结果」，
// 避开「两次 CDP 往返之间 portal 被重挂载」的竞态（探针的 --click 是两段式的，会撞上）。
// ⚠️ 会真的改数据：返回 caseId，跑完必须还原原值。
;(async () => {
  const ths = [...document.querySelectorAll('.ant-table-thead th')]
  const idx = ths.findIndex((th) => (th.textContent || '').trim() === '优先级')
  const rows = [...document.querySelectorAll('tr.ant-table-row')].filter((tr) =>
    tr.querySelector('.row-level-tag.level-case'),
  )
  const withValue = rows.filter((tr) => tr.children[idx]?.querySelector('.select-chip'))
  if (!withValue.length) return { found: false }

  const row = withValue[0]
  const caseId = Number(String(row.getAttribute('data-row-key') || '').replace(/^c-/, ''))
  const cell = row.children[idx]
  const display = cell.querySelector('.select-cell')
  const before = (display?.textContent || '').trim()

  display.click()
  await new Promise((r) => setTimeout(r, 1200))

  const btn = document.querySelector('.select-clear-row button')
  const btnText = (btn?.textContent || '').trim()
  if (btn) btn.click()
  await new Promise((r) => setTimeout(r, 1600))

  const cellAfter = document.querySelector(`tr[data-row-key="c-${caseId}"]`)?.children[idx]
  return {
    found: true,
    caseId,
    before,
    clearBtnText: btnText,
    clicked: !!btn,
    after: (cellAfter?.textContent || '').trim(),
    chipGone: !cellAfter?.querySelector('.select-chip'),
    placeholderShown: !!cellAfter?.querySelector('.select-cell-placeholder'),
    editorClosed: !cellAfter?.querySelector('.ant-select'),
  }
})()
