/**
 * Probe: report what actually rendered, for debugging selector/timing issues.
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const started = performance.now()
  let waited = 0
  while (waited < 30000) {
    if (document.querySelector('.case-table-body-host') || document.querySelector('.app-sider')) break
    await sleep(250)
    waited = performance.now() - started
  }
  const nav = performance.getEntriesByType('navigation')[0]
  return {
    waitedMs: Math.round(waited),
    tti: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
    loadEventMs: nav ? Math.round(nav.loadEventEnd) : null,
    hasAppShell: !!document.querySelector('.app-shell'),
    hasSider: !!document.querySelector('.app-sider'),
    hasProjectSelect: !!document.querySelector('.app-sider-project'),
    antSelectCount: document.querySelectorAll('.ant-select').length,
    resourceCount: performance.getEntriesByType('resource').length,
    selectClasses: [...document.querySelectorAll('.app-sider *')]
      .slice(0, 0)
      .concat([...document.querySelectorAll('[class*="ant-select"]')].slice(0, 6).map((e) => e.className)),
    bodyTextHead: (document.body.innerText || '').replace(/\s+/g, ' ').slice(0, 300),
  }
})()
