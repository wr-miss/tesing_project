(async () => {
  const st = document.createElement('style')
  st.textContent = `.ant-select-dropdown,.ant-modal,.ant-drawer{animation:none!important;transition:none!important;opacity:1!important}`
  document.head.appendChild(st)

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  await sleep(600)
  const outer = Array.from(document.querySelectorAll('.app-main-header .ant-segmented-item')).find(
    (e) => (e.textContent || '').trim() === '执行',
  )
  if (outer) outer.click()
  await sleep(2500)

  const txt = (el) => (el ? (el.textContent || '').trim() : null)
  const rows = Array.from(document.querySelectorAll('.exec-detail-table .ant-table-tbody > tr')).filter(
    (r) => !r.classList.contains('ant-table-measure-row'),
  )
  const out = { rowCount: rows.length }

  const first = rows[0]
  if (first) {
    const resultCell = first.children[2]
    out.resultCellText = txt(resultCell)
    out.resultCellHTML = resultCell ? resultCell.innerHTML.slice(0, 700) : null

    // 逐个候选类名探测，用事实说话
    const cands = [
      '.ant-select-selection-item',
      '.ant-select-selection-wrap',
      '.ant-select-selector',
      '.ant-select',
      '.ant-select-input',
    ]
    out.classProbe = {}
    for (const c of cands) {
      out.classProbe[c] = resultCell ? resultCell.querySelectorAll(c).length : -1
    }
    out.documentWideSelectionItem = document.querySelectorAll('.ant-select-selection-item').length
  }
  return out
})()
