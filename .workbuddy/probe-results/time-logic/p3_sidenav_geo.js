// 量测侧边栏「未分组」的真实渲染位置
(() => {
  const pick = (sel) => {
    const el = document.querySelector(sel)
    if (!el) return null
    const r = el.getBoundingClientRect()
    return { sel, top: Math.round(r.top), bottom: Math.round(r.bottom), height: Math.round(r.height), text: (el.textContent || '').slice(0, 30) }
  }
  const siders = [...document.querySelectorAll('.side-nav')]
  const out = { siderFound: siders.length, rects: [] }
  const scopes = [
    '.app-sider-scroll',
    '.side-nav',
    '.side-nav-top',
    '.side-nav-list',
    '.side-nav-actions',
  ]
  for (const s of scopes) out.rects.push(pick(s))
  // Collapse 的每个面板标题
  out.panels = [...document.querySelectorAll('.side-nav-list .ant-collapse-header')].map((el) => {
    const r = el.getBoundingClientRect()
    return { top: Math.round(r.top), text: (el.textContent || '').slice(0, 20) }
  })
  out.window = { h: innerHeight, w: innerWidth }
  return JSON.stringify(out)
})()
