/**
 * Pseudo-element overlay check.
 * elementsFromPoint() cannot see ::before / ::after, so an overlay drawn that
 * way blocks real mouse clicks while synthetic .click() still works. antd's
 * frozen-column shadows are ::after pseudo-elements - verify pointer-events.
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

  const pseudo = (el) => {
    const a = getComputedStyle(el, '::after')
    const b = getComputedStyle(el, '::before')
    const r = el.getBoundingClientRect()
    return {
      cls: String(el.className).slice(0, 130),
      rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
      after: {
        content: a.content,
        pointerEvents: a.pointerEvents,
        position: a.position,
        width: a.width,
        height: a.height,
        zIndex: a.zIndex,
        boxShadow: String(a.boxShadow).slice(0, 70),
      },
      before: {
        content: b.content,
        pointerEvents: b.pointerEvents,
        position: b.position,
        width: b.width,
        height: b.height,
        zIndex: b.zIndex,
      },
    }
  }

  const out = { targets: {} }
  const add = (label, el) => {
    if (el) out.targets[label] = pseudo(el)
  }

  add('header-selection-th', host.querySelector('.ant-table-thead .ant-table-selection-column'))
  const caseRow = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')].find((r) =>
    (r.getAttribute('data-row-key') || '').startsWith('c-'),
  )
  if (caseRow) {
    add('body-selection-td', caseRow.querySelector('.ant-table-selection-column'))
    const tds = [...caseRow.querySelectorAll('td')]
    add('body-fix-start-td', tds.find((t) => t.className.includes('fix-start')))
    add('body-fix-end-td', tds.find((t) => t.className.includes('fix-end')))
    add('body-normal-td', tds.find((t) => t.className === 'ant-table-cell'))
  }

  // Does the selection column's sticky position overlap the next column?
  const selTd = caseRow?.querySelector('.ant-table-selection-column')
  const nextTd = selTd?.nextElementSibling
  if (selTd && nextTd) {
    const a = selTd.getBoundingClientRect()
    const b = nextTd.getBoundingClientRect()
    out.overlap = {
      selectionRight: Math.round(a.right),
      nextLeft: Math.round(b.left),
      overlaps: a.right > b.left + 0.5,
    }
  }
  return out
})()
