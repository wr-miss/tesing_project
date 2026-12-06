/**
 * Confirms the destination of the no-options guide is actually usable:
 * open the drawer via the guide button and list the fields it renders.
 * Leaves the drawer OPEN so the post-probe screenshot shows it.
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
  const idxV = headerTexts.findIndex((t) => t.replace(/[▽▼\s]/g, '') === '涉及版本')
  const caseRow = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')].find((r) =>
    (r.getAttribute('data-row-key') || '').startsWith('c-'),
  )
  const cell = [...caseRow.querySelectorAll('td')][idxV]
  body.scrollLeft += cell.getBoundingClientRect().x - body.getBoundingClientRect().x - 120
  await sleep(300)
  click(cell.querySelector('.copyable-cell'))
  await sleep(800)
  click(document.querySelector('.select-no-option .ant-btn'))

  // give the drawer time to fetch /column-settings and render
  await waitFor('.ant-drawer-open .ant-table-row', 8000)
  await sleep(600)

  const drawer = document.querySelector('.ant-drawer')
  const rows = drawer ? [...drawer.querySelectorAll('.ant-table-row')] : []
  return {
    drawerOpen: !!document.querySelector('.ant-drawer-open'),
    drawerRowCount: rows.length,
    fieldNames: rows.map((r) => r.querySelector('td:nth-child(2)')?.innerText.trim()).filter(Boolean),
    optionCells: rows.map((r) => {
      const name = r.querySelector('td:nth-child(2)')?.innerText.trim()
      const type = r.querySelector('td:nth-child(3)')?.innerText.trim()
      const opt = r.querySelector('td:nth-child(5)')?.innerText.trim()
      return `${name}/${type}/${opt}`
    }),
    heading: drawer ? drawer.innerText.split('\n')[1]?.trim().slice(0, 40) : null,
  }
})()
