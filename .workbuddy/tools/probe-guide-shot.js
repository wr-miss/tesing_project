/**
 * Leaves the no-options guide dropdown OPEN so the post-probe screenshot
 * shows the fix. Minimal and defensive.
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
  const idx = headerTexts.findIndex((t) => t.replace(/[▽▼\s]/g, '') === '所属模块')
  const caseRow = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')].find((r) =>
    (r.getAttribute('data-row-key') || '').startsWith('c-'),
  )
  const cell = [...caseRow.querySelectorAll('td')][idx]
  body.scrollLeft += cell.getBoundingClientRect().x - body.getBoundingClientRect().x - 160
  await sleep(350)
  click(cell.querySelector('.copyable-cell'))
  await sleep(1200)
  const dd = [...document.querySelectorAll('.ant-select-dropdown')].find(
    (d) => !d.classList.contains('ant-select-dropdown-hidden'),
  )
  return {
    column: '所属模块',
    dropdownVisible: !!dd,
    text: dd ? dd.innerText.replace(/\s+/g, ' ').trim() : null,
    cellScreenPos: {
      x: Math.round(cell.getBoundingClientRect().x),
      y: Math.round(cell.getBoundingClientRect().y),
    },
  }
})()
