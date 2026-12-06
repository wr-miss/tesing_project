/**
 * Verifies the "no options" guide on single/multi select cells.
 * Defensive: every interaction is guarded and each section records its own
 * error, so a failure late in the walk still returns the earlier findings.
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
    if (!el) return false
    el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }))
    el.click()
    return true
  }
  if (!(await waitFor('.case-table-body-host .ant-table-row', 30000))) return { error: 'no rows' }
  await sleep(2500)

  const host = document.querySelector('.case-table-body-host')
  const body = host.querySelector('.ant-table-body')
  const heads = [...host.querySelectorAll('.ant-table-thead th')]
  const headerTexts = heads.map((h) => h.innerText.replace(/\s+/g, ' ').trim())
  const idxOf = (name) =>
    headerTexts.findIndex((t) => t.replace(/[▽▼\s]/g, '') === name)
  const caseRow = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')].find((r) =>
    (r.getAttribute('data-row-key') || '').startsWith('c-'),
  )
  const tds = caseRow ? [...caseRow.querySelectorAll('td')] : []
  const visibleDropdown = () =>
    [...document.querySelectorAll('.ant-select-dropdown')].find(
      (d) => !d.classList.contains('ant-select-dropdown-hidden'),
    )
  const out = { caseRowKey: caseRow?.getAttribute('data-row-key'), steps: {} }

  // ---------- 1) option-less field: 涉及版本 ----------
  try {
    const cell = tds[idxOf('涉及版本')]
    body.scrollLeft += cell.getBoundingClientRect().x - body.getBoundingClientRect().x - 120
    await sleep(300)
    out.steps.openCell = click(cell.querySelector('.copyable-cell'))
    await sleep(800)
    const dd = visibleDropdown()
    out.steps.emptyField = {
      dropdownAutoOpened: !!dd,
      guideText: dd ? dd.innerText.replace(/\s+/g, ' ').trim() : null,
      guideButtonFound: !!document.querySelector('.select-no-option .ant-btn'),
    }
  } catch (e) {
    out.steps.emptyFieldError = String(e)
  }

  // ---------- 2) click the guide button -> drawer ----------
  try {
    out.steps.guideClicked = click(document.querySelector('.select-no-option .ant-btn'))
    await sleep(1000)
    const drawer = document.querySelector('.ant-drawer')
    out.steps.afterGuide = {
      drawerFound: !!drawer,
      drawerOpen: !!document.querySelector('.ant-drawer-open'),
      drawerHeading: drawer ? drawer.innerText.replace(/\s+/g, ' ').trim().slice(0, 26) : null,
      editorClosed: !host.querySelector('.ant-select'),
      drawerRows: drawer ? drawer.querySelectorAll('.ant-table-row').length : 0,
    }
    click(document.querySelector('.ant-drawer-close'))
    await sleep(700)
    out.steps.drawerClosed = !document.querySelector('.ant-drawer-open')
  } catch (e) {
    out.steps.guideError = String(e)
  }

  // ---------- 3) field WITH options must behave normally ----------
  try {
    const cell = tds[idxOf('优先级')]
    body.scrollLeft += cell.getBoundingClientRect().x - body.getBoundingClientRect().x - 120
    await sleep(300)
    click(cell.querySelector('.copyable-cell'))
    await sleep(700)
    const sel = cell.querySelector('.ant-select')
    const rec = { selectAppeared: !!sel, dropdownAutoOpened: !!visibleDropdown() }
    if (sel) {
      click(sel.querySelector('.ant-select-selector'))
      await sleep(500)
      const dd = visibleDropdown()
      rec.optionCount = dd ? dd.querySelectorAll('.ant-select-item-option').length : 0
      rec.hasGuide = !!dd && !!dd.querySelector('.select-no-option')
    }
    out.steps.filledField = rec
  } catch (e) {
    out.steps.filledFieldError = String(e)
  }
  return out
})()
