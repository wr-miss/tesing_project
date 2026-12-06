// 诊断：点开优先级编辑器后，把下拉与「清空选择」按钮的真实几何打出来
;(async () => {
  const rect = (el) => {
    if (!el) return null
    const r = el.getBoundingClientRect()
    return { w: Math.round(r.width), h: Math.round(r.height), x: Math.round(r.left), y: Math.round(r.top) }
  }
  const ths = [...document.querySelectorAll('.ant-table-thead th')]
  const idx = ths.findIndex((th) => (th.textContent || '').trim() === '优先级')
  const rows = [...document.querySelectorAll('tr.ant-table-row')].filter((tr) =>
    tr.querySelector('.row-level-tag.level-case'),
  )
  const withValue = rows.filter((tr) => tr.children[idx]?.querySelector('.select-chip'))
  if (!withValue.length) return { found: false }
  const display = withValue[0].children[idx].querySelector('.select-cell')
  if (display) display.click()
  await new Promise((r) => setTimeout(r, 1500))

  const dropdowns = [...document.querySelectorAll('.ant-select-dropdown')]
  const unscoped = document.querySelector('.select-clear-row button')
  const scoped = document.querySelector('.ant-select-dropdown:not(.ant-select-dropdown-hidden) .select-clear-row button')
  const rowDiv = document.querySelector('.select-clear-row')

  return {
    dropdownCount: dropdowns.length,
    dropdowns: dropdowns.map((d) => ({
      cls: d.className,
      display: getComputedStyle(d).display,
      rect: rect(d),
      hasClearRow: !!d.querySelector('.select-clear-row'),
    })),
    clearRowRect: rect(rowDiv),
    clearRowDisplay: rowDiv ? getComputedStyle(rowDiv).display : null,
    unscopedBtnRect: rect(unscoped),
    unscopedBtnDisplay: unscoped ? getComputedStyle(unscoped).display : null,
    scopedBtnFound: !!scoped,
    scopedBtnRect: rect(scoped),
  }
})()
