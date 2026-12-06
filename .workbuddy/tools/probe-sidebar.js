/**
 * Sidebar probe: measures the visual gap between an expanded group name and the
 * first requirement row beneath it, plus the computed paddings that produce it.
 *
 * The complaint is "after expanding a group, the group name sits too far from
 * the requirement list below it". To tune CSS against real numbers instead of
 * guessing antd's internals (class names changed between v5 and v6), this dumps
 * the actual padding chain: header -> panel -> body -> row.
 */
(async () => {
  const waitFor = async (sel, timeoutMs) => {
    const t0 = Date.now()
    while (Date.now() - t0 < timeoutMs) {
      if (document.querySelector(sel)) return true
      await new Promise((r) => setTimeout(r, 200))
    }
    return false
  }
  if (!(await waitFor('.side-nav-list', 30000))) return { error: 'side-nav-list not found' }

  // 确保至少有一个分组是展开的，否则量不到「分组名 → 需求行」的间距
  const headers = [...document.querySelectorAll('.side-nav-list .ant-collapse-header')]
  if (headers.length && !document.querySelector('.side-nav-list .nav-req-row')) {
    headers[0].click()
    await new Promise((r) => setTimeout(r, 500))
  }

  const item = document.querySelector('.side-nav-list .ant-collapse-item')
  if (!item) {
    return {
      error: 'no collapse item found',
      navHtml: (document.querySelector('.side-nav-list')?.innerHTML || '').slice(0, 1200),
    }
  }

  const box = (el) => {
    if (!el) return null
    const c = getComputedStyle(el)
    const r = el.getBoundingClientRect()
    return {
      cls: typeof el.className === 'string' ? el.className : el.tagName,
      padding: `${c.paddingTop} ${c.paddingRight} ${c.paddingBottom} ${c.paddingLeft}`,
      margin: `${c.marginTop} ${c.marginRight} ${c.marginBottom} ${c.marginLeft}`,
      height: Math.round(r.height),
    }
  }

  const header = item.querySelector('.ant-collapse-header')
  const rows = [...item.querySelectorAll('.nav-req-row')]
  // v6 用 -panel/-body，v5 用 -content/-content-box，两者都试
  const panel = item.querySelector('.ant-collapse-panel, .ant-collapse-content')
  const body = item.querySelector('.ant-collapse-body, .ant-collapse-content-box')

  const out = {
    project: (document.querySelector('.app-sider-project .ant-select-selection-item')?.textContent || '').trim(),
    groupCount: document.querySelectorAll('.side-nav-list .ant-collapse-item').length,
    headerText: (header?.innerText || '').trim(),
    headerStyle: box(header),
    panelStyle: box(panel),
    bodyStyle: box(body),
    rowCount: rows.length,
    firstRowText: (rows[0]?.innerText || '').trim().slice(0, 20),
    rowStyle: box(rows[0]),
    secondRowStyle: box(rows[1]),
  }

  const rectOf = (el) => (el ? el.getBoundingClientRect() : null)
  const hr = rectOf(header)
  const r0 = rectOf(rows[0])
  const r1 = rectOf(rows[1])
  if (hr && r0) out.gapHeaderBottom_to_firstRowTop = Math.round(r0.top - hr.bottom)
  if (r0 && r1) out.gapRow_to_row = Math.round(r1.top - r0.bottom)
  if (body) {
    const br = rectOf(body)
    if (hr) out.gapHeaderBottom_to_bodyTop = Math.round(br.top - hr.bottom)
  }

  out.htmlHead = item.innerHTML.slice(0, 900)
  return out
})()
