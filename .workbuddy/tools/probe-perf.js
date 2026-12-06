/**
 * Perf probe: measures frame pacing while scrolling the case table.
 *
 * Run through browser-probe.mjs via --eval-file. The page must already show the
 * case table (project + requirement selected, expand depth = all).
 *
 * Reports row count, the scroll container geometry, and frame-interval stats
 * for a burst of vertical scrolls. Long frames (> 32 ms) indicate that work is
 * being done per scroll event — e.g. a full React re-render of the table.
 */
(async () => {
  // 后端若正在热重载（uvicorn --reload），页面首次拉数据会失败、表格不出现。
  // 先轮询等待表格挂载，避免把「服务端重启」误读成「前端渲染失败」。
  const waitFor = async (sel, timeoutMs) => {
    const t0 = Date.now()
    while (Date.now() - t0 < timeoutMs) {
      if (document.querySelector(sel)) return true
      await new Promise((r) => setTimeout(r, 200))
    }
    return false
  }
  if (!(await waitFor('.case-table-body-host', 30000))) {
    return {
      error: 'case-table-body-host not found within 30s',
      waitTiming: window.__PROBE_TIMING ?? null,
      bodyTextHead: (document.body?.innerText || '').slice(0, 200),
    }
  }

  const host = document.querySelector('.case-table-body-host')
  if (!host) return { error: 'case-table-body-host not found' }

  // 数据（用例行）也要等到，否则会测到空表
  await waitFor('.case-table-body-host tbody tr, .case-table-body-host .ant-table-row', 30000)
  // 首屏全量渲染是单个超长任务（可长达数秒）。等它彻底结束再测滚动，
  // 否则量到的是「渲染仍在进行中」的滚动，帧率会被严重低估。
  await new Promise((r) => setTimeout(r, 4000))

  const near = (a, b) => Math.abs(a - b) < 2
  const pick = (el) => {
    const box = el.getBoundingClientRect()
    return {
      sel: el.className && typeof el.className === 'string' ? el.className.slice(0, 80) : el.tagName,
      scrollW: el.scrollWidth,
      clientW: el.clientWidth,
      scrollH: el.scrollHeight,
      clientH: el.clientHeight,
      boxH: Math.round(box.height),
      canScrollY: el.scrollHeight > el.clientHeight + 4,
      canScrollX: el.scrollWidth > el.clientWidth + 4,
    }
  }
  const all = [host, ...host.querySelectorAll('*')]
  const vCandidates = all.filter((el) => el.scrollHeight > el.clientHeight + 4).map(pick)
  const hCandidates = all.filter((el) => el.scrollWidth > el.clientWidth + 4).map(pick)
  vCandidates.sort((a, b) => b.scrollH - b.clientH - (a.scrollH - a.clientH))
  hCandidates.sort((a, b) => b.scrollW - b.clientW - (a.scrollW - a.clientW))

  const vEl = all
    .filter((el) => el.scrollHeight > el.clientHeight + 4)
    .sort((a, b) => b.scrollHeight - a.scrollHeight)[0]

  // antd 虚拟表格用 div.ant-table-row 渲染（非 tbody tr），两种都统计
  const rows = host.querySelectorAll('tbody tr, .ant-table-row').length
  const cells = host.querySelectorAll('tbody td, .ant-table-row > .ant-table-cell').length
  const result = {
    startupTiming: window.__PROBE_TIMING ?? null,
    project: (document.querySelector('.app-sider-project .ant-select-selection-item')?.textContent || '').trim(),
    headerTitle: (document.querySelector('.app-main-header-title')?.textContent || '').trim(),
    rows,
    cells,
    domNodesInHost: host.querySelectorAll('*').length,
    verticalScrollCandidates: vCandidates.slice(0, 3),
    horizontalScrollCandidates: hCandidates.slice(0, 3),
  }

  if (!vEl) return { ...result, error: 'no vertical scroller found' }

  const statsOf = (frames) => {
    if (!frames.length) return null
    const sorted = [...frames].sort((a, b) => a - b)
    const at = (p) => Math.round(sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))] * 10) / 10
    return {
      frames: frames.length,
      avg: Math.round((frames.reduce((a, b) => a + b, 0) / frames.length) * 10) / 10,
      p50: at(0.5),
      p95: at(0.95),
      max: Math.round(Math.max(...frames) * 10) / 10,
      over32ms: frames.filter((f) => f > 32).length,
      over50ms: frames.filter((f) => f > 50).length,
    }
  }

  const burst = async (element, axis, steps) => {
    const frames = []
    let last = performance.now()
    let running = true
    const tick = (t) => {
      frames.push(t - last)
      last = t
      if (running) requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
    const span =
      axis === 'y' ? element.scrollHeight - element.clientHeight : element.scrollWidth - element.clientWidth
    // wall-clock timing: immune to renderer clock quirks under headless
    const wallStart = Date.now()
    let rendered = 0
    for (let i = 1; i <= steps; i++) {
      const next = Math.round((span * i) / steps)
      if (axis === 'y') element.scrollTop = next
      else element.scrollLeft = next
      await new Promise((r) => requestAnimationFrame(r))
      rendered++
    }
    const wallMs = Date.now() - wallStart
    running = false
    const stats = statsOf(frames.slice(1))
    return {
      steps,
      renderedFrames: rendered,
      wallMs,
      fps: Math.round((rendered / (wallMs / 1000)) * 10) / 10,
      msPerStep: Math.round((wallMs / steps) * 10) / 10,
      ...stats,
    }
  }

  result.vertical = await burst(vEl, 'y', 40)
  // scroll left/right on the same element the user actually drags: the table
  // body is the only node that scrolls on both axes.
  result.horizontal = await burst(vEl, 'x', 40)

  // reset scroll position for screenshots
  vEl.scrollTop = 0
  vEl.scrollLeft = 0
  return result
})()
