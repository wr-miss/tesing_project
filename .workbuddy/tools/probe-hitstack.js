/**
 * Hit-stack probe: is anything overlaying the clickable controls?
 * Synthetic .click() bypasses hit-testing, so a transparent overlay can make
 * programmatic probes pass while real mouse clicks fail. elementsFromPoint
 * returns the full stack, revealing any element sitting above the target.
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
  const body = host.querySelector('.ant-table-body')
  const out = {}

  const stackAt = (x, y) =>
    document.elementsFromPoint(x, y).slice(0, 7).map((el) => {
      const cs = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      return {
        tag: el.tagName,
        cls: String(el.className).slice(0, 110),
        z: cs.zIndex,
        pos: cs.position,
        pe: cs.pointerEvents,
        bg: cs.backgroundColor,
        rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
      }
    })

  const heads = [...host.querySelectorAll('.ant-table-thead th')]
  const headerTexts = heads.map((h) => h.innerText.replace(/\s+/g, ' ').trim())
  const idxPriority = headerTexts.findIndex((t) => t.includes('优先级'))
  const idxPlatforms = headerTexts.findIndex((t) => t.includes('涉及端'))
  out.headerTexts = headerTexts
  out.idxPriority = idxPriority
  out.idxPlatforms = idxPlatforms

  const caseRow = [...host.querySelectorAll('.ant-table-tbody .ant-table-row')].find((r) =>
    (r.getAttribute('data-row-key') || '').startsWith('c-'),
  )
  if (!caseRow) return out
  out.caseRowKey = caseRow.getAttribute('data-row-key')
  const tds = [...caseRow.querySelectorAll('td')]

  const probeCell = (name, idx) => {
    const cell = tds[idx]
    if (!cell) return { column: name, error: 'no cell' }
    const r = cell.getBoundingClientRect()
    const br = body.getBoundingClientRect()
    return {
      column: name,
      cellRect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
      insideBodyViewport: r.x >= br.x - 1 && r.x < br.right,
      bodyScrollLeft: Math.round(body.scrollLeft),
      stack: r.width > 0 && r.x >= br.x - 1 && r.x < br.right
        ? stackAt(r.x + Math.min(r.width / 2, 40), r.y + 14)
        : null,
    }
  }

  out.beforeScrollPriority = probeCell('优先级', idxPriority)

  // scroll so the priority column is comfortably inside the body viewport
  if (tds[idxPriority]) {
    const r = tds[idxPriority].getBoundingClientRect()
    const br = body.getBoundingClientRect()
    body.scrollLeft += r.x - br.x - 120
    await sleep(400)
  }
  out.afterScrollPriority = probeCell('优先级', idxPriority)
  out.afterScrollPlatforms = probeCell('涉及端', idxPlatforms)

  // the selection checkbox of the case row (sticky left column)
  const cb = caseRow.querySelector('.ant-table-selection-column input[type=checkbox]')
  if (cb) {
    const r = cb.getBoundingClientRect()
    out.checkboxStack = {
      rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
      stack: stackAt(r.x + r.width / 2, r.y + r.height / 2),
    }
  }

  // does the right-fixed 操作 column overlay a wide area?
  const opCell = tds[tds.length - 1]
  if (opCell) {
    const r = opCell.getBoundingClientRect()
    out.opCell = {
      cls: String(opCell.className).slice(0, 140),
      rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
    }
  }
  return out
})()
