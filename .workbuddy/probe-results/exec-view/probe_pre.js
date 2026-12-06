(async () => {
  // 中和 antd 入场动画：headless 下弹层常卡在第一帧（opacity:0），
  // 不中和就会把「看不见」误判成「没渲染」。
  const st = document.createElement('style')
  st.textContent = `
    .ant-select-dropdown, .ant-modal, .ant-drawer, .ant-segmented-thumb {
      animation: none !important; transition: none !important; opacity: 1 !important;
    }`
  document.head.appendChild(st)

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  await sleep(500)

  const segs = Array.from(document.querySelectorAll('.ant-segmented-item')).map((e) =>
    (e.textContent || '').trim(),
  )
  return {
    title: document.title,
    segItems: segs,
    libraryVisible: !!document.querySelector('.case-table-viewport'),
    execVisible: !!document.querySelector('.exec-view'),
  }
})()
