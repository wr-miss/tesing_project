/**
 * Diagnostic probe for "single/multi select cells in a case row cannot be chosen".
 * Walks: locate the 优先级 / 涉及端 column -> click a case-row cell ->
 * does the inline <Select> appear? -> open its dropdown -> does it list options?
 * -> pick the first option -> did the cell value change?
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
  const out = {}

  const heads = [...host.querySelectorAll('.ant-table-thead th')]
  out.headerTexts = heads.map((h) => h.innerText.replace(/\s+/g, ' ').trim())
  const idxOf = (name) => out.headerTexts.findIndex((t) => t.includes(name))
  out.idxPriority = idxOf('优先级')
  out.idxPlatforms = idxOf('涉及端')

  const caseRow = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')].find((r) =>
    (r.getAttribute('data-row-key') || '').startsWith('c-'),
  )
  out.caseRowKey = caseRow ? caseRow.getAttribute('data-row-key') : null
  if (!caseRow) return out

  const tds = [...caseRow.querySelectorAll('td')]
  out.tdCount = tds.length

  const testCell = async (name, idx) => {
    const res = { column: name, idx }
    if (idx < 0 || !tds[idx]) {
      res.error = 'no cell at index'
      return res
    }
    const cell = tds[idx]
    res.cellText = cell.innerText.replace(/\s+/g, ' ').trim().slice(0, 60)
    res.cellClass = String(cell.className).slice(0, 120)

    // scroll horizontally so the cell is inside the viewport, then hit-test
    const body = host.querySelector('.ant-table-body')
    if (body && cell) {
      const cr = cell.getBoundingClientRect()
      const br = body.getBoundingClientRect()
      if (cr.x < br.x || cr.right > br.right) {
        body.scrollLeft += cr.x - br.x - 60
        await sleep(300)
      }
    }

    const copyable = cell.querySelector('.copyable-cell')
    res.hasCopyable = !!copyable
    if (copyable) {
      click(copyable)
      await sleep(600)
    }

    const sel = cell.querySelector('.ant-select')
    res.selectAppeared = !!sel
    res.inputAppeared = !!cell.querySelector('.ant-input')
    if (!sel) {
      res.cellHtmlAfter = cell.innerHTML.replace(/\s+/g, ' ').slice(0, 260)
      return res
    }

    // open the dropdown
    const selector = sel.querySelector('.ant-select-selector') || sel
    click(selector)
    await sleep(500)
    const dropdowns = [...document.querySelectorAll('.ant-select-dropdown')]
    res.dropdownCount = dropdowns.length
    const visible = dropdowns.find((d) => !d.classList.contains('ant-select-dropdown-hidden'))
    res.dropdownVisible = !!visible
    if (visible) {
      const opts = [...visible.querySelectorAll('.ant-select-item-option')]
      res.optionCount = opts.length
      res.optionTexts = opts.slice(0, 6).map((o) => o.innerText.trim())
      if (opts.length) {
        click(opts[0])
        await sleep(700)
        res.afterPickCellText = cell.innerText.replace(/\s+/g, ' ').trim().slice(0, 60)
        res.selectStillMounted = !!cell.querySelector('.ant-select')
      }
    }
    return res
  }

  out.priority = await testCell('优先级', out.idxPriority)
  out.platforms = await testCell('涉及端', out.idxPlatforms)
  out.messages = [...document.querySelectorAll('.ant-message-notice')]
    .map((m) => m.innerText.trim())
    .slice(0, 5)

  return out
})()
