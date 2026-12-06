(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  await sleep(2500)
  const q = (s) => document.querySelector(s)
  const qa = (s) => Array.from(document.querySelectorAll(s))
  const out = {}

  // 侧栏分组面板：嵌套层级应该有 支付业务 > 退款流程 > 对账中心
  const headers = qa('.side-nav-list .ant-collapse-item > .ant-collapse-header').map(
    (h) => h.textContent.replace(/\d+$/, '').trim().slice(0, 12),
  )
  out.groupHeaders = headers

  // 嵌套缩进：子分组容器应有 .nav-nest 祖先（padding-left 14px）
  const findPanelByTitle = (title) =>
    qa('.side-nav-list .ant-collapse-item').find((it) =>
      (it.querySelector('.ant-collapse-header')?.textContent || '').includes(title),
    )
  const nest = findPanelByTitle('退款流程')
  const top = findPanelByTitle('支付业务')
  out.nestedExists = !!nest && !!top
  if (nest && top) {
    out.nestedIndent = nest.closest('.nav-nest') ? 14 : 0
    // 需求行紧凑度：行高
    const row = top.querySelector('.nav-req-row')
    if (row) {
      const r = row.getBoundingClientRect()
      out.reqRowHeight = Math.round(r.height)
      out.reqRowPadding = getComputedStyle(row).paddingTop
    }
    out.nestChildCount = top.querySelector('.nav-nest')
      ? top.querySelector('.nav-nest').querySelectorAll('.ant-collapse-item').length
      : 0
    // 展开全部三层，看「订单需求」是否出现在对账中心之下
    const expandBtn = [...qa('.side-nav-subhead button')].find((b) => b.textContent.includes('展开全部'))
    if (expandBtn) expandBtn.click()
    await sleep(600)
  }
  const orderReq = findPanelByTitle('对账中心')
  out.orderReqUnderNested = !!orderReq

  // 一键折叠按钮状态
  const collapseBtn = [...qa('.side-nav-subhead button')].find((b) => b.textContent.includes('折叠全部'))
  out.hasCollapseAllBtn = !!collapseBtn
  return out
})()
