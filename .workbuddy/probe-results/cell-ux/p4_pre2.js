// 探针4 预备（方案B）：找到「优先级已有值」的用例行 → 打 id → 打开下拉 →
// 再把「清空选择」按钮也打上 id。用 id 选择器点击（与探针1~3 同一条已验证可行的路径）。
// ⚠️ 会真的改数据：用完必须按返回的 caseId 还原原值。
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
  const caseId = Number(String(row.getAttribute('data-row-key') || '').replace(/^c-/, ''))
  if (display) display.click()
  await new Promise((r) => setTimeout(r, 1500))

  const btn = document.querySelector('.select-clear-row button')
  if (btn) btn.id = 'probe-clear'
  const r = btn ? btn.getBoundingClientRect() : null
  return {
    found: true,
    caseId,
    rowKey: row.getAttribute('data-row-key'),
    before,
    clearBtnStamped: !!btn,
    clearBtnRect: r ? { w: Math.round(r.width), h: Math.round(r.height), x: Math.round(r.left), y: Math.round(r.top) } : null,
  }
})()
