/**
 * Tests every single/multi select column in a case row.
 * A field whose options list is empty renders a Select you cannot choose
 * anything from - that is a "cannot select" experience for the user.
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const waitFor = async (sel, timeoutMs) => {
    const t0 = Date.now()
    while (Date.now() - t0 < timeoutMs) {
      if (document.querySelector(sel)) return true
      await sleep(200)
    }
    return false
  }
  const click = (el) => {
    el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }))
    el.click()
  }
  if (!(await waitFor('.case-table-body-host .ant-table-row', 30000))) return { error: 'no rows' }
  await sleep(2500)

  const host = document.querySelector('.case-table-body-host')
  const body = host.querySelector('.ant-table-body')
  const heads = [...host.querySelectorAll('.ant-table-thead th')]
  const headerTexts = heads.map((h) => h.innerText.replace(/\s+/g, ' ').trim())

  const caseRow = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')].find((r) =>
    (r.getAttribute('data-row-key') || '').startsWith('c-'),
  )
  const tds = caseRow ? [...caseRow.querySelectorAll('td')] : []
  const out = { caseRowKey: caseRow?.getAttribute('data-row-key'), results: [] }

  const names = ['优先级', '涉及端', '涉及版本', '测试结果', '所属模块', '更新人', '创建人']
  for (const name of names) {
    const idx = headerTexts.findIndex((t) => t.replace(/[▽▼\s]/g, '') === name)
    const rec = { column: name, idx }
    const cell = idx >= 0 ? tds[idx] : null
    if (!cell) {
      rec.error = 'cell not found'
      out.results.push(rec)
      continue
    }
    body.scrollLeft += cell.getBoundingClientRect().x - body.getBoundingClientRect().x - 120
    await sleep(250)
    rec.before = cell.innerText.replace(/\s+/g, ' ').trim().slice(0, 30)

    const copy = cell.querySelector('.copyable-cell')
    if (copy) {
      click(copy)
      await sleep(550)
    }
    const sel = cell.querySelector('.ant-select')
    rec.selectAppeared = !!sel
    if (sel) {
      rec.selectDisabled = sel.classList.contains('ant-select-disabled')
      click(sel.querySelector('.ant-select-selector') || sel)
      await sleep(450)
      const dd = [...document.querySelectorAll('.ant-select-dropdown')].find(
        (d) => !d.classList.contains('ant-select-dropdown-hidden'),
      )
      const opts = dd ? [...dd.querySelectorAll('.ant-select-item-option')] : []
      rec.optionCount = opts.length
      rec.optionTexts = opts.slice(0, 5).map((o) => o.innerText.trim())
      rec.emptyState = dd ? (dd.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 60) : null
      if (opts.length) {
        click(opts[0])
        await sleep(600)
        rec.afterPick = cell.innerText.replace(/\s+/g, ' ').trim().slice(0, 30)
      } else {
        rec.afterPick = null
      }
    }
    document.body.click()
    await sleep(250)
    out.results.push(rec)
  }
  return out
})()
