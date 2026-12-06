/**
 * Probe: is the page busy even when nobody touches it?
 *
 * Counts long tasks and frame pacing over an idle window. If long tasks keep
 * appearing while idle, something is re-rendering in a loop (e.g. a
 * ResizeObserver -> setState -> layout -> ResizeObserver cycle).
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

  const tasks = []
  const observer = new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) {
      tasks.push({ duration: Math.round(entry.duration), start: Math.round(entry.startTime) })
    }
  })
  try {
    observer.observe({ entryTypes: ['longtask'] })
  } catch {
    return { error: 'longtask not supported' }
  }

  const windowStart = performance.now()
  await sleep(3000)
  const windowMs = performance.now() - windowStart
  observer.disconnect()

  // frame pacing while idle
  const frames = []
  let last = performance.now()
  await new Promise((resolve) => {
    let n = 0
    const tick = (t) => {
      frames.push(t - last)
      last = t
      if (++n < 90) requestAnimationFrame(tick)
      else resolve()
    }
    requestAnimationFrame(tick)
  })
  const sorted = [...frames].sort((a, b) => a - b)
  const host = document.querySelector('.case-table-body-host')

  return {
    idleWindowMs: Math.round(windowMs),
    idleLongTaskCount: tasks.length,
    idleLongTaskTotalMs: tasks.reduce((a, b) => a + b.duration, 0),
    idleLongTasks: tasks.slice(0, 20),
    frameCount: frames.length,
    frameAvg: Math.round((frames.reduce((a, b) => a + b, 0) / frames.length) * 10) / 10,
    frameP50: Math.round(sorted[Math.floor(sorted.length / 2)] * 10) / 10,
    frameP95: Math.round(sorted[Math.floor(sorted.length * 0.95)] * 10) / 10,
    frameMax: Math.round(Math.max(...frames) * 10) / 10,
    rows: host ? host.querySelectorAll('tbody tr').length : null,
    tableScrollY: host ? host.querySelector('.ant-table-body')?.getBoundingClientRect().height : null,
  }
})()
