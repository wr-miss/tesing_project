/**
 * 诊断：多选单元格点击后编辑器为什么没挂上。
 * 对照「涉及端（有选项的 multi）」和「涉及版本（空选项的 multi）」两列。
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const out = { columns: [] }

  const colIndex = (name) =>
    Array.from(document.querySelectorAll('.ant-table-thead th')).findIndex((th) =>
      (th.innerText || '').trim().startsWith(name),
    )

  for (const name of ['涉及版本', '涉及端']) {
    const idx = colIndex(name)
    const rec = { name, idx }
    const row = Array.from(document.querySelectorAll('.ant-table-tbody tr.ant-table-row')).find(
      (tr) => {
        const c = tr.querySelectorAll('td')[idx]?.querySelector('.select-cell')
        return c && c.classList.contains('is-editable')
      },
    )
    rec.foundRow = !!row
    if (!row) {
      out.columns.push(rec)
      continue
    }
    const cell = row.querySelectorAll('td')[idx].querySelector('.select-cell')
    rec.cellClass = cell.className
    rec.cellText = (cell.textContent || '').trim().slice(0, 40)

    cell.click()
    await sleep(800)

    const visibleDd = Array.from(document.querySelectorAll('.ant-select-dropdown')).filter(
      (d) => !d.classList.contains('ant-select-dropdown-hidden'),
    )
    rec.afterClick = {
      // 编辑器是否在单元格里挂上
      selectInCell: !!row.querySelectorAll('td')[idx].querySelector('.ant-select'),
      selectorCount: document.querySelectorAll('.ant-select-selector').length,
      searchInputCount: document.querySelectorAll('.ant-select-selection-search-input')
        .length,
      activeElement: document.activeElement?.className || document.activeElement?.tagName,
      visibleDropdowns: visibleDd.length,
      dropdownBody: visibleDd[0]?.textContent?.trim().slice(0, 60) ?? null,
      cellHtml: (row.querySelectorAll('td')[idx].innerHTML || '').slice(0, 220),
    }
    // 关掉，别影响下一列
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await sleep(500)
    out.columns.push(rec)
  }
  return out
})()
