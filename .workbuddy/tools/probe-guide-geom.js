/**
 * Why is the guide dropdown absent from the screenshot?
 * Measures the dropdown's geometry/opacity, then neutralises antd's enter
 * animation so the post-probe screenshot reflects what a real user sees
 * (headless pages often never advance CSS enter animations, leaving
 * opacity:0 even though the DOM is present and correct).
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
  const headerTexts = [...host.querySelectorAll('.ant-table-thead th')].map((h) =>
    h.innerText.replace(/\s+/g, ' ').trim(),
  )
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
  if (!dd) return { dropdownFound: false }

  const cs = getComputedStyle(dd)
  const r = dd.getBoundingClientRect()
  const snap = {
    dropdownFound: true,
    className: String(dd.className).slice(0, 110),
    rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
    opacity: cs.opacity,
    visibility: cs.visibility,
    display: cs.display,
    transform: cs.transform,
    animationName: cs.animationName,
    inViewport: r.x >= 0 && r.y >= 0 && r.x < 1400 && r.y < 900,
  }

  // neutralise the enter animation so the screenshot shows real content
  const style = document.createElement('style')
  style.textContent =
    '.ant-select-dropdown{animation:none !important;opacity:1 !important;transform:none !important;}'
  document.head.appendChild(style)
  await sleep(300)
  const cs2 = getComputedStyle(dd)
  snap.afterNeutralise = { opacity: cs2.opacity, animationName: cs2.animationName }
  return snap
})()
