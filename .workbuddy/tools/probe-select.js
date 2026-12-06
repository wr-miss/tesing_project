/**
 * Diagnostic probe for the "case row checkbox cannot be selected" report.
 * Reports:
 *  - the selection column geometry and computed pointer-events
 *  - a hit-test at the checkbox centre (what element actually receives the click)
 *  - the result of programmatically clicking a case-row checkbox
 *  - how many row checkboxes exist / how many are disabled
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
  if (!(await waitFor('.case-table-body-host .ant-table-row', 30000))) return { error: 'no rows' }
  await sleep(2500)

  const host = document.querySelector('.case-table-body-host')
  const toolbar = document.querySelector('.case-table-toolbar')
  const out = { toolbarExists: !!toolbar }

  const rows = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')]
  out.rowCount = rows.length
  out.rowKeys = rows.slice(0, 6).map((r) => r.getAttribute('data-row-key'))

  const headCb = host.querySelector(
    '.ant-table-thead .ant-table-selection-column input[type=checkbox]',
  )
  out.headerCheckbox = headCb ? { disabled: headCb.disabled, checked: headCb.checked } : null

  const caseRow = rows.find((r) => (r.getAttribute('data-row-key') || '').startsWith('c-'))
  out.caseRowKey = caseRow ? caseRow.getAttribute('data-row-key') : null
  out.caseRowClasses = caseRow ? caseRow.className : null

  const describe = (el) => {
    if (!el) return null
    const r = el.getBoundingClientRect()
    return {
      tag: el.tagName,
      className: String(el.className).slice(0, 140),
      pointerEvents: getComputedStyle(el).pointerEvents,
      rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
    }
  }

  if (caseRow) {
    const cell = caseRow.querySelector('.ant-table-selection-column')
    const cb = caseRow.querySelector('.ant-table-selection-column input[type=checkbox]')
    out.selectionCell = describe(cell)
    out.checkbox = cb
      ? { disabled: cb.disabled, checked: cb.checked, ...describe(cb) }
      : { exists: false }

    if (cb) {
      const r = cb.getBoundingClientRect()
      const cx = r.x + r.width / 2
      const cy = r.y + r.height / 2
      const top = document.elementFromPoint(cx, cy)
      const chain = []
      let el = top
      for (let i = 0; i < 6 && el; i++) {
        chain.push(el.tagName + '.' + String(el.className).split(' ').filter(Boolean).slice(0, 3).join('.'))
        el = el.parentElement
      }
      out.hitTestCentre = {
        cx: Math.round(cx),
        cy: Math.round(cy),
        topTag: top ? top.tagName : null,
        topClass: top ? String(top.className).slice(0, 140) : null,
        resolvesToThisCheckbox: !!(top && top.closest && top.closest('input[type=checkbox]') === cb),
        chain,
      }
    }
  }

  // programmatic click on a case-row checkbox
  if (caseRow) {
    const box =
      caseRow.querySelector('.ant-table-selection-column .ant-checkbox') ||
      caseRow.querySelector('.ant-table-selection-column input[type=checkbox]')
    if (box) {
      box.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
      box.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }))
      box.click()
      await sleep(800)
      const cb2 = caseRow.querySelector('.ant-table-selection-column input[type=checkbox]')
      out.afterClick = {
        checked: cb2 ? cb2.checked : null,
        rowClasses: caseRow.className,
        selectedRowCount: host.querySelectorAll('.ant-table-row-selected').length,
        toolbarText: toolbar ? toolbar.innerText.replace(/\s+/g, ' ').trim() : null,
      }
    }
  }

  // select-type editor cells inside case rows
  out.selectCellsInBody = host.querySelectorAll('.ant-table-tbody .ant-select').length
  out.rowCheckboxTotal = host.querySelectorAll(
    '.ant-table-tbody .ant-table-selection-column input[type=checkbox]',
  ).length
  out.rowCheckboxDisabled = host.querySelectorAll(
    '.ant-table-tbody .ant-table-selection-column input[type=checkbox][disabled]',
  ).length

  return out
})()
