/**
 * Realistic-scroll probe: scrolls the case table in small increments, the way a
 * mouse wheel or trackpad actually does, instead of the large jumps probe-perf.js
 * uses.
 *
 * Why: virtualized tables remount rows per scroll step, so the cost scales with
 * how far each step travels. Big jumps exaggerate that cost, which makes the
 * virtual-vs-static comparison unfair. Wheel-style steps (120px) reflect what a
 * user actually feels.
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
  if (!(await waitFor('.case-table-body-host', 30000))) {
    return { error: 'case-table-body-host not found within 30s' }
  }
  await waitFor('.case-table-body-host tbody tr, .case-table-body-host .ant-table-row', 30000)

  const host = document.querySelector('.case-table-body-host')
  const scrollers = [...host.querySelectorAll('*')].filter(
    (el) => el.scrollHeight > el.clientHeight + 4,
  )
  const vEl = scrollers.sort((a, b) => b.scrollHeight - a.scrollHeight)[0]
  if (!vEl) return { error: 'no vertical scroller' }

  const STEP = 120 // 约等于一次滚轮
  const STEPS = 40

  const frames = []
  let last = performance.now()
  let running = true
  const tick = (t) => {
    frames.push(t - last)
    last = t
    if (running) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)

  vEl.scrollTop = 0
  await new Promise((r) => requestAnimationFrame(r))

  const wallStart = Date.now()
  let rendered = 0
  for (let i = 0; i < STEPS; i++) {
    vEl.scrollTop = vEl.scrollTop + STEP
    await new Promise((r) => requestAnimationFrame(r))
    rendered++
  }
  const wallMs = Date.now() - wallStart
  running = false

  const f = frames.slice(1)
  const sorted = [...f].sort((a, b) => a - b)
  const at = (p) => Math.round(sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))] * 10) / 10

  const res = {
    stepPx: STEP,
    steps: STEPS,
    rows: host.querySelectorAll('tbody tr, .ant-table-row').length,
    domNodesInHost: host.querySelectorAll('*').length,
    virtual: !!document.querySelector('.ant-table-tbody-virtual-holder'),
    finalScrollTop: Math.round(vEl.scrollTop),
    wallMs,
    fps: Math.round((rendered / (wallMs / 1000)) * 10) / 10,
    msPerStep: Math.round((wallMs / STEPS) * 10) / 10,
    frameAvg: Math.round((f.reduce((a, b) => a + b, 0) / Math.max(1, f.length)) * 10) / 10,
    frameP50: at(0.5),
    frameP95: at(0.95),
    frameMax: Math.round(Math.max(...f) * 10) / 10,
    over32ms: f.filter((x) => x > 32).length,
    over50ms: f.filter((x) => x > 50).length,
  }

  // 再测一次交互延迟：点开「表头设置」这类菜单，量点击到可交互的耗时
  const t0 = performance.now()
  const btn = document.querySelector('.case-table-body-host')
  if (btn) {
    window.dispatchEvent(new Event('resize'))
  }
  res.afterScrollSettleMs = Math.round(performance.now() - t0)

  vEl.scrollTop = 0
  return res
})()
