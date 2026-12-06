/**
 * Injected BEFORE any page script runs (Page.addScriptToEvaluateOnNewDocument).
 * Records when key UI milestones first appear, plus main-thread long tasks, so
 * the later probe can report real perceived start-up cost.
 */
;(() => {
  const t0 = performance.now()
  const timing = {
    navigationStart: 0,
    firstPaint: null,
    firstContentfulPaint: null,
    appShell: null,
    sider: null,
    navRows: null,
    caseTableHost: null,
    tableRows8: null,
    longTasks: [],
  }
  window.__PROBE_TIMING = timing

  try {
    performance.getEntriesByType('paint').forEach((p) => {
      if (p.name === 'first-paint') timing.firstPaint = Math.round(p.startTime)
      if (p.name === 'first-contentful-paint') timing.firstContentfulPaint = Math.round(p.startTime)
    })
  } catch {
    /* ignore */
  }

  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        timing.longTasks.push(Math.round(entry.duration))
      }
    }).observe({ entryTypes: ['longtask'] })
  } catch {
    /* longtask unsupported */
  }

  const milestones = [
    ['appShell', () => !!document.querySelector('.app-shell')],
    ['sider', () => !!document.querySelector('.app-sider')],
    ['navRows', () => document.querySelectorAll('.nav-req-row').length > 0],
    ['caseTableHost', () => !!document.querySelector('.case-table-body-host')],
    [
      'tableRows8',
      // 兼容 antd 虚拟表格（div.ant-table-row）与普通表格（tbody tr）
      () => document.querySelectorAll('.case-table-body-host tbody tr, .case-table-body-host .ant-table-row').length >= 8,
    ],
  ]

  const tick = () => {
    const now = performance.now() - t0
    let pending = false
    for (const [name, test] of milestones) {
      if (timing[name] != null) continue
      if (test()) timing[name] = Math.round(now)
      else pending = true
    }
    if (pending) setTimeout(tick, 40)
  }
  tick()
})()
